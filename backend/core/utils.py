from rest_framework import serializers


def validated(request, **fields):
    """Validate a small request body without declaring a serializer class."""
    serializer = type("Body", (serializers.Serializer,), fields)(data=request.data, context={"request": request})
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def text(required=True, max_length=255, **kw):
    if not required:
        kw.setdefault("default", "")
    return serializers.CharField(required=required, allow_blank=not required, max_length=max_length, **kw)
