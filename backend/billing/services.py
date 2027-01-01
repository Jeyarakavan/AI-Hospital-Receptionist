from decimal import Decimal

from django.utils import timezone
from rest_framework.exceptions import ValidationError

from core.exceptions import Conflict
from core.models import HospitalSettings

from .models import Invoice, InvoiceLine, Payment


def charge(visit, kind, description, unit_price, user, quantity=1, source=""):
    """Add a charge to the visit's bill. Does nothing when the hospital does not charge."""
    if not HospitalSettings.load().billing_enabled or not unit_price:
        return None
    invoice, _ = Invoice.objects.get_or_create(visit=visit)
    if source and invoice.lines.filter(source=source, voided_at__isnull=True).exists():
        return None
    if invoice.status == "final":  # Late charge: the bill must be checked again.
        invoice.status = "open"
        invoice.save(update_fields=["status", "updated_at"])
    return InvoiceLine.objects.create(
        invoice=invoice, kind=kind, description=description[:200], quantity=quantity,
        unit_price=unit_price, source=source, added_by=user,
    )


def void_line(line, user, reason):
    if line.voided_at:
        raise Conflict("This line is already removed.")
    line.voided_at, line.voided_by, line.void_reason = timezone.now(), user, reason
    line.save(update_fields=["voided_at", "voided_by", "void_reason", "updated_at"])


def void_source(source, user, reason):
    for line in InvoiceLine.objects.filter(source=source, voided_at__isnull=True):
        void_line(line, user, reason)


def pay(invoice, amount, method, user, reference=""):
    invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
    if amount <= 0:
        raise ValidationError({"amount": "Enter an amount above zero."})
    if amount > invoice.balance:
        raise ValidationError({"amount": f"The balance is only {invoice.balance}."})
    return Payment.objects.create(invoice=invoice, amount=amount, method=method, reference=reference, received_by=user)


def refund(invoice, amount, method, user, reason):
    invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
    if amount <= 0 or amount > invoice.paid:
        raise ValidationError({"amount": f"You can refund up to {invoice.paid}."})
    return Payment.objects.create(invoice=invoice, amount=-amount, method=method, reason=reason, received_by=user)


def discount(invoice, amount, user, reason):
    invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
    if amount <= 0 or amount > invoice.balance:
        raise ValidationError({"amount": "The discount must be above zero and not more than the balance."})
    return InvoiceLine.objects.create(
        invoice=invoice, kind="discount", description=f"Discount: {reason}"[:200],
        unit_price=-Decimal(amount), added_by=user,
    )
