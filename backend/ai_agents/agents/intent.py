"""Intent agent: decides which agent should answer. Rules come first. A language model is asked only when no rule fits."""
from ai_agents.llm import get_model

from .base import says

RULES = [  # The first match wins.
    ("cancel", r"cancel|reschedule|(?:move|change|postpone) (?:my|the|an) (?:appointment|booking|visit)"),
    ("person", r"(?:speak|talk) (?:to|with) (?:a |an |some)?(?:person|human|someone|somebody|one|staff|receptionist|operator)|receptionist|operator"),
    ("info", r"open|opening|hours|address|where|location|phone number|email|which doctors|what doctors|list of doctors|departments|nic|documents|what (?:do|should) i bring|what to bring"),
    ("booking", r"book|booking|appointment|see (?:a|the|my) doctor|doctor"),
    ("greeting", r"hi|hello|hey|good (?:morning|afternoon|evening)|vanakkam|ayubowan"),
]


def find_intent(text):
    for intent, words in RULES:
        if says(text, words):
            return intent
    return get_model().choose(text, [name for name, _ in RULES])
