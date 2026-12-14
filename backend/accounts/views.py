from django.contrib.auth import get_user_model
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from .permissions import IsAdminRole
from .serializers import (
    EmailTokenObtainPairSerializer,
    EmployeeCreateSerializer,
    EmployeeSerializer,
    EmployeeUpdateSerializer,
    UserProfileSerializer,
)

User = get_user_model()


class LoginView(TokenObtainPairView):
    """Authenticate with email and password, returning JWT tokens and user profile."""

    permission_classes = [AllowAny]
    serializer_class = EmailTokenObtainPairSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
        except ValidationError as exc:
            detail = exc.detail
            return Response(detail, status=status.HTTP_401_UNAUTHORIZED)
        return Response(serializer.validated_data, status=status.HTTP_200_OK)


class CurrentUserView(APIView):
    """Return the authenticated user's profile, role, and organization."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = UserProfileSerializer(request.user, context={'request': request})
        return Response(serializer.data, status=status.HTTP_200_OK)


class EmployeeListCreateView(generics.ListCreateAPIView):
    """List or create employees within the authenticated administrator's organization."""

    permission_classes = [IsAdminRole]

    def get_queryset(self):
        org = self.request.user.organization
        if org is None:
            return User.objects.none()
        return User.objects.filter(
            organization=org,
            role=User.Role.EMPLOYEE,
        ).select_related('organization')

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return EmployeeCreateSerializer
        return EmployeeSerializer

    def create(self, request, *args, **kwargs):
        org = request.user.organization
        if org is None:
            return Response(
                {'detail': 'Complete organization setup before creating employees.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = self.get_serializer(
            data=request.data,
            context={'request': request, 'organization': org},
        )
        serializer.is_valid(raise_exception=True)
        employee = serializer.save()
        output = EmployeeSerializer(employee, context={'request': request})
        return Response(output.data, status=status.HTTP_201_CREATED)


class EmployeeDetailView(generics.RetrieveUpdateAPIView):
    """Retrieve or update an employee belonging to the administrator's organization."""

    permission_classes = [IsAdminRole]
    http_method_names = ['get', 'patch', 'head', 'options']

    def get_queryset(self):
        org = self.request.user.organization
        if org is None:
            return User.objects.none()
        return User.objects.filter(
            organization=org,
            role=User.Role.EMPLOYEE,
        ).select_related('organization')

    def get_serializer_class(self):
        if self.request.method == 'PATCH':
            return EmployeeUpdateSerializer
        return EmployeeSerializer

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        employee = serializer.save()
        output = EmployeeSerializer(employee, context={'request': request})
        return Response(output.data, status=status.HTTP_200_OK)
