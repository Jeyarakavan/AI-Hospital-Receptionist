from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import DoctorProfile, User
from appointments.models import Schedule
from core.models import HospitalSettings
from clinical.models import LabParameter, LabTest
from facility.models import Bed, Department, Ward
from patients.models import Patient
from pharmacy.models import Medicine
from pharmacy.services import receive

PASSWORD = "Correct-horse-42"


class HospitalTest(TestCase):
    """A small hospital with one person in each role."""

    @classmethod
    def setUpTestData(cls):
        HospitalSettings.objects.create(billing_enabled=True, phone="0210000000")  # Free care is the default: see test_free_hospital.
        cls.dept = Department.objects.create(name="Clinic")
        for role in ("admin", "receptionist", "nurse", "doctor", "lab", "pharmacist", "cashier"):
            setattr(cls, role, User.objects.create_user(f"{role}@t.example", PASSWORD, full_name=role.title(), role=role))
        cls.doctor2 = User.objects.create_user("doctor2@t.example", PASSWORD, full_name="Second", role="doctor")
        cls.profile = DoctorProfile.objects.create(user=cls.doctor, department=cls.dept, specialty="GP", consultation_fee=1000)
        cls.profile2 = DoctorProfile.objects.create(user=cls.doctor2, department=cls.dept, specialty="GP", consultation_fee=1000)
        for day in range(7):
            Schedule.objects.create(doctor=cls.profile, weekday=day, start_time=time(9), end_time=time(10), slot_minutes=30)
        cls.patient = Patient.objects.create(full_name="Ana Perera", nic="905011234V", id_checked_at=timezone.now(), date_of_birth=date(1990, 1, 1), sex="female", phone="0771234567", allergy_status="none")
        cls.other = Patient.objects.create(full_name="Ben Silva", nic="198000109999", id_checked_at=timezone.now(), date_of_birth=date(1980, 1, 1), sex="male", phone="0771234567", allergy_status="none")
        cls.portal_user = User.objects.create_user("ana@t.example", PASSWORD, full_name="Ana Perera", role="patient")
        cls.patient.user = cls.portal_user
        cls.patient.save()
        cls.ward = Ward.objects.create(name="Ward A", sex="female", daily_rate=5000)
        cls.bed = Bed.objects.create(ward=cls.ward, label="01")
        cls.bed2 = Bed.objects.create(ward=cls.ward, label="02")
        cls.amoxicillin = Medicine.objects.create(generic_name="Amoxicillin", drug_class="Penicillin", form="capsule", strength="500 mg", unit_price=10)
        cls.ampicillin = Medicine.objects.create(generic_name="Ampicillin", drug_class="Penicillin", form="capsule", strength="250 mg", unit_price=10)
        cls.paracetamol = Medicine.objects.create(generic_name="Paracetamol", drug_class="Analgesic", form="tablet", strength="500 mg", unit_price=2)
        today = timezone.localdate()
        receive(medicine=cls.paracetamol, batch_number="LATE", expires_on=today + timedelta(days=300), quantity=50, user=cls.pharmacist)
        receive(medicine=cls.paracetamol, batch_number="SOON", expires_on=today + timedelta(days=30), quantity=10, user=cls.pharmacist)
        cls.test = LabTest.objects.create(name="Potassium", price=500)
        cls.k = LabParameter.objects.create(test=cls.test, name="Potassium", unit="mmol/L", low=Decimal("3.5"), high=Decimal("5.1"),
                                            critical_low=Decimal("2.5"), critical_high=Decimal("6.5"))

    def setUp(self):
        cache.clear()  # Resets request limits.

    def as_(self, user):
        client = APIClient()
        client.force_authenticate(User.objects.get(pk=user.pk))
        return client

    def post(self, user, url, data=None, expect=None):
        response = self.as_(user).post(f"/api/{url}", data or {}, format="json")
        if expect:
            self.assertEqual(response.status_code, expect, getattr(response, "data", response))
        return response

    def get(self, user, url, expect=200):
        response = self.as_(user).get(f"/api/{url}")
        self.assertEqual(response.status_code, expect, getattr(response, "data", response))
        return response.data

    def slot(self, days=1, hour=9, minute=0):
        day = timezone.localdate() + timedelta(days=days)
        return datetime.combine(day, time(hour, minute), tzinfo=timezone.get_current_timezone())

    def book(self, patient=None, start=None, expect=201, user=None):
        return self.post(user or self.receptionist, "appointments/", {
            "patient": (patient or self.patient).pk, "doctor": self.profile.pk, "start": (start or self.slot()).isoformat(), "reason": "Cough"}, expect)

    def visit(self, patient=None, started=True):
        v = self.post(self.receptionist, "visits/", {"patient": (patient or self.patient).pk, "department": self.dept.pk, "complaint": "Cough"}, 201).data["id"]
        if started:
            self.post(self.doctor, f"visits/{v}/start/", {}, 200)
        return v

    def document(self, v):
        self.post(self.doctor, f"visits/{v}/notes/", {"kind": "consultation", "assessment": "Cold"}, 201)
        self.post(self.doctor, f"visits/{v}/diagnoses/", {"name": "Common cold"}, 201)

    def item(self, medicine, **extra):
        return {"medicine": medicine.pk, "dose": "1", "frequency": "TDS", "days": 5, "quantity": 15, **extra}
