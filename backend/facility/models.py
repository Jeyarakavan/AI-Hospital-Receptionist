from django.db import models


class Department(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=255, blank=True)
    location = models.CharField(max_length=100, blank=True)
    is_emergency = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Ward(models.Model):
    KINDS = [("general", "General"), ("icu", "Intensive care"), ("maternity", "Maternity"),
             ("paediatric", "Paediatric"), ("private", "Private")]
    SEX = [("any", "Any"), ("female", "Female"), ("male", "Male")]
    name = models.CharField(max_length=100, unique=True)
    kind = models.CharField(max_length=20, choices=KINDS, default="general")
    sex = models.CharField(max_length=10, choices=SEX, default="any")
    daily_rate = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Bed(models.Model):
    """Occupancy comes from the patient's bed stay, so it can never disagree with this status."""

    STATUS = [("ready", "Ready"), ("cleaning", "Cleaning"), ("maintenance", "Maintenance")]
    ward = models.ForeignKey(Ward, on_delete=models.PROTECT, related_name="beds")
    label = models.CharField(max_length=20)
    status = models.CharField(max_length=15, choices=STATUS, default="ready")

    class Meta:
        ordering = ["ward__name", "label"]
        constraints = [models.UniqueConstraint(fields=["ward", "label"], name="unique_bed_label")]

    def __str__(self):
        return f"{self.ward.name} {self.label}"


class ServiceItem(models.Model):
    """Price list for charges added by hand, such as procedures and dressings."""

    name = models.CharField(max_length=150, unique=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name
