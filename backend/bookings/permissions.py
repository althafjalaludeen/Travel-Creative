from rest_framework.permissions import BasePermission


class IsActiveOrganizationMember(BasePermission):
    """Allow access only to authenticated, active users belonging to an organization."""

    message = 'You must belong to an active organization to access bookings.'

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_active
            and request.user.organization_id is not None
        )


class IsOrganizationAdminForDelete(BasePermission):
    """Restrict booking deletion to organization administrators."""

    message = 'Only organization administrators can permanently delete bookings.'

    def has_permission(self, request, view):
        if request.method != 'DELETE':
            return True
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_active
            and request.user.role == 'ADMIN'
            and request.user.organization_id is not None
        )
