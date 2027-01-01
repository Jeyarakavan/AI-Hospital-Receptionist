import base64
import hashlib
import hmac
from unittest.mock import patch
from urllib.parse import urlencode

from django.test import override_settings
from rest_framework.test import APIClient

from ai_agents.agents.booking import read_day
from ai_agents.agents.safety import SafetyAgent
from ai_agents.llm import ChatModel
from ai_agents.models import AgentRequest, Turn
from appointments.models import Appointment
from core.models import Notification

from .base import HospitalTest


@override_settings(AI_ENABLED=True, TWILIO_AUTH_TOKEN="test-token", FRONTEND_URL="https://hospital.test")
class AgentTests(HospitalTest):
    def say(self, text):
        return self.post(self.portal_user, "ai/chat/", {"text": text}, 200).data["text"]

    def call(self, said="", sid="CA1", sign=True):
        data = {"CallSid": sid, "From": "+94770000000", **({"SpeechResult": said} if said else {})}
        text = "https://hospital.test/api/ai/call/" + "".join(k + data[k] for k in sorted(data))
        signature = base64.b64encode(hmac.new(b"test-token", text.encode(), hashlib.sha1).digest()).decode() if sign else "wrong"
        return APIClient().post("/api/ai/call/", urlencode(data), content_type="application/x-www-form-urlencoded", HTTP_X_TWILIO_SIGNATURE=signature)

    def test_off_by_default(self):
        with override_settings(AI_ENABLED=False):
            self.post(self.portal_user, "ai/chat/", {"text": "Hello"}, 404)
            self.assertEqual(self.call().status_code, 404)

    def test_patient_books_then_cancels(self):
        self.assertIn("1. ", self.say("I want to book an appointment"))
        self.assertIn("Which day", self.say("1"))  # Choosing by number never worked in the old agents.
        self.assertIn("09:00", self.say("tomorrow"))
        self.say("09:00")
        self.assertIn("yes or no", self.say("I want to stop smoking"))
        self.assertIn("Booked", self.say("yes"))
        row = Appointment.objects.get()
        self.assertEqual((row.patient, row.start, row.reason), (self.patient, self.slot(), "I want to stop smoking"))
        self.say("cancel my appointment")
        self.say("1")
        self.assertIn("is cancelled", self.say("yes"))
        row.refresh_from_db()
        self.assertEqual(row.status, "cancelled")

    def test_a_time_taken_meanwhile_is_not_double_booked(self):
        for text in ("book", "1", "tomorrow", "1", "Cough"):
            self.say(text)
        self.book(patient=self.other)
        self.assertIn("taken", self.say("yes"))
        self.assertEqual(Appointment.objects.count(), 1)

    def test_danger_stops_everything_and_alerts_staff(self):
        self.say("book")
        answer = self.say("My father has chest pain")
        self.assertIn("1990", answer)
        self.assertEqual(AgentRequest.objects.get().kind, "emergency")
        self.assertTrue(Notification.objects.filter(user=self.nurse, urgent=True).exists())
        for text in ("I can't breathe", "she is not responding", "snake bite", "He cannot breathe"):
            self.assertTrue(SafetyAgent.is_emergency(text), text)
        for text in ("I want a check-up", "what are your opening hours"):
            self.assertFalse(SafetyAgent.is_emergency(text), text)

    def test_ward_patient_reaches_a_nurse(self):
        v = self.visit()
        self.document(v)
        a = self.post(self.doctor, f"visits/{v}/admit/", {"reason": "Rest"}, 201).data["admission"]["id"]
        self.post(self.nurse, f"admissions/{a}/assign_bed/", {"bed": self.bed.pk}, 200)
        self.assertIn("nurses", self.say("Please bring me water"))
        row = self.get(self.nurse, "ai/requests/")[0]
        self.assertEqual((row["kind"], row["details"]["bed"]), ("nurse_call", "Ward A 01"))
        self.assertEqual(self.get(self.receptionist, "ai/requests/"), [])
        self.post(self.receptionist, f"ai/requests/{row['id']}/done/", {}, 404)
        self.post(self.nurse, f"ai/requests/{row['id']}/done/", {}, 204)
        self.assertEqual(self.get(self.nurse, "ai/requests/"), [])

    def test_phone_call_becomes_a_request_and_reveals_nothing(self):
        self.assertEqual(self.call(sign=False).status_code, 403)
        self.assertIn(b"<Gather", self.call().content)
        self.call("I need an appointment")
        known = self.call("905011234V").content
        self.call("I need an appointment", sid="CA2")
        self.assertEqual(known, self.call("198000212345", sid="CA2").content)  # Registered or not: the same answer.
        for text in ("Ana Perera", "Cough", "Monday"):
            last = self.call(text).content
        self.assertIn(b"You do not have an appointment until they call", last)
        self.assertEqual(Appointment.objects.count(), 0)
        row = self.get(self.receptionist, "ai/requests/")[0]
        self.assertEqual((row["details"]["nic"], row["patient"]["id"], row["identified"]), ("905011234V", self.patient.pk, False))
        self.assertFalse(Turn.objects.filter(said__contains="905011234").exists())

    def test_emergency_call_is_connected_to_the_hospital(self):
        self.assertIn(b"<Dial>0210000000</Dial>", self.call("she collapsed").content)

    def test_model_only_chooses_from_the_list_and_never_sees_numbers(self):
        model = ChatModel("http://model.test/v1", "m")
        with patch("ai_agents.llm.urlopen") as opened:
            opened.return_value.__enter__.return_value.read.return_value = b'{"choices": [{"message": {"content": "Booking."}}]}'
            self.assertEqual(model.choose("My NIC is 905011234V", ["booking"]), "booking")
            self.assertNotIn(b"905011234", opened.call_args[0][0].data)
            self.assertIsNone(model.choose("x", ["info"]))
            opened.side_effect = OSError
            with self.assertLogs("ai_agents.llm", "ERROR"):
                self.assertIsNone(model.choose("x", ["info"]))

    def test_days(self):
        from datetime import date
        friday = date(2027, 1, 1)
        for text, expected in (("tomorrow", date(2027, 1, 2)), ("next Friday", date(2027, 1, 8)), ("5 March", date(2027, 3, 5)), ("2027-02-03", date(2027, 2, 3)), ("soon", None)):
            self.assertEqual(read_day(text, friday), expected, text)
