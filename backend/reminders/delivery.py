import json
import uuid
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from sync.models import SyncChange
from sync.services import acquire_org_sync_lock, allocate_cursor_and_record_change
from .models import (
    NotificationDelivery,
    PushSubscription,
    Reminder,
)
from .serializers import ReminderSerializer
from .services import get_or_create_org_settings

User = get_user_model()
KOLKATA_TZ = ZoneInfo('Asia/Kolkata')
MAX_DELIVERY_ATTEMPTS = 3
CLAIM_LEASE_MINUTES = 5


def _build_reminder_message(reminder):
    booking = reminder.booking
    stop = reminder.stop
    event_dt_local = reminder.event_datetime.astimezone(KOLKATA_TZ)
    event_str = event_dt_local.strftime('%d %b %Y, %I:%M %p IST')

    labels = {
        'TRIP_START': 'Trip Start',
        'HOTEL_CHECK_IN': 'Hotel Check-in',
        'HOTEL_CHECK_OUT': 'Hotel Check-out',
    }
    event_label = labels.get(reminder.event_type, reminder.event_type)
    if reminder.rule_type == 'HOURS_BEFORE':
        event_label = f'{event_label} (2-Hour Notice)'

    location = ''
    if stop:
        location = stop.hotel_name or stop.destination_name or ''
    elif booking.destination:
        location = booking.destination

    subject = f'[TravelCreative] {event_label}: {booking.booking_reference} ({booking.customer_name})'
    body = (
        f'Booking Reference: {booking.booking_reference}\n'
        f'Customer: {booking.customer_name} ({booking.customer_phone})\n'
        f'Event: {event_label}\n'
        f'Event Time: {event_str}\n'
        f'Destination / Hotel: {location or "—"}\n'
        f'Booking Status: {booking.status}\n'
    )
    return subject, body, event_label, event_str, location


def _publish_due_reminders_for_org(org_id, now):
    """
    Transaction 1: Lock Organization -> OrganizationSyncState -> due Reminders.
    Marks reminders SENT, emits REMINDER UPSERT SyncChange, and creates idempotent NotificationDelivery rows.
    """
    from organizations.models import Organization

    published_count = 0
    inapp_sent = 0

    with transaction.atomic():
        org_obj = Organization.objects.filter(pk=org_id).first()
        if not org_obj:
            return 0, 0
        org, sync_state = acquire_org_sync_lock(org_obj)
        org_settings = get_or_create_org_settings(org)

        due_reminders = list(
            Reminder.objects.select_for_update(of=('self',), skip_locked=True)
            .filter(organization=org, booking__deleted_at__isnull=True)
            .filter(
                Q(status=Reminder.Status.DUE)
                | Q(status=Reminder.Status.SCHEDULED, scheduled_for__lte=now)
                | Q(status=Reminder.Status.SNOOZED, snoozed_until__lte=now)
            )
            .exclude(booking__status__in=['CANCELLED', 'COMPLETED'])
            .order_by('id')
        )

        if not due_reminders:
            return 0, 0

        recipients = list(
            User.objects.filter(organization=org, is_active=True)
            .select_related('notification_preference')
            .order_by('id')
        )

        for reminder in due_reminders:
            published_count += 1
            local_date = reminder.scheduled_for.astimezone(KOLKATA_TZ).date().isoformat()
            group_key = f'b:{reminder.booking_id}:d:{local_date}'

            for recipient in recipients:
                pref = getattr(recipient, 'notification_preference', None)
                in_app_ok = org_settings.enable_in_app and (pref.in_app_enabled if pref else True)
                email_ok = org_settings.enable_email and (pref.email_enabled if pref else True)
                push_ok = org_settings.enable_push and (pref.push_enabled if pref else True)

                if in_app_ok:
                    d_inapp, _ = NotificationDelivery.objects.get_or_create(
                        reminder=reminder,
                        recipient=recipient,
                        channel=NotificationDelivery.Channel.IN_APP,
                        defaults={'group_key': group_key},
                    )
                    if d_inapp.status != NotificationDelivery.Status.SENT:
                        d_inapp.attempts += 1
                        d_inapp.status = NotificationDelivery.Status.SENT
                        d_inapp.sent_at = now
                        d_inapp.claimed_at = None
                        d_inapp.claim_token = None
                        d_inapp.save(
                            update_fields=[
                                'attempts',
                                'status',
                                'sent_at',
                                'claimed_at',
                                'claim_token',
                                'updated_at',
                            ]
                        )
                        inapp_sent += 1

                if email_ok:
                    NotificationDelivery.objects.get_or_create(
                        reminder=reminder,
                        recipient=recipient,
                        channel=NotificationDelivery.Channel.EMAIL,
                        defaults={'group_key': group_key},
                    )

                if push_ok:
                    NotificationDelivery.objects.get_or_create(
                        reminder=reminder,
                        recipient=recipient,
                        channel=NotificationDelivery.Channel.PUSH,
                        defaults={'group_key': group_key},
                    )

            reminder.status = Reminder.Status.SENT
            reminder.snoozed_until = None
            reminder.version += 1
            reminder.save(update_fields=['status', 'snoozed_until', 'version', 'updated_at'])

            allocate_cursor_and_record_change(
                sync_state=sync_state,
                entity_type=SyncChange.EntityType.REMINDER,
                entity_sync_id=reminder.sync_id,
                operation=SyncChange.Operation.UPSERT,
                version=reminder.version,
                payload=ReminderSerializer(reminder).data,
            )

    return published_count, inapp_sent


