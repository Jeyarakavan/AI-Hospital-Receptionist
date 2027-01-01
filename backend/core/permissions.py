"""Role checks. Access follows need to know: each role gets only what its job needs."""
from rest_framework.permissions import SAFE_METHODS, BasePermission

ADMIN, RECEPTION, NURSE, DOCTOR = "admin", "receptionist", "nurse", "doctor"
LAB, PHARMACY, CASHIER, PATIENT = "lab", "pharmacist", "cashier", "patient"
STAFF = (ADMIN, RECEPTION, NURSE, DOCTOR, LAB, PHARMACY, CASHIER)
CLINICAL = (DOCTOR, NURSE)


class IsReady(BasePermission):
    """Signed in, and not waiting to replace a temporary password."""

    message = "Change your temporary password first."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and not user.must_change_password)


def roles(*allowed, write=None):
    """`allowed` may read. `write` may change data, and defaults to `allowed`."""
    writers = allowed if write is None else write

    class RolePermission(IsReady):
        message = "Your role does not allow this."

        def has_permission(self, request, view):
            if not super().has_permission(request, view):
                return False
            return request.user.role in (allowed if request.method in SAFE_METHODS else writers)

    return RolePermission
