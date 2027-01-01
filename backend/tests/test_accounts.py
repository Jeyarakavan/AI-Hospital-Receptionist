import re

from django.core import mail
from rest_framework.test import APIClient

from accounts.models import User
from core.models import AuditLog
from patients.models import Patient, PortalClaim

from .base import PASSWORD, HospitalTest

SIGNUP = {"email": "new@t.example", "password": "Blue-kettle-77", "full_name": "New Person", "phone": "0770000000", "date_of_birth": "1995-05-05", "sex": "female", "nic": "199562612345"}


class AuthTests(HospitalTest):
    def login(self, password=PASSWORD, client=None):
        return (client or APIClient()).post("/api/auth/login/", {"email": "DOCTOR@t.example", "password": password})

    def test_sign_in_and_out(self):
        client = APIClient()
        self.assertEqual(self.login(client=client).status_code, 200)
        self.assertEqual(client.get("/api/auth/session/").data["user"]["role"], "doctor")
        client.post("/api/auth/logout/")
        self.assertEqual(client.get("/api/dashboard/").status_code, 401)

    def test_csrf_token_is_required(self):
        client = APIClient(enforce_csrf_checks=True)
        self.assertEqual(client.post("/api/auth/login/", {"email": "doctor@t.example", "password": PASSWORD}).status_code, 403)

    def test_account_locks_after_five_wrong_passwords(self):
        for _ in range(5):
            self.assertEqual(self.login("wrong").status_code, 400)
        self.assertEqual(self.login().status_code, 429)
        self.assertTrue(AuditLog.objects.filter(action="account_locked").exists())

    def test_nobody_can_choose_their_own_role(self):
        r = APIClient().post("/api/auth/signup/", {**SIGNUP, "role": "admin"})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(User.objects.get(email="new@t.example").role, "patient")
        for role in ("doctor", "nurse", "receptionist", "patient"):
            user = self.portal_user if role == "patient" else getattr(self, role)
            self.assertEqual(self.as_(user).patch(f"/api/staff/{user.pk}/", {"role": "admin"}).status_code, 403)

    def test_signup_never_opens_an_existing_record(self):
        client = APIClient()
        r = client.post("/api/auth/signup/", {**SIGNUP, "full_name": "someone else", "date_of_birth": "1980-01-01", "nic": "198000109999"})
        self.assertTrue(r.data["user"]["portal_pending"])
        self.assertEqual(client.get("/api/portal/record/").status_code, 403)
        claim = PortalClaim.objects.get()
        self.post(self.receptionist, f"portal-claims/{claim.pk}/approve/", {"patient": self.other.pk}, 200)
        self.assertEqual(client.get("/api/portal/record/").data["phn"], self.other.phn)

    def test_signup_creates_a_record_for_a_new_person(self):
        APIClient().post("/api/auth/signup/", SIGNUP)
        self.assertEqual(Patient.objects.get(full_name="New Person").user.email, "new@t.example")

    def test_signup_needs_a_nic_that_fits_the_birth_date(self):
        for wrong in ({"nic": ""}, {"nic": "123"}, {"date_of_birth": "1995-05-06"}):
            self.assertEqual(APIClient().post("/api/auth/signup/", {**SIGNUP, **wrong}).status_code, 400, wrong)

    def test_a_nic_number_alone_never_opens_health_information(self):
        client = APIClient()
        client.post("/api/auth/signup/", SIGNUP)
        patient = Patient.objects.get(nic=SIGNUP["nic"])
        self.visit(patient)
        for page in ("results", "medicines", "record", "bills"):
            self.assertEqual(client.get(f"/api/portal/{page}/").status_code, 403, page)
        self.assertIsNone(client.get("/api/portal/overview/").data["current_visit"])
        self.assertEqual(self.as_(self.receptionist).patch(f"/api/patients/{patient.pk}/", {"address": "Home"}).status_code, 409)
        self.post(self.receptionist, f"patients/{patient.pk}/confirm_id/", {}, 200)
        self.assertEqual(client.get("/api/portal/record/").status_code, 200)
        self.post(self.receptionist, f"patients/{patient.pk}/disconnect_account/", {"reason": "Not their account"}, 200)
        self.assertIn(client.get("/api/portal/record/").status_code, (401, 403))

    def test_reset_link_works_once_and_gives_no_hints(self):
        client = APIClient()
        with self.captureOnCommitCallbacks(execute=True):
            known = client.post("/api/auth/forgot/", {"email": "doctor@t.example"})
            unknown = client.post("/api/auth/forgot/", {"email": "nobody@t.example"})
        self.assertEqual(known.data, unknown.data)
        self.assertEqual(len(mail.outbox), 1)
        uid, token = re.search(r"uid=(\S+)&token=(\S+)", mail.outbox[0].body).groups()
        body = {"uid": uid, "token": token, "new_password": "Green-ladder-19"}
        self.assertEqual(client.post("/api/auth/reset/", body).status_code, 200)
        self.assertEqual(client.post("/api/auth/reset/", body).status_code, 400)

    def test_new_staff_must_replace_the_temporary_password(self):
        r = self.post(self.admin, "staff/", {"email": "n2@t.example", "full_name": "Nurse Two", "role": "nurse"}, 201)
        client, temporary = APIClient(), r.data["temporary_password"]
        client.post("/api/auth/login/", {"email": "n2@t.example", "password": temporary})
        self.assertEqual(client.get("/api/patients/").status_code, 403)
        client.post("/api/auth/change_password/", {"current_password": temporary, "new_password": "Silver-window-31"})
        self.assertEqual(client.get("/api/patients/").status_code, 200)

    def test_switching_off_an_account_ends_its_sessions(self):
        client = APIClient()
        self.login(client=client)
        self.as_(self.admin).patch(f"/api/staff/{self.doctor.pk}/", {"is_active": False}, format="json")
        self.assertEqual(client.get("/api/dashboard/").status_code, 401)

    def test_admin_cannot_lock_themselves_out(self):
        self.assertEqual(self.as_(self.admin).patch(f"/api/staff/{self.admin.pk}/", {"is_active": False}, format="json").status_code, 409)


