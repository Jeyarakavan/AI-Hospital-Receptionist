from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.contrib.sessions.models import Session
from django.db.models import Q
from django.utils import timezone
from django.utils.crypto import get_random_string
from django.utils.decorators import method_decorator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle

from core.exceptions import Conflict
from core.permissions import ADMIN, DOCTOR, NURSE, RECEPTION, STAFF, roles
from core.services import audit, send_email
from core.utils import text, validated
from facility.models import Department
from patients import nic as nic_number
from patients.models import Patient, PortalClaim

from .models import DoctorProfile, User


class AuthThrottle(SimpleRateThrottle):
    scope = "auth"
    rate = "30/min"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


def session_payload(user):
    if not user.is_authenticated:
        return {"user": None}
    doctor = getattr(user, "doctor", None) if user.role == "doctor" else None
    patient = getattr(user, "patient", None) if user.role == "patient" else None
    return {"user": {
        "id": user.pk, "email": user.email, "full_name": user.full_name, "display_name": user.display_name,
        "phone": user.phone, "role": user.role, "role_label": user.get_role_display(),
        "must_change_password": user.must_change_password,
        "doctor_id": doctor.pk if doctor else None,
        "department_id": doctor.department_id if doctor else None,
        "patient_id": patient.pk if patient else None,
        "portal_pending": user.role == "patient" and patient is None,
    }}


def end_sessions(user):
    """Sign the user out on every device."""
    for session in Session.objects.filter(expire_date__gt=timezone.now()):
        if session.get_decoded().get("_auth_user_id") == str(user.pk):
            session.delete()


