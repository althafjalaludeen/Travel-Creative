import uuid
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError as DRFValidationError

from reminders.services import sync_booking_reminders
from sync.models import SyncChange
from sync.services import (
    SyncConflictError,
    acquire_org_sync_lock,
    allocate_cursor_and_record_change,
    parse_client_uuid,
)
from .models import Booking, Destination, Hotel, ItineraryStop
from .serializers import BookingSerializer, DestinationSerializer, HotelSerializer


def _require_org_member(user):
    if not (user and user.is_authenticated and user.is_active and user.organization_id):
        raise PermissionDenied('You must belong to an active organization.')


def _check_unique_sync_id(model_cls, sync_id, field_name='sync_id'):
    if sync_id and model_cls.objects.filter(sync_id=sync_id).exists():
        raise DRFValidationError({field_name: 'This sync_id is already in use.'})


def _sync_booking_summary_from_stops(booking):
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
        booking.check_in_time = first_hotel.check_in_time
        booking.check_out_date = first_hotel.check_out_date
        booking.check_out_time = first_hotel.check_out_time
        booking.number_of_rooms = first_hotel.number_of_rooms
        booking.room_type = first_hotel.room_type
    else:
        booking.hotel_name = ''
        booking.hotel_location = ''
        booking.hotel_contact_number = ''
        booking.check_in_date = None
        booking.check_in_time = None
        booking.check_out_date = None
        booking.check_out_time = None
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
            'check_in_time',
            'check_out_date',
            'check_out_time',
            'number_of_rooms',
            'room_type',
            'updated_at',
        ]
    )


def _create_destination_locked(org, sync_state, user, data, request=None):
    client_sync_id = parse_client_uuid(data.pop('sync_id', None), 'sync_id')
    _check_unique_sync_id(Destination, client_sync_id)

    dest = Destination.objects.create(
        organization=org,
        created_by=user,
        updated_by=user,
        **({'sync_id': client_sync_id} if client_sync_id else {}),
        **data,
    )
    payload = DestinationSerializer(dest, context={'request': request}).data
    allocate_cursor_and_record_change(
        sync_state=sync_state,
        entity_type=SyncChange.EntityType.DESTINATION,
        entity_sync_id=dest.sync_id,
        operation=SyncChange.Operation.UPSERT,
        version=dest.version,
        payload=payload,
    )
    return dest


def _create_hotel_locked(org, sync_state, user, data, request=None):
    client_sync_id = parse_client_uuid(data.pop('sync_id', None), 'sync_id')
    _check_unique_sync_id(Hotel, client_sync_id)

    hotel = Hotel.objects.create(
        organization=org,
        created_by=user,
        updated_by=user,
        **({'sync_id': client_sync_id} if client_sync_id else {}),
        **data,
    )
    payload = HotelSerializer(hotel, context={'request': request}).data
    allocate_cursor_and_record_change(
        sync_state=sync_state,
        entity_type=SyncChange.EntityType.HOTEL,
        entity_sync_id=hotel.sync_id,
        operation=SyncChange.Operation.UPSERT,
        version=hotel.version,
        payload=payload,
    )
    return hotel


def _resolve_directory_links_locked(stop_data, org, sync_state, user, request=None):
    save_dest = stop_data.pop('save_destination_to_directory', False)
    save_hotel = stop_data.pop('save_hotel_to_directory', False)

    dest_obj = stop_data.get('destination')
    dest_name = (stop_data.get('destination_name') or '').strip()
    if save_dest and not dest_obj and dest_name:
        dest_obj = Destination.objects.filter(
            organization=org,
            deleted_at__isnull=True,
            name__iexact=dest_name,
        ).first()
        if not dest_obj:
            dest_obj = _create_destination_locked(
                org, sync_state, user, {'name': dest_name}, request=request
            )
        stop_data['destination'] = dest_obj

    hotel_obj = stop_data.get('hotel')
    hotel_name = (stop_data.get('hotel_name') or '').strip()
    if save_hotel and not hotel_obj and hotel_name:
        hotel_loc = (stop_data.get('hotel_location') or dest_name or '').strip()
        hotel_obj = Hotel.objects.filter(
            organization=org,
            deleted_at__isnull=True,
            name__iexact=hotel_name,
            destination_name__iexact=hotel_loc,
        ).first()
        if not hotel_obj:
            hotel_obj = _create_hotel_locked(
                org,
                sync_state,
                user,
                {
                    'destination': dest_obj,
                    'destination_name': hotel_loc,
                    'name': hotel_name,
                    'address': hotel_loc,
                    'contact_number': (stop_data.get('hotel_contact_number') or '').strip(),
                    'available_room_types': (stop_data.get('room_type') or '').strip(),
                    'notes': (stop_data.get('hotel_instructions') or '').strip(),
                },
                request=request,
            )
        stop_data['hotel'] = hotel_obj

    return stop_data


