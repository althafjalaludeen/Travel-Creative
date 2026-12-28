import hashlib
import json
import logging
import math
import uuid
from datetime import timedelta
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, connection, transaction
from django.db.models import Prefetch
from django.utils import timezone
from rest_framework.exceptions import ValidationError as DRFValidationError

logger = logging.getLogger(__name__)

from organizations.models import Organization
from .models import (
    OrganizationSyncState,
    SyncChange,
    SyncMutationLog,
    SyncSnapshotItem,
    SyncSnapshotSession,
)

SNAPSHOT_TTL_MINUTES = 30
SNAPSHOT_BULK_BATCH_SIZE = 500


class SyncStateMissingError(Exception):
    """Raised when an active organization unexpectedly lacks OrganizationSyncState."""


class SyncStateCorruptedError(Exception):
    """Raised when OrganizationSyncState violates cursor range invariants."""


class SyncCursorExpiredError(Exception):
    """Raised when requested_cursor < min_valid_cursor."""

    def __init__(self, min_valid_cursor, latest_cursor):
        super().__init__('A new initial snapshot is required.')
        self.min_valid_cursor = min_valid_cursor
        self.latest_cursor = latest_cursor


class SyncCursorAheadError(Exception):
    """Raised when requested_cursor > latest_cursor."""

    def __init__(self, min_valid_cursor, latest_cursor):
        super().__init__('The requested cursor is ahead of the organization synchronization state.')
        self.min_valid_cursor = min_valid_cursor
        self.latest_cursor = latest_cursor


class SyncEntityNotFoundError(Exception):
    """Raised when target entity or required related UUID does not exist in organization."""

    def __init__(self, detail='Entity not found.', code='ENTITY_NOT_FOUND'):
        super().__init__(detail)
        self.detail = detail
        self.code = code


class SyncUUIDCollisionError(Exception):
    """Raised when a client-generated entity_sync_id already exists."""

    def __init__(self, detail='Entity sync_id already exists.'):
        super().__init__(detail)
        self.detail = detail


class SyncConflictError(Exception):
    """Raised when optimistic concurrency version check fails or entity is deleted."""

    def __init__(
        self,
        detail,
        code='VERSION_CONFLICT',
        entity_type=None,
        entity_sync_id=None,
        expected_version=None,
        server_version=None,
        server_record=None,
    ):
        super().__init__(detail)
        self.detail = detail
        self.code = code
        self.entity_type = entity_type
        self.entity_sync_id = str(entity_sync_id) if entity_sync_id else None
        self.expected_version = expected_version
        self.server_version = server_version
        self.server_record = server_record

    def to_dict(self):
        return {
            'code': self.code,
            'detail': self.detail,
            'entity_type': self.entity_type,
            'entity_sync_id': self.entity_sync_id,
            'expected_version': self.expected_version,
            'server_version': self.server_version,
            'server_record': self.server_record,
        }


class IdempotencyConflictError(Exception):
    """Raised when a client_mutation_id is reused with a different request payload."""

    def __init__(self, detail='Idempotency key reused with a different request payload.'):
        super().__init__(detail)
        self.detail = detail


class IdempotencyPermissionError(Exception):
    """Raised when a different user attempts to replay another user's mutation ID."""

    def __init__(self, detail='You cannot replay another user mutation ID.'):
        super().__init__(detail)
        self.detail = detail


def ensure_org_sync_state(organization):
    """Idempotently ensure OrganizationSyncState exists for an organization."""
    state, _ = OrganizationSyncState.objects.get_or_create(
        organization=organization,
        defaults={'latest_cursor': 0, 'min_valid_cursor': 0},
    )
    return state


def acquire_org_sync_lock(organization):
    """
    Canonical lock acquisition Step 1 & 2:
    1. Lock Organization row
    2. Lock OrganizationSyncState row
    Must be called inside transaction.atomic().
    """
    org = Organization.objects.select_for_update().get(pk=organization.pk)
    ensure_org_sync_state(org)
    sync_state = OrganizationSyncState.objects.select_for_update().get(organization=org)
    return org, sync_state


