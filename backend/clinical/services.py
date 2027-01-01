from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.db.models import Max
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from billing.services import charge, void_source
from core.exceptions import Conflict, NeedsOverride
from core.services import notify
from facility.models import Department
from pharmacy.models import Medicine

from .models import Diagnosis, LabOrder, LabResult, Prescription, PrescriptionItem, Visit, Vitals
from .news2 import high_risk_signs, news2


def open_visit(*, patient, department, complaint, user, doctor=None, appointment=None, kind="outpatient"):
    if patient.deceased_at:
        raise Conflict("This patient is recorded as deceased.")
    if Visit.objects.filter(patient=patient, status__in=Visit.OPEN).exists():
        raise Conflict("This patient already has an open visit.")
    Department.objects.select_for_update().get(pk=department.pk)  # Tokens are handed out one at a time.
    today = timezone.localdate()
    last = Visit.objects.filter(department=department, queue_date=today).aggregate(n=Max("token"))["n"] or 0
    return Visit.objects.create(
        patient=patient, department=department, doctor=doctor, appointment=appointment, kind=kind,
        complaint=complaint, queue_date=today, token=last + 1, created_by=user,
    )


def arrive(appointment, user):
    if appointment.status != "booked":
        raise Conflict("This appointment is not waiting for arrival.")
    if timezone.localdate(appointment.start) != timezone.localdate():
        raise Conflict("The appointment is not today. Move it, or register a walk-in visit.")
    visit = open_visit(
        patient=appointment.patient, department=appointment.doctor.department, doctor=appointment.doctor,
        appointment=appointment, complaint=appointment.reason, user=user,
    )
    appointment.status = "arrived"
    appointment.save(update_fields=["status", "updated_at"])
    return visit


def require_open(visit, *statuses):
    allowed = statuses or Visit.OPEN
    if visit.status not in allowed:
        raise Conflict(f"This is not possible while the visit is: {visit.get_status_display().lower()}.")


def record_vitals(visit, data, user):
    require_open(visit)
    if not any(v not in (None, "", False) for v in data.values()):
        raise ValidationError("Enter at least one reading.")
    if data.get("systolic") and data.get("diastolic") and data["diastolic"] >= data["systolic"]:
        raise ValidationError({"diastolic": "The lower number must be below the upper number."})
    vitals = Vitals(visit=visit, recorded_by=user, **data)
    score, risk = news2(
        age=visit.patient.age, pregnant=vitals.pregnant, respiratory_rate=vitals.respiratory_rate,
        spo2=vitals.spo2, on_oxygen=vitals.on_oxygen, systolic=vitals.systolic, pulse=vitals.pulse,
        consciousness=vitals.consciousness, temperature=vitals.temperature, spo2_scale_2=vitals.spo2_scale_2,
    )
    vitals.news2_score, vitals.news2_risk = score, risk
    vitals.save()
    if risk in ("medium", "high") and visit.doctor:
        notify(
            [visit.doctor.user], f"NEWS2 score {score}: {visit.patient.full_name}",
            "Urgent review needed." if risk == "medium" else "Emergency review needed.",
            link=f"/staff/visits/{visit.pk}", urgent=True,
        )
    return vitals


def triage(visit, *, category, note, vitals_data, user):
    require_open(visit, "waiting", "triaged")
    signs = []
    if vitals_data:
        v = record_vitals(visit, vitals_data, user)
        signs = high_risk_signs(
            age=visit.patient.age, pulse=v.pulse, respiratory_rate=v.respiratory_rate,
            temperature=v.temperature, spo2=v.spo2, consciousness=v.consciousness,
        )
    if signs and category != "red" and not note:
        raise NeedsOverride([
            f"High-risk signs: {', '.join(signs)}. Choose red, or ask a clinician to review and write their decision in the note."
        ])
    visit.triage, visit.triage_note = category, note
    visit.triaged_by, visit.triaged_at, visit.status = user, timezone.now(), "triaged"
    visit.save()
    if category == "red":
        doctors = [visit.doctor.user] if visit.doctor else [
            d.user for d in visit.department.doctors.select_related("user").filter(user__is_active=True)
        ]
        notify(doctors, f"Red triage: {visit.patient.full_name}", visit.complaint,
               link=f"/staff/visits/{visit.pk}", urgent=True)
    return visit


def start_consultation(visit, doctor, take_over=False):
    visit = Visit.objects.select_for_update().get(pk=visit.pk)
    require_open(visit, "waiting", "triaged")
    if visit.doctor_id and visit.doctor_id != doctor.pk and not take_over:
        raise NeedsOverride([f"This patient is booked with {visit.doctor}. Continue only if you are taking over."])
    visit.doctor, visit.status, visit.started_at = doctor, "in_progress", timezone.now()
    visit.save()
    charge(visit, "consultation", f"Consultation: {doctor}", doctor.consultation_fee, doctor.user,
           source=f"consultation:{visit.pk}")
    return visit