@transaction.atomic
def create_destination(user, data, request=None):
    _require_org_member(user)
    org, sync_state = acquire_org_sync_lock(user.organization)
    return _create_destination_locked(org, sync_state, user, dict(data), request=request)


@transaction.atomic
def update_destination(user, dest_id, data, expected_version=None, request=None):
    _require_org_member(user)
    org, sync_state = acquire_org_sync_lock(user.organization)
    dest = get_object_or_404(
        Destination.objects.select_for_update(),
        pk=dest_id,
        organization=org,
    )
    if dest.deleted_at is not None:
        raise SyncConflictError(
            detail='Destination has been deleted.',
            code='ENTITY_DELETED',
            entity_type=SyncChange.EntityType.DESTINATION,
            entity_sync_id=dest.sync_id,
            expected_version=expected_version,
            server_version=dest.version,
        )
    if expected_version is not None and dest.version != expected_version:
        raise SyncConflictError(
            detail='Destination was modified by another device.',
            entity_type=SyncChange.EntityType.DESTINATION,
            entity_sync_id=dest.sync_id,
            expected_version=expected_version,
            server_version=dest.version,
            server_record=DestinationSerializer(dest, context={'request': request}).data,
        )

    changed = False
    for attr, value in data.items():
        if getattr(dest, attr) != value:
            setattr(dest, attr, value)
            changed = True

    if not changed:
        return dest

    dest.updated_by = user
    dest.version += 1
    dest.save()
    payload = DestinationSerializer(dest, context={'request': request}).data
    allocate_cursor_and_record_change(
        sync_state=sync_state,
        entity_type=SyncChange.EntityType.DESTINATION,
        entity_sync_id=dest.sync_id,
        operation=SyncChange.Operation.UPSERT,
        version=dest.version,
        payload=payload,
    )
    return dest


@transaction.atomic
def soft_delete_destination(user, dest_id, expected_version=None):
    _require_org_member(user)
    org, sync_state = acquire_org_sync_lock(user.organization)
    dest = get_object_or_404(
        Destination.objects.select_for_update(),
        pk=dest_id,
        organization=org,
    )
    if dest.deleted_at is not None:
        raise SyncConflictError(
            detail='Destination is already deleted.',
            code='ALREADY_DELETED',
            entity_type=SyncChange.EntityType.DESTINATION,
            entity_sync_id=dest.sync_id,
            expected_version=expected_version,
            server_version=dest.version,
        )
    if expected_version is not None and dest.version != expected_version:
        raise SyncConflictError(
            detail='Destination was modified by another device.',
            entity_type=SyncChange.EntityType.DESTINATION,
            entity_sync_id=dest.sync_id,
            expected_version=expected_version,
            server_version=dest.version,
            server_record=DestinationSerializer(dest).data,
        )
    if (
        dest.itinerary_stops.filter(booking__deleted_at__isnull=True).exists()
        or dest.hotels.filter(deleted_at__isnull=True).exists()
    ):
        raise DRFValidationError(
            {
                'detail': (
                    'This destination is referenced by existing bookings or hotels. '
                    'Deactivate it (is_active=false) instead of deleting.'
                )
            }
        )

    dest.deleted_at = timezone.now()
    dest.updated_by = user
    dest.version += 1
    dest.save(update_fields=['deleted_at', 'updated_by', 'version', 'updated_at'])
    allocate_cursor_and_record_change(
        sync_state=sync_state,
        entity_type=SyncChange.EntityType.DESTINATION,
        entity_sync_id=dest.sync_id,
        operation=SyncChange.Operation.DELETE,
        version=dest.version,
        payload=None,
    )
    return dest


@transaction.atomic
def create_hotel(user, data, request=None):
    _require_org_member(user)
    org, sync_state = acquire_org_sync_lock(user.organization)
    return _create_hotel_locked(org, sync_state, user, dict(data), request=request)


