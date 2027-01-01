from django.conf import settings
from django.db import models
from django.db.models import Q

from core.models import TimeStamped

USER = settings.AUTH_USER_MODEL


class Admission(TimeStamped):
    STATUS = [("requested", "Waiting for a bed"), ("admitted", "On the ward"),
              ("ready", "Ready to leave"), ("discharged", "Discharged"), ("cancelled", "Cancelled")]
    visit = models.OneToOneField("clinical.Visit", on_delete=models.PROTECT, related_name="admission")
    doctor = models.ForeignKey("accounts.DoctorProfile", on_delete=models.PROTECT, related_name="admissions")
    reason = models.CharField(max_length=255)
    preferred_ward = models.ForeignKey("facility.Ward", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=10, choices=STATUS, default="requested", db_index=True)
    requested_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    admitted_at = models.DateTimeField(null=True)
    expected_discharge = models.DateField(null=True, blank=True)
    discharge_summary = models.TextField(blank=True)
    discharge_advice = models.TextField(blank=True)
    discharge_outcome = models.CharField(max_length=15, blank=True)
    follow_up_on = models.DateField(null=True, blank=True)
    summary_by = models.ForeignKey(USER, null=True, on_delete=models.PROTECT, related_name="+")
    discharged_at = models.DateTimeField(null=True)
    discharged_by = models.ForeignKey(USER, null=True, on_delete=models.PROTECT, related_name="+")
    cancel_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]


class BedStay(models.Model):
    """A patient's time in one bed. A move ends one stay and starts the next."""

    admission = models.ForeignKey(Admission, on_delete=models.PROTECT, related_name="stays")
    bed = models.ForeignKey("facility.Bed", on_delete=models.PROTECT, related_name="stays")
    daily_rate = models.DecimalField(max_digits=10, decimal_places=2)
    start = models.DateTimeField()
    end = models.DateTimeField(null=True)
    moved_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-start"]
        constraints = [
            models.UniqueConstraint(fields=["bed"], condition=Q(end__isnull=True), name="one_patient_per_bed"),
            models.UniqueConstraint(fields=["admission"], condition=Q(end__isnull=True), name="one_bed_per_patient"),
        ]


class MedicineRound(models.Model):
    """Medication administration record. One row for each dose given, refused or missed."""

    STATUS = [("given", "Given"), ("refused", "Refused"), ("held", "Held"), ("missed", "Missed")]
    item = models.ForeignKey("clinical.PrescriptionItem", on_delete=models.PROTECT, related_name="rounds")
    status = models.CharField(max_length=10, choices=STATUS)
    reason = models.CharField(max_length=255, blank=True)
    recorded_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-recorded_at"]
