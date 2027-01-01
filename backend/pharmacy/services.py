from django.utils import timezone
from rest_framework.exceptions import ValidationError

from billing.services import charge
from clinical.models import Prescription, PrescriptionItem
from core.exceptions import Conflict

from .models import Batch, StockMovement


def receive(*, medicine, batch_number, expires_on, quantity, user, supplier=""):
    if expires_on <= timezone.localdate():
        raise ValidationError({"expires_on": "This batch has already expired."})
    batch = Batch.objects.select_for_update().filter(medicine=medicine, batch_number=batch_number).first()
    if batch and batch.expires_on != expires_on:
        raise ValidationError({"expires_on": f"This batch is already recorded with the date {batch.expires_on}."})
    if batch:
        batch.quantity += quantity
        batch.save(update_fields=["quantity", "updated_at"])
    else:
        batch = Batch.objects.create(
            medicine=medicine, batch_number=batch_number, expires_on=expires_on, quantity=quantity, supplier=supplier
        )
    StockMovement.objects.create(batch=batch, kind="received", change=quantity, user=user)
    return batch


def adjust(batch, change, kind, user, reason):
    batch = Batch.objects.select_for_update().get(pk=batch.pk)
    if batch.quantity + change < 0:
        raise ValidationError({"change": f"Only {batch.quantity} left in this batch."})
    batch.quantity += change
    batch.save(update_fields=["quantity", "updated_at"])
    StockMovement.objects.create(batch=batch, kind=kind, change=change, user=user, reason=reason)
    return batch


def dispense(prescription, quantities, user):
    """Give out medicine, taking the batch that expires first. `quantities` maps item id to amount."""
    prescription = Prescription.objects.select_for_update().get(pk=prescription.pk)
    if prescription.status not in ("active", "partial"):
        raise Conflict("This prescription is already closed.")
    items = {i.pk: i for i in PrescriptionItem.objects.select_for_update(of=("self",))
             .select_related("medicine").filter(prescription=prescription)}
    if not any(quantities.values()):
        raise ValidationError("Enter how much you are giving out.")
    for item_id, amount in quantities.items():
        item = items.get(item_id)
        if item is None:
            raise ValidationError("That medicine is not on this prescription.")
        if not amount:
            continue
        if item.stopped_at:
            raise Conflict(f"{item.medicine} was stopped by the doctor.")
        if amount > item.quantity - item.quantity_dispensed:
            raise ValidationError(f"Only {item.quantity - item.quantity_dispensed} of {item.medicine} left to give.")
        _take_stock(item, amount, user)
        item.quantity_dispensed += amount
        item.save(update_fields=["quantity_dispensed"])
        charge(prescription.visit, "medicine", str(item.medicine), item.medicine.unit_price, user, quantity=amount)
    done = all(i.stopped_at or i.quantity_dispensed == i.quantity for i in items.values())
    prescription.status = "dispensed" if done else "partial"
    prescription.save(update_fields=["status", "updated_at"])
    return prescription


def _take_stock(item, amount, user):
    batches = Batch.objects.select_for_update().filter(
        medicine=item.medicine, quantity__gt=0, expires_on__gt=timezone.localdate()
    ).order_by("expires_on", "id")
    remaining = amount
    for batch in batches:
        take = min(batch.quantity, remaining)
        batch.quantity -= take
        batch.save(update_fields=["quantity", "updated_at"])
        StockMovement.objects.create(batch=batch, kind="dispensed", change=-take, item=item, user=user)
        remaining -= take
        if not remaining:
            return
    raise Conflict(f"Not enough {item.medicine} in stock. Only {amount - remaining} available.")
