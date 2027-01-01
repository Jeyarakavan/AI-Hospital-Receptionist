from django.utils import timezone
from django.utils.dateparse import parse_date
from django_filters import rest_framework as filters
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from accounts.models import DoctorProfile
from clinical.services import arrive
from core.exceptions import Conflict
from core.permissions import ADMIN, DOCTOR, NURSE, RECEPTION, roles
from core.services import audit, notify
from core.utils import text, validated
from patients.api import PatientBrief
from patients.models import Patient

from . import services
from .models import Appointment, Leave, Schedule


class AppointmentSerializer(serializers.ModelSerializer):
    patient = PatientBrief(read_only=True)
    patient_phone = serializers.CharField(source="patient.phone", read_only=True)
    doctor_name = serializers.CharField(source="doctor.user.display_name", read_only=True)
    department_name = serializers.CharField(source="doctor.department.name", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Appointment
        fields = ["id", "patient", "patient_phone", "doctor", "doctor_name", "department_name", "start", "end",
                  "reason", "status", "status_label", "booked_online", "cancel_reason"]


class AppointmentFilter(filters.FilterSet):
    date = filters.DateFilter(field_name="start", lookup_expr="date")

    class Meta:
        model = Appointment
        fields = ["doctor", "status", "patient"]


def read_day(request):
    day = parse_date(request.query_params.get("date", "") or "")
    if not day:
        raise ValidationError({"date": "Choose a date."})
    return day


def tell_patient(appointment, title):
    when = timezone.localtime(appointment.start).strftime("%A %d %B %Y at %H:%M")
    if appointment.patient.user:
        notify([appointment.patient.user], title, f"{appointment.doctor}, {when}", link="/portal/appointments", email=True)


class AppointmentViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [roles(RECEPTION, NURSE, DOCTOR, ADMIN, write=(RECEPTION, NURSE, DOCTOR))]
    queryset = Appointment.objects.select_related("patient__user", "doctor__user", "doctor__department")
    serializer_class = AppointmentSerializer
    filterset_class = AppointmentFilter
    search_fields = ["patient__full_name", "patient__phn", "patient__nic", "patient__nic_key"]

    @action(detail=False)
    def slots(self, request):
        doctor = DoctorProfile.objects.filter(pk=request.query_params.get("doctor") or 0).first()
        if not doctor:
            raise ValidationError({"doctor": "Choose a doctor."})
        return Response(services.slots_for(doctor, read_day(request)))

    def create(self, request):
        data = validated(
            request, patient=serializers.PrimaryKeyRelatedField(queryset=Patient.objects.all()),
            doctor=serializers.PrimaryKeyRelatedField(queryset=DoctorProfile.objects.all()),
            start=serializers.DateTimeField(), reason=text(),
        )
        appointment = services.book(**data, user=request.user)
        audit(request, "appointment_booked", appointment, appointment.patient)
        tell_patient(appointment, "Appointment booked")
        return Response(self.get_serializer(appointment).data, status=201)

    @action(detail=True, methods=["post"])
    def reschedule(self, request, pk=None):
        appointment = self.get_object()
        services.reschedule(appointment, validated(request, start=serializers.DateTimeField())["start"])
        audit(request, "appointment_moved", appointment, appointment.patient)
        tell_patient(appointment, "Appointment moved")
        return Response(self.get_serializer(appointment).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        appointment = self.get_object()
        services.cancel(appointment, validated(request, reason=text())["reason"])
        audit(request, "appointment_cancelled", appointment, appointment.patient, reason=appointment.cancel_reason)
        tell_patient(appointment, "Appointment cancelled")
        return Response(self.get_serializer(appointment).data)

    @action(detail=True, methods=["post"])
    def noshow(self, request, pk=None):
        appointment = self.get_object()
        if appointment.status != "booked" or appointment.start > timezone.now():
            raise Conflict("Use this only after the appointment time has passed.")
        appointment.status = "noshow"
        appointment.save(update_fields=["status", "updated_at"])
        audit(request, "appointment_noshow", appointment, appointment.patient)
        return Response(self.get_serializer(appointment).data)

    @action(detail=True, methods=["post"])
    def arrive(self, request, pk=None):
        appointment = self.get_object()
        visit = arrive(appointment, request.user)
        audit(request, "patient_arrived", visit, appointment.patient)
        return Response({"visit": visit.pk, "token": visit.token}, status=201)


class ScheduleSerializer(serializers.ModelSerializer):
    day_label = serializers.CharField(source="get_weekday_display", read_only=True)

    class Meta:
        model = Schedule
        fields = ["id", "doctor", "weekday", "day_label", "start_time", "end_time", "slot_minutes", "room"]

    def validate(self, attrs):
        current = {f: getattr(self.instance, f) for f in ("doctor", "weekday", "start_time", "end_time")} if self.instance else {}
        session = Schedule(**{**current, **attrs})
        session.pk = getattr(self.instance, "pk", None)
        if session.end_time <= session.start_time:
            raise ValidationError({"end_time": "The end must be after the start."})
        session.clean()
        return attrs


class LeaveSerializer(serializers.ModelSerializer):
    class Meta:
        model = Leave
        fields = ["id", "doctor", "start_date", "end_date", "reason"]

    def validate(self, attrs):
        if attrs["end_date"] < attrs["start_date"]:
            raise ValidationError({"end_date": "The last day must not be before the first day."})
        return attrs


class OwnDoctorMixin:
    """Administrators manage every doctor. A doctor manages only their own times."""

    permission_classes = [roles(ADMIN, DOCTOR, RECEPTION, NURSE, write=(ADMIN, DOCTOR))]
    filterset_fields = ["doctor"]
    pagination_class = None

    def _check(self, doctor):
        if self.request.user.role == DOCTOR and doctor.user_id != self.request.user.pk:
            raise PermissionDenied("You can change only your own times.")

    def perform_create(self, serializer):
        self._check(serializer.validated_data["doctor"])
        audit(self.request, "created", serializer.save())

    def perform_destroy(self, instance):
        self._check(instance.doctor)
        audit(self.request, "deleted", instance)
        instance.delete()


class ScheduleViewSet(OwnDoctorMixin, mixins.ListModelMixin, mixins.CreateModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    queryset = Schedule.objects.select_related("doctor")
    serializer_class = ScheduleSerializer


class LeaveViewSet(OwnDoctorMixin, mixins.ListModelMixin, mixins.CreateModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    queryset = Leave.objects.select_related("doctor")
    serializer_class = LeaveSerializer

    def create(self, request, *args, **kwargs):
        response = super().create(request, *args, **kwargs)
        row = response.data
        affected = Appointment.objects.filter(
            doctor_id=row["doctor"], status="booked", start__date__gte=row["start_date"], start__date__lte=row["end_date"]
        ).select_related("patient", "doctor__user", "doctor__department")
        response.data = {**row, "affected": AppointmentSerializer(affected, many=True).data}
        return response
