from django.db import transaction
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdminRole
from .models import Organization
from .serializers import OrganizationSerializer


class OrganizationSetupView(APIView):
    """Allow an authenticated administrator to complete initial organization setup once."""

    permission_classes = [IsAdminRole]

    def post(self, request):
        user = request.user
        if hasattr(user, 'owned_organization') or user.organization_id is not None:
            return Response(
                {'detail': 'An organization is already configured for this administrator.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = OrganizationSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            org = Organization.objects.create(
                owner=user,
                **serializer.validated_data,
            )
            user.organization = org
            user.save(update_fields=['organization'])

        output = OrganizationSerializer(org, context={'request': request})
        return Response(output.data, status=status.HTTP_201_CREATED)


class OrganizationDetailView(APIView):
    """Retrieve (ADMIN or EMPLOYEE) or update (ADMIN owner only) the user's organization."""

    def get_permissions(self):
        if self.request.method == 'PATCH':
            return [IsAdminRole()]
        return [IsAuthenticated()]

    def get(self, request):
        org = request.user.organization
        if org is None:
            return Response(
                {'detail': 'No organization is associated with your account.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = OrganizationSerializer(org, context={'request': request})
        return Response(serializer.data, status=status.HTTP_200_OK)

    def patch(self, request):
        org = request.user.organization
        if org is None or org.owner_id != request.user.id:
            return Response(
                {'detail': 'You do not have permission to update this organization.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = OrganizationSerializer(
            org,
            data=request.data,
            partial=True,
            context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)
