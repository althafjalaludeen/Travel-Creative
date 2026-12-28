from datetime import datetime, time, timedelta, timezone as dt_timezone
from zoneinfo import ZoneInfo

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from sync.models import SyncChange
from sync.services import (
    SyncConflictError,
    acquire_org_sync_lock,
    allocate_cursor_and_record_change,
)
from .models import (
    BookingReminderRule,
    OrganizationReminderSettings,
    Reminder,
)
from .serializers import ReminderSerializer

DEFAULT_TZ = ZoneInfo('Asia/Kolkata')


def get_or_create_org_settings(organization):
    settings_obj, _ = OrganizationReminderSettings.objects.get_or_create(
        organization=organization,
        defaults={
            'default_reminder_time': time(7, 0),
            'default_days_before': 1,
            'timezone': 'Asia/Kolkata',
            'short_stay_max_hours': 36,
        },
    )
    return settings_obj


def get_org_tz(org_settings):
    try:
        return ZoneInfo(org_settings.timezone or 'Asia/Kolkata')
    except Exception:
        return DEFAULT_TZ


def combine_in_tz(d, t, tz):
    return datetime.combine(d, t, tzinfo=tz)


def is_qualifying_short_stay(stop, short_stay_max_hours=36, tz=DEFAULT_TZ):
    if not (stop.check_in_date and stop.check_in_time and stop.check_out_date and stop.check_out_time):
        return False
    ci_dt = combine_in_tz(stop.check_in_date, stop.check_in_time, tz)
    co_dt = combine_in_tz(stop.check_out_date, stop.check_out_time, tz)
    if co_dt <= ci_dt:
        return False
    return (co_dt - ci_dt) <= timedelta(hours=short_stay_max_hours)


def ensure_default_rules_for_booking(booking, org_settings):
    """Create default rules without overwriting explicit employee/booking overrides."""
    if booking.trip_start_date:
        has_trip_rule = BookingReminderRule.objects.filter(
            booking=booking,
            stop__isnull=True,
            event_type=BookingReminderRule.EventType.TRIP_START,
        ).exists()
        if not has_trip_rule:
            BookingReminderRule.objects.create(
                booking=booking,
                stop=None,
                event_type=BookingReminderRule.EventType.TRIP_START,
                rule_type=BookingReminderRule.RuleType.DAYS_BEFORE,
                offset_value=org_settings.default_days_before,
                delivery_time=org_settings.default_reminder_time,
                is_enabled=True,
                is_explicit_override=False,
            )

    tz = get_org_tz(org_settings)
    for stop in booking.stops.all().order_by('order', 'id'):
        has_hotel = bool((stop.hotel_name or '').strip() or stop.check_in_date or stop.check_out_date)
        if not has_hotel:
            continue

        if stop.check_in_date:
            has_ci_rule = BookingReminderRule.objects.filter(
                booking=booking,
                stop=stop,
                event_type=BookingReminderRule.EventType.HOTEL_CHECK_IN,
            ).exists()
            if not has_ci_rule:
                BookingReminderRule.objects.create(
                    booking=booking,
                    stop=stop,
                    event_type=BookingReminderRule.EventType.HOTEL_CHECK_IN,
                    rule_type=BookingReminderRule.RuleType.DAYS_BEFORE,
                    offset_value=org_settings.default_days_before,
                    delivery_time=org_settings.default_reminder_time,
                    is_enabled=True,
                    is_explicit_override=False,
                )

        if stop.check_out_date:
            has_co_day_rule = BookingReminderRule.objects.filter(
                booking=booking,
                stop=stop,
                event_type=BookingReminderRule.EventType.HOTEL_CHECK_OUT,
                rule_type=BookingReminderRule.RuleType.DAYS_BEFORE,
            ).exists()
            if not has_co_day_rule:
                BookingReminderRule.objects.create(
                    booking=booking,
                    stop=stop,
                    event_type=BookingReminderRule.EventType.HOTEL_CHECK_OUT,
                    rule_type=BookingReminderRule.RuleType.DAYS_BEFORE,
                    offset_value=org_settings.default_days_before,
                    delivery_time=org_settings.default_reminder_time,
                    is_enabled=True,
                    is_explicit_override=False,
                )

            short_rule = BookingReminderRule.objects.filter(
                booking=booking,
                stop=stop,
                event_type=BookingReminderRule.EventType.HOTEL_CHECK_OUT,
                rule_type=BookingReminderRule.RuleType.HOURS_BEFORE,
                offset_value=2,
            ).first()
            if (
                short_rule is None
                and org_settings.enable_short_stay_checkout_default
                and is_qualifying_short_stay(stop, org_settings.short_stay_max_hours, tz)
            ):
                BookingReminderRule.objects.create(
                    booking=booking,
                    stop=stop,
                    event_type=BookingReminderRule.EventType.HOTEL_CHECK_OUT,
                    rule_type=BookingReminderRule.RuleType.HOURS_BEFORE,
                    offset_value=2,
                    delivery_time=None,
                    is_enabled=True,
                    is_explicit_override=False,
                )


