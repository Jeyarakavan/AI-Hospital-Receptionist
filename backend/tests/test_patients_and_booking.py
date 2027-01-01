from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from django.db import connections, transaction
from django.test import TransactionTestCase
from django.utils import timezone

from appointments.models import Appointment, Leave, Schedule
from patients import nic, phn
from patients.models import Patient

from .base import HospitalTest


class PatientTests(HospitalTest):
    new = {"full_name": "Ana Perera", "date_of_birth": "1990-01-01", "sex": "female", "phone": "0770000001", "no_nic_reason": "Card lost"}

    def test_health_number_has_a_working_check_digit(self):
        self.assertEqual(phn.check_digit("7992739871"), "3")
        number = self.patient.phn
        self.assertTrue(phn.is_valid(f"{number[:4]} {number[4:7]} {number[7:]}".lower()))
        self.assertFalse(phn.is_valid(number[:-1] + str((int(number[-1]) + 1) % 10)))

    def test_possible_duplicate_needs_confirmation(self):
        self.post(self.receptionist, "patients/", self.new, 422)
        self.post(self.receptionist, "patients/", {**self.new, "confirm_new": True}, 201)

    def test_relatives_who_share_a_phone_stay_separate(self):
        self.post(self.receptionist, "patients/", {**self.new, "full_name": "Carl Perera", "phone": self.patient.phone}, 201)
        self.patient.refresh_from_db()
        self.assertEqual(self.patient.full_name, "Ana Perera")

    def test_nic_is_the_unique_key_in_old_and_new_format(self):
        card = nic.parse("855420159v")  # The example of the Department for Registration of Persons.
        self.assertEqual((card.key, card.born, card.sex), ("198554200159", date(1985, 2, 11), "female"))
        for wrong in ("", "901V", "85542015V9", "198540000159", "855420159", "299900112345"):
            with self.assertRaises(ValueError, msg=wrong):
                nic.parse(wrong)
        self.assertIsNone(nic.parse("198506000159").born)  # 29 February 1985 does not exist.
        person = {"full_name": "X Y", "nic": "19905010 1234", "phone": "1"}
        self.post(self.receptionist, "patients/", person, 400)  # Ana's old number in the new format.
        made = self.post(self.receptionist, "patients/", {**person, "nic": "855420159v", "sex": "", "date_of_birth": None}, 201).data
        self.assertEqual((made["nic"], made["date_of_birth"], made["sex"]), ("855420159V", "1985-02-11", "female"))

    def test_nic_that_differs_from_the_form_gives_a_warning(self):
        person = {**self.new, "full_name": "X Y", "nic": "855420159V"}
        self.assertEqual(len(self.post(self.receptionist, "patients/", person, 422).data["warnings"]), 1)
        self.post(self.receptionist, "patients/", {**person, "confirm_new": True}, 201)

    def test_nobody_is_refused_for_a_missing_card(self):
        adult = {"full_name": "No Card", "sex": "male", "date_of_birth": "1970-05-05"}
        self.post(self.receptionist, "patients/", adult, 400)
        self.post(self.receptionist, "patients/", {**adult, "no_nic_reason": "Lost in a flood"}, 201)
        self.post(self.receptionist, "patients/", {**adult, "full_name": "Visitor", "passport": "n 123"}, 201)
        child = {"full_name": "Little One", "sex": "female", "date_of_birth": str(timezone.localdate() - timedelta(days=900))}
        self.post(self.receptionist, "patients/", child, 400)
        for name in ("Little One", "Her Brother"):  # Brothers and sisters share a guardian.
            self.post(self.receptionist, "patients/", {**child, "full_name": name, "guardian_name": "Ana Perera", "guardian_nic": "905011234V"}, 201)
        self.assertEqual(self.get(self.receptionist, "patients/?search=905011234V")["count"], 3)

    def test_unknown_emergency_patient_can_be_registered(self):
        self.post(self.receptionist, "patients/", {"full_name": "Unknown man", "sex": "male", "is_unidentified": True}, 201)
        self.post(self.receptionist, "patients/", {"full_name": "No Birthday", "sex": "male"}, 400)

    def test_removing_the_last_allergy_asks_again(self):
        a = self.post(self.nurse, f"patients/{self.patient.pk}/allergies/", {"substance": "Latex"}, 201).data["id"]
        self.post(self.nurse, f"patients/{self.patient.pk}/no_allergies/", {}, 409)
        self.post(self.nurse, f"patients/{self.patient.pk}/remove_allergy/", {"allergy": a, "reason": "Entered by mistake"}, 204)
        self.patient.refresh_from_db()
        self.assertEqual(self.patient.allergy_status, "not_asked")

    def test_search(self):
        for term, count in (("ana", 1), (self.patient.phn.lower(), 1), ("905011234v", 1), ("199050101234", 1), ("0771234567", 2), ("zzz", 0)):
            self.assertEqual(self.get(self.receptionist, f"patients/?search={term}")["count"], count, term)


