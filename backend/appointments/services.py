from datetime import datetime, timedelta

from django.utils import timezone
from rest_framework.exceptions import ValidationError

from accounts.models import DoctorProfile
from core.exceptions import Conflict
from core.models import HospitalSettings

from .models import Appointment, Leave, Schedule

MAX_UPCOMING = 5


def slots_for(doctor, day, ignore=None):
    """All slots of one day, in hospital local time, each marked free or taken."""
    if Leave.objects.filter(doctor=doctor, start_date__lte=day, end_date__gte=day).exists():
        return []
    tz, now = timezone.get_current_timezone(), timezone.now()
    busy = list(
        Appointment.objects.filter(doctor=doctor, start__date=day, status__in=Appointment.ACTIVE)
        .exclude(pk=ignore).values_list("start", "end")
    )
    slots = []
    for session in Schedule.objects.filter(doctor=doctor, weekday=day.weekday()):
        start = datetime.combine(day, session.start_time, tzinfo=tz)
        closing = datetime.combine(day, session.end_time, tzinfo=tz)
        step = timedelta(minutes=session.slot_minutes)
        while start + step <= closing:
            end = start + step
            free = start > now and not any(b_start < end and b_end > start for b_start, b_end in busy)
            slots.append({"start": start, "end": end, "available": free, "room": session.room})
            start = end
    return slots


def _claim_slot(doctor, start, patient, ignore=None):
    # Lock the doctor's row so that two bookings are checked one after the other.
    DoctorProfile.objects.select_for_update().get(pk=doctor.pk)
    if not doctor.user.is_active:
        raise Conflict("This doctor is not available.")
    limit = HospitalSettings.load().booking_days_ahead
    if timezone.localdate(start) > timezone.localdate() + timedelta(days=limit):
        raise ValidationError({"start": f"Appointments open {limit} days ahead."})
    slot = next((s for s in slots_for(doctor, timezone.localdate(start), ignore) if s["start"] == start), None)
    if slot is None:
        raise ValidationError({"start": "The doctor has no clinic at that time."})
    if not slot["available"]:
        raise Conflict("That time has just been taken. Choose another time.")
    clash = Appointment.objects.filter(
        patient=patient, status__in=("booked", "arrived"), start__lt=slot["end"], end__gt=slot["start"]
    ).exclude(pk=ignore)
    if clash.exists():
        raise Conflict("The patient already has an appointment at that time.")
    return slot


def book(*, patient, doctor, start, reason, user, online=False):
    if patient.deceased_at:
        raise Conflict("This patient is recorded as deceased.")
    slot = _claim_slot(doctor, start, patient)
    return Appointment.objects.create(
        patient=patient, doctor=doctor, start=slot["start"], end=slot["end"],
        reason=reason, booked_online=online, created_by=user,
    )


def book_online(*, patient, user, **details):
    """A booking the patient makes alone, in the portal or with the assistant."""
    if patient.appointments.filter(status="booked", start__gte=timezone.now()).count() >= MAX_UPCOMING:
        raise Conflict(f"You can have up to {MAX_UPCOMING} upcoming appointments. Call the hospital if you need more.")
    return book(patient=patient, user=user, online=True, **details)


def reschedule(appointment, start):
    if appointment.status != "booked":
        raise Conflict("Only a booked appointment can be moved.")
    slot = _claim_slot(appointment.doctor, start, appointment.patient, ignore=appointment.pk)
    appointment.start, appointment.end = slot["start"], slot["end"]
    appointment.save(update_fields=["start", "end", "updated_at"])
    return appointment


def cancel(appointment, reason):
    if appointment.status != "booked":
        raise Conflict("Only a booked appointment can be cancelled.")
    appointment.status, appointment.cancel_reason = "cancelled", reason
    appointment.save(update_fields=["status", "cancel_reason", "updated_at"])
    return appointment
