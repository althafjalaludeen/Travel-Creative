import json
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import (
    NotificationDelivery,
    PushSubscription,
    Reminder,
    UserNotificationPreference,
)
from .services import get_or_create_org_settings

User = get_user_model()
KOLKATA_TZ = ZoneInfo('Asia/Kolkata')
MAX_DELIVERY_ATTEMPTS = 3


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


def _deliver_email(delivery, subject, body, now):
    if delivery.status == NotificationDelivery.Status.SENT:
        return True

    email_host = getattr(settings, 'EMAIL_HOST', '')
    if not email_host:
        delivery.attempts += 1
        delivery.status = NotificationDelivery.Status.FAILED
        delivery.error_message = 'SMTP EMAIL_HOST is not configured.'
        delivery.next_retry_at = None
        delivery.save(update_fields=['attempts', 'status', 'error_message', 'next_retry_at', 'updated_at'])
        return False

    try:
        send_mail(
            subject=subject,
            message=body,
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@travelcreative.co'),
            recipient_list=[delivery.recipient.email],
            fail_silently=False,
        )
        delivery.attempts += 1
        delivery.status = NotificationDelivery.Status.SENT
        delivery.sent_at = now
        delivery.error_message = ''
        delivery.next_retry_at = None
        delivery.save(update_fields=['attempts', 'status', 'sent_at', 'error_message', 'next_retry_at', 'updated_at'])
        return True
    except Exception as exc:
        delivery.attempts += 1
        delivery.status = NotificationDelivery.Status.FAILED
        delivery.error_message = str(exc)[:500]
        if delivery.attempts < MAX_DELIVERY_ATTEMPTS:
            delivery.next_retry_at = now + timedelta(minutes=2 ** delivery.attempts)
        else:
            delivery.next_retry_at = None
        delivery.save(update_fields=['attempts', 'status', 'error_message', 'next_retry_at', 'updated_at'])
        return False


def _deliver_push(delivery, subject, event_label, location, now):
    if delivery.status == NotificationDelivery.Status.SENT:
        return True

    vapid_private = getattr(settings, 'VAPID_PRIVATE_KEY', '')
    vapid_claims = {'sub': getattr(settings, 'VAPID_SUBJECT', 'mailto:admin@travelcreative.co')}

    subs = list(
        PushSubscription.objects.filter(
            user=delivery.recipient,
            organization=delivery.reminder.organization,
            is_active=True,
        )
    )
    if not subs or not vapid_private:
        delivery.attempts += 1
        delivery.status = NotificationDelivery.Status.FAILED
        delivery.error_message = (
            'No active push subscription.' if not subs else 'VAPID_PRIVATE_KEY is not configured.'
        )
        delivery.next_retry_at = None
        delivery.save(update_fields=['attempts', 'status', 'error_message', 'next_retry_at', 'updated_at'])
        return False

    try:
        from pywebpush import webpush, WebPushException
    except ImportError:
        delivery.attempts += 1
        delivery.status = NotificationDelivery.Status.FAILED
        delivery.error_message = 'pywebpush package is not installed.'
        delivery.next_retry_at = None
        delivery.save(update_fields=['attempts', 'status', 'error_message', 'next_retry_at', 'updated_at'])
        return False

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
                sub.is_active = False
                sub.save(update_fields=['is_active', 'updated_at'])
        except Exception as exc:
            last_error = str(exc)[:500]

    delivery.attempts += 1
    if sent_any:
        delivery.status = NotificationDelivery.Status.SENT
        delivery.sent_at = now
        delivery.error_message = ''
        delivery.next_retry_at = None
    else:
        delivery.status = NotificationDelivery.Status.FAILED
        delivery.error_message = last_error or 'Push delivery failed.'
        delivery.next_retry_at = (
            now + timedelta(minutes=2 ** delivery.attempts)
            if delivery.attempts < MAX_DELIVERY_ATTEMPTS
            else None
        )
    delivery.save(update_fields=['attempts', 'status', 'sent_at', 'error_message', 'next_retry_at', 'updated_at'])
    return sent_any


