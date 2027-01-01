from django.conf import settings
from django.http import FileResponse, Http404
from django.urls import include, path, re_path
from rest_framework.routers import DefaultRouter

from accounts.api import AuthViewSet, DoctorViewSet, StaffViewSet
from appointments.api import AppointmentViewSet, LeaveViewSet, ScheduleViewSet
from billing.api import InvoiceViewSet
from clinical.api import LabOrderViewSet, LabTestViewSet, PrescriptionViewSet, VisitViewSet
from core import api as core
from facility.api import BedViewSet, DepartmentViewSet, ServiceViewSet, WardViewSet
from inpatient.api import AdmissionViewSet, BedStatusViewSet
from patients.api import PatientViewSet, PortalClaimViewSet
from pharmacy.api import BatchViewSet, MedicineViewSet
from portal import api as portal

router = DefaultRouter()
router.include_root_view = False
for prefix, viewset, name in [
    ("auth", AuthViewSet, "auth"), ("staff", StaffViewSet, "staff"), ("doctors", DoctorViewSet, "doctor"),
    ("departments", DepartmentViewSet, "department"), ("wards", WardViewSet, "ward"), ("beds", BedViewSet, "bed"),
    ("bed-status", BedStatusViewSet, "bed-status"), ("services", ServiceViewSet, "service"),
    ("patients", PatientViewSet, "patient"), ("portal-claims", PortalClaimViewSet, "portal-claim"),
    ("appointments", AppointmentViewSet, "appointment"), ("schedules", ScheduleViewSet, "schedule"), ("leave", LeaveViewSet, "leave"),
    ("visits", VisitViewSet, "visit"), ("lab-tests", LabTestViewSet, "lab-test"), ("lab-orders", LabOrderViewSet, "lab-order"),
    ("prescriptions", PrescriptionViewSet, "prescription"), ("medicines", MedicineViewSet, "medicine"), ("batches", BatchViewSet, "batch"),
    ("admissions", AdmissionViewSet, "admission"), ("invoices", InvoiceViewSet, "invoice"),
    ("audit", core.AuditViewSet, "audit"), ("announcements", core.AnnouncementViewSet, "announcement"),
    ("notifications", core.NotificationViewSet, "notification"), ("messages", core.MessageViewSet, "message"),
]:
    router.register(prefix, viewset, basename=name)


def spa(request, path=""):
    """Serve the built React app, so one server can run the whole system."""
    index = settings.FRONTEND_DIST / "index.html"
    if not index.exists():
        raise Http404("Run `npm run build`, or open the Vite development server.")
    return FileResponse(index.open("rb"), content_type="text/html", headers={"Cache-Control": "no-cache"})


urlpatterns = [
    path("api/", include([
        path("", include(router.urls)),
        path("health/", core.health),
        path("public/hospital/", core.public_hospital),
        path("public/slots/", core.public_slots),
        path("settings/", core.hospital_settings),
        path("dashboard/", core.dashboard),
        path("reports/", core.reports),
        path("portal/overview/", portal.overview),
        path("portal/appointments/", portal.appointments),
        path("portal/appointments/<int:pk>/cancel/", portal.cancel_appointment),
        path("portal/appointments/<int:pk>/move/", portal.move_appointment),
        path("portal/results/", portal.results),
        path("portal/medicines/", portal.medicines),
        path("portal/record/", portal.record),
        path("portal/bills/", portal.bills),
        path("portal/details/", portal.details),
        path("ai/", include("ai_agents.urls")),
    ])),
    re_path(r"^(?!api/|static/)(?P<path>.*)$", spa),
]
