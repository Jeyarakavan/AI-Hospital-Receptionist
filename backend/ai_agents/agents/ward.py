"""Ward agent: for a patient in a hospital bed. It passes every need to a nurse, and never gives medical advice."""
from inpatient.models import BedStay

from .base import Agent
from .handoff import hand_over


class WardAgent(Agent):
    name = "ward"

    def handle(self, text):
        stay = BedStay.objects.filter(admission__visit__patient=self.patient, end__isnull=True).select_related("bed__ward").first()
        hand_over(self.conversation, "nurse_call", said=text[:300], bed=str(stay.bed) if stay else "")
        return self.finish("I have told the nurses what you said. If it is urgent, press the call bell.")
