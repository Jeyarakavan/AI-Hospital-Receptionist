from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q

from core.models import TimeStamped


class Schedule(models.Model):
    """A doctor's weekly clinic session."""

    DAYS = [(0, "Monday"), (1, "Tuesday"), (2, "Wednesday"), (3, "Thursday"),
            (4, "Friday"), (5, "Saturday"), (6, "Sunday")]
    doctor = models.ForeignKey("accounts.DoctorProfile", on_delete=models.CASCADE, related_name="schedules")
    weekday = models.PositiveSmallIntegerField(choices=DAYS)
    start_time = models.TimeField()
    end_time = models.TimeField()
    slot_minutes = models.PositiveSmallIntegerField(default=15)
    room = models.CharField(max_length=50, blank=True)

    class Meta:
        ordering = ["weekday", "start_time"]
        constraints = [
            models.CheckConstraint(condition=Q(end_time__gt=F("start_time")), name="schedule_ends_after_start"),
            models.CheckConstraint(condition=Q(slot_minutes__gte=5, slot_minutes__lte=240), name="schedule_slot_range"),
        ]

    def clean(self):
        clash = Schedule.objects.filter(
            doctor=self.doctor, weekday=self.weekday,
            start_time__lt=self.end_time, end_time__gt=self.start_time,
        ).exclude(pk=self.pk)
        if clash.exists():
            raise ValidationError("This overlaps another session on the same day.")


class Leave(models.Model):
    doctor = models.ForeignKey("accounts.DoctorProfile", on_delete=models.CASCADE, related_name="leave")
    start_date = models.DateField()
    end_date = models.DateField()
    reason = models.CharField(max_length=150, blank=True)

    class Meta:
        ordering = ["-start_date"]
        constraints = [
            models.CheckConstraint(condition=Q(end_date__gte=F("start_date")), name="leave_ends_after_start"),
        ]


class Appointment(TimeStamped):
    """Status names follow HL7 FHIR R4 appointment statuses."""

    STATUS = [("booked", "Booked"), ("arrived", "Arrived"), ("fulfilled", "Seen"),
              ("cancelled", "Cancelled"), ("noshow", "Did not attend")]
    ACTIVE = ("booked", "arrived", "fulfilled")

    patient = models.ForeignKey("patients.Patient", on_delete=models.PROTECT, related_name="appointments")
    doctor = models.ForeignKey("accounts.DoctorProfile", on_delete=models.PROTECT, related_name="appointments")
    start = models.DateTimeField()
    end = models.DateTimeField()
    reason = models.CharField(max_length=255)
    status = models.CharField(max_length=10, choices=STATUS, default="booked")
    booked_online = models.BooleanField(default=False)
    cancel_reason = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["start"]
        indexes = [models.Index(fields=["doctor", "start"]), models.Index(fields=["patient", "start"])]
        constraints = [
            # The database itself refuses a double booking, even when two people click at once.
            models.UniqueConstraint(
                fields=["doctor", "start"],
                condition=Q(status__in=("booked", "arrived", "fulfilled")),
                name="one_active_appointment_per_slot",
            ),
            models.CheckConstraint(condition=Q(end__gt=F("start")), name="appointment_ends_after_start"),
        ]