def _claim_external_deliveries(now, limit=50):
    """
    Transaction 2: Short claim transaction for EMAIL/PUSH deliveries.
    Commits claim_token & claimed_at before any external network I/O.
    """
    lease_cutoff = now - timedelta(minutes=CLAIM_LEASE_MINUTES)
    claimed = []

    with transaction.atomic():
        candidates = list(
            NotificationDelivery.objects.select_for_update(of=('self',), skip_locked=True)
            .filter(
                channel__in=[
                    NotificationDelivery.Channel.EMAIL,
                    NotificationDelivery.Channel.PUSH,
                ],
                reminder__booking__deleted_at__isnull=True,
            )
            .exclude(reminder__status='CANCELLED')
            .filter(
                Q(status=NotificationDelivery.Status.PENDING)
                | Q(
                    status=NotificationDelivery.Status.FAILED,
                    attempts__lt=MAX_DELIVERY_ATTEMPTS,
                    next_retry_at__lte=now,
                )
                | Q(
                    status=NotificationDelivery.Status.PROCESSING,
                    claimed_at__lte=lease_cutoff,
                )
            )
            .order_by('id')[:limit]
        )

        for delivery in candidates:
            token = uuid.uuid4()
            delivery.status = NotificationDelivery.Status.PROCESSING
            delivery.claimed_at = now
            delivery.claim_token = token
            delivery.save(update_fields=['status', 'claimed_at', 'claim_token', 'updated_at'])
            claimed.append((delivery.id, token))

    return claimed


def _send_email_external(delivery):
    subject, body, _, _, _ = _build_reminder_message(delivery.reminder)
    email_host = getattr(settings, 'EMAIL_HOST', '')
    if not email_host:
        return False, 'SMTP EMAIL_HOST is not configured.', False

    try:
        send_mail(
            subject=subject,
            message=body,
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@travelcreative.co'),
            recipient_list=[delivery.recipient.email],
            fail_silently=False,
        )
        return True, '', False
    except Exception as exc:
        return False, str(exc)[:500], True


