"""Notification agent: puts a request on the staff list and alerts the right people. Nothing is promised
to a patient before this has been saved."""
from accounts.models import User
from ai_agents.models import AgentRequest
from core.permissions import DOCTOR, NURSE, RECEPTION
from core.services import notify

# Who sees and handles each kind of request.
TEAMS = {"emergency": (NURSE, DOCTOR, RECEPTION), "nurse_call": (NURSE,), "booking": (RECEPTION,), "cancel": (RECEPTION,), "callback": (RECEPTION,)}


def hand_over(conversation, kind, **details):
    request = AgentRequest.objects.filter(conversation=conversation, kind=kind, done_at=None).first()
    if request:  # The same call never fills the list with copies.
        request.details.update(details)
        request.save()
        return request
    request = AgentRequest.objects.create(conversation=conversation, kind=kind, patient=conversation.patient, details=details)
    who = conversation.patient.full_name if conversation.patient else details.get("name") or conversation.caller or "A caller"
    notify(User.objects.filter(role__in=TEAMS[kind], is_active=True), f"{request.get_kind_display()}: {who}", "",
           link="/staff/requests", urgent=kind in ("emergency", "nurse_call"))
    return request
