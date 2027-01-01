from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.db.models import ProtectedError
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.views import exception_handler, set_rollback


class Conflict(APIException):
    """The request is valid, but the record is not in a state that allows it."""

    status_code = 409
    default_detail = "This action is not possible in the current state."
    default_code = "conflict"


class NeedsOverride(APIException):
    """A safety check failed. The user may continue only by giving a reason."""

    status_code = 422
    default_code = "needs_override"

    def __init__(self, warnings):
        super().__init__({"detail": "Safety check", "code": "needs_override", "warnings": warnings})


def handler(exc, context):
    if isinstance(exc, DjangoValidationError):
        exc = ValidationError(getattr(exc, "message_dict", None) or exc.messages)
    elif isinstance(exc, IntegrityError):
        exc = Conflict("This clashes with another record. Refresh the page and try again.")
    elif isinstance(exc, ProtectedError):
        exc = Conflict("Other records use this item, so it cannot be deleted. Deactivate it instead.")
    set_rollback()
    return exception_handler(exc, context)
