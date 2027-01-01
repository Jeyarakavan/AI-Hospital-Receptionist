"""Triage agent. It runs before every other agent, on every message, with fixed rules and no language model.

The word list is deliberately wide: a false alarm is better than a missed emergency. It is English only and has not
been clinically reviewed. A clinician must review it, and add Sinhala and Tamil, before real use.
"""
from .base import Agent, says
from .handoff import hand_over

RED_FLAGS = (
    r"chest (?:is )?(?:pain|hurts|hurting|tight|tightness)|pain in (?:my|his|her|the) chest|heart attack"
    r"|(?:can't|cannot|can not|cant|hard to|struggling to|difficulty|trouble|not) breath(?:e|ing)|short of breath|breathless|choking"
    r"|unconscious|passed out|collapsed|won't wake|not responding|unresponsive|blue lips|lips are blue"
    r"|stroke|face (?:is )?drooping|can't speak|slurred speech|seizure|seizures|convulsion|convulsions"
    r"|(?:severe|heavy|a lot of) bleeding|bleeding (?:heavily|a lot)|won't stop bleeding|vomiting blood"
    r"|snake ?bite|bitten by a snake|poison|poisoned|poisoning|overdose|kill myself|suicide|suicidal|end my life"
)


class SafetyAgent(Agent):
    name = "safety"

    @staticmethod
    def is_emergency(text):
        return says(text, RED_FLAGS)

    def handle(self, text):
        hand_over(self.conversation, "emergency", said=text[:300])
        if self.conversation.channel == "ward":
            return self.finish("Press the call bell now. I have also alerted the nurses.")
        return self.finish(f"This sounds like an emergency. Call {self.hospital.emergency_phone} now for an ambulance, or come straight to the "
                           "emergency department. Do not wait for a reply here. I have also alerted the hospital staff.",
                           transfer=self.conversation.channel == "phone")
