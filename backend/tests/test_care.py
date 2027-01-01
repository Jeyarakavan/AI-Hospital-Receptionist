from datetime import timedelta
from decimal import Decimal

from django.test import SimpleTestCase
from django.utils import timezone

from billing.models import Invoice
from clinical.models import LabOrder, Visit
from clinical.news2 import high_risk_signs, news2
from core.models import HospitalSettings, Notification
from inpatient.models import BedStay
from patients.models import Allergy
from pharmacy.models import Batch

from .base import HospitalTest

NORMAL = dict(age=40, pregnant=False, respiratory_rate=16, spo2=98, on_oxygen=False, systolic=120, pulse=70, consciousness="A", temperature=37)


class News2Tests(SimpleTestCase):
    """Boundaries from Chart 1 of the Royal College of Physicians' NEWS2 report."""

    def score(self, **change):
        return news2(**{**NORMAL, **change})[0]

    def test_every_band_edge(self):
        table = {
            "respiratory_rate": {8: 3, 9: 1, 11: 1, 12: 0, 20: 0, 21: 2, 24: 2, 25: 3},
            "spo2": {91: 3, 92: 2, 93: 2, 94: 1, 95: 1, 96: 0},
            "systolic": {90: 3, 91: 2, 100: 2, 101: 1, 110: 1, 111: 0, 219: 0, 220: 3},
            "pulse": {40: 3, 41: 1, 50: 1, 51: 0, 90: 0, 91: 1, 110: 1, 111: 2, 130: 2, 131: 3},
            "temperature": {35.0: 3, 35.1: 1, 36.0: 1, 36.1: 0, 38.0: 0, 38.1: 1, 39.0: 1, 39.1: 2},
            "consciousness": {"A": 0, "C": 3, "V": 3, "P": 3, "U": 3},
            "on_oxygen": {True: 2, False: 0},
        }
        for field, rows in table.items():
            for value, expected in rows.items():
                with self.subTest(field=field, value=value):
                    self.assertEqual(self.score(**{field: value}), expected)

    def test_scale_two(self):
        for spo2, oxygen, expected in [(83, False, 3), (84, False, 2), (86, False, 1), (88, False, 0), (97, False, 0),
                                       (92, True, 2), (93, True, 3), (95, True, 4), (97, True, 5)]:
            with self.subTest(spo2=spo2, oxygen=oxygen):
                self.assertEqual(self.score(spo2=spo2, on_oxygen=oxygen, spo2_scale_2=True), expected)

    def test_risk_levels(self):
        self.assertEqual(news2(**NORMAL)[1], "low")
        self.assertEqual(news2(**{**NORMAL, "pulse": 131})[1], "low_medium")
        self.assertEqual(news2(**{**NORMAL, "pulse": 131, "temperature": 39.5})[1], "medium")
        self.assertEqual(news2(**{**NORMAL, "pulse": 131, "temperature": 39.5, "spo2": 93})[1], "high")

    def test_not_used_for_children_pregnancy_or_missing_readings(self):
        for change in ({"age": 15}, {"age": None}, {"pregnant": True}, {"pulse": None}, {"consciousness": ""}):
            self.assertIsNone(self.score(**change))

    def test_high_risk_signs(self):
        ok = dict(age=30, pulse=80, respiratory_rate=16, temperature=37, spo2=98, consciousness="A")
        self.assertEqual(high_risk_signs(**ok), [])
        self.assertEqual(len(high_risk_signs(**{**ok, "pulse": 131, "spo2": 91})), 2)
        self.assertEqual(high_risk_signs(**{**ok, "age": 5, "pulse": 150}), [])


