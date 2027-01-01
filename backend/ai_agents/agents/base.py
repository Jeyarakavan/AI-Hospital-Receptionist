"""The contract every agent follows. To add an agent: subclass Agent, then register it in orchestrator.py."""
import re
from dataclasses import dataclass

from core.models import HospitalSettings


@dataclass
class Reply:
    text: str
    transfer: bool = False  # Phone: connect the caller to reception.


class Agent:
    name = ""

    def __init__(self, conversation):
        self.conversation = conversation
        self.patient = conversation.patient  # None on the phone: a caller is never identified for certain.
        self.hospital = HospitalSettings.load()

    def handle(self, text) -> Reply:
        """Start, or answer a single question."""
        raise NotImplementedError

    def resume(self, text, step, data) -> Reply:
        """Continue a conversation that `ask` started."""
        raise NotImplementedError

    def ask(self, question, step, data=None):
        """Ask one question, and remember where we are for the next message."""
        self.conversation.state = {"flow": self.name, "step": step, "data": data or {}}
        return Reply(question)

    def finish(self, text, **kw):
        self.conversation.state = {}
        return Reply(text, **kw)


def says(text, words):
    """Whole words only, so that "ear" is not found inside "year"."""
    return re.search(rf"\b(?:{words})\b", text.lower().replace("’", "'")) is not None


def is_yes(text):
    return says(text, "yes|yeah|yep|ok|okay|sure|confirm|correct") and not says(text, "no|not|don't")


def pick(text, options):
    """Match a list number or part of a name. `options` is a list of [id, label]. The answer must be unambiguous."""
    text = text.strip().lower().rstrip(".")
    if text.isdigit() and 1 <= int(text) <= len(options):
        return options[int(text) - 1]
    found = [o for o in options if len(text) >= 3 and text in o[1].lower()]
    return found[0] if len(found) == 1 else None


def listed(options):
    return "\n".join(f"{i}. {label}" for i, (_, label) in enumerate(options, 1))
