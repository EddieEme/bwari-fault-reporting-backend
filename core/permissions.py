from rest_framework.permissions import BasePermission

from .models import User


class IsSchoolAdmin(BasePermission):
    """Grants access only to authenticated School Administrators."""

    message = "Only School Administrators may perform this action."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role == User.Role.SCHOOL_ADMIN
        )


class IsLEAOfficer(BasePermission):
    """Grants access only to authenticated Bwari LEA Works Officers."""

    message = "Only Bwari LEA Works Officers may perform this action."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role == User.Role.LEA_OFFICER
        )


class IsSuperAdmin(BasePermission):
    """Grants access only to authenticated System Administrators."""

    message = "Only System Administrators may perform this action."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role == User.Role.SYSTEM_ADMIN
        )


class IsLEAOfficerOrSuperAdmin(BasePermission):
    """Used for district-wide, cross-school views (dashboard, analytics, triage)."""

    message = "Only Bwari LEA Works Officers or System Administrators may perform this action."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role in (User.Role.LEA_OFFICER, User.Role.SYSTEM_ADMIN)
        )