def allocate_cursor_and_record_change(
    sync_state,
    entity_type,
    entity_sync_id,
    operation,
    version,
    payload=None,
):
    """
    Canonical lock Step 6:
    Increment OrganizationSyncState.latest_cursor and insert SyncChange atomically.
    Caller must already hold acquire_org_sync_lock(organization).
    """
    sync_state.latest_cursor += 1
    sync_state.save(update_fields=['latest_cursor', 'updated_at'])

    return SyncChange.objects.create(
        organization_id=sync_state.organization_id,
        cursor=sync_state.latest_cursor,
        entity_type=entity_type,
        entity_sync_id=entity_sync_id,
        operation=operation,
        version=version,
        payload=payload if operation == SyncChange.Operation.UPSERT else None,
    )


def compute_request_hash(
    method,
    route_key,
    entity_type,
    entity_sync_id=None,
    expected_version=None,
    body=None,
):
    envelope = {
        'method': str(method).upper(),
        'route': str(route_key),
        'entity_type': str(entity_type),
        'entity_sync_id': str(entity_sync_id) if entity_sync_id else None,
        'expected_version': expected_version,
        'body': body if body is not None else {},
    }
    canonical = json.dumps(envelope, sort_keys=True, separators=(',', ':'), default=str)
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def parse_client_uuid(raw_value, field_name='sync_id'):
    """Validate optional client-generated UUID or return None."""
    if raw_value is None or raw_value == '':
        return None
    if isinstance(raw_value, uuid.UUID):
        return raw_value
    try:
        return uuid.UUID(str(raw_value))
    except (ValueError, TypeError) as exc:
        raise DRFValidationError({field_name: f'Invalid UUID for {field_name}.'}) from exc


def execute_idempotent_mutation(
    organization,
    user,
    client_mutation_id,
    entity_type,
    entity_sync_id,
    request_hash,
    fn,
):
    """
    Execute a business mutation with persistent idempotency inside transaction.atomic().
    Acquires Organization -> OrganizationSyncState locks first.
    fn(org, sync_state) -> (http_status, response_payload, resolved_entity_sync_id)
    """
    cid = parse_client_uuid(client_mutation_id, field_name='Idempotency-Key')
    if cid is None:
        raise DRFValidationError({'Idempotency-Key': 'A valid UUID Idempotency-Key is required.'})

    with transaction.atomic():
        org, sync_state = acquire_org_sync_lock(organization)

        existing = SyncMutationLog.objects.filter(
            organization=org,
            client_mutation_id=cid,
        ).first()
        if existing:
            if existing.user_id != user.id:
                raise IdempotencyPermissionError()
            if existing.request_hash != request_hash:
                raise IdempotencyConflictError()
            return existing.http_status, existing.response_payload, True

        result_status = SyncMutationLog.ResultStatus.APPLIED
        http_status = 200
        response_payload = {}
        resolved_sync_id = entity_sync_id or uuid.uuid4()

        try:
            with transaction.atomic():
                http_status, response_payload, resolved_sync_id = fn(org, sync_state)
        except SyncConflictError as exc:
            result_status = SyncMutationLog.ResultStatus.CONFLICT
            http_status = 409
            response_payload = exc.to_dict()
        except DRFValidationError as exc:
            result_status = SyncMutationLog.ResultStatus.VALIDATION_ERROR
            http_status = 400
            response_payload = exc.detail if isinstance(exc.detail, dict) else {'detail': exc.detail}
        except PermissionDenied as exc:
            result_status = SyncMutationLog.ResultStatus.FORBIDDEN
            http_status = 403
            response_payload = {'detail': str(exc) or 'Permission denied.'}
        except IntegrityError as exc:
            result_status = SyncMutationLog.ResultStatus.VALIDATION_ERROR
            http_status = 400
            response_payload = {'detail': f'Database integrity error: {exc}'}

        SyncMutationLog.objects.create(
            organization=org,
            client_mutation_id=cid,
            user=user,
            entity_type=entity_type,
            entity_sync_id=resolved_sync_id,
            request_hash=request_hash,
            result_status=result_status,
            http_status=http_status,
            response_payload=response_payload,
        )
        return http_status, response_payload, False