@transaction.atomic
def update_hotel(user, hotel_id, data, expected_version=None, request=None):
    _require_org_member(user)
    org, sync_state = acquire_org_sync_lock(user.organization)
    hotel = get_object_or_404(
        Hotel.objects.select_for_update(),
        pk=hotel_id,
        organization=org,
    )
    if hotel.deleted_at is not None:
        raise SyncConflictError(
            detail='Hotel has been deleted.',
            code='ENTITY_DELETED',
            entity_type=SyncChange.EntityType.HOTEL,
            entity_sync_id=hotel.sync_id,
            expected_version=expected_version,
            server_version=hotel.version,
        )
    if expected_version is not None and hotel.version != expected_version:
        raise SyncConflictError(
            detail='Hotel was modified by another device.',
            entity_type=SyncChange.EntityType.HOTEL,
            entity_sync_id=hotel.sync_id,
            expected_version=expected_version,
            server_version=hotel.version,
            server_record=HotelSerializer(hotel, context={'request': request}).data,
        )

    changed = False
    for attr, value in data.items():
        if getattr(hotel, attr) != value:
            setattr(hotel, attr, value)
            changed = True

    if not changed:
        return hotel

    hotel.updated_by = user
    hotel.version += 1
    hotel.save()
    payload = HotelSerializer(hotel, context={'request': request}).data
    allocate_cursor_and_record_change(
        sync_state=sync_state,
        entity_type=SyncChange.EntityType.HOTEL,
        entity_sync_id=hotel.sync_id,
        operation=SyncChange.Operation.UPSERT,
        version=hotel.version,
        payload=payload,
    )
    return hotel


@transaction.atomic
def soft_delete_hotel(user, hotel_id, expected_version=None):
    _require_org_member(user)
    org, sync_state = acquire_org_sync_lock(user.organization)
    hotel = get_object_or_404(
        Hotel.objects.select_for_update(),
        pk=hotel_id,
        organization=org,
    )
    if hotel.deleted_at is not None:
        raise SyncConflictError(
            detail='Hotel is already deleted.',
            code='ALREADY_DELETED',
            entity_type=SyncChange.EntityType.HOTEL,
            entity_sync_id=hotel.sync_id,
            expected_version=expected_version,
            server_version=hotel.version,
        )
    if expected_version is not None and hotel.version != expected_version:
        raise SyncConflictError(
            detail='Hotel was modified by another device.',
            entity_type=SyncChange.EntityType.HOTEL,
            entity_sync_id=hotel.sync_id,
            expected_version=expected_version,
            server_version=hotel.version,
            server_record=HotelSerializer(hotel).data,
        )
    if hotel.itinerary_stops.filter(booking__deleted_at__isnull=True).exists():
        raise DRFValidationError(
            {
                'detail': (
                    'This hotel is referenced by existing bookings. '
                    'Deactivate it (is_active=false) instead of deleting.'
                )
            }
        )

    hotel.deleted_at = timezone.now()
    hotel.updated_by = user
    hotel.version += 1
    hotel.save(update_fields=['deleted_at', 'updated_by', 'version', 'updated_at'])
    allocate_cursor_and_record_change(
        sync_state=sync_state,
        entity_type=SyncChange.EntityType.HOTEL,
        entity_sync_id=hotel.sync_id,
        operation=SyncChange.Operation.DELETE,
        version=hotel.version,
        payload=None,
    )
    return hotel


