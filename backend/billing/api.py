from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from core.exceptions import Conflict
from core.permissions import ADMIN, CASHIER, roles
from core.services import audit
from core.utils import text, validated
from facility.models import ServiceItem
from patients.api import PatientBrief

from . import services
from .models import Invoice, InvoiceLine, Payment


class LineSerializer(serializers.ModelSerializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)

    class Meta:
        model = InvoiceLine
        fields = ["id", "kind", "kind_label", "description", "quantity", "unit_price", "amount", "created_at", "voided_at", "void_reason"]


class PaymentSerializer(serializers.ModelSerializer):
    method_label = serializers.CharField(source="get_method_display")
    received_by_name = serializers.CharField(source="received_by.full_name")

    class Meta:
        model = Payment
        fields = ["id", "amount", "method", "method_label", "reference", "reason", "received_by_name", "created_at"]


class InvoiceBrief(serializers.ModelSerializer):
    number = serializers.CharField()
    patient = PatientBrief(source="visit.patient")
    total = serializers.DecimalField(max_digits=12, decimal_places=2)
    paid = serializers.DecimalField(max_digits=12, decimal_places=2)
    balance = serializers.DecimalField(max_digits=12, decimal_places=2)
    visit_kind = serializers.CharField(source="visit.get_kind_display")
    visit_open = serializers.SerializerMethodField()

    class Meta:
        model = Invoice
        fields = ["id", "number", "patient", "status", "total", "paid", "balance", "visit_kind", "visit_open", "created_at"]

    def get_visit_open(self, obj):
        return obj.visit.status in obj.visit.OPEN


class InvoiceSerializer(InvoiceBrief):
    lines = LineSerializer(many=True)
    payments = PaymentSerializer(many=True)

    class Meta(InvoiceBrief.Meta):
        fields = InvoiceBrief.Meta.fields + ["lines", "payments", "finalised_at"]


money = lambda: serializers.DecimalField(max_digits=10, decimal_places=2)  # noqa: E731


class InvoiceViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [roles(CASHIER, ADMIN, write=(CASHIER,))]
    queryset = Invoice.objects.select_related("visit__patient").prefetch_related("lines", "payments__received_by")
    filterset_fields = ["status", "visit"]
    search_fields = ["visit__patient__full_name", "visit__patient__phn", "visit__patient__nic", "visit__patient__nic_key"]

    def get_serializer_class(self):
        return InvoiceBrief if self.action == "list" else InvoiceSerializer

    def _done(self, request, invoice, name, **detail):
        audit(request, name, invoice, invoice.visit.patient, **{k: str(v) for k, v in detail.items()})
        return Response(InvoiceSerializer(self.get_queryset().get(pk=invoice.pk)).data)

    @action(detail=True, methods=["post"])
    def add_service(self, request, pk=None):
        invoice = self.get_object()
        data = validated(request, service=serializers.PrimaryKeyRelatedField(queryset=ServiceItem.objects.filter(is_active=True)),
                         quantity=serializers.IntegerField(min_value=1, max_value=1000, default=1))
        item = data["service"]
        services.charge(invoice.visit, "service", item.name, item.price, request.user, quantity=data["quantity"])
        return self._done(request, invoice, "charge_added", service=item.name)

    @action(detail=True, methods=["post"])
    def remove_line(self, request, pk=None):
        invoice = self.get_object()
        data = validated(request, line=serializers.PrimaryKeyRelatedField(queryset=invoice.lines.all()), reason=text())
        if data["line"].amount > invoice.balance:
            raise Conflict("This is already paid. Refund it first.")
        services.void_line(data["line"], request.user, data["reason"])
        return self._done(request, invoice, "charge_removed", line=data["line"].description, reason=data["reason"])

    @action(detail=True, methods=["post"])
    def discount(self, request, pk=None):
        invoice, data = self.get_object(), validated(request, amount=money(), reason=text(max_length=180))
        services.discount(invoice, data["amount"], request.user, data["reason"])
        return self._done(request, invoice, "discount_given", **data)

    @action(detail=True, methods=["post"])
    def finalise(self, request, pk=None):
        invoice = self.get_object()
        if invoice.visit.status in invoice.visit.OPEN:
            raise Conflict("The visit is still open, so more charges may come. You can take a part payment now.")
        invoice.status, invoice.finalised_at, invoice.finalised_by = "final", timezone.now(), request.user
        invoice.save()
        return self._done(request, invoice, "bill_finalised")

    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        invoice = self.get_object()
        data = validated(request, amount=money(), method=serializers.ChoiceField(Payment.METHOD), reference=text(required=False, max_length=80))
        services.pay(invoice, **data, user=request.user)
        return self._done(request, invoice, "payment_received", **data)

    @action(detail=True, methods=["post"])
    def refund(self, request, pk=None):
        invoice = self.get_object()
        data = validated(request, amount=money(), method=serializers.ChoiceField(Payment.METHOD), reason=text())
        services.refund(invoice, **data, user=request.user)
        return self._done(request, invoice, "payment_refunded", **data)
