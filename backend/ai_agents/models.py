from django.conf import settings
from django.db import models

from core.models import TimeStamped


class Conversation(TimeStamped):
    """Memory. It lives in PostgreSQL, so it survives a restart and works with many server processes."""

    CHANNEL = [("portal", "Patient portal"), ("ward", "Ward"), ("phone", "Phone")]
    channel = models.CharField(max_length=10, choices=CHANNEL)
    call_id = models.CharField(max_length=64, null=True, unique=True)  # Phone calls only.
    caller = models.CharField(max_length=20, blank=True)
    patient = models.ForeignKey("patients.Patient", null=True, on_delete=models.PROTECT, related_name="+")  # Signed-in patients only.
    state = models.JSONField(default=dict, blank=True)  # {"flow": ..., "step": ..., "data": {...}}

    class Meta:
        ordering = ["-id"]


class Turn(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="turns")
    said = models.TextField()  # NIC numbers are masked.
    answer = models.TextField()
    agent = models.CharField(max_length=20)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]


class AgentRequest(TimeStamped):
    """Work an agent hands to a person. Agents never act for someone they cannot identify."""

    KIND = [("emergency", "Emergency"), ("nurse_call", "Patient needs a nurse"), ("booking", "Wants an appointment"),
            ("cancel", "Wants to cancel or move an appointment"), ("callback", "Wants to speak to a person")]
    kind = models.CharField(max_length=12, choices=KIND)
    conversation = models.ForeignKey(Conversation, null=True, on_delete=models.SET_NULL, related_name="requests")
    patient = models.ForeignKey("patients.Patient", null=True, on_delete=models.PROTECT, related_name="+")
    details = models.JSONField(default=dict)
    done_at = models.DateTimeField(null=True)
    done_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["id"]
