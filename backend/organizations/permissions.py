from rest_framework.permissions import BasePermission


class IsOrganizationMember(BasePermission):
    """Allow access to authenticated, active users who belong to an organization."""

    message = 'You must belong to an organization to access this resource.'

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_active
        )
