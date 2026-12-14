import re
from decimal import Decimal
from rest_framework import serializers
from .models import Booking

PHONE_PATTERN = re.compile(r'^[+\d\s\-()]{7,25}$')

ALLOWED_STATUS_TRANSITIONS = {
    Booking.Status.PENDING: {
        Booking.Status.PENDING,
        Booking.Status.CONFIRMED,
        Booking.Status.ONGOING,
        Booking.Status.COMPLETED,
        Booking.Status.CANCELLED,
    },
    Booking.Status.CONFIRMED: {
        Booking.Status.PENDING,
        Booking.Status.CONFIRMED,
        Booking.Status.ONGOING,
        Booking.Status.COMPLETED,
        Booking.Status.CANCELLED,
    },
    Booking.Status.ONGOING: {
        Booking.Status.ONGOING,
        Booking.Status.COMPLETED,
        Booking.Status.CANCELLED,
    },
    Booking.Status.COMPLETED: {
        Booking.Status.COMPLETED,
    },
    Booking.Status.CANCELLED: {
        Booking.Status.CANCELLED,
        Booking.Status.PENDING,
    },
}


class BookingSerializer(serializers.ModelSerializer):
    created_by_name = serializers.SerializerMethodField()
    created_by_email = serializers.EmailField(source='created_by.email', read_only=True)
    updated_by_name = serializers.SerializerMethodField()
    updated_by_email = serializers.EmailField(source='updated_by.email', read_only=True)
    organization_name = serializers.CharField(source='organization.name', read_only=True)

    class Meta:
        model = Booking
        fields = (
            'id',
            'booking_reference',
            'category',
            'status',
            'organization',
            'organization_name',
            'created_by',
            'created_by_name',
            'created_by_email',
            'updated_by',
            'updated_by_name',
            'updated_by_email',
            'created_at',
            'updated_at',
            # Customer
            'customer_name',
            'customer_phone',
            'customer_email',
            'customer_alt_phone',
            # Travel
            'destination',
            'trip_start_date',
            'trip_end_date',
            'number_of_travellers',
            'travel_notes',
            'itinerary_description',
            # Hotel
            'hotel_name',
            'hotel_location',
            'hotel_contact_number',
            'check_in_date',
            'check_out_date',
            'number_of_rooms',
            'room_type',
            'special_hotel_instructions',
            # Financial
            'total_amount',
            'advance_amount',
            'remaining_amount',
        )
        read_only_fields = (
            'id',
            'booking_reference',
            'organization',
            'organization_name',
            'created_by',
            'created_by_name',
            'created_by_email',
            'updated_by',
            'updated_by_name',
            'updated_by_email',
            'created_at',
            'updated_at',
            'remaining_amount',
        )

    def get_created_by_name(self, obj):
        if not obj.created_by:
            return ''
        full = f'{obj.created_by.first_name} {obj.created_by.last_name}'.strip()
        return full or obj.created_by.username or obj.created_by.email

    def get_updated_by_name(self, obj):
        if not obj.updated_by:
            return ''
        full = f'{obj.updated_by.first_name} {obj.updated_by.last_name}'.strip()
        return full or obj.updated_by.username or obj.updated_by.email

    def validate_customer_name(self, value):
        cleaned = (value or '').strip()
        if not cleaned:
            raise serializers.ValidationError('Customer full name is required.')
        return cleaned

    def validate_customer_phone(self, value):
        cleaned = (value or '').strip()
        if not PHONE_PATTERN.match(cleaned):
            raise serializers.ValidationError('Enter a valid mobile number (7 to 25 characters).')
        return cleaned

    def validate_customer_alt_phone(self, value):
        cleaned = (value or '').strip()
        if cleaned and not PHONE_PATTERN.match(cleaned):
            raise serializers.ValidationError('Enter a valid alternate contact number.')
        return cleaned

    def validate_hotel_contact_number(self, value):
        cleaned = (value or '').strip()
        if cleaned and not PHONE_PATTERN.match(cleaned):
            raise serializers.ValidationError('Enter a valid hotel contact number.')
        return cleaned

    def validate(self, attrs):
        instance = self.instance
        errors = {}

        category = attrs.get('category', instance.category if instance else Booking.Category.COMBINED)
        next_status = attrs.get('status', instance.status if instance else Booking.Status.PENDING)

        if instance and 'status' in attrs:
            allowed = ALLOWED_STATUS_TRANSITIONS.get(instance.status, set())
            if next_status not in allowed:
                errors['status'] = (
                    f'Cannot change booking status from {instance.status} to {next_status}.'
                )

        # Dates validation
        trip_start = attrs.get('trip_start_date', instance.trip_start_date if instance else None)
        trip_end = attrs.get('trip_end_date', instance.trip_end_date if instance else None)
        if trip_start and trip_end and trip_end < trip_start:
            errors['trip_end_date'] = 'Trip end date cannot be earlier than trip start date.'

        check_in = attrs.get('check_in_date', instance.check_in_date if instance else None)
        check_out = attrs.get('check_out_date', instance.check_out_date if instance else None)
        if check_in and check_out and check_out < check_in:
            errors['check_out_date'] = 'Check-out date cannot be earlier than check-in date.'

        # Category-based conditional requirements
        destination = (
            attrs.get('destination', instance.destination if instance else '') or ''
        ).strip()
        hotel_name = (
            attrs.get('hotel_name', instance.hotel_name if instance else '') or ''
        ).strip()

        if category in (Booking.Category.TRIP, Booking.Category.COMBINED):
            if not destination:
                errors['destination'] = 'Destination is required for Trip and Combined bookings.'
            if not trip_start:
                errors['trip_start_date'] = 'Trip start date is required for Trip and Combined bookings.'

        if category in (Booking.Category.HOTEL, Booking.Category.COMBINED):
            if not hotel_name:
                errors['hotel_name'] = 'Hotel name is required for Hotel and Combined bookings.'
            if not check_in:
                errors['check_in_date'] = 'Check-in date is required for Hotel and Combined bookings.'
            if not check_out:
                errors['check_out_date'] = 'Check-out date is required for Hotel and Combined bookings.'

        # Financial validation
        total = attrs.get('total_amount', instance.total_amount if instance else Decimal('0.00'))
        advance = attrs.get('advance_amount', instance.advance_amount if instance else Decimal('0.00'))
        if total is not None and total < Decimal('0.00'):
            errors['total_amount'] = 'Total booking amount cannot be negative.'
        if advance is not None and advance < Decimal('0.00'):
            errors['advance_amount'] = 'Advance amount cannot be negative.'
        if total is not None and advance is not None and advance > total:
            errors['advance_amount'] = 'Advance amount cannot exceed total booking amount.'

        if errors:
            raise serializers.ValidationError(errors)

        return attrs