def dispatch_due_reminders(now=None):
    """
    Concurrency-safe scheduler pass:
    - Claims due SCHEDULED, DUE, or expired SNOOZED reminders via select_for_update(skip_locked=True).
    - Also retries FAILED deliveries whose next_retry_at <= now.
    """
    now = now or timezone.now()
    processed_reminders = 0
    sent_count = 0
    failed_count = 0

    with transaction.atomic():
        due_reminders = list(
            Reminder.objects.select_for_update(of=('self',), skip_locked=True)
            .filter(
                Q(status=Reminder.Status.DUE)
                | Q(status=Reminder.Status.SCHEDULED, scheduled_for__lte=now)
                | Q(status=Reminder.Status.SNOOZED, snoozed_until__lte=now)
            )
            .exclude(booking__status__in=['CANCELLED', 'COMPLETED'])
            .select_related('organization', 'booking', 'stop')
        )

        for reminder in due_reminders:
            processed_reminders += 1
            org_settings = get_or_create_org_settings(reminder.organization)
            subject, body, event_label, _, location = _build_reminder_message(reminder)
            local_date = reminder.scheduled_for.astimezone(KOLKATA_TZ).date().isoformat()
            group_key = f'b:{reminder.booking_id}:d:{local_date}'

            recipients = list(
                User.objects.filter(
                    organization=reminder.organization,
                    is_active=True,
                ).select_related('notification_preference')
            )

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
                        d_inapp.save(update_fields=['attempts', 'status', 'sent_at', 'updated_at'])
                        sent_count += 1

                if email_ok:
                    d_email, _ = NotificationDelivery.objects.get_or_create(
                        reminder=reminder,
                        recipient=recipient,
                        channel=NotificationDelivery.Channel.EMAIL,
                        defaults={'group_key': group_key},
                    )
                    if d_email.status != NotificationDelivery.Status.SENT:
                        if _deliver_email(d_email, subject, body, now):
                            sent_count += 1
                        else:
                            failed_count += 1

                if push_ok:
                    d_push, _ = NotificationDelivery.objects.get_or_create(
                        reminder=reminder,
                        recipient=recipient,
                        channel=NotificationDelivery.Channel.PUSH,
                        defaults={'group_key': group_key},
                    )
                    if d_push.status != NotificationDelivery.Status.SENT:
                        if _deliver_push(d_push, subject, event_label, location, now):
                            sent_count += 1
                        else:
                            failed_count += 1

            reminder.status = Reminder.Status.SENT
            reminder.snoozed_until = None
            reminder.save(update_fields=['status', 'snoozed_until', 'updated_at'])

    # Retry failed email/push deliveries whose backoff window has elapsed
    with transaction.atomic():
        retry_deliveries = list(
            NotificationDelivery.objects.select_for_update(of=('self',), skip_locked=True)
            .filter(
                status=NotificationDelivery.Status.FAILED,
                attempts__lt=MAX_DELIVERY_ATTEMPTS,
                next_retry_at__lte=now,
            )
            .exclude(reminder__status='CANCELLED')
            .select_related('reminder', 'reminder__booking', 'reminder__stop', 'recipient')
        )
        for delivery in retry_deliveries:
            subject, body, event_label, _, location = _build_reminder_message(delivery.reminder)
            if delivery.channel == NotificationDelivery.Channel.EMAIL:
                if _deliver_email(delivery, subject, body, now):
                    sent_count += 1
                else:
                    failed_count += 1
            elif delivery.channel == NotificationDelivery.Channel.PUSH:
                if _deliver_push(delivery, subject, event_label, location, now):
                    sent_count += 1
                else:
                    failed_count += 1

    return {
        'processed_reminders': processed_reminders,
        'deliveries_sent': sent_count,
        'deliveries_failed': failed_count,
    }
