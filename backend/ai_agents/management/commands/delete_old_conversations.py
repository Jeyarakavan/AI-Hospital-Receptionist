from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from ai_agents.models import Conversation


class Command(BaseCommand):
    help = "Delete assistant conversations older than a number of days. Run it every night."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=30)

    def handle(self, *args, **options):
        old = Conversation.objects.filter(updated_at__lt=timezone.now() - timedelta(days=options["days"]))
        self.stdout.write(f"Deleted {old.count()} conversations.")
        old.delete()
