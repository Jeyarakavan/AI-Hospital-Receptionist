import datetime

from django.utils import timezone
from rest_framework.renderers import JSONRenderer
from rest_framework.utils.encoders import JSONEncoder


class LocalTimeEncoder(JSONEncoder):
    """Send every time in hospital local time, with its offset."""

    def default(self, obj):
        if isinstance(obj, datetime.datetime) and timezone.is_aware(obj):
            return timezone.localtime(obj).isoformat(timespec="seconds")
        return super().default(obj)


class LocalJSONRenderer(JSONRenderer):
    encoder_class = LocalTimeEncoder
