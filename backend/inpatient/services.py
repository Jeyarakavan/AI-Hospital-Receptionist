from datetime import timedelta

from django.utils import timezone
from rest_framework.exceptions import ValidationError

from billing.services import charge
from clinical.models import PrescriptionItem
from clinical.services import close, require_open
from core.exceptions import Conflict, NeedsOverride
from core.services import notify
from facility.models import Bed

from .models import Admission, BedStay, MedicineRound


def request_admission(visit, *, doctor, reason, user, preferred_ward=None, expected_discharge=None):
    require_open(visit, "in_progress")
    admission = Admission.objects.filter(visit=visit).first()
    if admission and admission.status != "cancelled":
        raise Conflict("Admission is already requested.")
    values = dict(doctor=doctor, reason=reason, requested_by=user, preferred_ward=preferred_ward,
                  expected_discharge=expected_discharge, status="requested", cancel_reason="")
    return Admission.objects.update_or_create(visit=visit, defaults=values)[0]


def _free_bed(bed, patient, override_reason):
    bed = Bed.objects.select_for_update().select_related("ward").get(pk=bed.pk)
    if bed.status != "ready":
        raise Conflict(f"{bed} is not ready: {bed.get_status_display().lower()}.")
    if bed.stays.filter(end__isnull=True).exists():
        raise Conflict(f"{bed} is already taken.")
    if bed.ward.sex != "any" and patient.sex in ("male", "female") and bed.ward.sex != patient.sex and not override_reason:
        raise NeedsOverride([f"{bed.ward.name} is a {bed.ward.get_sex_display().lower()} ward."])
    return bed


def assign_bed(admission, bed, user, reason=""):
    """First bed for a new admission, or a move for a patient already on a ward."""
    admission = Admission.objects.select_for_update().get(pk=admission.pk)
    if admission.status not in ("requested", "admitted", "ready"):
        raise Conflict("This admission is closed.")
    patient, now = admission.visit.patient, timezone.now()
    bed = _free_bed(bed, patient, reason)
    current = admission.stays.filter(end__isnull=True).first()
    if current:
        if not reason:
            raise ValidationError({"reason": "Write why the patient is moving."})
        _end_stay(current, now)
    BedStay.objects.create(admission=admission, bed=bed, daily_rate=bed.ward.daily_rate, start=now, moved_by=user, reason=reason)
    if admission.status == "requested":
        admission.status, admission.admitted_at = "admitted", now
        admission.save()
        visit = admission.visit
        visit.kind, visit.status = "inpatient", "admitted"
        visit.save()
    return admission


def _end_stay(stay, now):
    stay.end = now
    stay.save(update_fields=["end"])
    stay.bed.status = "cleaning"
    stay.bed.save(update_fields=["status"])


def mark_ready(admission, *, summary, advice, outcome, follow_up_on, user):
    """The doctor's part of discharge: summary, advice and outcome."""
    if admission.status not in ("admitted", "ready"):
        raise Conflict("The patient is not on a ward.")
    if not admission.visit.diagnoses.exists():
        raise Conflict("Add at least one diagnosis first.")
    admission.discharge_summary, admission.discharge_advice = summary, advice
    admission.discharge_outcome, admission.follow_up_on = outcome, follow_up_on
    admission.status, admission.summary_by = "ready", user
    admission.save()
    return admission