class VisitTests(HospitalTest):
    def test_triage_warns_when_signs_do_not_fit(self):
        v = self.visit(started=False)
        body = {"category": "green", "vitals": {"pulse": 140, "consciousness": "A"}}
        self.assertIn("Pulse 140", self.post(self.nurse, f"visits/{v}/triage/", body, 422).data["warnings"][0])
        self.assertEqual(Visit.objects.get(pk=v).vitals.count(), 0)  # Nothing is half saved.
        self.post(self.nurse, f"visits/{v}/triage/", {**body, "note": "Seen by Dr Doctor"}, 200)

    def test_red_patients_come_first(self):
        first, second = self.visit(started=False), self.visit(self.other, started=False)
        self.post(self.nurse, f"visits/{first}/triage/", {"category": "green"}, 200)
        self.post(self.nurse, f"visits/{second}/triage/", {"category": "red"}, 200)
        self.assertEqual([v["id"] for v in self.get(self.doctor, "visits/queue/")], [second, first])
        self.assertTrue(Notification.objects.filter(user=self.doctor, urgent=True).exists())

    def test_one_open_visit_and_numbered_tokens(self):
        self.visit()
        self.post(self.receptionist, "visits/", {"patient": self.patient.pk, "department": self.dept.pk, "complaint": "x"}, 409)
        r = self.post(self.receptionist, "visits/", {"patient": self.other.pk, "department": self.dept.pk, "complaint": "x"}, 201)
        self.assertEqual(r.data["token"], 2)

    def test_visit_needs_a_note_and_diagnosis_to_finish(self):
        v = self.visit()
        self.post(self.doctor, f"visits/{v}/finish/", {"outcome": "home"}, 409)
        self.document(v)
        self.post(self.doctor, f"visits/{v}/finish/", {"outcome": "follow_up"}, 400)
        self.post(self.doctor, f"visits/{v}/finish/", {"outcome": "home", "advice": "Rest"}, 200)
        self.post(self.doctor, f"visits/{v}/vitals/", {"pulse": 80}, 409)
        self.assertEqual(self.get(self.portal_user, "portal/record/")["visits"][0]["advice"], "Rest")

    def test_taking_over_a_colleagues_patient_is_deliberate(self):
        v = self.post(self.receptionist, "visits/", {"patient": self.patient.pk, "department": self.dept.pk, "doctor": self.profile.pk, "complaint": "x"}, 201).data["id"]
        self.post(self.doctor2, f"visits/{v}/start/", {}, 422)
        self.post(self.doctor2, f"visits/{v}/start/", {"take_over": True}, 200)

    def test_notes_are_struck_out_not_edited(self):
        v = self.visit()
        self.document(v)
        note = Visit.objects.get(pk=v).notes.get()
        self.post(self.doctor2, f"visits/{v}/strike_note/", {"note": note.pk, "reason": "x"}, 403)
        self.post(self.doctor, f"visits/{v}/strike_note/", {"note": note.pk, "reason": "Wrong patient"}, 200)
        note.refresh_from_db()
        self.assertEqual((note.assessment, note.struck_reason), ("Cold", "Wrong patient"))
        self.post(self.nurse, f"visits/{v}/notes/", {"kind": "consultation", "plan": "x"}, 403)

    def test_only_doctors_prescribe_order_and_diagnose(self):
        v = self.visit()
        for action in ("prescribe", "order_tests", "diagnoses", "admit", "finish", "start"):
            self.post(self.nurse, f"visits/{v}/{action}/", {}, 403)


class MedicineTests(HospitalTest):
    def prescribe(self, v, *items, expect=201, **extra):
        return self.post(self.doctor, f"visits/{v}/prescribe/", {"items": list(items), **extra}, expect)

    def test_allergies_must_be_asked_first(self):
        self.patient.allergy_status = "not_asked"
        self.patient.save()
        self.prescribe(self.visit(), self.item(self.paracetamol), expect=409)

    def test_allergy_covers_the_whole_class(self):
        v = self.visit()
        for substance in ("Penicillin", "amoxicillin"):
            Allergy.objects.all().delete()
            Allergy.objects.create(patient=self.patient, substance=substance, recorded_by=self.nurse)
            self.assertIn("Allergy", self.prescribe(v, self.item(self.ampicillin), expect=422).data["warnings"][0])
        r = self.prescribe(v, self.item(self.ampicillin), override_reason="Tolerated before")
        self.assertTrue(r.data["prescriptions"][0]["override_warnings"])

    def test_duplicates_are_flagged(self):
        v = self.visit()
        self.prescribe(v, self.item(self.paracetamol))
        self.assertIn("already being taken", self.prescribe(v, self.item(self.paracetamol), expect=422).data["warnings"][0])

    def test_oldest_batch_goes_first_and_is_billed(self):
        v = self.visit()
        p = self.prescribe(v, self.item(self.paracetamol)).data["prescriptions"][0]
        self.post(self.pharmacist, f"prescriptions/{p['id']}/dispense/", {"quantities": {p["items"][0]["id"]: 12}}, 200)
        self.assertEqual(dict(Batch.objects.values_list("batch_number", "quantity")), {"SOON": 0, "LATE": 48})
        self.assertEqual(Invoice.objects.get(visit=v).total, Decimal("1024.00"))
        self.post(self.pharmacist, f"prescriptions/{p['id']}/dispense/", {"quantities": {p["items"][0]["id"]: 4}}, 400)
        self.assertEqual(self.post(self.pharmacist, f"prescriptions/{p['id']}/dispense/", {"quantities": {p["items"][0]["id"]: 3}}, 200).data["status"], "dispensed")

    def test_expired_stock_is_never_used(self):
        Batch.objects.update(expires_on=timezone.localdate())
        p = self.prescribe(self.visit(), self.item(self.paracetamol)).data["prescriptions"][0]
        self.post(self.pharmacist, f"prescriptions/{p['id']}/dispense/", {"quantities": {p["items"][0]["id"]: 1}}, 409)