def _send_push_external(delivery):
    subject, _, event_label, _, location = _build_reminder_message(delivery.reminder)
    vapid_private = getattr(settings, 'VAPID_PRIVATE_KEY', '')
    vapid_claims = {'sub': getattr(settings, 'VAPID_SUBJECT', 'mailto:admin@travelcreative.co')}

    subs = list(
        PushSubscription.objects.filter(
            user=delivery.recipient,
            organization=delivery.reminder.organization,
            is_active=True,
        )
    )
    if not subs:
        return False, 'No active push subscription.', False
    if not vapid_private:
        return False, 'VAPID_PRIVATE_KEY is not configured.', False

    try:
        from pywebpush import webpush, WebPushException
    except ImportError:
        return False, 'pywebpush package is not installed.', False

    payload = json.dumps({
        'title': subject,
        'body': f'{event_label} — {location or delivery.reminder.booking.customer_name}',
        'booking_id': delivery.reminder.booking_id,
        'url': f'/bookings/{delivery.reminder.booking_id}',
    })

    sent_any = False
    last_error = ''
    for sub in subs:
        try:
            webpush(
                subscription_info={
                    'endpoint': sub.endpoint,
                    'keys': {'p256dh': sub.p256dh, 'auth': sub.auth},
                },
                data=payload,
                vapid_private_key=vapid_private,
                vapid_claims=vapid_claims,
            )
            sent_any = True
        except WebPushException as exc:
            last_error = str(exc)[:500]
            if exc.response is not None and exc.response.status_code in (404, 410):
                PushSubscription.objects.filter(pk=sub.pk).update(is_active=False)
        except Exception as exc:
            last_error = str(exc)[:500]

    return sent_any, last_error or 'Push delivery failed.', True


def _finalize_delivery(delivery_id, claim_token, ok, error_msg, retryable, now):
    """Transaction 3: Finalize delivery only if claim_token still matches."""
    with transaction.atomic():
        delivery = (
            NotificationDelivery.objects.select_for_update()
            .filter(
                pk=delivery_id,
                status=NotificationDelivery.Status.PROCESSING,
                claim_token=claim_token,
            )
            .first()
        )
        if not delivery:
            return False

        delivery.attempts += 1
        delivery.claimed_at = None
        delivery.claim_token = None

        if ok:
            delivery.status = NotificationDelivery.Status.SENT
            delivery.sent_at = now
            delivery.error_message = ''
            delivery.next_retry_at = None
        else:
            delivery.status = NotificationDelivery.Status.FAILED
            delivery.error_message = error_msg
            if retryable and delivery.attempts < MAX_DELIVERY_ATTEMPTS:
                delivery.next_retry_at = now + timedelta(minutes=2 ** delivery.attempts)
            else:
                delivery.next_retry_at = None

        delivery.save(
            update_fields=[
                'attempts',
                'status',
                'sent_at',
                'error_message',
                'next_retry_at',
                'claimed_at',
                'claim_token',
                'updated_at',
            ]
        )
        return True


def dispatch_due_reminders(now=None):
    """
    3-Transaction Outbox Scheduler:
    1. Publish due reminders per org (Organization -> OrganizationSyncState -> Reminder locks).
    2. Claim eligible EMAIL/PUSH deliveries with lease token.
    3. Execute external SMTP/WebPush outside any DB transaction.
    4. Finalize delivery status matching claim_token.
    External delivery is at-least-once; never holds DB locks during network I/O.
    """
    now = now or timezone.now()
    processed_reminders = 0
    sent_count = 0
    failed_count = 0

    due_org_ids = list(
        Reminder.objects.filter(booking__deleted_at__isnull=True)
        .filter(
            Q(status=Reminder.Status.DUE)
            | Q(status=Reminder.Status.SCHEDULED, scheduled_for__lte=now)
            | Q(status=Reminder.Status.SNOOZED, snoozed_until__lte=now)
        )
        .exclude(booking__status__in=['CANCELLED', 'COMPLETED'])
        .order_by('organization_id')
        .values_list('organization_id', flat=True)
        .distinct()
    )

    for org_id in due_org_ids:
        pub, inapp = _publish_due_reminders_for_org(org_id, now)
        processed_reminders += pub
        sent_count += inapp

    claimed = _claim_external_deliveries(now)
    for delivery_id, token in claimed:
        delivery = (
            NotificationDelivery.objects.select_related(
                'reminder', 'reminder__booking', 'reminder__stop', 'recipient'
            )
            .filter(pk=delivery_id)
            .first()
        )
        if not delivery:
            continue

        if delivery.channel == NotificationDelivery.Channel.EMAIL:
            ok, err, retryable = _send_email_external(delivery)
        else:
            ok, err, retryable = _send_push_external(delivery)

        if _finalize_delivery(delivery_id, token, ok, err, retryable, now):
            if ok:
                sent_count += 1
            else:
                failed_count += 1

    return {
        'processed_reminders': processed_reminders,
        'deliveries_sent': sent_count,
        'deliveries_failed': failed_count,
    }
