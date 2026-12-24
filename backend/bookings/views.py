from datetime import date, timedelta
from zoneinfo import ZoneInfo

from django.db.models import Q
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Booking, Destination, Hotel
from .permissions import IsActiveOrganizationMember, IsOrganizationAdminForDelete
from .serializers import BookingSerializer, DestinationSerializer, HotelSerializer

KOLKATA_TZ = ZoneInfo('Asia/Kolkata')


def get_kolkata_today():
    return timezone.now().astimezone(KOLKATA_TZ).date()


def apply_date_view_filter(queryset, view_name, today):
    tomorrow = today + timedelta(days=1)

    if view_name == 'today':
        return queryset.exclude(status=Booking.Status.CANCELLED).filter(
            Q(trip_start_date=today)
            | Q(check_in_date=today)
            | Q(check_out_date=today)
            | Q(stops__arrival_date=today)
            | Q(stops__check_in_date=today)
            | Q(stops__check_out_date=today)
        ).distinct()

    if view_name == 'tomorrow':
        return queryset.exclude(status=Booking.Status.CANCELLED).filter(
            Q(trip_start_date=tomorrow)
            | Q(check_in_date=tomorrow)
            | Q(check_out_date=tomorrow)
            | Q(stops__arrival_date=tomorrow)
            | Q(stops__check_in_date=tomorrow)
            | Q(stops__check_out_date=tomorrow)
        ).distinct()

    if view_name == 'upcoming':
        return queryset.exclude(
            status__in=[Booking.Status.CANCELLED, Booking.Status.COMPLETED]
        ).filter(
            Q(trip_start_date__gt=today)
            | Q(check_in_date__gt=today)
            | Q(stops__arrival_date__gt=today)
            | Q(stops__check_in_date__gt=today)
        ).distinct()

    if view_name == 'ongoing':
        return queryset.exclude(
            status__in=[Booking.Status.CANCELLED, Booking.Status.COMPLETED]
        ).filter(
            Q(status=Booking.Status.ONGOING)
            | Q(trip_start_date__lte=today, trip_end_date__gte=today)
            | Q(check_in_date__lte=today, check_out_date__gte=today)
            | Q(stops__arrival_date__lte=today, stops__departure_date__gte=today)
            | Q(stops__check_in_date__lte=today, stops__check_out_date__gte=today)
        ).distinct()

    if view_name == 'past':
        return queryset.exclude(status=Booking.Status.CANCELLED).filter(
            Q(trip_end_date__lt=today)
            | Q(trip_end_date__isnull=True, trip_start_date__lt=today)
            | Q(check_out_date__lt=today)
            | Q(stops__departure_date__lt=today)
            | Q(stops__check_out_date__lt=today)
        ).exclude(
            Q(trip_end_date__gte=today)
            | Q(trip_start_date__gte=today)
            | Q(check_out_date__gte=today)
            | Q(check_in_date__gte=today)
            | Q(stops__departure_date__gte=today)
            | Q(stops__arrival_date__gte=today)
            | Q(stops__check_out_date__gte=today)
            | Q(stops__check_in_date__gte=today)
        ).distinct()

    if view_name == 'completed':
        return queryset.filter(status=Booking.Status.COMPLETED)

    if view_name == 'cancelled':
        return queryset.filter(status=Booking.Status.CANCELLED)

    return queryset


class BookingPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = 'page_size'
    max_page_size = 100


class BookingListCreateView(generics.ListCreateAPIView):
    """List or create bookings scoped strictly to the authenticated user's organization."""

    serializer_class = BookingSerializer
    permission_classes = [IsActiveOrganizationMember]
    pagination_class = BookingPagination

    def get_queryset(self):
        queryset = (
            Booking.objects.filter(organization=self.request.user.organization)
            .select_related('organization', 'created_by', 'updated_by')
            .prefetch_related('stops')
        )

        params = self.request.query_params
        search = (params.get('search') or '').strip()
        if search:
            queryset = queryset.filter(
                Q(booking_reference__icontains=search)
                | Q(customer_name__icontains=search)
                | Q(customer_phone__icontains=search)
                | Q(hotel_name__icontains=search)
                | Q(destination__icontains=search)
                | Q(stops__destination_name__icontains=search)
                | Q(stops__hotel_name__icontains=search)
            ).distinct()

        status_filter = (params.get('status') or '').strip().upper()
        if status_filter and status_filter in Booking.Status.values:
            queryset = queryset.filter(status=status_filter)

        category_filter = (params.get('category') or '').strip().upper()
        if category_filter and category_filter in Booking.Category.values:
            queryset = queryset.filter(category=category_filter)

        destination_filter = (params.get('destination') or '').strip()
        if destination_filter:
            queryset = queryset.filter(
                Q(destination__icontains=destination_filter)
                | Q(stops__destination_name__icontains=destination_filter)
            ).distinct()

        date_from = (params.get('date_from') or '').strip()
        if date_from:
            try:
                parsed_from = date.fromisoformat(date_from)
                queryset = queryset.filter(
                    Q(trip_start_date__gte=parsed_from)
                    | Q(check_in_date__gte=parsed_from)
                    | Q(stops__arrival_date__gte=parsed_from)
                    | Q(stops__check_in_date__gte=parsed_from)
                ).distinct()
            except ValueError:
                pass

        date_to = (params.get('date_to') or '').strip()
        if date_to:
            try:
                parsed_to = date.fromisoformat(date_to)
                queryset = queryset.filter(
                    Q(trip_start_date__lte=parsed_to)
                    | Q(check_in_date__lte=parsed_to)
                    | Q(stops__arrival_date__lte=parsed_to)
                    | Q(stops__check_in_date__lte=parsed_to)
                ).distinct()
            except ValueError:
                pass

        view_filter = (params.get('view') or '').strip().lower()
        if view_filter and view_filter != 'all':
            today = get_kolkata_today()
            queryset = apply_date_view_filter(queryset, view_filter, today)

        return queryset

    def perform_create(self, serializer):
        serializer.save(
            organization=self.request.user.organization,
            created_by=self.request.user,
            updated_by=self.request.user,
        )


class BookingDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, update, or (admin-only) delete a booking in the user's organization."""

    serializer_class = BookingSerializer
    permission_classes = [IsActiveOrganizationMember, IsOrganizationAdminForDelete]

    def get_queryset(self):
        return (
            Booking.objects.filter(organization=self.request.user.organization)
            .select_related('organization', 'created_by', 'updated_by')
            .prefetch_related('stops')
        )

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class BookingStatsView(APIView):
    """Return organization-scoped booking statistics and operational dashboard lists."""

    permission_classes = [IsActiveOrganizationMember]

    def get(self, request):
        today = get_kolkata_today()
        base_qs = (
            Booking.objects.filter(organization=request.user.organization)
            .select_related('organization', 'created_by', 'updated_by')
            .prefetch_related('stops')
        )

        ongoing_qs = apply_date_view_filter(base_qs, 'ongoing', today)
        today_qs = apply_date_view_filter(base_qs, 'today', today)
        tomorrow_qs = apply_date_view_filter(base_qs, 'tomorrow', today)
        upcoming_qs = apply_date_view_filter(base_qs, 'upcoming', today)

        upcoming_checkins_qs = (
            base_qs.exclude(status__in=[Booking.Status.CANCELLED, Booking.Status.COMPLETED])
            .filter(Q(check_in_date__gte=today) | Q(stops__check_in_date__gte=today))
            .distinct()
            .order_by('check_in_date', '-created_at')[:5]
        )

        stats = {
            'total': base_qs.count(),
            'pending': base_qs.filter(status=Booking.Status.PENDING).count(),
            'confirmed': base_qs.filter(status=Booking.Status.CONFIRMED).count(),
            'ongoing': ongoing_qs.count(),
            'completed': base_qs.filter(status=Booking.Status.COMPLETED).count(),
            'cancelled': base_qs.filter(status=Booking.Status.CANCELLED).count(),
            'today': today_qs.count(),
            'tomorrow': tomorrow_qs.count(),
            'upcoming': upcoming_qs.count(),
            'todays_bookings': BookingSerializer(today_qs[:5], many=True).data,
            'upcoming_checkins': BookingSerializer(upcoming_checkins_qs, many=True).data,
            'recent_bookings': BookingSerializer(base_qs[:5], many=True).data,
        }
        return Response(stats, status=status.HTTP_200_OK)


class DestinationListCreateView(generics.ListCreateAPIView):
    """List, search, or create shared organization destinations."""

    serializer_class = DestinationSerializer
    permission_classes = [IsActiveOrganizationMember]

    def get_queryset(self):
        qs = Destination.objects.filter(organization=self.request.user.organization)
        search = (self.request.query_params.get('search') or '').strip()
        if search:
            qs = qs.filter(
                Q(name__icontains=search)
                | Q(state__icontains=search)
                | Q(country__icontains=search)
            )
        is_active = self.request.query_params.get('is_active')
        if is_active is not None:
            if is_active.lower() == 'true':
                qs = qs.filter(is_active=True)
            elif is_active.lower() == 'false':
                qs = qs.filter(is_active=False)
        return qs

    def perform_create(self, serializer):
        serializer.save(
            organization=self.request.user.organization,
            created_by=self.request.user,
            updated_by=self.request.user,
        )


class DestinationDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, update, or deactivate a shared destination."""

    serializer_class = DestinationSerializer
    permission_classes = [IsActiveOrganizationMember]
    http_method_names = ['get', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        return Destination.objects.filter(organization=self.request.user.organization)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.itinerary_stops.exists() or instance.hotels.exists():
            return Response(
                {
                    'detail': (
                        'This destination is referenced by existing bookings or hotels. '
                        'Deactivate it (is_active=false) instead of deleting.'
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().destroy(request, *args, **kwargs)


class HotelListCreateView(generics.ListCreateAPIView):
    """List, search, or create shared organization hotels."""

    serializer_class = HotelSerializer
    permission_classes = [IsActiveOrganizationMember]

    def get_queryset(self):
        qs = Hotel.objects.filter(organization=self.request.user.organization).select_related('destination')
        search = (self.request.query_params.get('search') or '').strip()
        if search:
            qs = qs.filter(
                Q(name__icontains=search)
                | Q(destination_name__icontains=search)
                | Q(address__icontains=search)
                | Q(contact_number__icontains=search)
            )
        dest_id = self.request.query_params.get('destination')
        if dest_id:
            qs = qs.filter(destination_id=dest_id)
        is_active = self.request.query_params.get('is_active')
        if is_active is not None:
            if is_active.lower() == 'true':
                qs = qs.filter(is_active=True)
            elif is_active.lower() == 'false':
                qs = qs.filter(is_active=False)
        return qs

    def perform_create(self, serializer):
        serializer.save(
            organization=self.request.user.organization,
            created_by=self.request.user,
            updated_by=self.request.user,
        )


class HotelDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, update, or deactivate a shared hotel."""

    serializer_class = HotelSerializer
    permission_classes = [IsActiveOrganizationMember]
    http_method_names = ['get', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        return Hotel.objects.filter(organization=self.request.user.organization).select_related('destination')

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.itinerary_stops.exists():
            return Response(
                {
                    'detail': (
                        'This hotel is referenced by existing bookings. '
                        'Deactivate it (is_active=false) instead of deleting.'
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().destroy(request, *args, **kwargs)
