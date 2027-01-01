from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone


class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra):
        if not email:
            raise ValueError("Email is required")
        user = self.model(email=email.strip().lower(), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def get_by_natural_key(self, email):
        return self.get(email__iexact=email)


class User(AbstractBaseUser):
    ROLES = [
        ("admin", "Administrator"),
        ("receptionist", "Receptionist"),
        ("nurse", "Nurse"),
        ("doctor", "Doctor"),
        ("lab", "Laboratory"),
        ("pharmacist", "Pharmacist"),
        ("cashier", "Cashier"),
        ("patient", "Patient"),
    ]
    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20, blank=True)
    role = models.CharField(max_length=20, choices=ROLES)
    is_active = models.BooleanField(default=True)
    must_change_password = models.BooleanField(default=False)
    failed_logins = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = UserManager()
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name", "role"]

    class Meta:
        ordering = ["full_name"]
        constraints = [models.UniqueConstraint(Lower("email"), name="unique_email_ci")]

    def __str__(self):
        return self.full_name

    @property
    def is_locked(self):
        return bool(self.locked_until and self.locked_until > timezone.now())

    @property
    def display_name(self):
        if self.role == "doctor" and not self.full_name.lower().startswith("dr"):
            return f"Dr {self.full_name}"
        return self.full_name


class DoctorProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name="doctor", limit_choices_to={"role": "doctor"})
    department = models.ForeignKey("facility.Department", on_delete=models.PROTECT, related_name="doctors")
    specialty = models.CharField(max_length=120)
    licence_number = models.CharField(max_length=40, blank=True)
    qualifications = models.CharField(max_length=200, blank=True)
    languages = models.CharField(max_length=120, blank=True)
    bio = models.TextField(blank=True)
    consultation_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    accepts_online_booking = models.BooleanField(default=True)

    class Meta:
        ordering = ["user__full_name"]

    def __str__(self):
        return self.user.display_name