class LabTests(HospitalTest):
    def order(self):
        v = self.visit()
        return v, self.post(self.doctor, f"visits/{v}/order_tests/", {"tests": [self.test.pk]}, 201).data["lab_orders"][0]["id"]

    def test_result_reaches_people_only_after_release(self):
        v, o = self.order()
        self.post(self.lab, f"lab-orders/{o}/results/", {"values": {self.k.pk: "7"}}, 409)
        self.post(self.nurse, f"lab-orders/{o}/collect/", {}, 200)
        self.post(self.lab, f"lab-orders/{o}/results/", {"values": {self.k.pk: "high"}}, 400)
        self.post(self.lab, f"lab-orders/{o}/results/", {"values": {self.k.pk: "6.9"}}, 200)
        self.assertEqual(self.get(self.doctor, f"visits/{v}/")["lab_orders"][0]["results"], [])
        self.assertEqual(self.get(self.portal_user, "portal/results/"), [])
        self.post(self.lab, f"lab-orders/{o}/verify/", {}, 200)
        self.assertEqual(self.get(self.portal_user, "portal/results/")[0]["results"][0]["flag"], "critical")
        self.assertIn("CRITICAL", Notification.objects.get(user=self.doctor).title)

    def test_rejected_sample_is_taken_again(self):
        _, o = self.order()
        self.post(self.lab, f"lab-orders/{o}/collect/", {}, 200)
        self.assertEqual(self.post(self.lab, f"lab-orders/{o}/reject/", {"reason": "Clotted"}, 200).data["status"], "ordered")

    def test_cancelled_test_is_not_charged(self):
        v, o = self.order()
        self.assertEqual(Invoice.objects.get(visit=v).total, 1500)
        self.post(self.doctor, f"lab-orders/{o}/cancel/", {"reason": "Not needed"}, 200)
        self.assertEqual(Invoice.objects.get(visit=v).total, 1000)


class WardTests(HospitalTest):
    def admit(self, patient=None):
        v = self.visit(patient)
        self.document(v)
        a = self.post(self.doctor, f"visits/{v}/admit/", {"reason": "Observation"}, 201).data["admission"]["id"]
        return v, a

    def test_whole_ward_stay(self):
        v, a = self.admit()
        self.post(self.nurse, f"admissions/{a}/assign_bed/", {"bed": self.bed.pk}, 200)
        self.post(self.nurse, f"admissions/{a}/assign_bed/", {"bed": self.bed2.pk}, 400)
        self.post(self.nurse, f"admissions/{a}/assign_bed/", {"bed": self.bed2.pk, "reason": "Closer to nurses"}, 200)
        self.bed.refresh_from_db()
        self.assertEqual(self.bed.status, "cleaning")
        BedStay.objects.filter(bed=self.bed2).update(start=timezone.now() - timedelta(days=3))

        p = self.post(self.doctor, f"visits/{v}/prescribe/", {"items": [self.item(self.paracetamol, frequency="OD")], "for_ward": True}, 201).data["prescriptions"][0]
        dose = {"item": p["items"][0]["id"], "status": "given", "number": self.patient.phn}
        self.post(self.nurse, f"admissions/{a}/rounds/", {**dose, "number": self.other.nic}, 400)
        self.post(self.doctor, f"admissions/{a}/rounds/", dose, 403)
        self.post(self.nurse, f"admissions/{a}/rounds/", {**dose, "number": "199050101234"}, 201)  # Her old card, in the new format.
        self.post(self.nurse, f"admissions/{a}/rounds/", dose, 422)
        self.post(self.nurse, f"admissions/{a}/rounds/", {**dose, "status": "refused"}, 400)

        self.post(self.nurse, f"admissions/{a}/discharge/", {}, 409)
        self.post(self.doctor, f"admissions/{a}/ready/", {"summary": "Recovered well", "outcome": "discharged", "advice": "Rest"}, 200)
        self.post(self.doctor, f"visits/{v}/order_tests/", {"tests": [self.test.pk]}, 201)
        self.post(self.nurse, f"admissions/{a}/discharge/", {}, 422)
        self.post(self.nurse, f"admissions/{a}/discharge/", {"confirm": True}, 200)
        visit = Visit.objects.get(pk=v)
        self.assertEqual((visit.status, visit.kind, visit.outcome), ("finished", "inpatient", "discharged"))
        self.assertEqual(visit.invoice.lines.get(kind="bed").quantity, 3)
        self.assertTrue(visit.prescriptions.get().items.get().stopped_at)
        self.assertGreater(visit.invoice.balance, 0)  # An unpaid bill does not keep anyone in hospital.

    def test_bed_rules(self):
        _, a = self.admit()
        _, b = self.admit(self.other)
        self.post(self.nurse, f"admissions/{a}/assign_bed/", {"bed": self.bed.pk}, 200)
        self.post(self.nurse, f"admissions/{b}/assign_bed/", {"bed": self.bed.pk}, 409)
        self.post(self.nurse, f"admissions/{b}/assign_bed/", {"bed": self.bed2.pk}, 422)
        self.assertEqual(self.as_(self.admin).delete(f"/api/beds/{self.bed.pk}/").status_code, 409)

    def test_patient_waiting_for_a_bed_cannot_be_sent_home(self):
        v, a = self.admit()
        self.post(self.doctor, f"visits/{v}/finish/", {"outcome": "home"}, 409)
        self.post(self.doctor, f"admissions/{a}/cancel/", {"reason": "Better"}, 200)
        self.post(self.doctor, f"visits/{v}/finish/", {"outcome": "home"}, 200)

    def test_bed_board_hides_medical_reason_from_reception(self):
        self.admit()
        self.assertEqual(self.get(self.receptionist, "admissions/board/")["waiting"][0]["reason"], "")
        self.assertEqual(self.get(self.admin, "admissions/board/")["waiting"], [])


