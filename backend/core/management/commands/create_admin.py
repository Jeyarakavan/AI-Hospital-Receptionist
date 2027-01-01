from getpass import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from accounts.models import User


class Command(BaseCommand):
    help = "Create the first administrator. The password is asked for, and never shown or logged."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--name", required=True)

    def handle(self, *args, **options):
        email = options["email"].lower()
        if User.objects.filter(email=email).exists():
            raise CommandError("An account with this email already exists.")
        user = User(email=email, full_name=options["name"], role="admin")
        password = getpass("Password: ")
        if password != getpass("Repeat password: "):
            raise CommandError("The passwords do not match.")
        try:
            validate_password(password, user)
        except ValidationError as e:
            raise CommandError(" ".join(e.messages))
        user.set_password(password)
        user.save()
        self.stdout.write(self.style.SUCCESS(f"Administrator {email} created."))