def discharge(admission, user, confirm=False):
    """The ward's part: the patient leaves, the bed is freed, and the stay is charged.
    An unpaid bill is shown as a warning, but never keeps a patient in hospital."""
    admission = Admission.objects.select_for_update().get(pk=admission.pk)
    if admission.status != "ready":
        raise Conflict("A doctor must write the discharge summary first.")
    visit, now = admission.visit, timezone.now()
    warnings = []
    waiting = visit.lab_orders.filter(status__in=("ordered", "collected", "resulted")).select_related("test")
    if waiting:
        warnings.append("Test results still to come: " + ", ".join(o.test.name for o in waiting))
    if visit.prescriptions.filter(is_discharge=True, status__in=("active", "partial")).exists():
        warnings.append("Take-home medicines have not been collected from the pharmacy.")
    if warnings and not confirm:
        raise NeedsOverride(warnings)

    current = admission.stays.filter(end__isnull=True).first()
    if current:
        _end_stay(current, now)
    _charge_stays(admission, user)
    PrescriptionItem.objects.filter(
        prescription__visit=visit, prescription__for_ward=True, stopped_at__isnull=True
    ).update(stopped_at=now, stopped_by=user, stop_reason="Discharged")
    visit.prescriptions.filter(for_ward=True, status="active").update(status="cancelled", cancel_reason="Discharged")
    visit.prescriptions.filter(for_ward=True, status="partial").update(status="dispensed")
    admission.status, admission.discharged_at, admission.discharged_by = "discharged", now, user
    admission.save()
    close(visit, outcome=admission.discharge_outcome or "discharged", advice=admission.discharge_advice,
          follow_up_on=admission.follow_up_on)
    return admission


def _charge_stays(admission, user):
    """Charged by the night, with at least one night for the whole stay."""
    stays = list(admission.stays.order_by("start").select_related("bed__ward"))
    nights = [(timezone.localdate(s.end) - timezone.localdate(s.start)).days for s in stays]
    if stays and sum(nights) == 0:
        nights[-1] = 1
    for stay, count in zip(stays, nights):
        if count:
            charge(admission.visit, "bed", f"{stay.bed.ward.name}, per night", stay.daily_rate, user,
                   quantity=count, source=f"stay:{stay.pk}")


def cancel_admission(admission, reason):
    if admission.status != "requested":
        raise Conflict("Only a request that is waiting for a bed can be cancelled.")
    admission.status, admission.cancel_reason = "cancelled", reason
    admission.save()


def record_round(item, *, status, reason, number, user):
    """Record one dose. The nurse confirms the patient by the NIC or hospital number on the wristband."""
    item = PrescriptionItem.objects.select_for_update(of=("self",)).select_related("prescription__visit__patient", "medicine").get(pk=item.pk)
    visit = item.prescription.visit
    if visit.status != "admitted" or not item.prescription.for_ward:
        raise Conflict("This is not a ward medicine for an admitted patient.")
    if item.stopped_at or item.prescription.status == "cancelled":
        raise Conflict("The doctor has stopped this medicine.")
    if not visit.patient.has_number(number):
        raise ValidationError({"number": "This number does not match the patient. Check the wristband."})
    if status != "given" and not reason:
        raise ValidationError({"reason": "Write why the dose was not given."})
    if status == "given" and not reason:
        warning = _too_soon(item)
        if warning:
            raise NeedsOverride([warning])
    row = MedicineRound.objects.create(item=item, status=status, reason=reason, recorded_by=user)
    if status == "refused" and visit.doctor:
        notify([visit.doctor.user], f"Dose refused: {item.medicine}", f"{visit.patient.full_name}: {reason}",
               link=f"/staff/visits/{visit.pk}")
    return row


def _too_soon(item):
    given = item.rounds.filter(status="given")
    now = timezone.now()
    if item.frequency == "STAT" and given.exists():
        return "This was a single dose, and it has already been given."
    if item.frequency == "WEEKLY" and given.filter(recorded_at__gt=now - timedelta(days=6)).exists():
        return "This weekly medicine was already given in the last 7 days."
    limit = item.PER_DAY.get(item.frequency)
    # 23 hours, so that a once-a-day dose given a little early does not raise a false alarm.
    count = given.filter(recorded_at__gt=now - timedelta(hours=23)).count()
    if limit and count >= limit:
        return f"All {limit} dose(s) for the last day were already given."
    return ""


def bed_board(wards):
    stays = {
        s.bed_id: s for s in BedStay.objects.filter(end__isnull=True)
        .select_related("admission__visit__patient", "admission__doctor__user")
    }
    return [(ward, [(bed, stays.get(bed.pk)) for bed in ward.beds.all()]) for ward in wards]