class BillingTests(HospitalTest):
    def setUp(self):
        super().setUp()
        self.v = self.visit()
        self.inv = Invoice.objects.get(visit=self.v).pk

    def test_payments_cannot_exceed_the_bill(self):
        self.post(self.cashier, f"invoices/{self.inv}/pay/", {"amount": "1000.01", "method": "cash"}, 400)
        self.post(self.cashier, f"invoices/{self.inv}/pay/", {"amount": "600", "method": "cash"}, 200)
        r = self.post(self.cashier, f"invoices/{self.inv}/pay/", {"amount": "400", "method": "card"}, 200)
        self.assertEqual(Decimal(r.data["balance"]), 0)
        line = Invoice.objects.get(pk=self.inv).lines.get()
        self.post(self.cashier, f"invoices/{self.inv}/remove_line/", {"line": line.pk, "reason": "x"}, 409)
        self.post(self.cashier, f"invoices/{self.inv}/refund/", {"amount": "1000", "method": "cash", "reason": "Not seen"}, 200)
        self.post(self.cashier, f"invoices/{self.inv}/remove_line/", {"line": line.pk, "reason": "Not seen"}, 200)

    def test_open_visit_cannot_be_finalised_and_late_charge_reopens(self):
        self.post(self.cashier, f"invoices/{self.inv}/finalise/", {}, 409)
        self.document(self.v)
        p = self.post(self.doctor, f"visits/{self.v}/prescribe/", {"items": [self.item(self.paracetamol)]}, 201).data["prescriptions"][0]
        self.post(self.doctor, f"visits/{self.v}/finish/", {"outcome": "home"}, 200)
        self.post(self.cashier, f"invoices/{self.inv}/finalise/", {}, 200)
        self.post(self.pharmacist, f"prescriptions/{p['id']}/dispense/", {"quantities": {p["items"][0]["id"]: 15}}, 200)
        self.assertEqual(Invoice.objects.get(pk=self.inv).status, "open")

    def test_admin_reads_bills_but_takes_no_money(self):
        self.post(self.admin, f"invoices/{self.inv}/pay/", {"amount": "1", "method": "cash"}, 403)

    def test_free_hospital_creates_no_bills(self):
        self.assertFalse(HospitalSettings().billing_enabled)  # Free government care is the default.
        HospitalSettings.objects.update(billing_enabled=False)
        v = self.visit(self.other)
        self.post(self.doctor, f"visits/{v}/order_tests/", {"tests": [self.test.pk]}, 201)
        self.assertFalse(Invoice.objects.filter(visit=v).exists())
        self.assertEqual(LabOrder.objects.filter(visit=v).count(), 1)


class WorkspaceTests(HospitalTest):
    def test_every_role_has_a_dashboard(self):
        for role in ("admin", "receptionist", "nurse", "doctor", "lab", "pharmacist", "cashier"):
            self.assertTrue(self.get(getattr(self, role), "dashboard/")["tiles"])
        self.visit()
        self.assertEqual(self.get(self.admin, "reports/")["visits"], 1)
        self.assertIsNone(self.get(self.portal_user, "portal/overview/")["current_visit"]["ahead"])

    def test_messages_are_private(self):
        self.post(self.doctor, "messages/", {"recipient": self.nurse.pk, "body": "Bed 4 please"}, 201)
        self.assertEqual(self.get(self.nurse, "notifications/unread/")["messages"], 1)
        self.assertEqual(len(self.get(self.nurse, f"messages/?with={self.doctor.pk}")), 1)
        self.assertEqual(self.get(self.lab, f"messages/?with={self.doctor.pk}"), [])
        self.post(self.doctor, "messages/", {"recipient": self.portal_user.pk, "body": "x"}, 400)
