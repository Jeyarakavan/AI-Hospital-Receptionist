from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import F, Q, Sum

from core.models import TimeStamped

USER = settings.AUTH_USER_MODEL
ZERO = Decimal("0.00")


class Invoice(TimeStamped):
    """One bill for each visit. Totals are always added up from the lines, never typed in."""

    STATUS = [("open", "Open"), ("final", "Final"), ("void", "Void")]
    visit = models.OneToOneField("clinical.Visit", on_delete=models.PROTECT, related_name="invoice")
    status = models.CharField(max_length=6, choices=STATUS, default="open", db_index=True)
    finalised_at = models.DateTimeField(null=True)
    finalised_by = models.ForeignKey(USER, null=True, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["-created_at"]

    @property
    def number(self):
        return f"INV-{self.pk:06d}"

    @property
    def total(self):
        lines = self.lines.filter(voided_at__isnull=True)
        return lines.aggregate(t=Sum(F("quantity") * F("unit_price")))["t"] or ZERO

    @property
    def paid(self):
        return self.payments.aggregate(t=Sum("amount"))["t"] or ZERO

    @property
    def balance(self):
        return self.total - self.paid


class InvoiceLine(TimeStamped):
    KIND = [("consultation", "Consultation"), ("lab", "Tests"), ("medicine", "Medicine"),
            ("bed", "Ward stay"), ("service", "Service"), ("discount", "Discount")]
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="lines")
    kind = models.CharField(max_length=12, choices=KIND)
    description = models.CharField(max_length=200)
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    source = models.CharField(max_length=40, blank=True)
    added_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    voided_at = models.DateTimeField(null=True)
    voided_by = models.ForeignKey(USER, null=True, on_delete=models.PROTECT, related_name="+")
    void_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            # The same lab order or bed stay can never be charged twice.
            models.UniqueConstraint(fields=["source"], condition=Q(voided_at__isnull=True) & ~Q(source=""), name="charge_each_source_once"),
        ]

    @property
    def amount(self):
        return self.quantity * self.unit_price


class Payment(models.Model):
    """Refunds are negative payments. Rows are never edited or deleted."""

    METHOD = [("cash", "Cash"), ("card", "Card"), ("transfer", "Bank transfer"), ("insurance", "Insurance")]
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    method = models.CharField(max_length=10, choices=METHOD)
    reference = models.CharField(max_length=80, blank=True)
    reason = models.CharField(max_length=255, blank=True)
    received_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
