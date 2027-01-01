from django.db.models import Case, IntegerField, Value, When
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from accounts.models import DoctorProfile
from core.exceptions import Conflict
from core.permissions import ADMIN, CLINICAL, DOCTOR, LAB, NURSE, PHARMACY, RECEPTION, STAFF, roles
from core.services import audit
from core.utils import text, validated
from facility.api import SetupViewSet
from facility.models import Department, Ward
from patients.api import AllergySerializer, ConditionSerializer, PatientBrief, PatientSerializer
from patients.models import Patient
from pharmacy.models import Medicine

from . import services
from .models import Diagnosis, LabOrder, LabParameter, LabResult, LabTest, Note, Prescription, PrescriptionItem, Visit, Vitals

name_of = lambda field: serializers.CharField(source=f"{field}.display_name", read_only=True, default="")  # noqa: E731


class DiagnosisSerializer(serializers.ModelSerializer):
    class Meta:
        model = Diagnosis
        fields = ["id", "name", "icd10", "is_primary", "certainty", "recorded_at"]


class VisitSummary(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name")
    doctor_name = serializers.CharField(source="doctor.user.display_name", default="")
    status_label = serializers.CharField(source="get_status_display")
    kind_label = serializers.CharField(source="get_kind_display")
    outcome_label = serializers.CharField(source="get_outcome_display")
    diagnoses = DiagnosisSerializer(many=True)

    class Meta:
        model = Visit
        fields = ["id", "kind", "kind_label", "status", "status_label", "complaint", "department_name", "doctor_name",
                  "created_at", "finished_at", "outcome", "outcome_label", "diagnoses"]


class QueueSerializer(serializers.ModelSerializer):
    patient = PatientBrief()
    department_name = serializers.CharField(source="department.name")
    doctor_name = serializers.CharField(source="doctor.user.display_name", default="")
    status_label = serializers.CharField(source="get_status_display")
    appointment_time = serializers.DateTimeField(source="appointment.start", default=None)

    class Meta:
        model = Visit
        fields = ["id", "token", "patient", "department", "department_name", "doctor", "doctor_name", "kind", "status",
                  "status_label", "triage", "complaint", "appointment_time", "created_at", "triaged_at", "started_at"]


class VitalsSerializer(serializers.ModelSerializer):
    recorded_by_name = name_of("recorded_by")
    consciousness_label = serializers.CharField(source="get_consciousness_display", read_only=True)

    class Meta:
        model = Vitals
        exclude = ["visit", "recorded_by"]
        read_only_fields = ["news2_score", "news2_risk"]


class NoteSerializer(serializers.ModelSerializer):
    author_name = name_of("author")
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    struck_by_name = name_of("struck_by")

    class Meta:
        model = Note
        fields = ["id", "kind", "kind_label", "subjective", "objective", "assessment", "plan", "author_name",
                  "signed_at", "struck_reason", "struck_by_name", "struck_at"]
        read_only_fields = ["signed_at", "struck_reason", "struck_at"]

    def validate(self, attrs):
        if not any(attrs.get(f, "").strip() for f in ("subjective", "objective", "assessment", "plan")):
            raise ValidationError("Write something before you sign the note.")
        return attrs


class LabParameterSerializer(serializers.ModelSerializer):
    class Meta:
        model = LabParameter
        exclude = ["test"]


class LabTestSerializer(serializers.ModelSerializer):
    parameters = LabParameterSerializer(many=True)

    class Meta:
        model = LabTest
        fields = ["id", "name", "category", "specimen", "price", "is_active", "parameters"]

    def validate_parameters(self, value):
        if not value:
            raise ValidationError("Add at least one result field.")
        return value

    def create(self, validated_data):
        parameters = validated_data.pop("parameters")
        test = LabTest.objects.create(**validated_data)
        LabParameter.objects.bulk_create([LabParameter(test=test, **p) for p in parameters])
        return test

    def update(self, instance, validated_data):
        if "parameters" in validated_data:
            raise ValidationError({"parameters": "Create a new test to change its result fields, so old reports stay correct."})
        return super().update(instance, validated_data)


class LabTestViewSet(SetupViewSet):
    queryset = LabTest.objects.prefetch_related("parameters")
    serializer_class = LabTestSerializer
    filterset_fields = ["is_active", "category"]
    permission_classes = [roles(*STAFF, write=(ADMIN, LAB))]


class LabResultSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="parameter.name")
    flag_label = serializers.CharField(source="get_flag_display")

    class Meta:
        model = LabResult
        fields = ["id", "parameter", "name", "value", "unit", "low", "high", "flag", "flag_label"]


