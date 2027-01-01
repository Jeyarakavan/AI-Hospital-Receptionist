from datetime import timedelta

from django.conf import settings
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from django_filters import rest_framework as filters
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from accounts.models import DoctorProfile, User
from appointments.api import read_day
from appointments.models import Appointment
from appointments.services import slots_for
from billing.models import Invoice, Payment
from clinical.models import Diagnosis, LabOrder, Prescription, Visit
from facility.models import Bed, Department
from inpatient.models import Admission, BedStay
from patients.models import Patient, PortalClaim
from patients.nic import key_of
from patients.phn import normalise
from pharmacy.models import Batch, Medicine

from .models import Announcement, AuditLog, HospitalSettings, Message, Notification
from .permissions import ADMIN, STAFF, IsReady, roles
from .services import audit
from .utils import text, validated


class SettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = HospitalSettings
        exclude = ["id"]


class AnnouncementSerializer(serializers.ModelSerializer):
    posted_by_name = serializers.CharField(source="posted_by.full_name", read_only=True)

    class Meta:
        model = Announcement
        fields = ["id", "title", "body", "audience", "posted_by_name", "created_at"]


# --- Public pages ---------------------------------------------------------------

@api_view(["GET"])
@permission_classes([AllowAny])
def public_hospital(request):
    doctors = DoctorProfile.objects.filter(user__is_active=True).select_related("user", "department")
    return Response({
        "hospital": {**SettingsSerializer(HospitalSettings.load()).data, "ai_enabled": settings.AI_ENABLED},
        "departments": [{"id": d.pk, "name": d.name, "description": d.description, "location": d.location, "is_emergency": d.is_emergency}
                        for d in Department.objects.filter(is_active=True)],
        "doctors": [{"id": d.pk, "name": d.user.display_name, "specialty": d.specialty, "department": d.department_id,
                     "department_name": d.department.name, "qualifications": d.qualifications, "languages": d.languages, "bio": d.bio,
                     "online": d.accepts_online_booking} for d in doctors],
        "announcements": AnnouncementSerializer(Announcement.objects.filter(audience="public")[:5], many=True).data,
    })


@api_view(["GET"])
@permission_classes([AllowAny])
def public_slots(request):
    doctor = DoctorProfile.objects.filter(pk=request.query_params.get("doctor") or 0, accepts_online_booking=True, user__is_active=True).first()
    if not doctor:
        raise ValidationError({"doctor": "Choose a doctor."})
    day, today = read_day(request), timezone.localdate()
    if not today <= day <= today + timedelta(days=HospitalSettings.load().booking_days_ahead):
        return Response([])
    return Response([s for s in slots_for(doctor, day) if s["available"]])


@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    HospitalSettings.objects.exists()
    return Response({"status": "ok"})


# --- Staff ----------------------------------------------------------------------