def create_snapshot_session(user, page_size=100):
    """
    Create a materialized, organization- and user-scoped SyncSnapshotSession
    inside a PostgreSQL REPEATABLE READ transaction without acquiring org write locks.
    """
    if not (user and user.is_authenticated and user.is_active and user.organization_id):
        raise PermissionDenied('You must belong to an active organization.')

    from bookings.models import Booking, Destination, Hotel, ItineraryStop
    from bookings.serializers import BookingSerializer, DestinationSerializer, HotelSerializer
    from reminders.models import Reminder
    from reminders.serializers import ReminderSerializer

    org_id = user.organization_id
    use_repeatable_read = (
        connection.vendor == 'postgresql' and not connection.in_atomic_block
    )

    with transaction.atomic():
        if use_repeatable_read:
            with connection.cursor() as cursor:
                cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')

        sync_state = OrganizationSyncState.objects.filter(organization_id=org_id).first()
        if sync_state is None:
            raise SyncStateMissingError('Organization synchronization state is missing.')
        if sync_state.min_valid_cursor < 0 or sync_state.latest_cursor < sync_state.min_valid_cursor:
            raise SyncStateCorruptedError('Organization synchronization cursor state is invalid.')

        snapshot_cursor = sync_state.latest_cursor

        destinations = list(
            Destination.objects.filter(
                organization_id=org_id,
                deleted_at__isnull=True,
            ).order_by('sync_id')
        )
        hotels = list(
            Hotel.objects.filter(
                organization_id=org_id,
                deleted_at__isnull=True,
            )
            .select_related('destination')
            .order_by('sync_id')
        )
        bookings = list(
            Booking.objects.filter(
                organization_id=org_id,
                deleted_at__isnull=True,
            )
            .select_related('organization', 'created_by', 'updated_by')
            .prefetch_related(
                Prefetch(
                    'stops',
                    queryset=ItineraryStop.objects.select_related('destination', 'hotel').order_by(
                        'order', 'arrival_date', 'id'
                    ),
                )
            )
            .order_by('sync_id')
        )
        reminders = list(
            Reminder.objects.filter(
                organization_id=org_id,
                booking__deleted_at__isnull=True,
            )
            .select_related('booking', 'stop')
            .prefetch_related('deliveries', 'deliveries__recipient')
            .order_by('sync_id')
        )

        now = timezone.now()
        expires_at = now + timedelta(minutes=SNAPSHOT_TTL_MINUTES)

        items_to_create = []
        seq = 0

        for dest in destinations:
            seq += 1
            items_to_create.append(
                SyncSnapshotItem(
                    seq=seq,
                    entity_type=SyncChange.EntityType.DESTINATION,
                    entity_sync_id=dest.sync_id,
                    entity_version=dest.version,
                    payload=DestinationSerializer(dest).data,
                )
            )

        for hotel in hotels:
            seq += 1
            items_to_create.append(
                SyncSnapshotItem(
                    seq=seq,
                    entity_type=SyncChange.EntityType.HOTEL,
                    entity_sync_id=hotel.sync_id,
                    entity_version=hotel.version,
                    payload=HotelSerializer(hotel).data,
                )
            )

        for booking in bookings:
            seq += 1
            items_to_create.append(
                SyncSnapshotItem(
                    seq=seq,
                    entity_type=SyncChange.EntityType.BOOKING,
                    entity_sync_id=booking.sync_id,
                    entity_version=booking.version,
                    payload=BookingSerializer(booking).data,
                )
            )

        for reminder in reminders:
            seq += 1
            items_to_create.append(
                SyncSnapshotItem(
                    seq=seq,
                    entity_type=SyncChange.EntityType.REMINDER,
                    entity_sync_id=reminder.sync_id,
                    entity_version=reminder.version,
                    payload=ReminderSerializer(reminder).data,
                )
            )

        session = SyncSnapshotSession.objects.create(
            organization_id=org_id,
            user=user,
            snapshot_cursor=snapshot_cursor,
            total_items=len(items_to_create),
            expires_at=expires_at,
        )

        if items_to_create:
            for item in items_to_create:
                item.session = session
            SyncSnapshotItem.objects.bulk_create(
                items_to_create,
                batch_size=SNAPSHOT_BULK_BATCH_SIZE,
            )

        total_pages = max(1, math.ceil(session.total_items / page_size))
        return session, page_size, total_pages