class LabOrderSerializer(serializers.ModelSerializer):
    patient = PatientBrief(source="visit.patient", read_only=True)
    test = LabTestSerializer(read_only=True)
    results = LabResultSerializer(many=True, read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    ordered_by_name = name_of("ordered_by")
    resulted_by_name = name_of("resulted_by")
    verified_by_name = name_of("verified_by")

    class Meta:
        model = LabOrder
        fields = ["id", "visit", "patient", "test", "urgent", "clinical_note", "status", "status_label", "created_at",
                  "ordered_by_name", "collected_at", "rejected_reason", "resulted_by_name", "resulted_at",
                  "verified_by_name", "verified_at", "comment", "cancel_reason", "results"]

    def to_representation(self, obj):
        data = super().to_representation(obj)
        request = self.context.get("request")
        if obj.status != "verified" and not (request and request.user.role == LAB):
            data["results"], data["comment"] = [], ""  # Unchecked results stay inside the lab.
        return data


class PrescriptionItemSerializer(serializers.ModelSerializer):
    medicine_name = serializers.CharField(source="medicine.__str__", read_only=True)
    high_alert = serializers.BooleanField(source="medicine.high_alert", read_only=True)
    route_label = serializers.CharField(source="get_route_display", read_only=True)
    frequency_label = serializers.CharField(source="get_frequency_display", read_only=True)
    medicine = serializers.PrimaryKeyRelatedField(queryset=Medicine.objects.filter(is_active=True))

    class Meta:
        model = PrescriptionItem
        fields = ["id", "medicine", "medicine_name", "high_alert", "dose", "route", "route_label", "frequency",
                  "frequency_label", "days", "quantity", "quantity_dispensed", "instructions", "stopped_at", "stop_reason"]
        read_only_fields = ["quantity_dispensed", "stopped_at", "stop_reason"]


class PrescriptionSerializer(serializers.ModelSerializer):
    items = PrescriptionItemSerializer(many=True)
    patient = PatientBrief(source="visit.patient", read_only=True)
    prescriber_name = name_of("prescriber")
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Prescription
        fields = ["id", "visit", "patient", "prescriber_name", "for_ward", "is_discharge", "status", "status_label",
                  "notes", "override_reason", "override_warnings", "cancel_reason", "created_at", "items"]
        read_only_fields = ["visit", "status", "override_warnings", "cancel_reason"]

    def validate_items(self, value):
        if not value:
            raise ValidationError("Add at least one medicine.")
        return value


def admission_data(visit):
    from inpatient.api import AdmissionSerializer

    admission = getattr(visit, "admission", None)
    return AdmissionSerializer(admission).data if admission else None


class VisitDetail(QueueSerializer):
    patient = PatientSerializer()
    triage_label = serializers.CharField(source="get_triage_display")
    triaged_by_name = name_of("triaged_by")
    outcome_label = serializers.CharField(source="get_outcome_display")
    allergies = serializers.SerializerMethodField()
    conditions = serializers.SerializerMethodField()
    vitals = VitalsSerializer(many=True)
    notes = NoteSerializer(many=True)
    diagnoses = DiagnosisSerializer(many=True)
    lab_orders = LabOrderSerializer(many=True)
    prescriptions = PrescriptionSerializer(many=True)
    admission = serializers.SerializerMethodField()

    class Meta(QueueSerializer.Meta):
        fields = QueueSerializer.Meta.fields + [
            "triage_label", "triage_note", "triaged_by_name", "finished_at", "outcome", "outcome_label", "advice",
            "follow_up_on", "allergies", "conditions", "vitals", "notes", "diagnoses", "lab_orders", "prescriptions", "admission"]

    def get_allergies(self, obj):
        return AllergySerializer(obj.patient.allergies.filter(is_active=True), many=True).data

    def get_conditions(self, obj):
        return ConditionSerializer(obj.patient.conditions.filter(is_active=True), many=True).data

    def get_admission(self, obj):
        return admission_data(obj)


DOCTORS = roles(DOCTOR)
TREATING = roles(*CLINICAL)


class VisitViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = Visit.objects.select_related("patient", "department", "doctor__user", "appointment")
    serializer_class = QueueSerializer
    permission_classes = [roles(RECEPTION, NURSE, DOCTOR)]
    filterset_fields = ["department", "doctor", "status", "kind", "patient"]
    search_fields = ["patient__full_name", "patient__phn", "patient__nic", "patient__nic_key"]

    def get_permissions(self):
        if self.action == "retrieve":
            return [TREATING()]
        return super().get_permissions()

    def _detail(self, visit, status=200):
        fresh = self.queryset.get(pk=visit.pk)
        return Response(VisitDetail(fresh, context=self.get_serializer_context()).data, status=status)

    def retrieve(self, request, pk=None):
        visit = self.get_object()
        audit(request, "visit_opened", visit, visit.patient)
        return self._detail(visit)

    @action(detail=False)
    def queue(self, request):
        """Everyone still in the building: red triage first, then yellow, then by arrival."""
        order = Case(When(triage="red", then=Value(0)), When(triage="yellow", then=Value(1)), default=Value(2), output_field=IntegerField())
        rows = self.filter_queryset(self.get_queryset()).filter(status__in=("waiting", "triaged", "in_progress")).order_by(order, "created_at")
        return Response(QueueSerializer(rows, many=True).data)

    def create(self, request):
        """Walk-in or emergency arrival without an appointment."""
        data = validated(
            request, patient=serializers.PrimaryKeyRelatedField(queryset=Patient.objects.all()),
            department=serializers.PrimaryKeyRelatedField(queryset=Department.objects.filter(is_active=True)),
            doctor=serializers.PrimaryKeyRelatedField(queryset=DoctorProfile.objects.filter(user__is_active=True), required=False, allow_null=True),
            complaint=text(), kind=serializers.ChoiceField(["outpatient", "emergency"], default="outpatient"),
        )
        visit = services.open_visit(**data, user=request.user)
        audit(request, "visit_opened_walk_in", visit, visit.patient)
        return Response(QueueSerializer(visit).data, status=201)

    def _vitals(self, data):
        serializer = VitalsSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data

    @action(detail=True, methods=["post"], permission_classes=[TREATING])
    def triage(self, request, pk=None):
        visit = self.get_object()
        data = validated(request, category=serializers.ChoiceField(Visit.TRIAGE), note=text(required=False))
        vitals = request.data.get("vitals")
        services.triage(visit, category=data["category"], note=data["note"],
                        vitals_data=self._vitals(vitals) if vitals else None, user=request.user)
        audit(request, "triaged", visit, visit.patient, category=data["category"])
        return self._detail(visit)

    @action(detail=True, methods=["post"], permission_classes=[TREATING])
    def vitals(self, request, pk=None):
        visit = self.get_object()
        row = services.record_vitals(visit, self._vitals(request.data), request.user)
        audit(request, "vitals_recorded", row, visit.patient)
        return self._detail(visit, 201)

    @action(detail=True, methods=["post"], permission_classes=[DOCTORS])
    def start(self, request, pk=None):
        take_over = bool(request.data.get("take_over"))
        visit = services.start_consultation(self.get_object(), request.user.doctor, take_over)
        audit(request, "consultation_started", visit, visit.patient, take_over=take_over)
        return self._detail(visit)

    @action(detail=True, methods=["post"], permission_classes=[TREATING])
    def notes(self, request, pk=None):
        visit = self.get_object()
        serializer = NoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        kind = serializer.validated_data["kind"]
        if (kind == "nursing") != (request.user.role == NURSE) and kind != "addendum":
            raise PermissionDenied("Nurses write nursing notes. Doctors write consultation and ward round notes.")
        if kind == "consultation":
            services.require_open(visit, "in_progress", "admitted")
        elif kind != "addendum":
            services.require_open(visit)
        note = serializer.save(visit=visit, author=request.user)
        audit(request, "note_signed", note, visit.patient, kind=kind)
        return self._detail(visit, 201)

    @action(detail=True, methods=["post"], permission_classes=[TREATING])
    def strike_note(self, request, pk=None):
        visit = self.get_object()
        data = validated(request, note=serializers.PrimaryKeyRelatedField(queryset=visit.notes.filter(struck_at__isnull=True)), reason=text())
        note = data["note"]
        if note.author_id != request.user.pk:
            raise PermissionDenied("Only the author can strike out a note. Add an addendum instead.")
        note.struck_reason, note.struck_by, note.struck_at = data["reason"], request.user, timezone.now()
        note.save(update_fields=["struck_reason", "struck_by", "struck_at"])
        audit(request, "note_struck_out", note, visit.patient, reason=data["reason"])
        return self._detail(visit)

    @action(detail=True, methods=["post"], permission_classes=[DOCTORS])
    def diagnoses(self, request, pk=None):
        visit = self.get_object()
        serializer = DiagnosisSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        row = services.add_diagnosis(visit, serializer.validated_data, request.user)
        audit(request, "diagnosis_added", row, visit.patient, name=row.name)
        return self._detail(visit, 201)

    @action(detail=True, methods=["post"], permission_classes=[DOCTORS])
    def order_tests(self, request, pk=None):
        visit = self.get_object()
        data = validated(
            request, tests=serializers.PrimaryKeyRelatedField(queryset=LabTest.objects.filter(is_active=True), many=True, allow_empty=False),
            urgent=serializers.BooleanField(default=False), clinical_note=text(required=False),
        )
        orders = services.order_tests(visit, **data, user=request.user)
        audit(request, "tests_ordered", visit, visit.patient, tests=[o.test.name for o in orders])
        return self._detail(visit, 201)

    @action(detail=True, methods=["post"], permission_classes=[DOCTORS])
    def prescribe(self, request, pk=None):
        visit = self.get_object()
        serializer = PrescriptionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        row = services.prescribe(visit, **serializer.validated_data, user=request.user)
        audit(request, "prescribed", row, visit.patient, overridden=row.override_warnings, reason=row.override_reason)
        return self._detail(visit, 201)

    @action(detail=True, methods=["post"], permission_classes=[DOCTORS])
    def admit(self, request, pk=None):
        from inpatient.services import request_admission

        visit = self.get_object()
        data = validated(
            request, reason=text(), expected_discharge=serializers.DateField(required=False, allow_null=True),
            preferred_ward=serializers.PrimaryKeyRelatedField(queryset=Ward.objects.filter(is_active=True), required=False, allow_null=True),
        )
        row = request_admission(visit, doctor=request.user.doctor, user=request.user, **data)
        audit(request, "admission_requested", row, visit.patient)
        return self._detail(visit, 201)

    @action(detail=True, methods=["post"], permission_classes=[DOCTORS])
    def finish(self, request, pk=None):
        visit = self.get_object()
        if hasattr(visit, "admission") and visit.admission.status == "requested":
            raise Conflict("This patient is waiting for a bed. Cancel the admission first.")
        data = validated(
            request, outcome=serializers.ChoiceField(Visit.OUTCOME), advice=text(required=False, max_length=4000),
            follow_up_on=serializers.DateField(required=False, allow_null=True, default=None),
        )
        services.finish(visit, **data)
        audit(request, "visit_finished", visit, visit.patient, outcome=data["outcome"])
        return self._detail(visit)

    @action(detail=True, methods=["post"])
    def left(self, request, pk=None):
        visit = self.get_object()
        services.leave_unseen(visit)
        audit(request, "left_unseen", visit, visit.patient)
        return Response(status=204)


class LabOrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = LabOrder.objects.select_related(
        "visit__patient__user", "test", "ordered_by", "resulted_by", "verified_by"
    ).prefetch_related("results__parameter", "test__parameters")
    serializer_class = LabOrderSerializer
    permission_classes = [roles(LAB, DOCTOR, NURSE, write=(LAB,))]
    filterset_fields = ["status", "test__category", "visit"]
    search_fields = ["visit__patient__full_name", "visit__patient__phn", "visit__patient__nic", "visit__patient__nic_key"]

    def _done(self, request, order, name, **detail):
        audit(request, name, order, order.visit.patient, **detail)
        return Response(self.get_serializer(self.get_queryset().get(pk=order.pk)).data)

    @action(detail=True, methods=["post"], permission_classes=[roles(LAB, NURSE)])
    def collect(self, request, pk=None):
        return self._done(request, services.collect_sample(self.get_object(), request.user), "sample_collected")

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        reason = validated(request, reason=text())["reason"]
        return self._done(request, services.reject_sample(self.get_object(), reason), "sample_rejected", reason=reason)

    @action(detail=True, methods=["post"])
    def results(self, request, pk=None):
        data = validated(request, values=serializers.DictField(child=serializers.CharField(allow_blank=True)), comment=text(required=False, max_length=2000))
        values = {int(k): v for k, v in data["values"].items() if k.isdigit()}
        return self._done(request, services.enter_results(self.get_object(), values, data["comment"], request.user), "results_entered")

    @action(detail=True, methods=["post"])
    def verify(self, request, pk=None):
        return self._done(request, services.verify_results(self.get_object(), request.user), "results_released")

    @action(detail=True, methods=["post"], permission_classes=[roles(LAB, DOCTOR)])
    def cancel(self, request, pk=None):
        reason = validated(request, reason=text())["reason"]
        return self._done(request, services.cancel_order(self.get_object(), request.user, reason), "test_cancelled", reason=reason)


class PrescriptionViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = Prescription.objects.select_related("visit__patient", "prescriber").prefetch_related("items__medicine")
    serializer_class = PrescriptionSerializer
    permission_classes = [roles(PHARMACY, DOCTOR, NURSE, write=(DOCTOR,))]
    filterset_fields = ["status", "visit", "for_ward"]
    search_fields = ["visit__patient__full_name", "visit__patient__phn", "visit__patient__nic", "visit__patient__nic_key"]

    @action(detail=False)
    def waiting(self, request):
        rows = self.filter_queryset(self.get_queryset()).filter(status__in=("active", "partial")).order_by("created_at")
        return Response(self.get_serializer(rows, many=True).data)

    @action(detail=True, methods=["post"], permission_classes=[roles(PHARMACY)])
    def dispense(self, request, pk=None):
        from pharmacy.services import dispense

        prescription = self.get_object()
        data = validated(request, quantities=serializers.DictField(child=serializers.IntegerField(min_value=0)))
        dispense(prescription, {int(k): v for k, v in data["quantities"].items() if k.isdigit()}, request.user)
        audit(request, "medicine_dispensed", prescription, prescription.visit.patient, quantities=data["quantities"])
        return Response(self.get_serializer(self.get_queryset().get(pk=prescription.pk)).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        prescription, reason = self.get_object(), validated(request, reason=text())["reason"]
        services.cancel_prescription(prescription, reason)
        audit(request, "prescription_cancelled", prescription, prescription.visit.patient, reason=reason)
        return Response(self.get_serializer(prescription).data)

    @action(detail=True, methods=["post"])
    def stop_item(self, request, pk=None):
        prescription = self.get_object()
        data = validated(request, item=serializers.PrimaryKeyRelatedField(queryset=prescription.items.all()), reason=text())
        services.stop_item(data["item"], request.user, data["reason"])
        audit(request, "medicine_stopped", data["item"], prescription.visit.patient, reason=data["reason"])
        return Response(self.get_serializer(self.get_queryset().get(pk=prescription.pk)).data)
