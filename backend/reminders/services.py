from datetime import datetime, time, timedelta, timezone as dt_timezone
from zoneinfo import ZoneInfo

from django.db import transaction
from django.utils import timezone

from .models import (
    BookingReminderRule,
    OrganizationReminderSettings,
    Reminder,
)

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
    for stop in booking.stops.all():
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

            # Optional 2-hour checkout reminder for qualifying short stays (never overrides explicit choice)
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
    """Return (event_datetime_utc, scheduled_for_utc) or (None, None) if not schedulable."""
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


@transaction.atomic
def sync_booking_reminders(booking):
    """Synchronize Reminder rows for a booking inside an atomic transaction."""
    pending_statuses = [
        Reminder.Status.SCHEDULED,
        Reminder.Status.DUE,
        Reminder.Status.SNOOZED,
    ]

    if booking.status in ('CANCELLED', 'COMPLETED'):
        Reminder.objects.filter(
            booking=booking,
            status__in=pending_statuses,
        ).update(status=Reminder.Status.CANCELLED)
        return

    org_settings = get_or_create_org_settings(booking.organization)
    tz = get_org_tz(org_settings)
    ensure_default_rules_for_booking(booking, org_settings)

    now = timezone.now()
    active_rule_ids = set()

    rules = (
        BookingReminderRule.objects.filter(booking=booking, is_enabled=True)
        .select_related('stop')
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
            if existing.status in pending_statuses:
                existing.event_datetime = event_dt
                existing.scheduled_for = sched_dt
                existing.status = desired_status
                existing.save(update_fields=['event_datetime', 'scheduled_for', 'status', 'updated_at'])
        else:
            Reminder.objects.create(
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

    # Cancel any pending reminders whose rule was disabled or removed
    Reminder.objects.filter(
        booking=booking,
        status__in=pending_statuses,
    ).exclude(rule_id__in=active_rule_ids).update(status=Reminder.Status.CANCELLED)