def get_pull_changes(user, requested_cursor, limit=100):
    """
    Read-only incremental pull for the authenticated user's organization.
    Uses PostgreSQL REPEATABLE READ without locks to observe a consistent high-water mark.
    """
    if not (user and user.is_authenticated and user.is_active and user.organization_id):
        raise PermissionDenied('You must belong to an active organization.')

    org_id = user.organization_id
    use_repeatable_read = (
        connection.vendor == 'postgresql' and not connection.in_atomic_block
    )

    with transaction.atomic():
        if use_repeatable_read:
            with connection.cursor() as cursor:
                cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')

        sync_state = OrganizationSyncState.objects.filter(organization_id=org_id).first()
        if sync_state is None:
            raise SyncStateMissingError('Organization synchronization state is missing.')
        if sync_state.min_valid_cursor < 0 or sync_state.latest_cursor < sync_state.min_valid_cursor:
            raise SyncStateCorruptedError('Organization synchronization cursor state is invalid.')

        high_water_mark = sync_state.latest_cursor
        min_valid_cursor = sync_state.min_valid_cursor

        if requested_cursor < min_valid_cursor:
            raise SyncCursorExpiredError(min_valid_cursor, high_water_mark)
        if requested_cursor > high_water_mark:
            raise SyncCursorAheadError(min_valid_cursor, high_water_mark)

        rows = list(
            SyncChange.objects.filter(
                organization_id=org_id,
                cursor__gt=requested_cursor,
                cursor__lte=high_water_mark,
            )
            .order_by('cursor')[: limit + 1]
        )

        has_more = len(rows) > limit
        events = rows[:limit]
        next_cursor = events[-1].cursor if events else requested_cursor

        return {
            'from_cursor': requested_cursor,
            'next_cursor': next_cursor,
            'latest_cursor': high_water_mark,
            'min_valid_cursor': min_valid_cursor,
            'has_more': has_more,
            'events': events,
        }


def _resolve_org_destination_by_uuid(org, raw_uuid):
    from bookings.models import Destination

    uid = parse_client_uuid(raw_uuid, 'destination_sync_id')
    if uid is None:
        return None
    dest = Destination.objects.filter(
        organization=org,
        sync_id=uid,
        deleted_at__isnull=True,
    ).first()
    if dest is None:
        raise SyncEntityNotFoundError(
            'Referenced destination was not found in your organization.',
            code='RELATED_ENTITY_NOT_FOUND',
        )
    return dest


def _resolve_org_hotel_by_uuid(org, raw_uuid):
    from bookings.models import Hotel

    uid = parse_client_uuid(raw_uuid, 'hotel_sync_id')
    if uid is None:
        return None
    hotel = Hotel.objects.filter(
        organization=org,
        sync_id=uid,
        deleted_at__isnull=True,
    ).first()
    if hotel is None:
        raise SyncEntityNotFoundError(
            'Referenced hotel was not found in your organization.',
            code='RELATED_ENTITY_NOT_FOUND',
        )
    return hotel


def _normalize_hotel_push_payload(org, raw_payload):
    data = dict(raw_payload or {})
    if 'destination' in data and 'destination_sync_id' in data:
        raise DRFValidationError(
            {'destination_sync_id': 'Provide destination_sync_id only, not integer destination.'}
        )
    if 'destination' in data and data['destination'] is not None:
        raise DRFValidationError(
            {'destination': 'Offline push must use destination_sync_id instead of integer ID.'}
        )
    if 'destination_sync_id' in data:
        dest_raw = data.pop('destination_sync_id')
        if dest_raw is None or dest_raw == '':
            data['destination'] = None
        else:
            data['destination'] = _resolve_org_destination_by_uuid(org, dest_raw).id
    return data


