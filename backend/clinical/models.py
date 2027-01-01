from django.conf import settings
from django.core.validators import MaxValueValidator as Max
from django.core.validators import MinValueValidator as Min
from django.db import models
from django.db.models import Q

from core.models import TimeStamped

USER = settings.AUTH_USER_MODEL


class Visit(TimeStamped):
    """One episode of care, from arrival until the patient leaves. Everything else hangs off it."""

    KIND = [("outpatient", "Outpatient"), ("emergency", "Emergency"), ("inpatient", "Inpatient")]
    STATUS = [("waiting", "Waiting for nurse"), ("triaged", "Waiting for doctor"),
              ("in_progress", "With doctor"), ("admitted", "Admitted"),
              ("finished", "Finished"), ("cancelled", "Left before being seen")]
    OPEN = ("waiting", "triaged", "in_progress", "admitted")
    TRIAGE = [("red", "Red: see now"), ("yellow", "Yellow: see soon"), ("green", "Green: can wait")]
    OUTCOME = [("home", "Went home"), ("follow_up", "Follow-up needed"), ("referred", "Referred elsewhere"),
               ("discharged", "Discharged from ward"), ("against_advice", "Left against advice"), ("died", "Died")]

    patient = models.ForeignKey("patients.Patient", on_delete=models.PROTECT, related_name="visits")
    department = models.ForeignKey("facility.Department", on_delete=models.PROTECT, related_name="visits")
    doctor = models.ForeignKey("accounts.DoctorProfile", null=True, blank=True, on_delete=models.PROTECT, related_name="visits")
    appointment = models.OneToOneField("appointments.Appointment", null=True, blank=True, on_delete=models.PROTECT, related_name="visit")
    kind = models.CharField(max_length=12, choices=KIND, default="outpatient")
    status = models.CharField(max_length=12, choices=STATUS, default="waiting")
    queue_date = models.DateField()
    token = models.PositiveIntegerField()
    complaint = models.CharField(max_length=255)
    triage = models.CharField(max_length=6, choices=TRIAGE, blank=True)
    triage_note = models.CharField(max_length=255, blank=True)
    triaged_by = models.ForeignKey(USER, null=True, on_delete=models.PROTECT, related_name="+")
    triaged_at = models.DateTimeField(null=True)
    started_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)
    outcome = models.CharField(max_length=15, choices=OUTCOME, blank=True)
    advice = models.TextField("Advice for the patient", blank=True)
    follow_up_on = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "queue_date"])]
        constraints = [
            models.UniqueConstraint(fields=["department", "queue_date", "token"], name="unique_queue_token"),
            models.UniqueConstraint(
                fields=["patient"], condition=Q(status__in=("waiting", "triaged", "in_progress", "admitted")),
                name="one_open_visit_per_patient",
            ),
        ]


class Vitals(models.Model):
    AVPU = [("A", "Alert"), ("C", "New confusion"), ("V", "Responds to voice"),
            ("P", "Responds to pain"), ("U", "Unresponsive")]
    visit = models.ForeignKey(Visit, on_delete=models.PROTECT, related_name="vitals")
    temperature = models.DecimalField("Temperature (°C)", max_digits=4, decimal_places=1, null=True, blank=True, validators=[Min(25), Max(45)])
    pulse = models.PositiveSmallIntegerField(null=True, blank=True, validators=[Max(300)])
    respiratory_rate = models.PositiveSmallIntegerField(null=True, blank=True, validators=[Max(120)])
    systolic = models.PositiveSmallIntegerField(null=True, blank=True, validators=[Max(320)])
    diastolic = models.PositiveSmallIntegerField(null=True, blank=True, validators=[Max(220)])
    spo2 = models.PositiveSmallIntegerField("Oxygen saturation (%)", null=True, blank=True, validators=[Min(20), Max(100)])
    on_oxygen = models.BooleanField(default=False)
    spo2_scale_2 = models.BooleanField("Target range is 88–92%", default=False)
    consciousness = models.CharField(max_length=1, choices=AVPU, blank=True)
    pregnant = models.BooleanField(default=False)
    pain = models.PositiveSmallIntegerField(null=True, blank=True, validators=[Max(10)])
    glucose = models.DecimalField("Blood glucose (mmol/L)", max_digits=4, decimal_places=1, null=True, blank=True, validators=[Min(0)])
    weight = models.DecimalField("Weight (kg)", max_digits=5, decimal_places=1, null=True, blank=True, validators=[Min(0), Max(500)])
    height = models.DecimalField("Height (cm)", max_digits=5, decimal_places=1, null=True, blank=True, validators=[Min(20), Max(260)])
    news2_score = models.PositiveSmallIntegerField(null=True, editable=False)
    news2_risk = models.CharField(max_length=12, blank=True, editable=False)
    recorded_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-recorded_at", "-id"]


