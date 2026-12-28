import re
from decimal import Decimal
from django.db import transaction
from rest_framework import serializers
from .models import Booking, Destination, Hotel, ItineraryStop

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


class DestinationSerializer(serializers.ModelSerializer):
    sync_id = serializers.UUIDField(required=False)

    class Meta:
        model = Destination
        fields = (
            'id',
            'sync_id',
            'version',
            'name',
            'state',
            'country',
            'notes',
            'is_active',
            'created_at',
            'updated_at',
        )
        read_only_fields = ('id', 'version', 'created_at', 'updated_at')

    def validate_name(self, value):
        cleaned = (value or '').strip()
        if not cleaned:
            raise serializers.ValidationError('Destination name is required.')
        return cleaned

    def validate(self, attrs):
        request = self.context.get('request')
        org = request.user.organization if request else (self.instance.organization if self.instance else None)
        name = attrs.get('name', self.instance.name if self.instance else '').strip()
        state = attrs.get('state', self.instance.state if self.instance else '').strip()
        country = attrs.get('country', self.instance.country if self.instance else 'India').strip()

        if org and name:
            qs = Destination.objects.filter(
                organization=org,
                deleted_at__isnull=True,
                name__iexact=name,
                state__iexact=state,
                country__iexact=country,
            )
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    {'name': 'This destination already exists in your organization directory.'}
                )
        attrs['name'] = name
        attrs['state'] = state
        attrs['country'] = country
        return attrs


class HotelSerializer(serializers.ModelSerializer):
    sync_id = serializers.UUIDField(required=False)
    destination_label = serializers.CharField(source='destination.name', read_only=True)
    destination_sync_id = serializers.SerializerMethodField()

    class Meta:
        model = Hotel
        fields = (
            'id',
            'sync_id',
            'version',
            'destination',
            'destination_sync_id',
            'destination_label',
            'destination_name',
            'name',
            'address',
            'contact_number',
            'email',
            'website',
            'available_room_types',
            'notes',
            'is_active',
            'created_at',
            'updated_at',
        )
        read_only_fields = (
            'id',
            'version',
            'destination_sync_id',
            'destination_label',
            'created_at',
            'updated_at',
        )

    def get_destination_sync_id(self, obj):
        return str(obj.destination.sync_id) if obj.destination_id else None

    def validate_name(self, value):
        cleaned = (value or '').strip()
        if not cleaned:
            raise serializers.ValidationError('Hotel name is required.')
        return cleaned

    def validate_contact_number(self, value):
        cleaned = (value or '').strip()
        if cleaned and not PHONE_PATTERN.match(cleaned):
            raise serializers.ValidationError('Enter a valid hotel contact number.')
        return cleaned

    def validate(self, attrs):
        request = self.context.get('request')
        org = request.user.organization if request else (self.instance.organization if self.instance else None)

        dest = attrs.get('destination', self.instance.destination if self.instance else None)
        if dest and org and dest.organization_id != org.id:
            raise serializers.ValidationError(
                {'destination': 'Selected destination does not belong to your organization.'}
            )

        dest_name = (
            attrs.get('destination_name', self.instance.destination_name if self.instance else '')
            or (dest.name if dest else '')
        ).strip()

        name = attrs.get('name', self.instance.name if self.instance else '').strip()
        if org and name:
            qs = Hotel.objects.filter(
                organization=org,
                deleted_at__isnull=True,
                name__iexact=name,
                destination_name__iexact=dest_name,
            )
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    {'name': 'A hotel with this name and destination already exists in your directory.'}
                )

        attrs['name'] = name
        attrs['destination_name'] = dest_name
        return attrs


class ItineraryStopSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False)
    sync_id = serializers.UUIDField(required=False)
    destination_sync_id = serializers.SerializerMethodField()
    hotel_sync_id = serializers.SerializerMethodField()
    save_hotel_to_directory = serializers.BooleanField(write_only=True, required=False, default=False)
    save_destination_to_directory = serializers.BooleanField(write_only=True, required=False, default=False)

    class Meta:
        model = ItineraryStop
        fields = (
            'id',
            'sync_id',
            'order',
            'destination',
            'destination_sync_id',
            'destination_name',
            'arrival_date',
            'departure_date',
            'hotel',
            'hotel_sync_id',
            'hotel_name',
            'hotel_location',
            'hotel_contact_number',
            'check_in_date',
            'check_in_time',
            'check_out_date',
            'check_out_time',
            'number_of_rooms',
            'room_type',
            'hotel_instructions',
            'notes',
            'is_migrated_legacy',
            'migrated_modified',
            'save_hotel_to_directory',
            'save_destination_to_directory',
        )
        read_only_fields = (
            'destination_sync_id',
            'hotel_sync_id',
            'is_migrated_legacy',
            'migrated_modified',
        )

    def get_destination_sync_id(self, obj):
        return str(obj.destination.sync_id) if obj.destination_id else None

    def get_hotel_sync_id(self, obj):
        return str(obj.hotel.sync_id) if obj.hotel_id else None

    def validate_hotel_contact_number(self, value):
        cleaned = (value or '').strip()
        if cleaned and not PHONE_PATTERN.match(cleaned):
            raise serializers.ValidationError('Enter a valid hotel contact number.')
        return cleaned

    def validate(self, attrs):
        errors = {}
        request = self.context.get('request')
        org = request.user.organization if request else None

        dest = attrs.get('destination')
        if dest and org and dest.organization_id != org.id:
            errors['destination'] = 'Selected destination does not belong to your organization.'

        hotel = attrs.get('hotel')
        if hotel and org and hotel.organization_id != org.id:
            errors['hotel'] = 'Selected hotel does not belong to your organization.'

        dest_name = (attrs.get('destination_name') or (dest.name if dest else '') or '').strip()
        hotel_name = (attrs.get('hotel_name') or '').strip()
        if not dest_name and not hotel_name:
            errors['destination_name'] = 'Each itinerary stop must have a destination or hotel.'

        arrival = attrs.get('arrival_date')
        departure = attrs.get('departure_date')
        if arrival and departure and departure < arrival:
            errors['departure_date'] = 'Departure date cannot be earlier than arrival date.'

        check_in = attrs.get('check_in_date')
        check_in_time = attrs.get('check_in_time')
        check_out = attrs.get('check_out_date')
        check_out_time = attrs.get('check_out_time')
        if check_in and check_out:
            if check_out < check_in:
                errors['check_out_date'] = 'Hotel check-out date cannot be earlier than check-in date.'
            elif check_out == check_in and check_in_time and check_out_time and check_out_time <= check_in_time:
                errors['check_out_time'] = 'Hotel check-out time must be after check-in time on the same day.'

        # Stop-hotel date consistency
        if arrival and check_in and check_in < arrival:
            errors['check_in_date'] = 'Hotel check-in date cannot be earlier than stop arrival date.'
        if departure and check_out and check_out > departure:
            errors['check_out_date'] = 'Hotel check-out date cannot be after stop departure date.'

        if errors:
            raise serializers.ValidationError(errors)

        attrs['destination_name'] = dest_name
        attrs['hotel_name'] = hotel_name
        return attrs


