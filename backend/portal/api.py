"""The patient's own view. Every query starts from the signed-in patient, so no id from
the browser can reach another person's record."""
from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.response import Response

from accounts.models import DoctorProfile
from appointments import services as booking
from appointments.models import Appointment
from billing.api import LineSerializer, PaymentSerializer
from billing.models import Invoice
from clinical.api import DiagnosisSerializer, LabResultSerializer
from clinical.models import LabOrder, PrescriptionItem
from core.exceptions import Conflict
from core.models import HospitalSettings
from core.permissions import PATIENT, roles
from core.services import audit
from core.utils import text, validated
from patients.api import AllergySerializer, ConditionSerializer

portal = permission_classes([roles(PATIENT)])


def me(request):
    patient = getattr(request.user, "patient", None)
    if not patient:
        raise PermissionDenied("Visit reception with your ID to finish setting up your account.")
    return patient


def checked(request):
    """Health information opens only after staff have seen the patient's card. Anyone can type a NIC number."""
    patient = me(request)
    if not patient.id_checked_at:
        raise PermissionDenied("Show your NIC card at reception once. After that you can read your health record here.")
    return patient


class OwnAppointment(serializers.ModelSerializer):
    doctor_name = serializers.CharField(source="doctor.user.display_name")
    specialty = serializers.CharField(source="doctor.specialty")
    department_name = serializers.CharField(source="doctor.department.name")
    location = serializers.CharField(source="doctor.department.location")
    status_label = serializers.CharField(source="get_status_display")
    can_change = serializers.SerializerMethodField()

    class Meta:
        model = Appointment
        fields = ["id", "doctor", "doctor_name", "specialty", "department_name", "location", "start", "end", "reason",
                  "status", "status_label", "can_change"]

    def get_can_change(self, obj):
        cutoff = timedelta(hours=HospitalSettings.load().cancel_cutoff_hours)
        return obj.status == "booked" and obj.start - cutoff > timezone.now()


def own_appointments(patient):
    rows = patient.appointments.select_related("doctor__user", "doctor__department")
    return rows if patient.id_checked_at else rows.filter(booked_online=True)


@api_view(["GET"])
@portal
def overview(request):
    patient, now = me(request), timezone.now()
    upcoming = own_appointments(patient).filter(status="booked", start__gte=now)
    visits = patient.visits.all() if patient.id_checked_at else patient.visits.none()
    visit = visits.filter(status__in=("waiting", "triaged", "in_progress", "admitted")).select_related("department").first()
    invoices = [i for i in Invoice.objects.filter(visit__in=visits).exclude(status="void") if i.balance > 0]
    ahead = None
    if visit and visit.status in ("waiting", "triaged"):
        ahead = type(visit).objects.filter(
            department=visit.department, status__in=("waiting", "triaged"), created_at__lt=visit.created_at
        ).count()
    return Response({
        "name": patient.full_name, "nic": patient.nic, "phn": patient.phn, "id_checked": bool(patient.id_checked_at),
        "next_appointment": OwnAppointment(upcoming.first()).data if upcoming else None,
        "current_visit": {"token": visit.token, "status": visit.status, "status_label": visit.get_status_display(),
                          "department": visit.department.name, "ahead": ahead} if visit else None,
        "recent_results": LabOrder.objects.filter(visit__in=visits, status="verified", verified_at__gte=now - timedelta(days=30)).count(),
        "to_pay": sum((i.balance for i in invoices), 0),
    })


@api_view(["GET", "POST"])
@portal
def appointments(request):
    patient = me(request)
    if request.method == "GET":
        return Response(OwnAppointment(own_appointments(patient).order_by("-start")[:100], many=True).data)
    data = validated(
        request, doctor=serializers.PrimaryKeyRelatedField(queryset=DoctorProfile.objects.filter(accepts_online_booking=True, user__is_active=True)),
        start=serializers.DateTimeField(), reason=text(),
    )
    appointment = booking.book_online(patient=patient, user=request.user, **data)
    audit(request, "appointment_booked_online", appointment, patient)
    return Response(OwnAppointment(appointment).data, status=201)


def _changeable(request, pk):
    appointment = get_object_or_404(own_appointments(me(request)), pk=pk)
    if not OwnAppointment().get_can_change(appointment):
        raise Conflict("It is too late to change this online. Call the hospital.")
    return appointment