def _normalize_stops_push_payload(org, raw_stops):
    if not isinstance(raw_stops, list):
        raise DRFValidationError({'stops': 'stops must be a list.'})
    normalized = []
    for raw_stop in raw_stops:
        if not isinstance(raw_stop, dict):
            raise DRFValidationError({'stops': 'Each stop must be a JSON object.'})
        stop = dict(raw_stop)
        if 'destination' in stop and stop['destination'] is not None:
            raise DRFValidationError(
                {'stops': 'Offline push must use destination_sync_id instead of integer destination.'}
            )
        if 'hotel' in stop and stop['hotel'] is not None:
            raise DRFValidationError(
                {'stops': 'Offline push must use hotel_sync_id instead of integer hotel.'}
            )
        if 'destination_sync_id' in stop:
            dest_raw = stop.pop('destination_sync_id')
            if dest_raw is None or dest_raw == '':
                stop['destination'] = None
            else:
                dest_obj = _resolve_org_destination_by_uuid(org, dest_raw)
                stop['destination'] = dest_obj.id
                if not (stop.get('destination_name') or '').strip():
                    stop['destination_name'] = dest_obj.name
        if 'hotel_sync_id' in stop:
            hotel_raw = stop.pop('hotel_sync_id')
            if hotel_raw is None or hotel_raw == '':
                stop['hotel'] = None
            else:
                hotel_obj = _resolve_org_hotel_by_uuid(org, hotel_raw)
                stop['hotel'] = hotel_obj.id
                if not (stop.get('hotel_name') or '').strip():
                    stop['hotel_name'] = hotel_obj.name
        normalized.append(stop)
    return normalized