def _require_documented(visit):
    if not visit.notes.filter(kind="consultation", struck_at__isnull=True).exists():
        raise Conflict("Write the consultation note first.")
    if not visit.diagnoses.exists():
        raise Conflict("Add at least one diagnosis first.")


def finish(visit, *, outcome, advice, follow_up_on):
    require_open(visit, "in_progress")
    _require_documented(visit)
    if outcome == "discharged":
        raise ValidationError({"outcome": "Use this only for patients leaving a ward."})
    if outcome == "follow_up" and not follow_up_on:
        raise ValidationError({"follow_up_on": "Choose the follow-up date."})
    if follow_up_on and follow_up_on <= timezone.localdate():
        raise ValidationError({"follow_up_on": "Choose a date after today."})
    close(visit, outcome=outcome, advice=advice, follow_up_on=follow_up_on)
    return visit


def close(visit, *, outcome, advice, follow_up_on):
    visit.status, visit.finished_at = "finished", timezone.now()
    visit.outcome, visit.advice, visit.follow_up_on = outcome, advice, follow_up_on
    visit.save()
    if visit.appointment_id:
        visit.appointment.status = "fulfilled"
        visit.appointment.save(update_fields=["status", "updated_at"])
    if outcome == "died":
        visit.patient.deceased_at = visit.finished_at
        visit.patient.save(update_fields=["deceased_at", "updated_at"])


def leave_unseen(visit):
    require_open(visit, "waiting", "triaged")
    visit.status, visit.finished_at = "cancelled", timezone.now()
    visit.save()
    if visit.appointment_id:
        visit.appointment.status = "noshow"
        visit.appointment.cancel_reason = "Left before being seen"
        visit.appointment.save(update_fields=["status", "cancel_reason", "updated_at"])


def add_diagnosis(visit, data, user):
    require_open(visit, "in_progress", "admitted")
    if data.get("is_primary"):
        visit.diagnoses.update(is_primary=False)
    elif not visit.diagnoses.exists():
        data["is_primary"] = True
    return Diagnosis.objects.create(visit=visit, recorded_by=user, **data)


# --- Prescribing ---------------------------------------------------------------

def _mentions(a, b):
    a, b = a.lower().strip(), b.lower().strip()
    return bool(a and b) and (a in b or b in a)


def prescribing_warnings(patient, medicines):
    warnings = []
    for allergy in patient.allergies.filter(is_active=True):
        # An allergy to one medicine also warns for others in the same class.
        classes = {
            c for c in Medicine.objects.filter(generic_name__iexact=allergy.substance.strip())
            .values_list("drug_class", flat=True) if c
        }
        for m in medicines:
            direct = any(_mentions(allergy.substance, name) for name in (m.generic_name, m.brand_name, m.drug_class))
            if direct or m.drug_class in classes:
                warnings.append(
                    f"Allergy: {patient.full_name} is allergic to {allergy.substance} "
                    f"({allergy.get_severity_display().lower()}{', ' + allergy.reaction if allergy.reaction else ''}). "
                    f"{m} may cause a reaction."
                )
    current = PrescriptionItem.objects.filter(
        prescription__visit__patient=patient, stopped_at__isnull=True,
    ).exclude(prescription__status="cancelled").select_related("medicine", "prescription")
    now = timezone.now()
    active_names = {
        i.medicine.generic_name.lower() for i in current
        if i.prescription.created_at + timedelta(days=i.days) > now
    }
    names = [m.generic_name.lower() for m in medicines]
    for m in medicines:
        name = m.generic_name.lower()
        if name in active_names:
            warnings.append(f"Duplicate: {m.generic_name} is already being taken.")
        if names.count(name) > 1:
            warnings.append(f"Duplicate: {m.generic_name} is on this prescription more than once.")
    return list(dict.fromkeys(warnings))


def prescribe(visit, *, items, user, for_ward=False, is_discharge=False, notes="", override_reason=""):
    require_open(visit, "in_progress", "admitted")
    if visit.patient.allergy_status == "not_asked":
        raise Conflict("Record the patient's allergies first, or confirm that there are none.")
    if for_ward and visit.status != "admitted":
        raise ValidationError("Ward medicines are only for admitted patients.")
    warnings = prescribing_warnings(visit.patient, [i["medicine"] for i in items])
    if warnings and not override_reason.strip():
        raise NeedsOverride(warnings)
    prescription = Prescription.objects.create(
        visit=visit, prescriber=user, for_ward=for_ward, is_discharge=is_discharge, notes=notes,
        override_reason=override_reason if warnings else "", override_warnings=warnings,
    )
    PrescriptionItem.objects.bulk_create([PrescriptionItem(prescription=prescription, **i) for i in items])
    return prescription


