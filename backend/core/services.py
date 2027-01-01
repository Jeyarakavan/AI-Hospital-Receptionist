import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction

from .models import AuditLog, Notification

logger = logging.getLogger(__name__)


def audit(request, action, obj=None, patient=None, **detail):
    user = getattr(request, "user", None)
    AuditLog.objects.create(
        user=user if user and user.is_authenticated else None,
        action=action,
        object_type=obj._meta.label if obj is not None else "",
        object_id=str(obj.pk) if obj is not None else "",
        patient=patient,
        detail=detail,
        ip_address=request.META.get("REMOTE_ADDR") or None,
    )


def notify(users, title, body="", link="", urgent=False, email=False):
    """In-app notification. Emails go out only after the database commit succeeds."""
    users = [u for u in users if u and u.is_active]
    Notification.objects.bulk_create(
        [Notification(user=u, title=title, body=body, link=link, urgent=urgent) for u in users]
    )
    if email:
        for address in {u.email for u in users if u.email}:
            transaction.on_commit(lambda to=address: send_email(to, title, body, link))


def send_email(to, subject, body, link=""):
    if link:
        body = f"{body}\n\n{settings.FRONTEND_URL}{link}"
    try:
        send_mail(subject, body, None, [to])
    except Exception:  # A mail outage must never undo clinical work.
        logger.exception("Email could not be sent")