@api_view(["GET", "PATCH"])
@permission_classes([roles(*STAFF, write=(ADMIN,))])
def hospital_settings(request):
    row = HospitalSettings.load()
    if request.method == "PATCH":
        serializer = SettingsSerializer(row, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        audit(request, "settings_updated", row, fields=sorted(serializer.validated_data))
    return Response(SettingsSerializer(row).data)


def _low_stock():
    today = timezone.localdate()
    rows = Medicine.objects.filter(is_active=True).annotate(n=Sum("batches__quantity", filter=Q(batches__expires_on__gt=today)))
    return sum(1 for m in rows if (m.n or 0) <= m.reorder_level)


@api_view(["GET"])
@permission_classes([roles(*STAFF)])
def dashboard(request):
    """Work waiting for the signed-in role right now. Each tile links to its work list."""
    user, today = request.user, timezone.localdate()
    queue = Visit.objects.filter(status__in=("waiting", "triaged", "in_progress"))
    todays = Appointment.objects.filter(start__date=today)
    tile = lambda label, value, link, urgent=False: {"label": label, "value": value, "link": link, "urgent": bool(urgent and value)}  # noqa: E731
    if user.role == "receptionist":
        tiles = [tile("Still to arrive today", todays.filter(status="booked").count(), "/staff/appointments"),
                 tile("In the queue", queue.count(), "/staff/queue"),
                 tile("Portal accounts to check", PortalClaim.objects.filter(status="pending").count(), "/staff/portal-requests")]
    elif user.role == "nurse":
        tiles = [tile("Waiting for triage", queue.filter(status="waiting").count(), "/staff/queue"),
                 tile("Red triage, not yet seen", queue.filter(triage="red", status="triaged").count(), "/staff/queue", True),
                 tile("Waiting for a bed", Admission.objects.filter(status="requested").count(), "/staff/wards"),
                 tile("Ready to leave", Admission.objects.filter(status="ready").count(), "/staff/wards")]
    elif user.role == "doctor":
        mine = queue.filter(Q(doctor__user=user) | Q(doctor__isnull=True, department=user.doctor.department))
        tiles = [tile("Waiting for you", mine.filter(status="triaged").count(), "/staff/queue"),
                 tile("Red triage, not yet seen", mine.filter(triage="red", status="triaged").count(), "/staff/queue", True),
                 tile("Your appointments today", todays.filter(doctor__user=user, status__in=Appointment.ACTIVE).count(), "/staff/appointments"),
                 tile("Your ward patients", Admission.objects.filter(doctor__user=user, status__in=("admitted", "ready")).count(), "/staff/wards")]
    elif user.role == "lab":
        orders = LabOrder.objects
        tiles = [tile("Samples to take", orders.filter(status="ordered").count(), "/staff/lab"),
                 tile("Urgent and not released", orders.filter(urgent=True, status__in=("ordered", "collected", "resulted")).count(), "/staff/lab", True),
                 tile("To be tested", orders.filter(status="collected").count(), "/staff/lab"),
                 tile("Waiting for check", orders.filter(status="resulted").count(), "/staff/lab")]
    elif user.role == "pharmacist":
        soon = Batch.objects.filter(quantity__gt=0, expires_on__lte=today + timedelta(days=90)).count()
        tiles = [tile("Prescriptions waiting", Prescription.objects.filter(status__in=("active", "partial")).count(), "/staff/pharmacy"),
                 tile("Low or out of stock", _low_stock(), "/staff/stock", True),
                 tile("Batches expiring in 90 days", soon, "/staff/stock")]
    elif user.role == "cashier" and not HospitalSettings.load().billing_enabled:
        tiles = []
    elif user.role == "cashier":
        taken = Payment.objects.filter(created_at__date=today).aggregate(t=Sum("amount"))["t"] or 0
        tiles = [tile("Bills still open", Invoice.objects.filter(status="open").count(), "/staff/billing"),
                 tile("Taken today", taken, "/staff/billing")]
    else:
        beds = Bed.objects.filter(ward__is_active=True).count()
        tiles = [tile("Patients in the building", queue.count(), "/staff/reports"),
                 tile("Beds in use", f"{BedStay.objects.filter(end__isnull=True).count()} of {beds}", "/staff/wards"),
                 tile("Appointments today", todays.filter(status__in=Appointment.ACTIVE).count(), "/staff/reports"),
                 tile("Medicines low or out", _low_stock(), "/staff/stock", True)]
    return Response({"tiles": tiles, "announcements": AnnouncementSerializer(Announcement.objects.all()[:4], many=True).data})


@api_view(["GET"])
@permission_classes([roles(ADMIN)])
def reports(request):
    """Totals only. No patient can be identified from this page."""
    try:
        days = min(max(int(request.query_params.get("days", 30)), 1), 366)
    except ValueError:
        raise ValidationError({"days": "Enter a number."})
    since = timezone.localdate() - timedelta(days=days - 1)
    visits = Visit.objects.filter(queue_date__gte=since)
    seen = visits.filter(started_at__isnull=False).values_list("created_at", "started_at")
    waits = sorted((s - c).total_seconds() / 60 for c, s in seen)
    past = Appointment.objects.filter(start__date__gte=since, start__lt=timezone.now())
    ended = past.filter(status__in=("fulfilled", "noshow")).count()
    return Response({
        "since": since,
        "visits": visits.count(), "new_patients": Patient.objects.filter(created_at__date__gte=since).count(),
        "admissions": Admission.objects.filter(admitted_at__date__gte=since).count(),
        "median_wait": round(waits[len(waits) // 2]) if waits else None,
        "noshow_rate": round(100 * past.filter(status="noshow").count() / ended) if ended else None,
        "income": Payment.objects.filter(created_at__date__gte=since).aggregate(t=Sum("amount"))["t"] or 0,
        "by_day": list(visits.values("queue_date").annotate(n=Count("id")).order_by("queue_date")),
        "by_department": list(visits.values("department__name").annotate(n=Count("id")).order_by("-n")),
        "top_diagnoses": list(Diagnosis.objects.filter(recorded_at__date__gte=since).values("name").annotate(n=Count("id")).order_by("-n")[:8]),
        "income_by_day": list(Payment.objects.filter(created_at__date__gte=since).annotate(day=TruncDate("created_at"))
                              .values("day").annotate(total=Sum("amount")).order_by("day")),
    })


class AuditSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source="user.full_name", default="Not signed in")
    role = serializers.CharField(source="user.role", default="")
    patient_number = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = ["id", "created_at", "user_name", "role", "action", "object_type", "object_id", "patient_number", "detail", "ip_address"]

    def get_patient_number(self, row):
        return (row.patient.nic or row.patient.phn) if row.patient else ""


class AuditFilter(filters.FilterSet):
    number = filters.CharFilter(method="by_number")
    date = filters.DateFilter(field_name="created_at", lookup_expr="date")

    class Meta:
        model = AuditLog
        fields = ["user", "action"]

    def by_number(self, queryset, name, value):
        return queryset.filter(Q(patient__nic_key=key_of(value) or "-") | Q(patient__phn=normalise(value)))


class AuditViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [roles(ADMIN)]
    queryset = AuditLog.objects.select_related("user", "patient")
    serializer_class = AuditSerializer
    filterset_class = AuditFilter
    search_fields = ["user__full_name", "action"]


class AnnouncementViewSet(viewsets.ModelViewSet):
    permission_classes = [roles(*STAFF, write=(ADMIN,))]
    queryset = Announcement.objects.select_related("posted_by")
    serializer_class = AnnouncementSerializer

    def perform_create(self, serializer):
        audit(self.request, "announcement_posted", serializer.save(posted_by=self.request.user))


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "title", "body", "link", "urgent", "read_at", "created_at"]


class NotificationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsReady]
    serializer_class = NotificationSerializer

    def get_queryset(self):
        return self.request.user.notifications.all()

    @action(detail=False)
    def unread(self, request):
        messages = Message.objects.filter(recipient=request.user, read_at__isnull=True).count()
        return Response({"notifications": self.get_queryset().filter(read_at__isnull=True).count(), "messages": messages})

    @action(detail=False, methods=["post"])
    def read_all(self, request):
        self.get_queryset().filter(read_at__isnull=True).update(read_at=timezone.now())
        return Response(status=204)


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = ["id", "sender", "recipient", "body", "read_at", "created_at"]