def _compute_rule_datetimes(booking, rule, org_settings, tz):
    delivery_time = rule.delivery_time or org_settings.default_reminder_time

    if rule.event_type == BookingReminderRule.EventType.TRIP_START:
        if not booking.trip_start_date:
            return None, None
        event_local = combine_in_tz(booking.trip_start_date, time(9, 0), tz)
        sched_date = booking.trip_start_date - timedelta(days=rule.offset_value)
        sched_local = combine_in_tz(sched_date, delivery_time, tz)
        return event_local.astimezone(dt_timezone.utc), sched_local.astimezone(dt_timezone.utc)

    stop = rule.stop
    if not stop:
        return None, None

    if rule.event_type == BookingReminderRule.EventType.HOTEL_CHECK_IN:
        if not stop.check_in_date:
            return None, None
        ci_time = stop.check_in_time or time(14, 0)
        event_local = combine_in_tz(stop.check_in_date, ci_time, tz)
        if rule.rule_type == BookingReminderRule.RuleType.HOURS_BEFORE:
            sched_local = event_local - timedelta(hours=rule.offset_value)
        else:
            sched_date = stop.check_in_date - timedelta(days=rule.offset_value)
            sched_local = combine_in_tz(sched_date, delivery_time, tz)
        return event_local.astimezone(dt_timezone.utc), sched_local.astimezone(dt_timezone.utc)

    if rule.event_type == BookingReminderRule.EventType.HOTEL_CHECK_OUT:
        if not stop.check_out_date:
            return None, None
        if rule.rule_type == BookingReminderRule.RuleType.HOURS_BEFORE:
            if not stop.check_out_time:
                return None, None
            event_local = combine_in_tz(stop.check_out_date, stop.check_out_time, tz)
            sched_local = event_local - timedelta(hours=rule.offset_value)
            return event_local.astimezone(dt_timezone.utc), sched_local.astimezone(dt_timezone.utc)

        co_time = stop.check_out_time or time(11, 0)
        event_local = combine_in_tz(stop.check_out_date, co_time, tz)
        sched_date = stop.check_out_date - timedelta(days=rule.offset_value)
        sched_local = combine_in_tz(sched_date, delivery_time, tz)
        return event_local.astimezone(dt_timezone.utc), sched_local.astimezone(dt_timezone.utc)

    return None, None


def _emit_reminder_sync_change(sync_state, reminder):
    if sync_state is None:
        return
    payload = ReminderSerializer(reminder).data
    allocate_cursor_and_record_change(
        sync_state=sync_state,
        entity_type=SyncChange.EntityType.REMINDER,
        entity_sync_id=reminder.sync_id,
        operation=SyncChange.Operation.UPSERT,
        version=reminder.version,
        payload=payload,
    )


