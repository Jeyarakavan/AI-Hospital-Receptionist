"""Appointment agent.

Signed-in patients book and cancel for themselves, through the same service as every other screen, so an agent can
never double-book. A phone caller gives their details, and reception confirms the appointment by calling back.
"""
import re
from datetime import date, datetime, timedelta

from django.utils import timezone
from rest_framework.exceptions import APIException

from accounts.models import DoctorProfile
from appointments import services as booking
from appointments.models import Appointment
from core.models import AuditLog
from patients import nic as nic_number

from .base import Agent, is_yes, listed, pick, says
from .handoff import hand_over

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
# A hint about which specialty to list first. It is not a diagnosis, and the patient can still choose anyone.
SPECIALTIES = {
    "cardio": "heart|palpitation|palpitations|blood pressure", "paediatric": "child|baby|infant|son|daughter", "derma": "skin|rash|acne",
    "ortho": "bone|joint|back pain|fracture", "ent": "ear|nose|throat", "eye": "eye|eyes|vision", "gyn": "pregnant|pregnancy",
}


def read_day(text, today):
    """Understand today, tomorrow, a weekday, 2027-03-05 or 5 March."""
    text = text.lower()
    if says(text, "today"):
        return today
    if says(text, "tomorrow"):
        return today + timedelta(days=1)
    for i, name in enumerate(DAYS):
        if says(text, name):
            return today + timedelta(days=(i - today.weekday()) % 7 or 7)
    try:
        if m := re.search(r"\d{4}-\d{2}-\d{2}", text):
            return date.fromisoformat(m[0])
        if m := re.search(r"(\d{1,2})(?:st|nd|rd|th)? (?:of )?([a-z]{3})", text):
            day = datetime.strptime(f"{m[1]} {m[2]} {today.year}", "%d %b %Y").date()
            return day if day >= today else day.replace(year=today.year + 1)
    except ValueError:
        pass
    return None