class MessageViewSet(viewsets.GenericViewSet):
    """Staff to staff. Only the two people in a conversation can read it."""

    permission_classes = [roles(*STAFF)]

    def list(self, request):
        """One conversation with ?with=<user id>, or the list of colleagues without it."""
        me, other = request.user, request.query_params.get("with", "")
        if other.isdigit():
            thread = Message.objects.filter(Q(sender=me, recipient=other) | Q(sender=other, recipient=me))
            thread.filter(recipient=me, read_at__isnull=True).update(read_at=timezone.now())
            return Response(MessageSerializer(thread.order_by("-id")[:200][::-1], many=True).data)
        people = User.objects.exclude(role="patient").filter(is_active=True).exclude(pk=me.pk).annotate(
            unread=Count("sent_messages", filter=Q(sent_messages__recipient=me, sent_messages__read_at__isnull=True)))
        return Response([{"id": u.pk, "name": u.display_name, "role": u.get_role_display(), "unread": u.unread} for u in people])

    def create(self, request):
        people = User.objects.exclude(role="patient").filter(is_active=True).exclude(pk=request.user.pk)
        data = validated(request, recipient=serializers.PrimaryKeyRelatedField(queryset=people), body=text(max_length=4000))
        return Response(MessageSerializer(Message.objects.create(sender=request.user, **data)).data, status=201)