def _dispatch_single_push_mutation(org, user, mutation, request=None):
    """
    Execute a single validated push mutation inside an already-locked org transaction.
    Returns (result_status, push_status, entity_version, payload_dict).
    """
    from bookings.models import Booking, Destination, Hotel
    from bookings.serializers import BookingSerializer, DestinationSerializer, HotelSerializer
    from bookings.services import (
        create_booking,
        create_destination,
        create_hotel,
        replace_booking_stops,
        soft_delete_booking,
        soft_delete_destination,
        soft_delete_hotel,
        update_booking,
        update_destination,
        update_hotel,
    )
    from reminders.models import Reminder
    from reminders.serializers import ReminderSerializer, SnoozeSerializer
    from reminders.services import acknowledge_reminder, dismiss_reminder, snooze_reminder

    entity_type = mutation['entity_type']
    operation = mutation['operation']
    entity_sync_id = mutation['entity_sync_id']
    expected_version = mutation.get('expected_version')
    raw_payload = dict(mutation.get('payload') or {})

    if entity_type == SyncChange.EntityType.DESTINATION:
        if operation == 'CREATE':
            if Destination.objects.filter(sync_id=entity_sync_id).exists():
                raise SyncUUIDCollisionError('A destination with this sync_id already exists.')
            ser = DestinationSerializer(data=raw_payload, context={'request': request})
            ser.is_valid(raise_exception=True)
            data = dict(ser.validated_data)
            data['sync_id'] = entity_sync_id
            dest = create_destination(user, data, request=request)
            return (
                SyncMutationLog.ResultStatus.APPLIED,
                'APPLIED',
                dest.version,
                DestinationSerializer(dest, context={'request': request}).data,
            )

        dest = Destination.objects.filter(organization=org, sync_id=entity_sync_id).first()
        if dest is None:
            raise SyncEntityNotFoundError('Destination not found.')

        if operation == 'UPDATE':
            ser = DestinationSerializer(dest, data=raw_payload, partial=True, context={'request': request})
            ser.is_valid(raise_exception=True)
            prev_ver = dest.version
            updated = update_destination(
                user, dest.id, ser.validated_data, expected_version=expected_version, request=request
            )
            push_status = 'NO_CHANGE' if updated.version == prev_ver else 'APPLIED'
            return (
                SyncMutationLog.ResultStatus.APPLIED,
                push_status,
                updated.version,
                DestinationSerializer(updated, context={'request': request}).data,
            )

        if operation == 'DELETE':
            deleted = soft_delete_destination(user, dest.id, expected_version=expected_version)
            return SyncMutationLog.ResultStatus.APPLIED, 'APPLIED', deleted.version, None

    elif entity_type == SyncChange.EntityType.HOTEL:
        if operation == 'CREATE':
            if Hotel.objects.filter(sync_id=entity_sync_id).exists():
                raise SyncUUIDCollisionError('A hotel with this sync_id already exists.')
            norm = _normalize_hotel_push_payload(org, raw_payload)
            ser = HotelSerializer(data=norm, context={'request': request})
            ser.is_valid(raise_exception=True)
            data = dict(ser.validated_data)
            data['sync_id'] = entity_sync_id
            hotel = create_hotel(user, data, request=request)
            return (
                SyncMutationLog.ResultStatus.APPLIED,
                'APPLIED',
                hotel.version,
                HotelSerializer(hotel, context={'request': request}).data,
            )

        hotel = Hotel.objects.filter(organization=org, sync_id=entity_sync_id).first()
        if hotel is None:
            raise SyncEntityNotFoundError('Hotel not found.')

        if operation == 'UPDATE':
            norm = _normalize_hotel_push_payload(org, raw_payload)
            ser = HotelSerializer(hotel, data=norm, partial=True, context={'request': request})
            ser.is_valid(raise_exception=True)
            prev_ver = hotel.version
            updated = update_hotel(
                user, hotel.id, ser.validated_data, expected_version=expected_version, request=request
            )
            push_status = 'NO_CHANGE' if updated.version == prev_ver else 'APPLIED'
            return (
                SyncMutationLog.ResultStatus.APPLIED,
                push_status,
                updated.version,
                HotelSerializer(updated, context={'request': request}).data,
            )

        if operation == 'DELETE':
            deleted = soft_delete_hotel(user, hotel.id, expected_version=expected_version)
            return SyncMutationLog.ResultStatus.APPLIED, 'APPLIED', deleted.version, None

    elif entity_type == SyncChange.EntityType.BOOKING:
        if operation == 'CREATE':
            if Booking.objects.filter(sync_id=entity_sync_id).exists():
                raise SyncUUIDCollisionError('A booking with this sync_id already exists.')
            if 'stops' in raw_payload and raw_payload['stops'] is not None:
                raw_payload['stops'] = _normalize_stops_push_payload(org, raw_payload['stops'])
            ser = BookingSerializer(data=raw_payload, context={'request': request})
            ser.is_valid(raise_exception=True)
            validated = dict(ser.validated_data)
            validated['sync_id'] = entity_sync_id
            stops_data = validated.pop('stops', None)
            booking = create_booking(user, validated, stops_data=stops_data, request=request)
            return (
                SyncMutationLog.ResultStatus.APPLIED,
                'APPLIED',
                booking.version,
                BookingSerializer(booking, context={'request': request}).data,
            )

        booking = Booking.objects.filter(organization=org, sync_id=entity_sync_id).first()
        if booking is None:
            raise SyncEntityNotFoundError('Booking not found.')

        if operation == 'UPDATE':
            replace_stops = raw_payload.pop('replace_stops', False)
            if not isinstance(replace_stops, bool):
                raise DRFValidationError({'replace_stops': 'replace_stops must be a boolean.'})
            if 'stops' in raw_payload and not replace_stops:
                raise DRFValidationError(
                    {'stops': 'stops cannot be supplied unless replace_stops is true.'}
                )
            if replace_stops:
                if 'stops' not in raw_payload or not isinstance(raw_payload['stops'], list) or len(raw_payload['stops']) == 0:
                    raise DRFValidationError(
                        {'stops': 'At least one itinerary stop is required when replace_stops is true.'}
                    )
                raw_payload['stops'] = _normalize_stops_push_payload(org, raw_payload['stops'])

            ser = BookingSerializer(booking, data=raw_payload, partial=True, context={'request': request})
            ser.is_valid(raise_exception=True)
            validated = dict(ser.validated_data)
            stops_data = validated.pop('stops', None)
            prev_ver = booking.version

            if replace_stops:
                updated = replace_booking_stops(
                    user,
                    booking.id,
                    stops_data,
                    expected_version=expected_version,
                    data=validated,
                    request=request,
                )
            else:
                updated = update_booking(
                    user,
                    booking.id,
                    validated,
                    expected_version=expected_version,
                    request=request,
                )
            push_status = 'NO_CHANGE' if updated.version == prev_ver else 'APPLIED'
            return (
                SyncMutationLog.ResultStatus.APPLIED,
                push_status,
                updated.version,
                BookingSerializer(updated, context={'request': request}).data,
            )

        if operation == 'DELETE':
            deleted = soft_delete_booking(user, booking.id, expected_version=expected_version)
            return SyncMutationLog.ResultStatus.APPLIED, 'APPLIED', deleted.version, None

    elif entity_type == SyncChange.EntityType.REMINDER:
        reminder = Reminder.objects.filter(
            organization=org,
            sync_id=entity_sync_id,
            booking__deleted_at__isnull=True,
        ).first()
        if reminder is None:
            raise SyncEntityNotFoundError('Reminder not found.')

        prev_ver = reminder.version
        if operation == 'ACKNOWLEDGE':
            updated = acknowledge_reminder(user, reminder.id, expected_version=expected_version)
        elif operation == 'DISMISS':
            updated = dismiss_reminder(user, reminder.id, expected_version=expected_version)
        elif operation == 'SNOOZE':
            snooze_ser = SnoozeSerializer(data=raw_payload)
            snooze_ser.is_valid(raise_exception=True)
            updated = snooze_reminder(
                user,
                reminder.id,
                snooze_ser.get_snoozed_until(),
                expected_version=expected_version,
            )
        else:
            raise DRFValidationError({'operation': f'Unsupported reminder operation: {operation}'})

        push_status = 'NO_CHANGE' if updated.version == prev_ver else 'APPLIED'
        return (
            SyncMutationLog.ResultStatus.APPLIED,
            push_status,
            updated.version,
            ReminderSerializer(updated, context={'request': request}).data,
        )

    raise DRFValidationError({'operation': f'Unsupported operation {operation} for {entity_type}.'})


