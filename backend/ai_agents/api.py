from datetime import timedelta

from django.conf import settings
from django.http import Http404, HttpResponse
from django.utils import timezone
from rest_framework.decorators import api_view, authentication_classes, parser_classes, permission_classes, throttle_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.generics import get_object_or_404
from rest_framework.parsers import FormParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from core.exceptions import Conflict
from core.models import HospitalSettings
from core.permissions import DOCTOR, NURSE, PATIENT, RECEPTION, roles
from core.services import audit
from core.utils import text, validated
from patients.nic import key_of

from .agents import Orchestrator
from .agents.handoff import TEAMS
from .models import AgentRequest, Conversation
from .voice import is_from_twilio, speak


def require_enabled():
    if not settings.AI_ENABLED:
        raise Http404


class ChatThrottle(UserRateThrottle):
    rate = "30/min"


@api_view(["POST"])
@permission_classes([roles(PATIENT)])
@throttle_classes([ChatThrottle])
def chat(request):
    """A signed-in patient writes to the assistant, from home or from a hospital bed."""
    require_enabled()
    patient = getattr(request.user, "patient", None)
    if not patient:
        raise PermissionDenied("Visit reception with your NIC card to finish setting up your account.")
    message = validated(request, text=text(max_length=1000))["text"]
    channel = "ward" if patient.id_checked_at and patient.visits.filter(status="admitted").exists() else "portal"
    conversation = Conversation.objects.filter(patient=patient, channel=channel, updated_at__gt=timezone.now() - timedelta(hours=2)).first()
    reply = Orchestrator(conversation or Conversation.objects.create(patient=patient, channel=channel)).reply(message)
    return Response({"text": reply.text})


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@parser_classes([FormParser])
def call(request):
    """Twilio sends one request for each thing a caller says."""
    require_enabled()
    data = request.data.dict()
    if not is_from_twilio(data, request.headers.get("X-Twilio-Signature")):
        raise PermissionDenied("The signature is not valid.")
    hospital = HospitalSettings.load()
    conversation, _ = Conversation.objects.get_or_create(call_id=data["CallSid"][:64], defaults={"channel": "phone", "caller": data.get("From", "")[:20]})
    said = data.get("SpeechResult", "")
    if not said:
        answer = speak(f"{hospital.name}. I am an automatic assistant. If a life is in danger, hang up and call {hospital.emergency_phone}. How can I help?")
    else:
        reply = Orchestrator(conversation).reply(said)
        answer = speak(reply.text, hospital.phone if reply.transfer else "")
    return HttpResponse(answer, content_type="text/xml")


def _mine(user):
    return AgentRequest.objects.filter(kind__in=[k for k, team in TEAMS.items() if user.role in team])


@api_view(["GET"])
@permission_classes([roles(RECEPTION, NURSE, DOCTOR)])
def requests(request):
    """Work the agents have handed to people."""
    from patients.api import PatientBrief
    from patients.models import Patient

    rows = []
    for r in _mine(request.user).filter(done_at=None).select_related("patient", "conversation")[:200]:
        # For staff only: a caller's NIC number may belong to a registered patient. Ask questions before trusting it.
        patient = r.patient or Patient.objects.filter(nic_key=key_of(r.details.get("nic")) or "-").first()
        rows.append({"id": r.pk, "kind": r.kind, "kind_label": r.get_kind_display(), "created_at": r.created_at, "details": r.details,
                     "channel": r.conversation.get_channel_display() if r.conversation else "", "identified": r.patient_id is not None,
                     "patient": PatientBrief(patient).data if patient else None})
    return Response(sorted(rows, key=lambda r: r["kind"] not in ("emergency", "nurse_call")))


@api_view(["POST"])
@permission_classes([roles(RECEPTION, NURSE, DOCTOR)])
def request_done(request, pk):
    row = get_object_or_404(_mine(request.user).select_for_update(), pk=pk)
    if row.done_at:
        raise Conflict("Somebody has already dealt with this.")
    row.done_at, row.done_by = timezone.now(), request.user
    row.save()
    audit(request, "assistant_request_done", row, row.patient, kind=row.kind)
    return Response(status=204)