@api_view(["POST"])
@portal
def cancel_appointment(request, pk):
    appointment = booking.cancel(_changeable(request, pk), "Cancelled by the patient online")
    audit(request, "appointment_cancelled_online", appointment, appointment.patient)
    return Response(OwnAppointment(appointment).data)


@api_view(["POST"])
@portal
def move_appointment(request, pk):
    start = validated(request, start=serializers.DateTimeField())["start"]
    appointment = booking.reschedule(_changeable(request, pk), start)
    audit(request, "appointment_moved_online", appointment, appointment.patient)
    return Response(OwnAppointment(appointment).data)


@api_view(["GET"])
@portal
def results(request):
    """Only results the laboratory has checked and released."""
    orders = LabOrder.objects.filter(visit__patient=checked(request), status="verified").order_by("-verified_at")
    return Response([{
        "id": o.pk, "test": o.test.name, "category": o.test.category, "released_at": o.verified_at,
        "ordered_by": o.ordered_by.display_name, "comment": o.comment, "results": LabResultSerializer(o.results.all(), many=True).data,
    } for o in orders.select_related("test", "ordered_by").prefetch_related("results__parameter")])


@api_view(["GET"])
@portal
def medicines(request):
    items = PrescriptionItem.objects.filter(prescription__visit__patient=checked(request), prescription__for_ward=False).exclude(
        prescription__status="cancelled").select_related("medicine", "prescription__prescriber").order_by("-prescription__created_at")
    now = timezone.now()
    return Response([{
        "id": i.pk, "name": str(i.medicine), "dose": i.dose, "route": i.get_route_display(), "frequency": i.get_frequency_display(),
        "days": i.days, "instructions": i.instructions, "prescribed_at": i.prescription.created_at,
        "prescriber": i.prescription.prescriber.display_name, "collected": i.quantity_dispensed >= i.quantity,
        "current": not i.stopped_at and i.prescription.created_at + timedelta(days=i.days) > now, "stopped": bool(i.stopped_at),
    } for i in items])


@api_view(["GET"])
@portal
def record(request):
    patient = checked(request)
    audit(request, "own_record_opened", patient, patient)
    visits = patient.visits.filter(status="finished").select_related("department", "doctor__user").prefetch_related("diagnoses")
    return Response({
        "nic": patient.nic, "phn": patient.phn, "blood_group": patient.blood_group, "allergy_status": patient.allergy_status,
        "allergies": AllergySerializer(patient.allergies.filter(is_active=True), many=True).data,
        "conditions": ConditionSerializer(patient.conditions.filter(is_active=True), many=True).data,
        "visits": [{
            "id": v.pk, "date": v.created_at, "kind": v.get_kind_display(), "department": v.department.name,
            "doctor": v.doctor.user.display_name if v.doctor else "", "reason": v.complaint, "advice": v.advice,
            "follow_up_on": v.follow_up_on, "diagnoses": DiagnosisSerializer(v.diagnoses.all(), many=True).data,
        } for v in visits],
    })


@api_view(["GET"])
@portal
def bills(request):
    invoices = Invoice.objects.filter(visit__patient=checked(request)).exclude(status="void").select_related("visit__department")
    return Response([{
        "id": i.pk, "number": i.number, "date": i.created_at, "department": i.visit.department.name, "status": i.status,
        "total": i.total, "paid": i.paid, "balance": i.balance,
        "lines": LineSerializer(i.lines.filter(voided_at__isnull=True), many=True).data,
        "payments": PaymentSerializer(i.payments.all(), many=True).data,
    } for i in invoices])


CONTACT = ["phone", "address", "emergency_contact_name", "emergency_contact_relation", "emergency_contact_phone"]


@api_view(["GET", "PATCH"])
@portal
def details(request):
    """Patients keep their contact details current. Name, birth date and ID need reception."""
    patient = me(request)
    if request.method == "PATCH":
        data = validated(request, **{f: text(required=False, max_length=patient._meta.get_field(f).max_length) for f in CONTACT})
        if not data["phone"].strip():
            raise ValidationError({"phone": "We need a phone number to reach you."})
        for field, value in data.items():
            setattr(patient, field, value)
        patient.save()
        audit(request, "own_details_updated", patient, patient)
    return Response({**{f: getattr(patient, f) for f in CONTACT}, "full_name": patient.full_name, "phn": patient.phn,
                     "date_of_birth": patient.date_of_birth, "email": request.user.email, "nic": patient.nic})