def sync_booking_reminders(booking, sync_state=None):
    """
    Synchronize Reminder rows for a booking.
    Caller must already be inside transaction.atomic() and hold Organization -> OrganizationSyncState locks
    when sync_state is passed.
    """
    pending_statuses = [
        Reminder.Status.SCHEDULED,
        Reminder.Status.DUE,
        Reminder.Status.SNOOZED,
    ]

    if booking.deleted_at is not None or booking.status in ('CANCELLED', 'COMPLETED'):
        to_cancel = list(
            Reminder.objects.select_for_update()
            .filter(booking=booking, status__in=pending_statuses)
            .order_by('id')
        )
        for rem in to_cancel:
            rem.status = Reminder.Status.CANCELLED
            rem.version += 1
            rem.save(update_fields=['status', 'version', 'updated_at'])
            _emit_reminder_sync_change(sync_state, rem)
        return

    org_settings = get_or_create_org_settings(booking.organization)
    tz = get_org_tz(org_settings)
    ensure_default_rules_for_booking(booking, org_settings)

    now = timezone.now()
    active_rule_ids = set()
    changed_reminders = []

    rules = (
        BookingReminderRule.objects.filter(booking=booking, is_enabled=True)
        .select_related('stop')
        .order_by('id')
    )

    for rule in rules:
        event_dt, sched_dt = _compute_rule_datetimes(booking, rule, org_settings, tz)
        if not event_dt or not sched_dt or event_dt <= now:
            continue

        active_rule_ids.add(rule.id)
        desired_status = Reminder.Status.DUE if sched_dt <= now else Reminder.Status.SCHEDULED
        dedupe_key = f'b:{booking.id}:s:{rule.stop_id or 0}:r:{rule.id}'

        existing = (
            Reminder.objects.select_for_update()
            .filter(organization=booking.organization, dedupe_key=dedupe_key)
            .exclude(status=Reminder.Status.CANCELLED)
            .first()
        )

        if existing:
            if existing.status in pending_statuses and (
                existing.event_datetime != event_dt
                or existing.scheduled_for != sched_dt
                or existing.status != desired_status
            ):
                existing.event_datetime = event_dt
                existing.scheduled_for = sched_dt
                existing.status = desired_status
                existing.version += 1
                existing.save(
                    update_fields=['event_datetime', 'scheduled_for', 'status', 'version', 'updated_at']
                )
                changed_reminders.append(existing)
        else:
            created = Reminder.objects.create(
                organization=booking.organization,
                booking=booking,
                stop=rule.stop,
                rule=rule,
                event_type=rule.event_type,
                rule_type=rule.rule_type,
                event_datetime=event_dt,
                scheduled_for=sched_dt,
                status=desired_status,
                dedupe_key=dedupe_key,
            )
            changed_reminders.append(created)

    orphaned = list(
        Reminder.objects.select_for_update()
        .filter(booking=booking, status__in=pending_statuses)
        .exclude(rule_id__in=active_rule_ids)
        .order_by('id')
    )
    for rem in orphaned:
        rem.status = Reminder.Status.CANCELLED
        rem.version += 1
        rem.save(update_fields=['status', 'version', 'updated_at'])
        changed_reminders.append(rem)

    for rem in sorted(changed_reminders, key=lambda r: r.id):
        _emit_reminder_sync_change(sync_state, rem)


@transaction.atomic
def _transition_reminder_status(user, reminder_id, target_status, snoozed_until=None, expected_version=None):
    _, sync_state = acquire_org_sync_lock(user.organization)
    reminder = get_object_or_404(
        Reminder.objects.select_for_update(),
        pk=reminder_id,
        organization=user.organization,
        booking__deleted_at__isnull=True,
    )
    if expected_version is not None and reminder.version != expected_version:
        raise SyncConflictError(
            detail='Reminder was modified by another device.',
            entity_type=SyncChange.EntityType.REMINDER,
            entity_sync_id=reminder.sync_id,
            expected_version=expected_version,
            server_version=reminder.version,
            server_record=ReminderSerializer(reminder).data,
        )

    if target_status == Reminder.Status.ACKNOWLEDGED and reminder.status == Reminder.Status.ACKNOWLEDGED:
        return reminder
    if target_status == Reminder.Status.DISMISSED and reminder.status == Reminder.Status.DISMISSED:
        return reminder
    if (
        target_status == Reminder.Status.SNOOZED
        and reminder.status == Reminder.Status.SNOOZED
        and reminder.snoozed_until == snoozed_until
    ):
        return reminder

    now = timezone.now()
    reminder.status = target_status
    update_fields = ['status', 'updated_at']

    if target_status == Reminder.Status.ACKNOWLEDGED:
        reminder.acknowledged_at = now
        reminder.acknowledged_by = user
        update_fields.extend(['acknowledged_at', 'acknowledged_by'])
    elif target_status == Reminder.Status.DISMISSED:
        reminder.dismissed_at = now
        reminder.dismissed_by = user
        update_fields.extend(['dismissed_at', 'dismissed_by'])
    elif target_status == Reminder.Status.SNOOZED:
        reminder.snoozed_until = snoozed_until
        update_fields.append('snoozed_until')

    reminder.version += 1
    update_fields.append('version')
    reminder.save(update_fields=update_fields)
    _emit_reminder_sync_change(sync_state, reminder)
    return reminder


def acknowledge_reminder(user, reminder_id, expected_version=None):
    return _transition_reminder_status(
        user, reminder_id, Reminder.Status.ACKNOWLEDGED, expected_version=expected_version
    )


def dismiss_reminder(user, reminder_id, expected_version=None):
    return _transition_reminder_status(
        user, reminder_id, Reminder.Status.DISMISSED, expected_version=expected_version
    )


def snooze_reminder(user, reminder_id, snoozed_until, expected_version=None):
    return _transition_reminder_status(
        user,
        reminder_id,
        Reminder.Status.SNOOZED,
        snoozed_until=snoozed_until,
        expected_version=expected_version,
    )