@transaction.atomic
def create_booking(user, data, stops_data=None, request=None):
    _require_org_member(user)
    org, sync_state = acquire_org_sync_lock(user.organization)

    booking_fields = dict(data)
    client_sync_id = parse_client_uuid(booking_fields.pop('sync_id', None), 'sync_id')
    _check_unique_sync_id(Booking, client_sync_id, 'sync_id')

    booking = Booking.objects.create(
        organization=org,
        created_by=user,
        updated_by=user,
        **({'sync_id': client_sync_id} if client_sync_id else {}),
        **booking_fields,
    )

    if stops_data is not None:
        seen_stop_uuids = set()
        for idx, raw_stop in enumerate(stops_data, start=1):
            stop_data = dict(raw_stop)
            stop_data.pop('id', None)
            stop_uid = parse_client_uuid(stop_data.pop('sync_id', None), 'stops.sync_id')
            if stop_uid:
                if stop_uid in seen_stop_uuids:
                    raise DRFValidationError({'stops': 'Duplicate stop sync_id in itinerary.'})
                seen_stop_uuids.add(stop_uid)
                _check_unique_sync_id(ItineraryStop, stop_uid, 'stops.sync_id')
            stop_data['order'] = stop_data.get('order') or idx
            stop_data = _resolve_directory_links_locked(
                stop_data, org, sync_state, user, request=request
            )
            ItineraryStop.objects.create(
                booking=booking,
                **({'sync_id': stop_uid} if stop_uid else {}),
                **stop_data,
            )
        _sync_booking_summary_from_stops(booking)
    else:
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

    # Emit BOOKING UPSERT before REMINDER UPSERTs
    booking.refresh_from_db()
    payload = BookingSerializer(booking, context={'request': request}).data
    allocate_cursor_and_record_change(
        sync_state=sync_state,
        entity_type=SyncChange.EntityType.BOOKING,
        entity_sync_id=booking.sync_id,
        operation=SyncChange.Operation.UPSERT,
        version=booking.version,
        payload=payload,
    )

    sync_booking_reminders(booking, sync_state=sync_state)
    return booking


@transaction.atomic
def update_booking(user, booking_id, data, expected_version=None, request=None):
    """Ordinary partial update: preserves existing stops when stops are omitted."""
    _require_org_member(user)
    org, sync_state = acquire_org_sync_lock(user.organization)
    booking = get_object_or_404(
        Booking.objects.select_for_update(),
        pk=booking_id,
        organization=org,
    )
    if booking.deleted_at is not None:
        raise SyncConflictError(
            detail='Booking has been deleted.',
            code='ENTITY_DELETED',
            entity_type=SyncChange.EntityType.BOOKING,
            entity_sync_id=booking.sync_id,
            expected_version=expected_version,
            server_version=booking.version,
        )
    if expected_version is not None and booking.version != expected_version:
        raise SyncConflictError(
            detail='Booking was modified by another device.',
            entity_type=SyncChange.EntityType.BOOKING,
            entity_sync_id=booking.sync_id,
            expected_version=expected_version,
            server_version=booking.version,
            server_record=BookingSerializer(booking, context={'request': request}).data,
        )

    changed = False
    for attr, value in data.items():
        if getattr(booking, attr) != value:
            setattr(booking, attr, value)
            changed = True

    if not changed:
        return booking

    booking.updated_by = user
    booking.version += 1
    booking.save()

    payload = BookingSerializer(booking, context={'request': request}).data
    allocate_cursor_and_record_change(
        sync_state=sync_state,
        entity_type=SyncChange.EntityType.BOOKING,
        entity_sync_id=booking.sync_id,
        operation=SyncChange.Operation.UPSERT,
        version=booking.version,
        payload=payload,
    )
    sync_booking_reminders(booking, sync_state=sync_state)
    return booking


