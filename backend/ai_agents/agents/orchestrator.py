"""Takes each message, checks it for danger, then gives it to one agent.

    message -> SafetyAgent -> agent already in a conversation -> ward, or intent -> agent -> saved reply
"""
import re

from ai_agents.llm import mask

from .base import Reply
from .booking import BookingAgent, CancelAgent
from .handoff import hand_over
from .info import InfoAgent
from .intent import find_intent
from .safety import SafetyAgent
from .ward import WardAgent

AGENTS = {agent.name: agent for agent in (BookingAgent, CancelAgent, InfoAgent, WardAgent)}
# The whole message must say stop. "I want to stop smoking" is a reason for a visit.
STOP = re.compile(r"(?:please )?(?:stop|quit|never ?mind|start again|cancel)(?: it| that| this)?[.! ]*", re.I)


class Orchestrator:
    def __init__(self, conversation):
        self.conversation = conversation

    def reply(self, text) -> Reply:
        text = text.strip()[:1000]
        name, answer = self._route(text)
        self.conversation.save()
        self.conversation.turns.create(said=mask(text), answer=answer.text, agent=name)
        return answer

    def _route(self, text):
        c = self.conversation
        if SafetyAgent.is_emergency(text):
            return "safety", SafetyAgent(c).handle(text)
        flow = c.state.get("flow")
        if flow in AGENTS:
            if STOP.fullmatch(text):
                c.state = {}
                return flow, Reply("Stopped. Nothing was changed. What else can I do for you?")
            return flow, AGENTS[flow](c).resume(text, c.state["step"], c.state["data"])
        intent = find_intent(text)
        if c.channel == "ward" and intent != "greeting":  # A nurse hears every need, even one that looks like a question.
            return "ward", WardAgent(c).handle(text)
        if intent == "person":
            hand_over(c, "callback", said=text[:300], phone=c.caller or (c.patient.phone if c.patient else ""))
            return "handoff", Reply("I have asked reception to contact you.", transfer=c.channel == "phone")
        if intent in AGENTS:
            return intent, AGENTS[intent](c).handle(text)
        if c.channel == "ward":
            return "greeting", Reply("Hello. Tell me what you need, and I will pass it to a nurse.")
        return "greeting", Reply("Hello. I am the hospital's automatic assistant, not a doctor. I can book or cancel an appointment, "
                                 "tell you about the hospital, or ask reception to contact you. What do you need?")
