from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone

from core.models import TimeStamped

from . import nic as nic_number
from . import phn


class Patient(TimeStamped):
    """One person, one record. The NIC number is the unique key. Every visit, result and medicine hangs off this row.
    Care is never refused for a missing card: see `no_nic_reason`, `guardian_nic` and `is_unidentified`."""

    SEX = [("female", "Female"), ("male", "Male"), ("other", "Other"), ("unknown", "Unknown")]
    BLOOD = [(b, b) for b in ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-")]
    ALLERGY_STATUS = [("not_asked", "Not asked yet"), ("none", "No known allergies"), ("recorded", "Has allergies")]

    nic = models.CharField("NIC number, as printed on the card", max_length=12, blank=True)
    nic_key = models.CharField("NIC number in its 12-digit form", max_length=12, unique=True, null=True, editable=False)
    # For babies, foreigners and people without a card. Also printed on the wristband.
    phn = models.CharField("Personal Health Number", max_length=11, unique=True, editable=False)
    passport = models.CharField(max_length=20, blank=True)
    guardian_name = models.CharField(max_length=150, blank=True)
    guardian_nic = models.CharField("Parent or guardian's NIC number", max_length=12, blank=True)
    no_nic_reason = models.CharField(max_length=150, blank=True)
    id_checked_at = models.DateTimeField("When staff saw the identity card", null=True, blank=True, editable=False)
    full_name = models.CharField(max_length=150, db_index=True)
    date_of_birth = models.DateField(null=True, blank=True)
    dob_is_estimated = models.BooleanField(default=False)
    sex = models.CharField(max_length=10, choices=SEX)
    phone = models.CharField(max_length=20, blank=True, db_index=True)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=255, blank=True)
    blood_group = models.CharField(max_length=3, choices=BLOOD, blank=True)
    emergency_contact_name = models.CharField(max_length=150, blank=True)
    emergency_contact_relation = models.CharField(max_length=50, blank=True)
    emergency_contact_phone = models.CharField(max_length=20, blank=True)
    is_unidentified = models.BooleanField(default=False)
    allergy_status = models.CharField(max_length=10, choices=ALLERGY_STATUS, default="not_asked")
    deceased_at = models.DateTimeField(null=True, blank=True)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="patient"
    )

    class Meta:
        ordering = ["full_name"]
        constraints = [
            models.UniqueConstraint(fields=["passport"], condition=~Q(passport=""), name="unique_passport_when_known"),
        ]

    def __str__(self):
        return f"{self.full_name} ({self.nic or self.phn})"

    def save(self, *args, **kwargs):
        if not self.phn:
            self.phn = phn.generate(settings.PHN_POI)
            while Patient.objects.filter(phn=self.phn).exists():
                self.phn = phn.generate(settings.PHN_POI)
        self.nic, self.passport = nic_number.clean(self.nic), nic_number.clean(self.passport)
        try:
            self.nic_key = nic_number.parse(self.nic).key if self.nic else None
        except ValueError as e:
            raise ValidationError({"nic": str(e)})
        super().save(*args, **kwargs)

    def has_number(self, value):
        """True when a wristband or card number belongs to this patient."""
        return phn.normalise(value) == self.phn or (self.nic_key is not None and nic_number.key_of(value) == self.nic_key)

    @property
    def age(self):
        if not self.date_of_birth:
            return None
        today, born = timezone.localdate(), self.date_of_birth
        return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


class Allergy(TimeStamped):
    SEVERITY = [("mild", "Mild"), ("moderate", "Moderate"), ("severe", "Severe")]
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="allergies")
    substance = models.CharField(max_length=120)
    reaction = models.CharField(max_length=200, blank=True)
    severity = models.CharField(max_length=10, choices=SEVERITY, default="moderate")
    is_active = models.BooleanField(default=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["-is_active", "substance"]


class Condition(TimeStamped):
    """Long-term problem, such as diabetes."""

    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="conditions")
    name = models.CharField(max_length=150)
    since = models.DateField(null=True, blank=True)
    notes = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["-is_active", "name"]


class PortalClaim(TimeStamped):
    """A new portal account whose details match an existing record.
    Reception checks identity in person before the account can open that record."""

    STATUS = [("pending", "Pending"), ("approved", "Approved"), ("rejected", "Rejected")]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="portal_claim")
    details = models.JSONField()
    status = models.CharField(max_length=10, choices=STATUS, default="pending")
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["created_at"]
