from datetime import timedelta

from django.db.models import Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from core.permissions import ADMIN, DOCTOR, NURSE, PHARMACY, roles
from core.services import audit
from core.utils import text, validated
from facility.api import SetupViewSet

from . import services
from .models import Batch, Medicine, StockMovement


class MedicineSerializer(serializers.ModelSerializer):
    label = serializers.CharField(source="__str__", read_only=True)
    stock = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Medicine
        fields = ["id", "label", "generic_name", "brand_name", "drug_class", "form", "strength", "unit_price",
                  "reorder_level", "high_alert", "is_active", "stock"]


class MedicineViewSet(SetupViewSet):
    serializer_class = MedicineSerializer
    permission_classes = [roles(ADMIN, PHARMACY, DOCTOR, NURSE, write=(ADMIN, PHARMACY))]
    filterset_fields = ["is_active"]
    search_fields = ["generic_name", "brand_name"]

    def get_queryset(self):
        usable = Q(batches__expires_on__gt=timezone.localdate())
        return Medicine.objects.annotate(stock=Coalesce(Sum("batches__quantity", filter=usable), 0))


class BatchSerializer(serializers.ModelSerializer):
    medicine_name = serializers.CharField(source="medicine.__str__", read_only=True)
    is_expired = serializers.SerializerMethodField()

    class Meta:
        model = Batch
        fields = ["id", "medicine", "medicine_name", "batch_number", "expires_on", "quantity", "supplier", "is_expired"]

    def get_is_expired(self, obj):
        return obj.expires_on <= timezone.localdate()


class BatchViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [roles(PHARMACY, ADMIN, write=(PHARMACY,))]
    queryset = Batch.objects.select_related("medicine")
    serializer_class = BatchSerializer
    filterset_fields = ["medicine"]
    search_fields = ["medicine__generic_name", "batch_number"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.query_params.get("expiring"):
            queryset = queryset.filter(quantity__gt=0, expires_on__lte=timezone.localdate() + timedelta(days=90))
        return queryset

    def create(self, request):
        data = validated(
            request, medicine=serializers.PrimaryKeyRelatedField(queryset=Medicine.objects.all()), batch_number=text(max_length=40),
            expires_on=serializers.DateField(), quantity=serializers.IntegerField(min_value=1, max_value=1_000_000),
            supplier=text(required=False, max_length=120),
        )
        batch = services.receive(**data, user=request.user)
        audit(request, "stock_received", batch, quantity=data["quantity"])
        return Response(self.get_serializer(batch).data, status=201)

    @action(detail=True, methods=["post"])
    def adjust(self, request, pk=None):
        data = validated(request, change=serializers.IntegerField(), reason=text(),
                         kind=serializers.ChoiceField([k for k in StockMovement.KIND if k[0] in ("adjusted", "expired", "returned")]))
        batch = services.adjust(self.get_object(), data["change"], data["kind"], request.user, data["reason"])
        audit(request, "stock_adjusted", batch, **data)
        return Response(self.get_serializer(batch).data)