class Note(models.Model):
    """Signed notes never change. Corrections are added as new notes, or the note is struck out with a reason."""

    KIND = [("consultation", "Consultation"), ("progress", "Ward round"), ("nursing", "Nursing"), ("addendum", "Addendum")]
    visit = models.ForeignKey(Visit, on_delete=models.PROTECT, related_name="notes")
    kind = models.CharField(max_length=15, choices=KIND)
    subjective = models.TextField("History", blank=True)
    objective = models.TextField("Examination", blank=True)
    assessment = models.TextField(blank=True)
    plan = models.TextField(blank=True)
    author = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    signed_at = models.DateTimeField(auto_now_add=True)
    struck_reason = models.CharField(max_length=255, blank=True)
    struck_by = models.ForeignKey(USER, null=True, on_delete=models.PROTECT, related_name="+")
    struck_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["-signed_at", "-id"]


class Diagnosis(models.Model):
    visit = models.ForeignKey(Visit, on_delete=models.PROTECT, related_name="diagnoses")
    name = models.CharField(max_length=200)
    icd10 = models.CharField("ICD-10 code", max_length=10, blank=True)
    is_primary = models.BooleanField(default=False)
    certainty = models.CharField(max_length=12, choices=[("provisional", "Provisional"), ("confirmed", "Confirmed")], default="provisional")
    recorded_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_primary", "id"]
        constraints = [
            models.UniqueConstraint(fields=["visit"], condition=Q(is_primary=True), name="one_primary_diagnosis"),
        ]


class LabTest(models.Model):
    CATEGORY = [("lab", "Laboratory"), ("imaging", "Imaging")]
    name = models.CharField(max_length=120, unique=True)
    category = models.CharField(max_length=10, choices=CATEGORY, default="lab")
    specimen = models.CharField(max_length=60, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["category", "name"]

    def __str__(self):
        return self.name


class LabParameter(models.Model):
    """One measured value of a test. Ranges left empty mean the result is free text."""

    test = models.ForeignKey(LabTest, on_delete=models.CASCADE, related_name="parameters")
    name = models.CharField(max_length=80)
    unit = models.CharField(max_length=20, blank=True)
    low = models.DecimalField(max_digits=10, decimal_places=3, null=True, blank=True)
    high = models.DecimalField(max_digits=10, decimal_places=3, null=True, blank=True)
    critical_low = models.DecimalField(max_digits=10, decimal_places=3, null=True, blank=True)
    critical_high = models.DecimalField(max_digits=10, decimal_places=3, null=True, blank=True)
    is_numeric = models.BooleanField(default=True)

    class Meta:
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["test", "name"], name="unique_parameter_per_test")]


