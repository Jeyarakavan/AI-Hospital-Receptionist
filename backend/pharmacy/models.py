from django.conf import settings
from django.db import models
from django.db.models import Q, Sum
from django.utils import timezone

from core.models import TimeStamped

USER = settings.AUTH_USER_MODEL


class Medicine(TimeStamped):
    FORM = [("tablet", "Tablet"), ("capsule", "Capsule"), ("syrup", "Syrup"), ("injection", "Injection"),
            ("inhaler", "Inhaler"), ("cream", "Cream"), ("drops", "Drops"), ("infusion", "Infusion"), ("other", "Other")]
    generic_name = models.CharField(max_length=120)
    brand_name = models.CharField(max_length=120, blank=True)
    drug_class = models.CharField(max_length=80, blank=True, help_text="Used for allergy checks, for example Penicillin.")
    form = models.CharField(max_length=12, choices=FORM)
    strength = models.CharField(max_length=40)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    reorder_level = models.PositiveIntegerField(default=50)
    high_alert = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["generic_name", "strength"]
        constraints = [
            models.UniqueConstraint(fields=["generic_name", "brand_name", "form", "strength"], name="unique_medicine"),
        ]

    def __str__(self):
        return f"{self.generic_name} {self.strength} {self.get_form_display().lower()}"

    @property
    def in_stock(self):
        """Usable stock only: expired batches do not count."""
        return self.batches.filter(expires_on__gt=timezone.localdate()).aggregate(n=Sum("quantity"))["n"] or 0


class Batch(TimeStamped):
    medicine = models.ForeignKey(Medicine, on_delete=models.PROTECT, related_name="batches")
    batch_number = models.CharField(max_length=40)
    expires_on = models.DateField()
    quantity = models.PositiveIntegerField()
    supplier = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["expires_on", "id"]
        constraints = [
            models.UniqueConstraint(fields=["medicine", "batch_number"], name="unique_batch"),
            models.CheckConstraint(condition=Q(quantity__gte=0), name="stock_never_negative"),
        ]


class StockMovement(models.Model):
    KIND = [("received", "Received"), ("dispensed", "Given out"), ("adjusted", "Adjusted"), ("expired", "Expired"), ("returned", "Returned")]
    batch = models.ForeignKey(Batch, on_delete=models.PROTECT, related_name="movements")
    kind = models.CharField(max_length=10, choices=KIND)
    change = models.IntegerField()
    item = models.ForeignKey("clinical.PrescriptionItem", null=True, on_delete=models.PROTECT, related_name="movements")
    reason = models.CharField(max_length=255, blank=True)
    user = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]
