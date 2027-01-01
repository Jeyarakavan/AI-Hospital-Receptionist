from django.db.models import Q
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from core.exceptions import Conflict, NeedsOverride
from core.permissions import CASHIER, CLINICAL, DOCTOR, LAB, NURSE, PHARMACY, RECEPTION, roles
from core.services import audit, notify
from core.utils import text, validated

from . import nic as nic_number
from .models import Allergy, Condition, Patient, PortalClaim
from .phn import is_valid, normalise


class PatientBrief(serializers.ModelSerializer):
    """Enough to identify the right person: name, NIC, age, date of birth and sex."""

    age = serializers.IntegerField(read_only=True)

    class Meta:
        model = Patient
        fields = ["id", "nic", "phn", "full_name", "date_of_birth", "dob_is_estimated", "age", "sex"]


class PatientSerializer(serializers.ModelSerializer):
    nic = serializers.CharField(max_length=20, required=False, allow_blank=True)  # Room for spaces.
    guardian_nic = serializers.CharField(max_length=20, required=False, allow_blank=True)
    age = serializers.IntegerField(read_only=True)
    has_portal = serializers.SerializerMethodField()

    class Meta:
        model = Patient
        exclude = ["user", "updated_at", "nic_key"]
        read_only_fields = ["allergy_status", "deceased_at", "id_checked_at"]
        extra_kwargs = {"sex": {"required": False, "allow_blank": True}}

    def get_has_portal(self, obj):
        return obj.user_id is not None

    def validate_date_of_birth(self, value):
        if value and (value > timezone.localdate() or value.year < 1900):
            raise ValidationError("Enter a real date in the past.")
        return value

    def validate_nic(self, value):
        if not value:
            return ""
        try:
            key = nic_number.parse(value).key
        except ValueError as e:
            raise ValidationError(str(e))
        if Patient.objects.filter(nic_key=key).exclude(pk=getattr(self.instance, "pk", None)).exists():
            raise ValidationError("A patient with this NIC is already registered. Search for the number and open their record.")
        return nic_number.clean(value)

    def validate_guardian_nic(self, value):
        if value:
            try:
                nic_number.parse(value)
            except ValueError as e:
                raise ValidationError(str(e))
        return nic_number.clean(value)

    def validate(self, attrs):
        now = lambda name, empty="": attrs.get(name, getattr(self.instance, name, empty))  # noqa: E731
        if now("nic"):
            card = nic_number.parse(now("nic"))
            if not now("date_of_birth", None):
                attrs["date_of_birth"] = card.born
            if not now("sex"):
                attrs["sex"] = card.sex
        if not now("sex"):
            raise ValidationError({"sex": "Choose one."})
        if now("is_unidentified", False):
            return attrs
        born = now("date_of_birth", None)
        if not born:
            raise ValidationError({"date_of_birth": "Enter the date of birth. An estimate is fine: tick the box."})
        if not (now("nic") or now("passport") or now("no_nic_reason")):
            if Patient(date_of_birth=born).age >= nic_number.CARD_AGE:
                raise ValidationError({"nic": "Enter the NIC number. If they do not have it, write why below."})
            if not (now("guardian_name") and now("guardian_nic")):
                raise ValidationError({"guardian_nic": "For a child, enter the name and NIC of a parent or guardian. If that is not possible, write why below."})
        return attrs


class AllergySerializer(serializers.ModelSerializer):
    class Meta:
        model = Allergy
        fields = ["id", "substance", "reaction", "severity", "is_active", "created_at"]


class ConditionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Condition
        fields = ["id", "name", "since", "notes", "is_active", "created_at"]


class PatientViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                     mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """Patients cannot be deleted: a medical record must be kept."""

    queryset = Patient.objects.all()
    serializer_class = PatientSerializer
    filterset_fields = ["sex"]
    permission_classes = [roles(RECEPTION, NURSE, DOCTOR, LAB, PHARMACY, CASHIER, write=(RECEPTION, NURSE, DOCTOR))]

    def get_serializer_class(self):
        return PatientBrief if self.request.user.role in (LAB, PHARMACY, CASHIER) else PatientSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        term = self.request.query_params.get("search", "").strip()
        if term:
            queryset = queryset.filter(
                Q(nic_key=nic_number.key_of(term) or "-") | Q(nic__startswith=nic_number.clean(term) or "-")
                | Q(full_name__icontains=term) | Q(phn__startswith=normalise(term) or "-") | Q(passport=nic_number.clean(term) or "-")
                | Q(guardian_nic=nic_number.clean(term) or "-") | Q(phone__endswith=term[-9:] if term[-9:].isdigit() and len(term) >= 6 else "-")
            )
        return queryset

    def filter_queryset(self, queryset):
        return queryset  # Searching is handled above.

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if not request.data.get("confirm_new") and not data.get("is_unidentified"):
            warnings = self._card_differs(data)
            same = Q(full_name__iexact=data["full_name"], date_of_birth=data.get("date_of_birth"))
            if data.get("phone"):
                # Families share phones, so a shared number is only a hint, never a match.
                same |= Q(phone=data["phone"], full_name__istartswith=data["full_name"].split()[0])
            if data.get("nic"):  # Two different NICs are two different people, whatever their names.
                same &= Q(nic="")
            warnings += [f"Possible match: {p.full_name}, born {p.date_of_birth or 'unknown'}, {p.nic or p.phn}"
                         for p in Patient.objects.filter(same)[:5]]
            if warnings:
                raise NeedsOverride(warnings)
        patient = serializer.save(id_checked_at=timezone.now())
        audit(request, "patient_registered", patient, patient)
        return Response(self.get_serializer(patient).data, status=201)

    @staticmethod
    def _card_differs(data):
        """The NIC holds a birth date and sex. A difference is usually a typing mistake, but cards can be wrong too."""
        if not data.get("nic"):
            return []
        card = nic_number.parse(data["nic"])
        out = []
        if card.born and data.get("date_of_birth") and card.born != data["date_of_birth"]:
            out.append(f"The NIC number gives the birth date {card.born}, but the form says {data['date_of_birth']}.")
        if data.get("sex") in ("female", "male") and card.sex != data["sex"]:
            out.append(f"The NIC number says {card.sex}, but the form says {data['sex']}.")
        return out

    def perform_update(self, serializer):
        if serializer.instance.user_id and not serializer.instance.id_checked_at:
            raise Conflict("This person registered online. Check their NIC card first.")
        if {"nic", "date_of_birth", "sex"} & serializer.validated_data.keys() and not self.request.data.get("confirm_new"):
            old = serializer.instance
            warnings = self._card_differs({f: serializer.validated_data.get(f, getattr(old, f)) for f in ("nic", "date_of_birth", "sex")})
            if warnings and any(getattr(old, f) != v for f, v in serializer.validated_data.items() if f in ("nic", "date_of_birth", "sex")):
                raise NeedsOverride(warnings)
        patient = serializer.save()
        audit(self.request, "patient_updated", patient, patient, fields=sorted(serializer.validated_data))

    @action(detail=False)
    def lookup(self, request):
        """Find one patient from a typed or scanned NIC, or from the hospital number on a wristband."""
        number = request.query_params.get("number", "")
        key = nic_number.key_of(number)
        if not key and not is_valid(number):
            raise ValidationError({"number": "This number is not valid. Check it and type it again."})
        patient = Patient.objects.filter(Q(nic_key=key) if key else Q(phn=normalise(number))).first()
        if not patient:
            return Response({"detail": "No patient has this number."}, status=404)
        return Response(PatientBrief(patient).data)

    @action(detail=True, methods=["post"], permission_classes=[roles(RECEPTION, NURSE, DOCTOR)])
    def confirm_id(self, request, pk=None):
        """Staff saw the card. Only now can the online account open the health record."""
        patient = self.get_object()
        patient.id_checked_at = timezone.now()
        patient.save(update_fields=["id_checked_at", "updated_at"])
        audit(request, "identity_checked", patient, patient)
        return Response(PatientSerializer(patient).data)

    @action(detail=True, methods=["post"], permission_classes=[roles(RECEPTION)])
    def disconnect_account(self, request, pk=None):
        """Somebody else signed up with this person's NIC, or the patient asked for it."""
        patient = self.get_object()
        reason = validated(request, reason=text())["reason"]
        account = patient.user
        if not account:
            raise Conflict("No online account is connected.")
        patient.user = None
        patient.id_checked_at = patient.id_checked_at or timezone.now()
        patient.save(update_fields=["user", "id_checked_at", "updated_at"])
        account.is_active = False
        account.save(update_fields=["is_active"])
        audit(request, "portal_disconnected", patient, patient, reason=reason)
        return Response(PatientSerializer(patient).data)

    @action(detail=True, permission_classes=[roles(DOCTOR, NURSE, PHARMACY, LAB)])
    def safety(self, request, pk=None):
        """Allergies, for everyone who prescribes, prepares or gives treatment."""
        patient = self.get_object()
        return Response({
            "allergy_status": patient.allergy_status,
            "allergies": AllergySerializer(patient.allergies.filter(is_active=True), many=True).data,
        })

    @action(detail=True, permission_classes=[roles(*CLINICAL)])
    def chart(self, request, pk=None):
        from clinical.api import VisitSummary

        patient = self.get_object()
        audit(request, "chart_opened", patient, patient)
        visits = patient.visits.select_related("department", "doctor__user").prefetch_related("diagnoses")
        return Response({
            "patient": PatientSerializer(patient).data,
            "allergies": AllergySerializer(patient.allergies.all(), many=True).data,
            "conditions": ConditionSerializer(patient.conditions.all(), many=True).data,
            "visits": VisitSummary(visits, many=True).data,
        })

    @action(detail=True, methods=["post"], permission_classes=[roles(*CLINICAL)])
    def allergies(self, request, pk=None):
        patient = self.get_object()
        serializer = AllergySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        allergy = serializer.save(patient=patient, recorded_by=request.user)
        patient.allergy_status = "recorded"
        patient.save(update_fields=["allergy_status", "updated_at"])
        audit(request, "allergy_added", allergy, patient, substance=allergy.substance)
        return Response(serializer.data, status=201)

    @action(detail=True, methods=["post"], permission_classes=[roles(*CLINICAL)])
    def no_allergies(self, request, pk=None):
        patient = self.get_object()
        if patient.allergies.filter(is_active=True).exists():
            raise Conflict("This patient has recorded allergies. Remove them first if they are wrong.")
        patient.allergy_status = "none"
        patient.save(update_fields=["allergy_status", "updated_at"])
        audit(request, "no_known_allergies", patient, patient)
        return Response({"allergy_status": "none"})

    @action(detail=True, methods=["post"], permission_classes=[roles(*CLINICAL)])
    def remove_allergy(self, request, pk=None):
        patient = self.get_object()
        data = validated(request, allergy=serializers.PrimaryKeyRelatedField(queryset=patient.allergies.filter(is_active=True)), reason=text())
        allergy = data["allergy"]
        allergy.is_active = False
        allergy.save(update_fields=["is_active", "updated_at"])
        if not patient.allergies.filter(is_active=True).exists():
            patient.allergy_status = "not_asked"  # Somebody must ask again and confirm.
            patient.save(update_fields=["allergy_status", "updated_at"])
        audit(request, "allergy_removed", allergy, patient, substance=allergy.substance, reason=data["reason"])
        return Response(status=204)

    @action(detail=True, methods=["post"], permission_classes=[roles(*CLINICAL)])
    def conditions(self, request, pk=None):
        patient = self.get_object()
        serializer = ConditionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        condition = serializer.save(patient=patient, recorded_by=request.user)
        audit(request, "condition_added", condition, patient, name=condition.name)
        return Response(serializer.data, status=201)


class PortalClaimViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Reception checks an identity document, then links the account to the right record."""

    permission_classes = [roles(RECEPTION)]
    queryset = PortalClaim.objects.filter(status="pending").select_related("user")
    pagination_class = None

    def list(self, request):
        rows = []
        for claim in self.get_queryset():
            d = claim.details
            match = Q(full_name__iexact=d["full_name"], date_of_birth=d["date_of_birth"])
            if d.get("nic"):
                match |= Q(nic_key=nic_number.key_of(d["nic"]) or "-")
            if d.get("passport"):
                match |= Q(passport=nic_number.clean(d["passport"]))
            rows.append({"id": claim.pk, "email": claim.user.email, "created_at": claim.created_at, **d,
                         "matches": PatientSerializer(Patient.objects.filter(match, user__isnull=True), many=True).data})
        return Response(rows)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        claim = self.get_object()
        patient = validated(request, patient=serializers.PrimaryKeyRelatedField(queryset=Patient.objects.filter(user__isnull=True)))["patient"]
        patient.user, patient.id_checked_at = claim.user, timezone.now()
        patient.nic = patient.nic or claim.details.get("nic", "")
        patient.save(update_fields=["user", "id_checked_at", "nic", "nic_key", "updated_at"])
        claim.status, claim.decided_by = "approved", request.user
        claim.save()
        notify([claim.user], "Your account is ready", "You can now see your health record and book appointments.", link="/portal", email=True)
        audit(request, "portal_linked", claim, patient)
        return Response({"detail": "Linked."})

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        claim = self.get_object()
        claim.status, claim.decided_by = "rejected", request.user
        claim.save()
        claim.user.is_active = False
        claim.user.save(update_fields=["is_active"])
        audit(request, "portal_rejected", claim)
        return Response({"detail": "Rejected."})
