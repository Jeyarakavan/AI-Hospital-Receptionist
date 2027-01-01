"""Fill an empty database with a made-up hospital, so every screen has something to show."""
from datetime import date, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import get_random_string

from accounts.models import DoctorProfile, User
from appointments.models import Appointment, Schedule
from appointments.services import slots_for
from billing.services import pay
from clinical import services as clinical
from clinical.models import LabParameter, LabTest, Note
from core.models import Announcement, HospitalSettings
from facility.models import Bed, Department, ServiceItem, Ward
from inpatient import services as inpatient
from patients.models import Allergy, Condition, Patient
from pharmacy.models import Medicine
from pharmacy.services import dispense, receive

STAFF = [
    ("admin", "Ishara Fernando"), ("receptionist", "Tharshini Kumar"), ("nurse", "Dilani Perera"),
    ("lab", "Ruwan Jayasinghe"), ("pharmacist", "Fathima Nazeer"), ("cashier", "Suresh Rajan"),
]
DOCTORS = [
    ("doctor", "Anjali Sivakumar", "Outpatient clinic", "General medicine", "MBBS, MD", "English, Tamil", 1500),
    ("doctor2", "Kasun Wijeratne", "Cardiology", "Cardiology", "MBBS, MD, MRCP", "English, Sinhala", 3000),
    ("doctor3", "Maryam Hameed", "Children's clinic", "Paediatrics", "MBBS, DCH, MD", "English, Tamil, Sinhala", 2000),
    ("doctor4", "Nimal Gunaratne", "Emergency", "Emergency medicine", "MBBS, MD", "English, Sinhala", 2500),
]
DEPARTMENTS = [
    ("Outpatient clinic", "Everyday illness, check-ups and referrals", "Ground floor, rooms 1 to 6", False),
    ("Emergency", "Open all day, every day", "Ground floor, east entrance", True),
    ("Cardiology", "Heart and blood pressure care", "First floor, room 12", False),
    ("Children's clinic", "Care for babies, children and teenagers", "First floor, room 8", False),
]
PATIENTS = [
    ("Kavitha Selvam", date(1988, 4, 12), "female", "0771000001", "O+"),
    ("Nuwan Bandara", date(1959, 9, 3), "male", "0771000002", "A+"),
    ("Aisha Rahman", date(2019, 1, 25), "female", "0771000003", "B+"),
    ("Pradeep Silva", date(1975, 11, 30), "male", "0771000004", "AB+"),
    ("Meena Arul", date(1994, 7, 8), "female", "0771000005", "O-"),
    ("George Mendis", date(1948, 2, 17), "male", "0771000006", "A-"),
    ("Shanthi Joseph", date(1966, 6, 21), "female", "0771000007", "B-"),
    ("Rifkan Ismail", date(2001, 12, 5), "male", "0771000008", "O+"),
]
MEDICINES = [  # name, class, form, strength, price, reorder, high alert, stock
    ("Paracetamol", "Analgesic", "tablet", "500 mg", "3", 500, False, 4000),
    ("Amoxicillin", "Penicillin", "capsule", "500 mg", "18", 200, False, 900),
    ("Co-amoxiclav", "Penicillin", "tablet", "625 mg", "65", 100, False, 60),
    ("Azithromycin", "Macrolide", "tablet", "500 mg", "90", 60, False, 240),
    ("Metformin", "Biguanide", "tablet", "500 mg", "6", 500, False, 3000),
    ("Amlodipine", "Calcium channel blocker", "tablet", "5 mg", "5", 300, False, 1800),
    ("Atorvastatin", "Statin", "tablet", "20 mg", "12", 300, False, 1500),
    ("Aspirin", "Salicylate", "tablet", "75 mg", "3", 300, False, 2000),
    ("Salbutamol", "Bronchodilator", "inhaler", "100 micrograms", "650", 20, False, 45),
    ("Insulin soluble", "Insulin", "injection", "100 units/ml", "1400", 20, True, 12),
    ("Ceftriaxone", "Cephalosporin", "injection", "1 g", "320", 40, False, 150),
    ("Enoxaparin", "Anticoagulant", "injection", "40 mg", "980", 30, True, 80),
]
TESTS = [
    ("Full blood count", "lab", "Blood", 900, [
        ("Haemoglobin", "g/dL", "12", "17", "7", "20"), ("White cells", "×10⁹/L", "4", "11", "1.5", "30"),
        ("Platelets", "×10⁹/L", "150", "400", "20", "1000")]),
    ("Kidney function", "lab", "Blood", 1400, [
        ("Potassium", "mmol/L", "3.5", "5.1", "2.5", "6.5"), ("Sodium", "mmol/L", "135", "145", "120", "160"),
        ("Creatinine", "µmol/L", "60", "110", None, "500")]),
    ("Fasting glucose", "lab", "Blood", 350, [("Glucose", "mmol/L", "3.9", "5.5", "2.5", "25")]),
    ("Troponin I", "lab", "Blood", 2800, [("Troponin I", "ng/L", None, "26", None, "52")]),
    ("Urine dipstick", "lab", "Urine", 400, [("Findings", "", None, None, None, None)]),
    ("Chest X-ray", "imaging", "", 1800, [("Report", "", None, None, None, None)]),
]