class BookingTests(HospitalTest):
    def test_slot_can_be_booked_once(self):
        self.book()
        self.book(patient=self.other, expect=409)

    def test_closing_time_and_odd_times_are_refused(self):
        self.book(start=self.slot(hour=10), expect=400)
        self.book(start=self.slot(minute=10), expect=400)
        self.book(start=self.slot(days=-1), expect=409)
        self.book(start=self.slot(days=200), expect=400)

    def test_appointment_can_be_moved_and_cancelled(self):
        """Editing any appointment crashed in the old version."""
        pk = self.book().data["id"]
        self.post(self.receptionist, f"appointments/{pk}/reschedule/", {"start": self.slot(minute=30).isoformat()}, 200)
        self.book(patient=self.other)  # The old time is free again.
        self.post(self.doctor, f"appointments/{pk}/cancel/", {"reason": "Doctor away"}, 200)
        self.post(self.receptionist, f"appointments/{pk}/reschedule/", {"start": self.slot(days=2).isoformat()}, 409)

    def test_leave_blocks_booking_and_lists_affected_patients(self):
        self.book()
        day = str(timezone.localdate() + timedelta(days=1))
        r = self.post(self.doctor, "leave/", {"doctor": self.profile.pk, "start_date": day, "end_date": day}, 201)
        self.assertEqual(len(r.data["affected"]), 1)
        self.book(patient=self.other, start=self.slot(minute=30), expect=400)

    def test_doctors_change_only_their_own_times(self):
        body = {"doctor": self.profile.pk, "weekday": 0, "start_time": "13:00", "end_time": "14:00"}
        self.post(self.doctor2, "schedules/", body, 403)
        self.post(self.doctor, "schedules/", body, 201)
        self.post(self.doctor, "schedules/", {**body, "start_time": "13:30", "end_time": "15:00"}, 400)
        session = Schedule.objects.filter(doctor=self.profile).first()
        self.assertEqual(self.as_(self.doctor2).delete(f"/api/schedules/{session.pk}/").status_code, 403)

    def test_arrival_only_on_the_day(self):
        pk = self.book().data["id"]
        self.post(self.receptionist, f"appointments/{pk}/arrive/", {}, 409)
        Appointment.objects.filter(pk=pk).update(start=timezone.now(), end=timezone.now() + timedelta(minutes=30))
        self.assertEqual(self.post(self.receptionist, f"appointments/{pk}/arrive/", {}, 201).data["token"], 1)


class PortalTests(HospitalTest):
    def portal_book(self, start, expect=201):
        return self.post(self.portal_user, "portal/appointments/", {"doctor": self.profile.pk, "start": start.isoformat(), "reason": "Cough"}, expect)

    def test_patient_books_moves_and_cancels(self):
        pk = self.portal_book(self.slot()).data["id"]
        self.post(self.portal_user, f"portal/appointments/{pk}/move/", {"start": self.slot(minute=30).isoformat()}, 200)
        self.post(self.portal_user, f"portal/appointments/{pk}/cancel/", {}, 200)

    def test_patient_cannot_touch_another_persons_appointment(self):
        pk = self.book(patient=self.other).data["id"]
        self.post(self.portal_user, f"portal/appointments/{pk}/cancel/", {}, 404)

    def test_late_change_is_refused(self):
        pk = self.portal_book(self.slot()).data["id"]
        soon = timezone.now() + timedelta(minutes=30)
        Appointment.objects.filter(pk=pk).update(start=soon, end=soon + timedelta(minutes=30))
        self.post(self.portal_user, f"portal/appointments/{pk}/cancel/", {}, 409)

    def test_patient_updates_contact_details_only(self):
        r = self.as_(self.portal_user).patch("/api/portal/details/", {"phone": "0779999999", "full_name": "Hacker", "nic": "1"}, format="json")
        self.assertEqual((r.data["phone"], r.data["full_name"], r.data["nic"]), ("0779999999", "Ana Perera", "905011234V"))


class RaceTest(TransactionTestCase):
    """Two people press Book at the same moment."""

    def test_only_one_booking_wins(self):
        with transaction.atomic():
            HospitalTest.setUpTestData.__func__(type(self))
        helper = HospitalTest()
        start = helper.slot()
        patients = list(Patient.objects.all())

        def attempt(patient):
            try:
                client = helper.as_(self.receptionist)
                return client.post("/api/appointments/", {"patient": patient.pk, "doctor": self.profile.pk, "start": start.isoformat(), "reason": "x"}, format="json").status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(2) as pool:
            codes = sorted(pool.map(attempt, patients))
        self.assertEqual(codes, [201, 409])
        self.assertEqual(Leave.objects.count(), 0)
        self.assertEqual(Appointment.objects.count(), 1)