class BookingAgent(Agent):
    name = "booking"

    def handle(self, text):
        if not self.patient:
            return self.ask("I will take your details, and reception will call you to confirm a time. What is your NIC number? If you have none, say no.", "nic")
        doctors = DoctorProfile.objects.filter(accepts_online_booking=True, user__is_active=True).select_related("user")
        hints = [part for part, words in SPECIALTIES.items() if says(text, words)]
        rows = sorted(doctors, key=lambda d: not any(h in d.specialty.lower() for h in hints))
        if not rows:
            return self.finish(f"No doctor takes online bookings now. Call {self.hospital.phone}.")
        options = [[d.pk, f"{d.user.display_name}, {d.specialty}"] for d in rows[:8]]
        return self.ask(f"Which doctor would you like to see? Answer with a number or a name.\n{listed(options)}", "doctor", {"options": options})

    def resume(self, text, step, data):
        return getattr(self, f"_{step}")(text, data)

    # --- A signed-in patient ---

    def _doctor(self, text, data):
        choice = pick(text, data["options"])
        if not choice:
            return self.ask(f"Please choose from this list.\n{listed(data['options'])}", "doctor", data)
        return self.ask(f"Which day would you like to see {choice[1]}? For example: tomorrow, Monday or 5 March.", "day", {"doctor": choice[0], "name": choice[1]})

    def _day(self, text, data):
        day = read_day(text, timezone.localdate())
        if not day:
            return self.ask("I did not understand the day. Try: tomorrow, Monday or 5 March.", "day", data)
        doctor = DoctorProfile.objects.get(pk=data["doctor"])
        free = [s["start"] for s in booking.slots_for(doctor, day) if s["available"]]
        limit = timezone.localdate() + timedelta(days=self.hospital.booking_days_ahead)
        if not free or day > limit:
            return self.ask(f"There are no free times on {day:%A %d %B}. Which other day suits you?", "day", data)
        step = max(1, len(free) // 6)  # A spread over the day, not only the first hour.
        options = [[s.isoformat(), f"{timezone.localtime(s):%H:%M}"] for s in free[::step][:8]]
        return self.ask(f"Free times on {day:%A %d %B}:\n{listed(options)}\nWhich one?", "time", {**data, "options": options})

    def _time(self, text, data):
        choice = pick(text, data["options"]) or next((o for o in data["options"] if o[1] in text), None)
        if not choice:
            return self.ask(f"Please choose one of these times.\n{listed(data['options'])}", "time", data)
        return self.ask("What do you need help with?", "reason", {**data, "start": choice[0]})

    def _reason(self, text, data):
        start = timezone.localtime(datetime.fromisoformat(data["start"]))
        return self.ask(f"Book {data['name']} on {start:%A %d %B at %H:%M}? Answer yes or no.", "confirm", {**data, "reason": text[:255]})

    def _confirm(self, text, data):
        if not is_yes(text):
            return self.finish("Nothing was booked. What else can I do for you?")
        try:
            row = booking.book_online(patient=self.patient, user=self.patient.user, doctor=DoctorProfile.objects.get(pk=data["doctor"]),
                                      start=datetime.fromisoformat(data["start"]), reason=data["reason"])
        except APIException as e:  # For example, somebody else has just taken the time.
            return self.ask(f"{problem(e)} Which other day suits you?", "day", {k: data[k] for k in ("doctor", "name")})
        log(self.patient, "appointment_booked_by_assistant", row)
        return self.finish(f"Booked: {data['name']}, {timezone.localtime(row.start):%A %d %B at %H:%M}. Bring your NIC card.")

    # --- A phone caller. We never say whether a NIC number is registered here. ---

    def _nic(self, text, data):
        number = ""
        if not says(text, "no|none|don't"):
            try:
                number = nic_number.clean(text)
                nic_number.parse(number)
            except ValueError as e:
                if data.get("tried"):
                    number = ""
                else:
                    return self.ask(f"{e} Please say it again, or say no.", "nic", {"tried": True})
        return self.ask("What is the patient's full name?", "name", {"nic": number})

    def _name(self, text, data):
        return self.ask("What is the problem, in a few words?", "problem", {**data, "name": text[:150]})

    def _problem(self, text, data):
        return self.ask("Which day suits you?", "when", {**data, "reason": text[:255]})

    def _when(self, text, data):
        hand_over(self.conversation, "booking", **data, day=text[:80], phone=self.conversation.caller)
        return self.finish("Thank you. Reception has your request and will call you on this number to confirm. You do not have an appointment until they call.")


class CancelAgent(Agent):
    name = "cancel"

    def handle(self, text):
        if not self.patient:
            hand_over(self.conversation, "cancel", said=text[:300], phone=self.conversation.caller)
            return self.finish("I have asked reception to call you on this number about your appointment. Nothing has changed yet.")
        rows = self.patient.appointments.filter(status="booked", start__gt=timezone.now(), **({} if self.patient.id_checked_at else {"booked_online": True}))
        options = [[a.pk, f"{a.doctor.user.display_name}, {timezone.localtime(a.start):%A %d %B at %H:%M}"] for a in rows.select_related("doctor__user").order_by("start")[:8]]
        if not options:
            return self.finish("You have no upcoming appointments.")
        return self.ask(f"Which appointment do you want to cancel? To move one instead, use the Appointments page.\n{listed(options)}", "choose", {"options": options})

    def resume(self, text, step, data):
        if step == "choose":
            choice = pick(text, data["options"])
            if not choice:
                return self.ask(f"Please answer with a number.\n{listed(data['options'])}", "choose", data)
            return self.ask(f"Cancel {choice[1]}? Answer yes or no.", "confirm", {"appointment": choice[0]})
        if not is_yes(text):
            return self.finish("Your appointment stays as it is.")
        row = Appointment.objects.get(pk=data["appointment"], patient=self.patient)
        if row.start - timedelta(hours=self.hospital.cancel_cutoff_hours) <= timezone.now():
            return self.finish(f"It is too late to cancel this online. Call {self.hospital.phone}.")
        try:
            booking.cancel(row, "Cancelled by the patient with the assistant")
        except APIException as e:
            return self.finish(problem(e))
        log(self.patient, "appointment_cancelled_by_assistant", row)
        return self.finish("Your appointment is cancelled.")


def problem(error):
    detail = error.detail
    while isinstance(detail, (dict, list)):
        detail = next(iter(detail.values() if isinstance(detail, dict) else detail))
    return str(detail)


def log(patient, action, row):
    AuditLog.objects.create(user=patient.user, action=action, object_type=row._meta.label, object_id=str(row.pk), patient=patient)