def cancel_prescription(prescription, reason):
    if prescription.status != "active":
        raise Conflict("Some medicine was already given out. Stop each medicine instead.")
    prescription.status, prescription.cancel_reason = "cancelled", reason
    prescription.save(update_fields=["status", "cancel_reason", "updated_at"])


def stop_item(item, user, reason):
    if item.stopped_at:
        raise Conflict("This medicine is already stopped.")
    item.stopped_at, item.stopped_by, item.stop_reason = timezone.now(), user, reason
    item.save(update_fields=["stopped_at", "stopped_by", "stop_reason"])
    prescription = item.prescription
    left = prescription.items.filter(stopped_at__isnull=True)
    if prescription.status in ("active", "partial") and not any(i.quantity_dispensed < i.quantity for i in left):
        prescription.status = "dispensed" if prescription.items.filter(quantity_dispensed__gt=0).exists() else "cancelled"
        prescription.save(update_fields=["status", "updated_at"])


# --- Laboratory ----------------------------------------------------------------

def order_tests(visit, *, tests, urgent, clinical_note, user):
    require_open(visit, "in_progress", "admitted")
    pending = set(visit.lab_orders.filter(test__in=tests, status__in=("ordered", "collected", "resulted")).values_list("test__name", flat=True))
    if pending:
        raise Conflict(f"Already ordered and waiting: {', '.join(sorted(pending))}.")
    orders = []
    for test in tests:
        order = LabOrder.objects.create(visit=visit, test=test, urgent=urgent, clinical_note=clinical_note, ordered_by=user)
        charge(visit, "lab", test.name, test.price, user, source=f"lab:{order.pk}")
        orders.append(order)
    return orders


def _step(order, *allowed):
    order = LabOrder.objects.select_for_update().get(pk=order.pk)
    if order.status not in allowed:
        raise Conflict(f"This is not possible while the test is: {order.get_status_display().lower()}.")
    return order


def collect_sample(order, user):
    order = _step(order, "ordered")
    order.status, order.collected_by, order.collected_at = "collected", user, timezone.now()
    order.save()
    return order


def reject_sample(order, reason):
    order = _step(order, "collected")
    order.status, order.rejected_reason, order.collected_at, order.collected_by = "ordered", reason, None, None
    order.save()
    notify([order.ordered_by], f"New sample needed: {order.test}", f"{order.visit.patient.full_name}: {reason}",
           link=f"/staff/visits/{order.visit_id}")
    return order


def _flag(parameter, value):
    def beyond(limit, compare):
        return limit is not None and compare(value, limit)

    if beyond(parameter.critical_low, lambda v, x: v <= x) or beyond(parameter.critical_high, lambda v, x: v >= x):
        return "critical"
    if beyond(parameter.low, lambda v, x: v < x):
        return "low"
    if beyond(parameter.high, lambda v, x: v > x):
        return "high"
    return ""


def enter_results(order, values, comment, user):
    """`values` maps parameter id to the typed value. Every parameter is required."""
    order = _step(order, "collected", "resulted")
    rows, errors = [], {}
    for p in order.test.parameters.all():
        raw = str(values.get(p.pk, "")).strip()
        flag = ""
        if not raw:
            errors[p.name] = "Enter a result."
            continue
        if p.is_numeric:
            try:
                number = Decimal(raw)
                if not number.is_finite():
                    raise InvalidOperation
            except InvalidOperation:
                errors[p.name] = "Enter a number."
                continue
            flag = _flag(p, number)
        rows.append(LabResult(order=order, parameter=p, value=raw, unit=p.unit, low=p.low, high=p.high, flag=flag))
    if errors:
        raise ValidationError(errors)
    order.results.all().delete()  # Not released yet, so nobody outside the lab has seen these.
    LabResult.objects.bulk_create(rows)
    order.status, order.comment, order.resulted_by, order.resulted_at = "resulted", comment, user, timezone.now()
    order.save()
    return order


def verify_results(order, user):
    order = _step(order, "resulted")
    order.status, order.verified_by, order.verified_at = "verified", user, timezone.now()
    order.save()
    critical = [f"{r.parameter.name} {r.value} {r.unit}".strip() for r in order.results.filter(flag="critical").select_related("parameter")]
    notify(
        [order.ordered_by],
        f"{'CRITICAL result' if critical else 'Result ready'}: {order.test}",
        f"{order.visit.patient.full_name}" + (f": {', '.join(critical)}" if critical else ""),
        link=f"/staff/visits/{order.visit_id}", urgent=bool(critical),
    )
    if order.visit.patient.user:
        notify([order.visit.patient.user], "A test result is ready", "Sign in to read it.", link="/portal/results", email=True)
    return order


def cancel_order(order, user, reason):
    order = _step(order, "ordered")
    order.status, order.cancel_reason = "cancelled", reason
    order.save()
    void_source(f"lab:{order.pk}", user, f"Test cancelled: {reason}"[:255])
    return order