@transaction.atomic
def replace_booking_stops(user, booking_id, stops_data, expected_version=None, data=None, request=None):
    """Explicit aggregate stop replacement (replace_stops=true)."""
    _require_org_member(user)
    if not isinstance(stops_data, list) or len(stops_data) == 0:
        raise DRFValidationError({'stops': 'At least one itinerary stop is required.'})

    org, sync_state = acquire_org_sync_lock(user.organization)
    booking = get_object_or_404(
        Booking.objects.select_for_update(),
        pk=booking_id,
        organization=org,
    )
    if booking.deleted_at is not None:
        raise SyncConflictError(
            detail='Booking has been deleted.',
            code='ENTITY_DELETED',
            entity_type=SyncChange.EntityType.BOOKING,
            entity_sync_id=booking.sync_id,
            expected_version=expected_version,
            server_version=booking.version,
        )
    if expected_version is not None and booking.version != expected_version:
        raise SyncConflictError(
            detail='Booking was modified by another device.',
            entity_type=SyncChange.EntityType.BOOKING,
            entity_sync_id=booking.sync_id,
            expected_version=expected_version,
            server_version=booking.version,
            server_record=BookingSerializer(booking, context={'request': request}).data,
        )

    if data:
        for attr, value in data.items():
            setattr(booking, attr, value)

    existing_stops = list(ItineraryStop.objects.select_for_update().filter(booking=booking).order_by('id'))
    by_id = {s.id: s for s in existing_stops}
    by_sync_id = {s.sync_id: s for s in existing_stops}
    kept_ids = set()
    seen_ids = set()
    seen_sync_ids = set()

    for idx, raw_stop in enumerate(stops_data, start=1):
        stop_data = dict(raw_stop)
        stop_id = stop_data.pop('id', None)
        stop_uid = parse_client_uuid(stop_data.pop('sync_id', None), 'stops.sync_id')
        stop_data['order'] = stop_data.get('order') or idx

        if stop_id is not None:
            if stop_id in seen_ids:
                raise DRFValidationError({'stops': f'Duplicate stop id {stop_id}.'})
            seen_ids.add(stop_id)
            if stop_id not in by_id:
                raise DRFValidationError({'stops': f'Stop id {stop_id} does not belong to this booking.'})

        if stop_uid is not None:
            if stop_uid in seen_sync_ids:
                raise DRFValidationError({'stops': f'Duplicate stop sync_id {stop_uid}.'})
            seen_sync_ids.add(stop_uid)

        stop_data = _resolve_directory_links_locked(
            stop_data, org, sync_state, user, request=request
        )

        target = None
        if stop_uid is not None and stop_uid in by_sync_id:
            target = by_sync_id[stop_uid]
        elif stop_id is not None and stop_id in by_id:
            target = by_id[stop_id]

        if target is not None:
            if stop_uid is not None and target.sync_id != stop_uid:
                raise DRFValidationError({'stops': 'Cannot change an existing stop sync_id.'})
            for k, v in stop_data.items():
                setattr(target, k, v)
            if target.is_migrated_legacy:
                target.migrated_modified = True
            target.save()
            kept_ids.add(target.id)
        else:
            if stop_uid is not None:
                _check_unique_sync_id(ItineraryStop, stop_uid, 'stops.sync_id')
            created = ItineraryStop.objects.create(
                booking=booking,
                **({'sync_id': stop_uid} if stop_uid else {}),
                **stop_data,
            )
            kept_ids.add(created.id)

    booking.stops.exclude(id__in=kept_ids).delete()
    booking.updated_by = user
    booking.version += 1
    booking.save()
    _sync_booking_summary_from_stops(booking)

    booking.refresh_from_db()
    payload = BookingSerializer(booking, context={'request': request}).data
    allocate_cursor_and_record_change(
        sync_state=sync_state,
        entity_type=SyncChange.EntityType.BOOKING,
        entity_sync_id=booking.sync_id,
        operation=SyncChange.Operation.UPSERT,
        version=booking.version,
        payload=payload,
    )
    sync_booking_reminders(booking, sync_state=sync_state)
    return booking


@transaction.atomic
def soft_delete_booking(user, booking_id, expected_version=None):
    _require_org_member(user)
    if user.role != 'ADMIN':
        raise PermissionDenied('Only organization administrators can delete bookings.')

    org, sync_state = acquire_org_sync_lock(user.organization)
    booking = get_object_or_404(
        Booking.objects.select_for_update(),
        pk=booking_id,
        organization=org,
    )
    if booking.deleted_at is not None:
        raise SyncConflictError(
            detail='Booking is already deleted.',
            code='ALREADY_DELETED',
            entity_type=SyncChange.EntityType.BOOKING,
            entity_sync_id=booking.sync_id,
            expected_version=expected_version,
            server_version=booking.version,
        )
    if expected_version is not None and booking.version != expected_version:
        raise SyncConflictError(
            detail='Booking was modified by another device.',
            entity_type=SyncChange.EntityType.BOOKING,
            entity_sync_id=booking.sync_id,
            expected_version=expected_version,
            server_version=booking.version,
            server_record=BookingSerializer(booking).data,
        )

    booking.deleted_at = timezone.now()
    booking.updated_by = user
    booking.version += 1
    booking.save(update_fields=['deleted_at', 'updated_by', 'version', 'updated_at'])

    allocate_cursor_and_record_change(
        sync_state=sync_state,
        entity_type=SyncChange.EntityType.BOOKING,
        entity_sync_id=booking.sync_id,
        operation=SyncChange.Operation.DELETE,
        version=booking.version,
        payload=None,
    )
    sync_booking_reminders(booking, sync_state=sync_state)
    return booking
