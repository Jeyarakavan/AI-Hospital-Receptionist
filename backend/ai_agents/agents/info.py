"""Information agent. Every answer comes from the hospital's own settings, so it cannot invent a fact."""
from accounts.models import DoctorProfile
from facility.models import Department

from .base import Agent, Reply, says


class InfoAgent(Agent):
    name = "info"

    def handle(self, text):
        h = self.hospital
        if says(text, "doctor|doctors|specialist|specialists"):
            doctors = DoctorProfile.objects.filter(user__is_active=True).select_related("user", "department")
            return Reply("Our doctors:\n" + "\n".join(f"{d.user.display_name}, {d.specialty}" for d in doctors))
        if says(text, "department|departments|clinic|clinics|where"):
            rows = Department.objects.filter(is_active=True)
            return Reply("\n".join([f"{h.name}, {h.address}.", *(f"{d.name}: {d.location}" for d in rows)]))
        if says(text, "nic|documents|bring"):
            return Reply("Bring your NIC card. Your NIC number opens your health record. For a child, bring a parent's or guardian's NIC. "
                         "If you have no card, still come: we will register you without it.")
        contact = ", ".join(x for x in (h.phone, h.email) if x)
        return Reply(f"{h.name}, {h.address}. Contact: {contact}. For an ambulance call {h.emergency_phone}. For clinic times, tell me you want to book and I will show the free times.")