class Command(BaseCommand):
    help = "Create demo staff, patients and activity. For an empty development database only."

    def add_arguments(self, parser):
        parser.add_argument("--password", help="Password for every demo account. Left out, a random one is made and printed.")
        parser.add_argument("--billing", action="store_true", help="Show a hospital that charges patients. Without this, care is free.")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Demo accounts are not allowed when DEBUG=false.")
        if User.objects.exists():
            raise CommandError("The database already has accounts. Use an empty database.")
        password = options["password"] or get_random_string(14)
        self.now, self.today = timezone.now(), timezone.localdate()

        hospital = HospitalSettings.load()
        hospital.address, hospital.phone, hospital.email = "12 Hospital Road, Jaffna", "021 000 0000", "hello@example.org"
        hospital.billing_enabled = options["billing"]
        hospital.save()
        departments = {n: Department.objects.create(name=n, description=d, location=l, is_emergency=e) for n, d, l, e in DEPARTMENTS}
        self.users = {}
        for key, name in STAFF:
            if key == "cashier" and not options["billing"]:
                continue
            role = key
            self.users[key] = User.objects.create_user(f"{key}@demo.example", password, full_name=name, role=role, phone="0770000000")
        for key, name, dept, specialty, qualifications, languages, fee in DOCTORS:
            user = User.objects.create_user(f"{key}@demo.example", password, full_name=name, role="doctor", phone="0770000000")
            self.users[key] = user
            profile = DoctorProfile.objects.create(
                user=user, department=departments[dept], specialty=specialty, qualifications=qualifications,
                languages=languages, consultation_fee=fee, accepts_online_booking=dept != "Emergency",
                bio=f"Sees patients in the {dept.lower()}." if dept != "Emergency" else "Leads the emergency team.")
            if dept != "Emergency":
                for day in range(7):
                    Schedule.objects.create(doctor=profile, weekday=day, start_time=time(8), end_time=time(12), slot_minutes=15, room="Room 1")
                    if day < 5:
                        Schedule.objects.create(doctor=profile, weekday=day, start_time=time(14), end_time=time(20), slot_minutes=20, room="Room 1")
        for name, kind, sex, rate, count in [("Ward A", "general", "female", 4500, 8), ("Ward B", "general", "male", 4500, 8),
                                             ("Children's ward", "paediatric", "any", 4000, 6), ("Intensive care", "icu", "any", 22000, 4)]:
            ward = Ward.objects.create(name=name, kind=kind, sex=sex, daily_rate=rate)
            Bed.objects.bulk_create([Bed(ward=ward, label=f"{n:02d}") for n in range(1, count + 1)])
        Bed.objects.filter(label="08", ward__name="Ward B").update(status="maintenance")
        for name, price in [("Wound dressing", 600), ("ECG", 1200), ("Nebuliser treatment", 500), ("Medical certificate", 300)]:
            ServiceItem.objects.create(name=name, price=price)
        for name, category, specimen, price, parameters in TESTS:
            test = LabTest.objects.create(name=name, category=category, specimen=specimen, price=price)
            for p, unit, low, high, c_low, c_high in parameters:
                LabParameter.objects.create(test=test, name=p, unit=unit, low=low, high=high, critical_low=c_low,
                                            critical_high=c_high, is_numeric=bool(unit))
        for i, (name, cls, form, strength, price, reorder, alert, stock) in enumerate(MEDICINES):
            m = Medicine.objects.create(generic_name=name, drug_class=cls, form=form, strength=strength,
                                        unit_price=Decimal(price), reorder_level=reorder, high_alert=alert)
            first = max(stock // 4, 1)
            receive(medicine=m, batch_number=f"B{i:03d}-1", expires_on=self.today + timedelta(days=60 + i * 9), quantity=first, user=self.users["pharmacist"])
            receive(medicine=m, batch_number=f"B{i:03d}-2", expires_on=self.today + timedelta(days=500), quantity=stock - first, user=self.users["pharmacist"])

        self.patients = [Patient.objects.create(full_name=n, date_of_birth=b, sex=s, phone=p, blood_group=g, address="Jaffna",
                                                allergy_status="none", emergency_contact_name="Family contact", emergency_contact_phone="0770000009",
                                                id_checked_at=self.now, **self._identity(b, s, i))
                         for i, (n, b, s, p, g) in enumerate(PATIENTS)]
        kavitha, nuwan, aisha, pradeep, meena, george, shanthi, rifkan = self.patients
        kavitha.user = User.objects.create_user("patient@demo.example", password, full_name=kavitha.full_name, role="patient", phone=kavitha.phone)
        kavitha.allergy_status = nuwan.allergy_status = "recorded"
        kavitha.save(), nuwan.save()
        nurse = self.users["nurse"]
        Allergy.objects.create(patient=kavitha, substance="Penicillin", reaction="Rash and swelling", severity="severe", recorded_by=nurse)
        Allergy.objects.create(patient=nuwan, substance="Aspirin", reaction="Wheezing", severity="moderate", recorded_by=nurse)
        Condition.objects.create(patient=nuwan, name="High blood pressure", since=date(2015, 1, 1), recorded_by=nurse)
        Condition.objects.create(patient=kavitha, name="Asthma", since=date(2004, 1, 1), recorded_by=nurse)

        self._history(kavitha, nuwan, shanthi)
        self._ward(george, pradeep, meena)
        self._today(aisha, rifkan, nuwan)
        self._bookings(kavitha, shanthi)
        Announcement.objects.create(title="Flu vaccines are available", audience="public", posted_by=self.users["admin"],
                                    body="Ask at reception in the outpatient clinic. No appointment is needed.")
        Announcement.objects.create(title="Hand hygiene audit this week", audience="staff", posted_by=self.users["admin"],
                                    body="The infection control team will visit each ward. Please check that dispensers are full.")
        self.stdout.write(self.style.SUCCESS("Demo hospital ready. Sign in with any of these:"))
        for user in User.objects.order_by("role", "email"):
            self.stdout.write(f"  {user.get_role_display():<15} {user.email}")
        self.stdout.write(f"Password for all of them: {password}" if not options["password"] else "Password: the one you chose")

    def _identity(self, born, sex, i):
        """Made-up NIC numbers. Real ones have a 0 where these have a 9, so they belong to nobody."""
        day = (date(2000, born.month, born.day) - date(2000, 1, 1)).days + 1 + (500 if sex == "female" else 0)
        number = f"{born.year}{day:03d}9999{i}"
        if self.today.year - born.year > 16:
            return {"nic": number}
        return {"guardian_name": "Farah Rahman", "guardian_nic": "199055099999"}

    def _visit(self, patient, doctor_key, complaint, diagnosis, icd10="", kind="outpatient", triage="green", **vitals):
        doctor = self.users[doctor_key].doctor
        visit = clinical.open_visit(patient=patient, department=doctor.department, doctor=doctor, complaint=complaint,
                                    user=self.users["receptionist"], kind=kind)
        readings = {"temperature": Decimal("36.8"), "pulse": 78, "respiratory_rate": 16, "systolic": 124, "diastolic": 80,
                    "spo2": 98, "consciousness": "A", **vitals}
        clinical.triage(visit, category=triage, note="Reviewed with the doctor" if triage != "red" else "", vitals_data=readings, user=self.users["nurse"])
        if not diagnosis:
            return visit
        visit = clinical.start_consultation(visit, doctor)
        Note.objects.create(visit=visit, kind="consultation", subjective=f"{complaint}.", objective="Examined. See vital signs.",
                            assessment=diagnosis, plan="As ordered.", author=doctor.user)
        clinical.add_diagnosis(visit, {"name": diagnosis, "icd10": icd10, "certainty": "confirmed"}, doctor.user)
        return visit

    def _item(self, name, dose, frequency, days, quantity, **extra):
        return {"medicine": Medicine.objects.get(generic_name=name), "dose": dose, "frequency": frequency, "days": days, "quantity": quantity, **extra}

    def _test(self, visit, name, values, release=True):
        doctor, lab = visit.doctor.user, self.users["lab"]
        order = clinical.order_tests(visit, tests=[LabTest.objects.get(name=name)], urgent=False, clinical_note="", user=doctor)[0]
        if values:
            clinical.collect_sample(order, lab)
            clinical.enter_results(order, dict(zip(order.test.parameters.values_list("pk", flat=True), values)), "", lab)
            if release:
                clinical.verify_results(order, lab)

    def _backdate(self, visit, days):
        """Move a finished demo visit into the past."""
        shift = timedelta(days=days)
        created, started = visit.created_at - shift, visit.created_at - shift + timedelta(minutes=18 + days % 25)
        type(visit).objects.filter(pk=visit.pk).update(queue_date=self.today - shift, created_at=created, triaged_at=created + timedelta(minutes=7),
                                                       started_at=started, finished_at=started + timedelta(minutes=14))
        visit.notes.update(signed_at=started)
        visit.diagnoses.update(recorded_at=started)
        visit.vitals.update(recorded_at=created + timedelta(minutes=7))
        visit.prescriptions.update(created_at=started)
        visit.lab_orders.update(created_at=started, verified_at=started + timedelta(hours=3))
        if hasattr(visit, "invoice"):
            visit.invoice.payments.update(created_at=started + timedelta(hours=1))

    def _history(self, kavitha, nuwan, shanthi):
        plan = [(kavitha, "doctor", "Cough and wheeze", "Asthma flare-up", "J45.9", 20), (nuwan, "doctor2", "Blood pressure review", "High blood pressure", "I10", 16),
                (shanthi, "doctor", "Burning when passing urine", "Urinary tract infection", "N39.0", 12), (kavitha, "doctor", "Sore throat", "Viral throat infection", "J02.9", 9),
                (shanthi, "doctor", "Tired all the time", "Iron deficiency anaemia", "D50.9", 5), (nuwan, "doctor2", "Blood pressure review", "High blood pressure", "I10", 3),
                (kavitha, "doctor", "Asthma review", "Asthma", "J45.9", 2)]
        for patient, doctor, complaint, diagnosis, code, days in plan:
            visit = self._visit(patient, doctor, complaint, diagnosis, code)
            user = visit.doctor.user
            if "sthma" in diagnosis:
                clinical.prescribe(visit, items=[self._item("Salbutamol", "2 puffs", "PRN", 30, 1, route="inhaled", instructions="Use when breathless. Rinse your mouth afterwards.")],
                                   user=user, override_reason="Repeat supply")
            elif "blood pressure" in diagnosis:
                clinical.prescribe(visit, items=[self._item("Amlodipine", "1 tablet", "OD", 30, 30, instructions="Take in the morning.")], user=user, override_reason="Repeat supply")
                self._test(visit, "Kidney function", ["4.3", "139", "96"])
            elif "anaemia" in diagnosis:
                self._test(visit, "Full blood count", ["9.8", "6.1", "262"])
            if patient == kavitha and days == 2:
                self._test(visit, "Full blood count", ["12.9", "11.8", "301"])
            for prescription in visit.prescriptions.all():
                if days != 2:
                    dispense(prescription, {i.pk: i.quantity for i in prescription.items.all()}, self.users["pharmacist"])
            clinical.finish(visit, outcome="home", follow_up_on=None, advice="Drink plenty of water and rest. Come back if you feel worse or are not better in a week.")
            if days != 2 and hasattr(visit, "invoice"):
                pay(visit.invoice, visit.invoice.balance, "cash", self.users["cashier"])
                visit.invoice.status = "final"
                visit.invoice.save()
            self._backdate(visit, days)

    def _ward(self, george, pradeep, meena):
        nurse = self.users["nurse"]
        for patient, doctor, complaint, diagnosis, code, ward, days in [
            (george, "doctor2", "Chest pain for two hours", "Unstable angina", "I20.0", "Ward B", 2), (pradeep, "doctor", "Fever and cough", "Pneumonia", "J18.9", "Ward B", 1)]:
            visit = self._visit(patient, doctor, complaint, diagnosis, code, kind="emergency", triage="red", pulse=104, temperature=Decimal("38.3"), spo2=94)
            admission = inpatient.request_admission(visit, doctor=visit.doctor, reason=f"{diagnosis}: monitoring and treatment", user=visit.doctor.user,
                                                    expected_discharge=self.today + timedelta(days=days))
            bed = Bed.objects.filter(ward__name=ward, status="ready", stays__isnull=True).first()
            inpatient.assign_bed(admission, bed, nurse)
            visit.refresh_from_db()
            admission.stays.update(start=self.now - timedelta(days=days))
            type(admission).objects.filter(pk=admission.pk).update(admitted_at=self.now - timedelta(days=days))
            items = ([self._item("Atorvastatin", "1 tablet", "NOCTE", 7, 7), self._item("Enoxaparin", "40 mg", "OD", 5, 5, route="sc")] if patient == george
                     else [self._item("Ceftriaxone", "1 g", "BD", 5, 10, route="iv"), self._item("Paracetamol", "2 tablets", "QDS", 5, 40)])
            clinical.prescribe(visit, items=items, user=visit.doctor.user, for_ward=True)
            clinical.record_vitals(visit, {"temperature": Decimal("37.2"), "pulse": 88, "respiratory_rate": 18, "systolic": 118, "diastolic": 76, "spo2": 96, "consciousness": "A"}, nurse)
            Note.objects.create(visit=visit, kind="nursing", plan="Comfortable overnight. Observations every four hours.", author=nurse)
            self._test(visit, "Troponin I" if patient == george else "Full blood count", ["31"] if patient == george else ["13.1", "15.4", "340"], release=patient == george)
        visit = self._visit(meena, "doctor4", "Severe stomach pain", "Suspected appendicitis", "K35.8", kind="emergency", triage="yellow", pulse=98)
        self._test(visit, "Full blood count", None)
        inpatient.request_admission(visit, doctor=visit.doctor, reason="Surgical review", user=visit.doctor.user, preferred_ward=Ward.objects.get(name="Ward A"))

    def _today(self, aisha, rifkan, nuwan):
        self._visit(aisha, "doctor3", "Ear pain since yesterday", None, triage="yellow", temperature=Decimal("38.4"), pulse=112)
        self._visit(rifkan, "doctor", "Twisted ankle", None)
        clinical.open_visit(patient=nuwan, department=self.users["doctor"].doctor.department, complaint="Dizzy when standing up", user=self.users["receptionist"])

    def _bookings(self, *patients):
        doctors = [self.users["doctor"].doctor, self.users["doctor2"].doctor]
        for patient, doctor, offset in zip(patients, doctors, (3, 0)):
            for day in range(offset, offset + 8):
                free = [s for s in slots_for(doctor, self.today + timedelta(days=day)) if s["available"]]
                if free:
                    slot = free[min(3, len(free) - 1)]
                    Appointment.objects.create(patient=patient, doctor=doctor, start=slot["start"], end=slot["end"], reason="Follow-up",
                                               created_by=self.users["receptionist"])
                    break