class AccessTests(HospitalTest):
    def test_each_role_reaches_only_what_it_needs(self):
        v = self.visit()
        allowed = {
            f"visits/{v}/": {"doctor", "nurse"},
            f"patients/{self.patient.pk}/chart/": {"doctor", "nurse"},
            f"patients/{self.patient.pk}/safety/": {"doctor", "nurse", "pharmacist", "lab"},
            "visits/queue/": {"doctor", "nurse", "receptionist"},
            "lab-orders/": {"lab", "doctor", "nurse"},
            "prescriptions/waiting/": {"pharmacist", "doctor", "nurse"},
            "invoices/": {"cashier", "admin"},
            "portal-claims/": {"receptionist"},
            "batches/": {"pharmacist", "admin"},
            "staff/": {"admin"}, "audit/": {"admin"}, "reports/": {"admin"},
            "portal/record/": {"portal_user"},
        }
        everyone = ("admin", "receptionist", "nurse", "doctor", "lab", "pharmacist", "cashier", "portal_user")
        for url, roles in allowed.items():
            for role in everyone:
                with self.subTest(url=url, role=role):
                    self.assertEqual(self.as_(getattr(self, role)).get(f"/api/{url}").status_code, 200 if role in roles else 403)

    def test_lab_pharmacy_and_cashier_do_not_see_contact_details(self):
        for user in (self.lab, self.pharmacist, self.cashier):
            self.assertNotIn("phone", self.get(user, "patients/")["results"][0])

    def test_visitors_see_nothing_private(self):
        for url in ("patients/", "visits/queue/", "staff/", "portal/record/", "settings/"):
            self.assertEqual(APIClient().get(f"/api/{url}").status_code, 401)
        self.assertEqual(APIClient().get("/api/public/hospital/").status_code, 200)

    def test_opening_a_chart_is_recorded(self):
        self.get(self.nurse, f"patients/{self.patient.pk}/chart/")
        log = AuditLog.objects.get(action="chart_opened")
        self.assertEqual((log.user, log.patient), (self.nurse, self.patient))

    def test_medical_records_cannot_be_deleted(self):
        for user in (self.admin, self.doctor, self.receptionist):
            self.assertIn(self.as_(user).delete(f"/api/patients/{self.patient.pk}/").status_code, (403, 405))

    def test_private_data_is_never_cached(self):
        response = self.as_(self.nurse).get("/api/patients/")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
