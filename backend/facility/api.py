from rest_framework import serializers, viewsets

from core.permissions import ADMIN, STAFF, roles
from core.services import audit

from .models import Bed, Department, ServiceItem, Ward


class SetupViewSet(viewsets.ModelViewSet):
    """Hospital set-up lists: every staff member can read them, and administrators change them."""

    permission_classes = [roles(*STAFF, write=(ADMIN,))]
    pagination_class = None
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def perform_create(self, serializer):
        audit(self.request, "created", serializer.save())

    def perform_update(self, serializer):
        audit(self.request, "updated", serializer.save(), fields=sorted(serializer.validated_data))

    def perform_destroy(self, instance):
        audit(self.request, "deleted", instance, name=str(instance))
        instance.delete()


def setup_viewset(model_class, fields_=None, **attrs):
    meta = type("Meta", (), {"model": model_class, "fields": fields_ or "__all__"})
    serializer = type(f"{model_class.__name__}Serializer", (serializers.ModelSerializer,), {"Meta": meta})
    return type(f"{model_class.__name__}ViewSet", (SetupViewSet,),
                {"queryset": model_class.objects.all(), "serializer_class": serializer, **attrs})


DepartmentViewSet = setup_viewset(Department, filterset_fields=["is_active"])
WardViewSet = setup_viewset(Ward, filterset_fields=["is_active"])
BedViewSet = setup_viewset(Bed, filterset_fields=["ward", "status"])
ServiceViewSet = setup_viewset(ServiceItem, filterset_fields=["is_active"])