class LabOrder(TimeStamped):
    STATUS = [("ordered", "Ordered"), ("collected", "Sample taken"), ("resulted", "Waiting for check"),
              ("verified", "Released"), ("cancelled", "Cancelled")]
    visit = models.ForeignKey(Visit, on_delete=models.PROTECT, related_name="lab_orders")
    test = models.ForeignKey(LabTest, on_delete=models.PROTECT, related_name="orders")
    urgent = models.BooleanField(default=False)
    clinical_note = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=10, choices=STATUS, default="ordered", db_index=True)
    ordered_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    collected_by = models.ForeignKey(USER, null=True, on_delete=models.PROTECT, related_name="+")
    collected_at = models.DateTimeField(null=True)
    rejected_reason = models.CharField("Last sample problem", max_length=255, blank=True)
    resulted_by = models.ForeignKey(USER, null=True, on_delete=models.PROTECT, related_name="+")
    resulted_at = models.DateTimeField(null=True)
    verified_by = models.ForeignKey(USER, null=True, on_delete=models.PROTECT, related_name="+")
    verified_at = models.DateTimeField(null=True)
    comment = models.TextField(blank=True)
    cancel_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-urgent", "created_at"]


class LabResult(models.Model):
    FLAG = [("", "Normal"), ("low", "Low"), ("high", "High"), ("critical", "Critical")]
    order = models.ForeignKey(LabOrder, on_delete=models.PROTECT, related_name="results")
    parameter = models.ForeignKey(LabParameter, on_delete=models.PROTECT, related_name="+")
    value = models.TextField()
    # Copied from the catalogue, so later range changes do not alter old reports.
    unit = models.CharField(max_length=20, blank=True)
    low = models.DecimalField(max_digits=10, decimal_places=3, null=True)
    high = models.DecimalField(max_digits=10, decimal_places=3, null=True)
    flag = models.CharField(max_length=10, choices=FLAG, blank=True)

    class Meta:
        ordering = ["parameter_id"]
        constraints = [models.UniqueConstraint(fields=["order", "parameter"], name="one_result_per_parameter")]


class Prescription(TimeStamped):
    STATUS = [("active", "Waiting"), ("partial", "Partly given out"), ("dispensed", "Given out"), ("cancelled", "Cancelled")]
    visit = models.ForeignKey(Visit, on_delete=models.PROTECT, related_name="prescriptions")
    prescriber = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    for_ward = models.BooleanField("Given by ward nurses", default=False)
    is_discharge = models.BooleanField("Medicines to take home", default=False)
    status = models.CharField(max_length=10, choices=STATUS, default="active", db_index=True)
    override_reason = models.CharField(max_length=255, blank=True)
    override_warnings = models.JSONField(default=list, blank=True)
    notes = models.CharField(max_length=255, blank=True)
    cancel_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]


class PrescriptionItem(models.Model):
    FREQUENCY = [("OD", "Once a day"), ("BD", "Twice a day"), ("TDS", "Three times a day"), ("QDS", "Four times a day"),
                 ("NOCTE", "At night"), ("WEEKLY", "Once a week"), ("PRN", "Only when needed"), ("STAT", "One dose now")]
    PER_DAY = {"OD": 1, "BD": 2, "TDS": 3, "QDS": 4, "NOCTE": 1}
    ROUTE = [("oral", "By mouth"), ("iv", "Into a vein"), ("im", "Into a muscle"), ("sc", "Under the skin"),
             ("inhaled", "Breathed in"), ("topical", "On the skin"), ("eye", "In the eye"), ("ear", "In the ear"), ("rectal", "Rectal")]
    prescription = models.ForeignKey(Prescription, on_delete=models.PROTECT, related_name="items")
    medicine = models.ForeignKey("pharmacy.Medicine", on_delete=models.PROTECT, related_name="+")
    dose = models.CharField(max_length=60)
    route = models.CharField(max_length=10, choices=ROUTE, default="oral")
    frequency = models.CharField(max_length=8, choices=FREQUENCY)
    days = models.PositiveSmallIntegerField(validators=[Min(1), Max(365)])
    quantity = models.PositiveIntegerField(validators=[Min(1), Max(5000)])
    quantity_dispensed = models.PositiveIntegerField(default=0)
    instructions = models.CharField(max_length=255, blank=True)
    stopped_at = models.DateTimeField(null=True)
    stopped_by = models.ForeignKey(USER, null=True, on_delete=models.PROTECT, related_name="+")
    stop_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(condition=Q(quantity_dispensed__lte=models.F("quantity")), name="never_dispense_more_than_prescribed"),
        ]
