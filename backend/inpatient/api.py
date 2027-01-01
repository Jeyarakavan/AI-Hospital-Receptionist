from django.db.models import Prefetch
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from clinical.models import PrescriptionItem, Visit
from core.permissions import ADMIN, CLINICAL, DOCTOR, NURSE, RECEPTION, roles
from core.services import audit
from core.utils import text, validated
from facility.models import Bed, Ward
from patients.api import PatientBrief

from . import services
from .models import Admission, BedStay, MedicineRound


class StaySerializer(serializers.ModelSerializer):
    bed_label = serializers.CharField(source="bed.__str__")

    class Meta:
        model = BedStay
        fields = ["id", "bed", "bed_label", "start", "end", "reason"]


class AdmissionSerializer(serializers.ModelSerializer):
    patient = PatientBrief(source="visit.patient", read_only=True)
    doctor_name = serializers.CharField(source="doctor.user.display_name", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    preferred_ward_name = serializers.CharField(source="preferred_ward.name", default="", read_only=True)
    stays = StaySerializer(many=True, read_only=True)

    class Meta:
        model = Admission
        fields = ["id", "visit", "patient", "doctor", "doctor_name", "reason", "preferred_ward", "preferred_ward_name",
                  "status", "status_label", "created_at", "admitted_at", "expected_discharge", "discharge_summary",
                  "discharge_advice", "discharge_outcome", "follow_up_on", "discharged_at", "stays"]


class RoundSerializer(serializers.ModelSerializer):
    recorded_by_name = serializers.CharField(source="recorded_by.display_name")
    status_label = serializers.CharField(source="get_status_display")

    class Meta:
        model = MedicineRound
        fields = ["id", "item", "status", "status_label", "reason", "recorded_by_name", "recorded_at"]


class AdmissionViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = Admission.objects.select_related("visit__patient", "doctor__user", "preferred_ward").prefetch_related("stays__bed__ward")
    serializer_class = AdmissionSerializer
    permission_classes = [roles(*CLINICAL)]
    filterset_fields = ["status"]

    def _done(self, request, admission, name, **detail):
        audit(request, name, admission, admission.visit.patient, **detail)
        return Response(self.get_serializer(self.get_queryset().get(pk=admission.pk)).data)

    @action(detail=False, permission_classes=[roles(*CLINICAL, RECEPTION, ADMIN)])
    def board(self, request):
        """Every ward and bed, with who is in it. Medical details are left out."""
        wards = Ward.objects.filter(is_active=True).prefetch_related(Prefetch("beds", Bed.objects.order_by("label")))
        rows = []
        for ward, beds in services.bed_board(wards):
            rows.append({"id": ward.pk, "name": ward.name, "kind": ward.get_kind_display(), "sex": ward.sex, "beds": [{
                "id": bed.pk, "label": bed.label, "status": "occupied" if stay else bed.status,
                "admission": stay.admission_id if stay else None, "visit": stay.admission.visit_id if stay else None,
                "admission_status": stay.admission.status if stay else None,
                "patient": PatientBrief(stay.admission.visit.patient).data if stay and request.user.role != ADMIN else None,
                "doctor_name": stay.admission.doctor.user.display_name if stay else "", "since": stay.start if stay else None,
                "expected_discharge": stay.admission.expected_discharge if stay else None,
            } for bed, stay in beds]})
        waiting = [] if request.user.role == ADMIN else AdmissionSerializer(self.get_queryset().filter(status="requested"), many=True).data
        for row in waiting:
            if request.user.role == RECEPTION:
                row["reason"] = ""
        return Response({"wards": rows, "waiting": waiting})

    @action(detail=True, methods=["post"])
    def assign_bed(self, request, pk=None):
        data = validated(request, bed=serializers.PrimaryKeyRelatedField(queryset=Bed.objects.all()), reason=text(required=False))
        admission = services.assign_bed(self.get_object(), data["bed"], request.user, data["reason"])
        return self._done(request, admission, "bed_assigned", bed=str(data["bed"]), reason=data["reason"])

    @action(detail=True, methods=["post"], permission_classes=[roles(DOCTOR)])
    def ready(self, request, pk=None):
        data = validated(
            request, summary=text(max_length=10000), advice=text(required=False, max_length=4000),
            outcome=serializers.ChoiceField([o for o in Visit.OUTCOME if o[0] not in ("home", "follow_up")]),
            follow_up_on=serializers.DateField(required=False, allow_null=True, default=None),
        )
        return self._done(request, services.mark_ready(self.get_object(), **data, user=request.user), "discharge_summary_signed")

    @action(detail=True, methods=["post"])
    def discharge(self, request, pk=None):
        admission = services.discharge(self.get_object(), request.user, bool(request.data.get("confirm")))
        return self._done(request, admission, "discharged")

    @action(detail=True, methods=["post"], permission_classes=[roles(DOCTOR)])
    def cancel(self, request, pk=None):
        admission, reason = self.get_object(), validated(request, reason=text())["reason"]
        services.cancel_admission(admission, reason)
        return self._done(request, admission, "admission_cancelled", reason=reason)

    @action(detail=True, methods=["get", "post"])
    def rounds(self, request, pk=None):
        """Medicine chart for a ward stay. Only nurses record doses."""
        admission = self.get_object()
        items = PrescriptionItem.objects.filter(prescription__visit=admission.visit, prescription__for_ward=True)
        if request.method == "POST":
            if request.user.role != NURSE:
                self.permission_denied(request, "Only nurses record doses.")
            data = validated(
                request, item=serializers.PrimaryKeyRelatedField(queryset=items),
                status=serializers.ChoiceField(MedicineRound.STATUS), reason=text(required=False), number=text(max_length=20),
            )
            row = services.record_round(**data, user=request.user)
            audit(request, f"dose_{row.status}", row, admission.visit.patient, medicine=str(row.item.medicine), reason=row.reason)
            return Response(RoundSerializer(row).data, status=201)
        rows = MedicineRound.objects.filter(item__in=items).select_related("recorded_by")
        return Response(RoundSerializer(rows, many=True).data)


class BedStatusViewSet(viewsets.GenericViewSet):
    """Ward staff say when a bed is clean. Set-up of beds is in the facility list."""

    queryset = Bed.objects.select_related("ward")
    permission_classes = [roles(NURSE, ADMIN)]

    @action(detail=True, methods=["post"])
    def status(self, request, pk=None):
        bed = self.get_object()
        if bed.stays.filter(end__isnull=True).exists():
            raise ValidationError("A patient is in this bed.")
        bed.status = validated(request, status=serializers.ChoiceField(Bed.STATUS))["status"]
        bed.save(update_fields=["status"])
        audit(request, "bed_status", bed, status=bed.status)
        return Response({"id": bed.pk, "status": bed.status})
