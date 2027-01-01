"""Phone calls through Twilio. Twilio turns speech into text and reads our answer aloud, so no audio is stored here.

For another provider, or your own speech models, keep `Orchestrator.reply(text)` and replace this file.
"""
import base64
import hashlib
import hmac
from xml.etree.ElementTree import Element, SubElement, tostring

from django.conf import settings
from django.utils.crypto import constant_time_compare

PATH = "/api/ai/call/"


def is_from_twilio(data, signature):
    """Without this check, anybody could send us made-up calls."""
    if not settings.TWILIO_AUTH_TOKEN:
        return False
    payload = settings.FRONTEND_URL + PATH + "".join(k + data[k] for k in sorted(data))
    digest = hmac.new(settings.TWILIO_AUTH_TOKEN.encode(), payload.encode(), hashlib.sha1).digest()
    return constant_time_compare(base64.b64encode(digest).decode(), signature or "")


def speak(text, transfer_to=""):
    """Say something, then listen for the answer, or connect the caller to reception."""
    response = Element("Response")
    if transfer_to:
        SubElement(response, "Say").text = text
        SubElement(response, "Dial").text = transfer_to
    else:
        gather = SubElement(response, "Gather", input="speech", action=PATH, method="POST", speechTimeout="auto")
        SubElement(gather, "Say").text = text
        SubElement(response, "Say").text = "I did not hear anything. Goodbye."
    return tostring(response, encoding="unicode", xml_declaration=True)