class BookingSerializer(serializers.ModelSerializer):
    sync_id = serializers.UUIDField(required=False)
    created_by_name = serializers.SerializerMethodField()
    created_by_email = serializers.EmailField(source='created_by.email', read_only=True)
    updated_by_name = serializers.SerializerMethodField()
    updated_by_email = serializers.EmailField(source='updated_by.email', read_only=True)
    organization_name = serializers.CharField(source='organization.name', read_only=True)
    stops = ItineraryStopSerializer(many=True, required=False)

    class Meta:
        model = Booking
        fields = (
            'id',
            'sync_id',
            'version',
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
            # Summary Travel & Hotel (kept synced for overview/list compatibility)
            'destination',
            'trip_start_date',
            'trip_end_date',
            'number_of_travellers',
            'travel_notes',
            'itinerary_description',
            'hotel_name',
            'hotel_location',
            'hotel_contact_number',
            'check_in_date',
            'check_in_time',
            'check_out_date',
            'check_out_time',
            'number_of_rooms',
            'room_type',
            'special_hotel_instructions',
            # Multi-stop itinerary
            'stops',
            # Financial
            'total_amount',
            'advance_amount',
            'remaining_amount',
        )
        read_only_fields = (
            'id',
            'version',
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

        # Legacy flat date validation (for backward-compatible callers)
        trip_start = attrs.get('trip_start_date', instance.trip_start_date if instance else None)
        trip_end = attrs.get('trip_end_date', instance.trip_end_date if instance else None)
        if trip_start and trip_end and trip_end < trip_start:
            errors['trip_end_date'] = 'Trip end date cannot be earlier than trip start date.'

        check_in = attrs.get('check_in_date', instance.check_in_date if instance else None)
        check_out = attrs.get('check_out_date', instance.check_out_date if instance else None)
        if check_in and check_out and check_out < check_in:
            errors['check_out_date'] = 'Check-out date cannot be earlier than check-in date.'

        stops = attrs.get('stops')
        if stops is not None:
            if len(stops) == 0:
                errors['stops'] = 'At least one itinerary stop is required.'
            else:
                # Cross-stop chronological validation
                ordered_stops = sorted(
                    enumerate(stops),
                    key=lambda pair: pair[1].get('order', pair[0] + 1),
                )
                prev_end = None
                for idx, stop in ordered_stops:
                    eff_start = stop.get('arrival_date') or stop.get('check_in_date')
                    eff_end = stop.get('departure_date') or stop.get('check_out_date') or eff_start
                    if prev_end and eff_start and eff_start < prev_end:
                        errors['stops'] = (
                            f'Stop #{idx + 1} ({stop.get("destination_name") or "Stop"}) '
                            f'starts ({eff_start}) before the previous stop ends ({prev_end}).'
                        )
                        break
                    if eff_end:
                        prev_end = eff_end

                if category in (Booking.Category.HOTEL, Booking.Category.COMBINED):
                    has_hotel = any((s.get('hotel_name') or '').strip() for s in stops)
                    if not has_hotel:
                        errors['stops'] = (
                            'At least one itinerary stop must include hotel details for '
                            'Hotel or Combined bookings.'
                        )
        elif not instance:
            # Legacy flat creation without stops array
            destination = (attrs.get('destination') or '').strip()
            hotel_name = (attrs.get('hotel_name') or '').strip()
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

    def _resolve_directory_links(self, stop_data, org, user):
        save_dest = stop_data.pop('save_destination_to_directory', False)
        save_hotel = stop_data.pop('save_hotel_to_directory', False)

        dest_obj = stop_data.get('destination')
        dest_name = (stop_data.get('destination_name') or '').strip()
        if save_dest and not dest_obj and dest_name:
            dest_obj = Destination.objects.filter(
                organization=org,
                name__iexact=dest_name,
            ).first()
            if not dest_obj:
                dest_obj = Destination.objects.create(
                    organization=org,
                    name=dest_name,
                    created_by=user,
                    updated_by=user,
                )
            stop_data['destination'] = dest_obj

        hotel_obj = stop_data.get('hotel')
        hotel_name = (stop_data.get('hotel_name') or '').strip()
        if save_hotel and not hotel_obj and hotel_name:
            hotel_loc = (stop_data.get('hotel_location') or dest_name or '').strip()
            hotel_obj = Hotel.objects.filter(
                organization=org,
                name__iexact=hotel_name,
                destination_name__iexact=hotel_loc,
            ).first()
            if not hotel_obj:
                hotel_obj = Hotel.objects.create(
                    organization=org,
                    destination=dest_obj,
                    destination_name=hotel_loc,
                    name=hotel_name,
                    address=hotel_loc,
                    contact_number=(stop_data.get('hotel_contact_number') or '').strip(),
                    available_room_types=(stop_data.get('room_type') or '').strip(),
                    notes=(stop_data.get('hotel_instructions') or '').strip(),
                    created_by=user,
                    updated_by=user,
                )
            stop_data['hotel'] = hotel_obj

        return stop_data

    def _sync_booking_summary_from_stops(self, booking):
        stops = list(booking.stops.all().order_by('order', 'arrival_date', 'id'))
        if not stops:
            return

        dest_names = []
        for s in stops:
            name = (s.destination_name or '').strip()
            if name and (not dest_names or dest_names[-1].lower() != name.lower()):
                dest_names.append(name)

        start_dates = [s.arrival_date or s.check_in_date for s in stops if (s.arrival_date or s.check_in_date)]
        end_dates = [s.departure_date or s.check_out_date for s in stops if (s.departure_date or s.check_out_date)]
        hotel_stops = [s for s in stops if (s.hotel_name or '').strip()]

        booking.destination = ' → '.join(dest_names)[:255]
        booking.trip_start_date = min(start_dates) if start_dates else None
        booking.trip_end_date = max(end_dates) if end_dates else None

        if hotel_stops:
            first_hotel = hotel_stops[0]
            booking.hotel_name = first_hotel.hotel_name
            booking.hotel_location = first_hotel.hotel_location
            booking.hotel_contact_number = first_hotel.hotel_contact_number
            booking.check_in_date = first_hotel.check_in_date
            booking.check_out_date = first_hotel.check_out_date
            booking.number_of_rooms = first_hotel.number_of_rooms
            booking.room_type = first_hotel.room_type
        else:
            booking.hotel_name = ''
            booking.hotel_location = ''
            booking.hotel_contact_number = ''
            booking.check_in_date = None
            booking.check_out_date = None
            booking.number_of_rooms = None
            booking.room_type = ''

        booking.save(
            update_fields=[
                'destination',
                'trip_start_date',
                'trip_end_date',
                'hotel_name',
                'hotel_location',
                'hotel_contact_number',
                'check_in_date',
                'check_out_date',
                'number_of_rooms',
                'room_type',
                'updated_at',
            ]
        )

    @transaction.atomic
    def create(self, validated_data):
        stops_data = validated_data.pop('stops', None)
        booking = Booking.objects.create(**validated_data)
        user = validated_data['created_by']
        org = validated_data['organization']

        if stops_data is not None:
            for idx, raw_stop in enumerate(stops_data, start=1):
                stop_data = dict(raw_stop)
                stop_data.pop('id', None)
                stop_data['order'] = stop_data.get('order') or idx
                stop_data = self._resolve_directory_links(stop_data, org, user)
                ItineraryStop.objects.create(booking=booking, **stop_data)
            self._sync_booking_summary_from_stops(booking)
        else:
            # Create initial ItineraryStop from flat legacy fields
            has_stop_data = any([
                booking.destination,
                booking.hotel_name,
                booking.trip_start_date,
                booking.check_in_date,
            ])
            if has_stop_data:
                ItineraryStop.objects.create(
                    booking=booking,
                    order=1,
                    destination_name=booking.destination or booking.hotel_location,
                    arrival_date=booking.trip_start_date or booking.check_in_date,
                    departure_date=booking.trip_end_date or booking.check_out_date,
                    hotel_name=booking.hotel_name,
                    hotel_location=booking.hotel_location,
                    hotel_contact_number=booking.hotel_contact_number,
                    check_in_date=booking.check_in_date,
                    check_in_time=booking.check_in_time,
                    check_out_date=booking.check_out_date,
                    check_out_time=booking.check_out_time,
                    number_of_rooms=booking.number_of_rooms,
                    room_type=booking.room_type,
                    hotel_instructions=booking.special_hotel_instructions,
                    notes=booking.itinerary_description,
                )

        from reminders.services import sync_booking_reminders
        sync_booking_reminders(booking)

        return booking

    @transaction.atomic
    def update(self, instance, validated_data):
        stops_data = validated_data.pop('stops', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()

        if stops_data is not None:
            user = validated_data.get('updated_by') or instance.updated_by
            org = instance.organization
            existing_by_id = {s.id: s for s in instance.stops.all()}
            kept_ids = set()

            for idx, raw_stop in enumerate(stops_data, start=1):
                stop_data = dict(raw_stop)
                stop_id = stop_data.pop('id', None)
                stop_data['order'] = stop_data.get('order') or idx
                stop_data = self._resolve_directory_links(stop_data, org, user)

                if stop_id and stop_id in existing_by_id:
                    stop_obj = existing_by_id[stop_id]
                    for k, v in stop_data.items():
                        setattr(stop_obj, k, v)
                    if stop_obj.is_migrated_legacy:
                        stop_obj.migrated_modified = True
                    stop_obj.save()
                    kept_ids.add(stop_id)
                else:
                    created = ItineraryStop.objects.create(booking=instance, **stop_data)
                    kept_ids.add(created.id)

            # Remove stops explicitly removed by employee
            instance.stops.exclude(id__in=kept_ids).delete()
            self._sync_booking_summary_from_stops(instance)

        from reminders.services import sync_booking_reminders
        sync_booking_reminders(instance)

        return instance