def process_push_batch(user, mutations, request=None):
    """
    Process a validated push batch sequentially, each mutation in its own atomic
    transaction with persistent SyncMutationLog idempotency.
    """
    if not (user and user.is_authenticated and user.is_active and user.organization_id):
        raise PermissionDenied('You must belong to an active organization.')

    results = []
    for mut in mutations:
        cid = mut['client_mutation_id']
        entity_type = mut['entity_type']
        operation = mut['operation']
        entity_sync_id = mut['entity_sync_id']
        expected_version = mut.get('expected_version')
        raw_payload = mut.get('payload')

        req_hash = compute_request_hash(
            method='PUSH',
            route_key=f'sync:push:{entity_type}:{operation}',
            entity_type=entity_type,
            entity_sync_id=entity_sync_id,
            expected_version=expected_version,
            body=raw_payload if raw_payload is not None else {},
        )

        try:
            with transaction.atomic():
                org, _ = acquire_org_sync_lock(user.organization)

                existing = SyncMutationLog.objects.filter(
                    organization=org,
                    client_mutation_id=cid,
                ).first()
                if existing:
                    if existing.user_id != user.id:
                        results.append(
                            {
                                'client_mutation_id': str(cid),
                                'status': 'FORBIDDEN',
                                'entity_type': entity_type,
                                'entity_sync_id': str(entity_sync_id),
                                'replayed': True,
                                'error': {
                                    'code': 'IDEMPOTENCY_FORBIDDEN',
                                    'message': 'You cannot replay another user mutation ID.',
                                },
                            }
                        )
                        continue
                    if existing.request_hash != req_hash:
                        results.append(
                            {
                                'client_mutation_id': str(cid),
                                'status': 'IDEMPOTENCY_MISMATCH',
                                'entity_type': entity_type,
                                'entity_sync_id': str(entity_sync_id),
                                'replayed': True,
                                'error': {
                                    'code': 'IDEMPOTENCY_CONFLICT',
                                    'message': 'Mutation UUID reused with a different request payload.',
                                },
                            }
                        )
                        continue
                    cached = dict(existing.response_payload)
                    cached['replayed'] = True
                    results.append(cached)
                    continue

                log_status = SyncMutationLog.ResultStatus.APPLIED
                http_status = 200
                result_item = None

                try:
                    with transaction.atomic():
                        log_status, push_status, entity_version, payload_out = (
                            _dispatch_single_push_mutation(org, user, mut, request=request)
                        )
                        result_item = {
                            'client_mutation_id': str(cid),
                            'status': push_status,
                            'entity_type': entity_type,
                            'entity_sync_id': str(entity_sync_id),
                            'entity_version': entity_version,
                            'payload': payload_out,
                            'replayed': False,
                        }
                except SyncConflictError as exc:
                    log_status = SyncMutationLog.ResultStatus.CONFLICT
                    http_status = 409
                    result_item = {
                        'client_mutation_id': str(cid),
                        'status': 'CONFLICT',
                        'entity_type': entity_type,
                        'entity_sync_id': str(entity_sync_id),
                        'error': {'code': exc.code, 'message': exc.detail},
                        'replayed': False,
                    }
                    if exc.server_version is not None:
                        result_item['current'] = {
                            'entity_version': exc.server_version,
                            'payload': exc.server_record,
                        }
                except SyncUUIDCollisionError as exc:
                    log_status = SyncMutationLog.ResultStatus.CONFLICT
                    http_status = 409
                    result_item = {
                        'client_mutation_id': str(cid),
                        'status': 'CONFLICT',
                        'entity_type': entity_type,
                        'entity_sync_id': str(entity_sync_id),
                        'error': {'code': 'UUID_CONFLICT', 'message': str(exc)},
                        'replayed': False,
                    }
                except SyncEntityNotFoundError as exc:
                    log_status = SyncMutationLog.ResultStatus.VALIDATION_ERROR
                    http_status = 404
                    result_item = {
                        'client_mutation_id': str(cid),
                        'status': 'NOT_FOUND',
                        'entity_type': entity_type,
                        'entity_sync_id': str(entity_sync_id),
                        'error': {'code': exc.code, 'message': exc.detail},
                        'replayed': False,
                    }
                except DRFValidationError as exc:
                    log_status = SyncMutationLog.ResultStatus.VALIDATION_ERROR
                    http_status = 400
                    result_item = {
                        'client_mutation_id': str(cid),
                        'status': 'INVALID',
                        'entity_type': entity_type,
                        'entity_sync_id': str(entity_sync_id),
                        'error': {
                            'code': 'VALIDATION_ERROR',
                            'message': 'Validation failed.',
                            'details': exc.detail,
                        },
                        'replayed': False,
                    }
                except PermissionDenied as exc:
                    log_status = SyncMutationLog.ResultStatus.FORBIDDEN
                    http_status = 403
                    result_item = {
                        'client_mutation_id': str(cid),
                        'status': 'FORBIDDEN',
                        'entity_type': entity_type,
                        'entity_sync_id': str(entity_sync_id),
                        'error': {
                            'code': 'FORBIDDEN',
                            'message': str(exc) or 'Permission denied.',
                        },
                        'replayed': False,
                    }

                SyncMutationLog.objects.create(
                    organization=org,
                    client_mutation_id=cid,
                    user=user,
                    entity_type=entity_type,
                    entity_sync_id=entity_sync_id,
                    request_hash=req_hash,
                    result_status=log_status,
                    http_status=http_status,
                    response_payload=result_item,
                )
                results.append(result_item)
        except Exception:
            logger.exception('Unexpected error processing push mutation %s', cid)
            results.append(
                {
                    'client_mutation_id': str(cid),
                    'status': 'ERROR',
                    'entity_type': entity_type,
                    'entity_sync_id': str(entity_sync_id),
                    'error': {
                        'code': 'INTERNAL_ERROR',
                        'message': 'An unexpected server error occurred. Safe to retry with the same client_mutation_id.',
                    },
                    'replayed': False,
                }
            )

    return results