# DRF skips CSRF checks for visitors who are not signed in, so they are added back here.
@method_decorator(csrf_protect, name="dispatch")
class AuthViewSet(viewsets.ViewSet):
    permission_classes = [AllowAny]
    throttle_classes = [AuthThrottle]

    def get_throttles(self):
        return [] if self.action == "session" else super().get_throttles()

    @method_decorator(ensure_csrf_cookie)
    @action(detail=False)
    def session(self, request):
        return Response(session_payload(request.user))

    @action(detail=False, methods=["post"])
    def login(self, request):
        data = validated(request, email=serializers.EmailField(), password=serializers.CharField(trim_whitespace=False))
        bad = Response({"detail": "The email or password is not correct."}, status=400)
        account = User.objects.select_for_update().filter(email__iexact=data["email"]).first()
        if account and account.is_locked:
            return Response({"detail": "Too many attempts. Wait 15 minutes, or reset your password."}, status=429)
        user = authenticate(request, username=account.email if account else data["email"], password=data["password"])
        if user is None:
            # Returned, not raised: an exception would roll back the failed-attempt count.
            if account:
                account.failed_logins += 1
                if account.failed_logins >= settings.MAX_FAILED_LOGINS:
                    account.failed_logins = 0
                    account.locked_until = timezone.now() + timedelta(minutes=settings.LOCKOUT_MINUTES)
                    audit(request, "account_locked", account)
                account.save(update_fields=["failed_logins", "locked_until"])
            return bad
        if user.failed_logins or user.locked_until:
            user.failed_logins, user.locked_until = 0, None
            user.save(update_fields=["failed_logins", "locked_until"])
        login(request, user)
        audit(request, "signed_in", user)
        return Response(session_payload(user))

    @action(detail=False, methods=["post"])
    def logout(self, request):
        logout(request)
        return Response(status=204)

    @action(detail=False, methods=["post"])
    def signup(self, request):
        """Patients only. Staff accounts are created by an administrator."""
        data = validated(
            request, email=serializers.EmailField(), password=serializers.CharField(trim_whitespace=False),
            full_name=text(max_length=150), phone=text(max_length=20),
            date_of_birth=serializers.DateField(), sex=serializers.ChoiceField(["female", "male", "other"]),
            nic=text(required=False, max_length=15), passport=text(required=False, max_length=20),
        )
        if data["date_of_birth"] > timezone.localdate():
            raise ValidationError({"date_of_birth": "Enter a date in the past."})
        card_key = self._read_card(data)
        email = data["email"].lower()
        if User.objects.filter(email=email).exists():
            raise ValidationError({"email": "An account with this email already exists. Sign in or reset your password."})
        user = User(email=email, full_name=data["full_name"], phone=data["phone"], role="patient")
        validate_password_field(data["password"], user)
        user.set_password(data["password"])
        user.save()
        details = {k: data[k] for k in ("full_name", "phone", "sex", "date_of_birth", "nic", "passport")}
        match = Q(nic_key=card_key) if card_key else Q(passport=data["passport"])
        match |= Q(nic="", passport="", full_name__iexact=data["full_name"], date_of_birth=data["date_of_birth"])
        if Patient.objects.filter(match).exists():
            # Never open an existing record from typed details alone.
            PortalClaim.objects.create(user=user, details={**details, "date_of_birth": str(data["date_of_birth"])})
        else:
            # A NIC number is not a secret, so health information stays closed until staff see the card.
            Patient.objects.create(user=user, email=email, **details)
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        audit(request, "portal_signup", user)
        return Response(session_payload(user), status=201)

    @staticmethod
    def _read_card(data):
        data["nic"], data["passport"] = nic_number.clean(data["nic"]), nic_number.clean(data["passport"])
        if not data["nic"]:
            if not data["passport"]:
                raise ValidationError({"nic": "Enter your NIC number. If you have no NIC, enter your passport number, or register at reception."})
            return ""
        try:
            card = nic_number.parse(data["nic"])
        except ValueError as e:
            raise ValidationError({"nic": str(e)})
        if card.born and card.born != data["date_of_birth"]:
            raise ValidationError({"date_of_birth": "This is not the birth date in your NIC number. Check both. If your card is wrong, register at reception."})
        return card.key

    @action(detail=False, methods=["post"], permission_classes=[IsAuthenticated])
    def change_password(self, request):
        data = validated(request, current_password=serializers.CharField(trim_whitespace=False),
                         new_password=serializers.CharField(trim_whitespace=False))
        user = request.user
        if not user.check_password(data["current_password"]):
            raise ValidationError({"current_password": "This is not your current password."})
        if data["current_password"] == data["new_password"]:
            raise ValidationError({"new_password": "Choose a new password."})
        validate_password_field(data["new_password"], user, "new_password")
        user.set_password(data["new_password"])
        user.must_change_password = False
        user.save(update_fields=["password", "must_change_password"])
        update_session_auth_hash(request, user)
        audit(request, "password_changed", user)
        return Response(session_payload(user))

    @action(detail=False, methods=["post"])
    def forgot(self, request):
        data = validated(request, email=serializers.EmailField())
        user = User.objects.filter(email__iexact=data["email"], is_active=True).first()
        if user:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            send_email(user.email, "Reset your password",
                       "Use this link within 30 minutes. If you did not ask for it, ignore this email.",
                       f"/reset-password?uid={uid}&token={default_token_generator.make_token(user)}")
        # Same answer either way, so nobody can test which emails have accounts.
        return Response({"detail": "If that email has an account, we have sent a reset link."})

    @action(detail=False, methods=["post"])
    def reset(self, request):
        data = validated(request, uid=text(), token=text(), new_password=serializers.CharField(trim_whitespace=False))
        try:
            user = User.objects.get(pk=urlsafe_base64_decode(data["uid"]).decode(), is_active=True)
        except (ValueError, OverflowError, User.DoesNotExist):
            user = None
        if not user or not default_token_generator.check_token(user, data["token"]):
            raise ValidationError("This link has expired or was already used. Ask for a new one.")
        validate_password_field(data["new_password"], user, "new_password")
        user.set_password(data["new_password"])
        user.must_change_password, user.failed_logins, user.locked_until = False, 0, None
        user.save()
        end_sessions(user)
        audit(request, "password_reset", user)
        return Response({"detail": "Your password is changed. You can sign in now."})


def validate_password_field(password, user, field="password"):
    from django.core.exceptions import ValidationError as DjangoError

    try:
        validate_password(password, user)
    except DjangoError as e:
        raise ValidationError({field: e.messages})


class DoctorSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="user.display_name", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True)

    class Meta:
        model = DoctorProfile
        fields = ["id", "name", "department", "department_name", "specialty", "licence_number", "qualifications",
                  "languages", "bio", "consultation_fee", "accepts_online_booking"]


class DoctorFieldsSerializer(serializers.ModelSerializer):
    department = serializers.PrimaryKeyRelatedField(queryset=Department.objects.filter(is_active=True))

    class Meta:
        model = DoctorProfile
        exclude = ["id", "user"]


class StaffSerializer(serializers.ModelSerializer):
    role_label = serializers.CharField(source="get_role_display", read_only=True)
    role = serializers.ChoiceField(choices=[r for r in User.ROLES if r[0] in STAFF])
    doctor = DoctorFieldsSerializer(required=False, allow_null=True)
    is_locked = serializers.BooleanField(read_only=True)

    class Meta:
        model = User
        fields = ["id", "email", "full_name", "phone", "role", "role_label", "is_active", "is_locked",
                  "must_change_password", "doctor", "created_at"]
        read_only_fields = ["must_change_password", "created_at"]

    def validate_email(self, value):
        value = value.lower()
        if User.objects.filter(email=value).exclude(pk=getattr(self.instance, "pk", None)).exists():
            raise ValidationError("Another account uses this email.")
        return value

    def validate(self, attrs):
        role = attrs.get("role", getattr(self.instance, "role", None))
        if self.instance and role != self.instance.role and "doctor" in (role, self.instance.role):
            raise ValidationError({"role": "A doctor's role cannot be changed. Create a new account instead."})
        if role == "doctor" and not self.instance and not attrs.get("doctor"):
            raise ValidationError({"doctor": "Enter the doctor's department and specialty."})
        return attrs

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.role != "doctor":
            data["doctor"] = None
        return data

    def create(self, validated_data):
        doctor = validated_data.pop("doctor", None)
        user = User(**validated_data, must_change_password=True)
        user.set_password(self.context["temporary_password"])
        user.save()
        if user.role == "doctor":
            DoctorProfile.objects.create(user=user, **doctor)
        return user

    def update(self, instance, validated_data):
        doctor = validated_data.pop("doctor", None)
        instance = super().update(instance, validated_data)
        if doctor and instance.role == "doctor":
            for key, value in doctor.items():
                setattr(instance.doctor, key, value)
            instance.doctor.save()
        return instance


class StaffViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                   mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """Accounts are switched off, never deleted, so records keep their author."""

    permission_classes = [roles(ADMIN)]
    queryset = User.objects.exclude(role="patient").select_related("doctor__department")
    serializer_class = StaffSerializer
    filterset_fields = ["role", "is_active"]
    search_fields = ["full_name", "email"]

    def create(self, request, *args, **kwargs):
        password = get_random_string(12, "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789")
        serializer = self.get_serializer(data=request.data, context={**self.get_serializer_context(), "temporary_password": password})
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        audit(request, "staff_created", user, role=user.role)
        return Response({**serializer.data, "temporary_password": password}, status=201)

    def perform_update(self, serializer):
        before = serializer.instance
        role, active = before.role, before.is_active
        data = serializer.validated_data
        if before == self.request.user and (data.get("is_active") is False or data.get("role", role) != role):
            raise Conflict("You cannot remove your own administrator access.")
        user = serializer.save()
        if (role, active) != (user.role, user.is_active):
            end_sessions(user)
        audit(self.request, "staff_updated", user, role=user.role, is_active=user.is_active)

    @action(detail=True, methods=["post"])
    def reset_password(self, request, pk=None):
        user = self.get_object()
        if user == request.user:
            raise Conflict("Change your own password from your account page.")
        password = get_random_string(12, "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789")
        user.set_password(password)
        user.must_change_password, user.failed_logins, user.locked_until = True, 0, None
        user.save()
        end_sessions(user)
        audit(request, "password_reset_by_admin", user)
        return Response({"temporary_password": password})


class DoctorViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [roles(ADMIN, RECEPTION, NURSE, DOCTOR)]
    queryset = DoctorProfile.objects.filter(user__is_active=True).select_related("user", "department")
    serializer_class = DoctorSerializer
    filterset_fields = ["department"]
    pagination_class = None
