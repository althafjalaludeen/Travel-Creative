from datetime import time
import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q


class OrganizationReminderSettings(models.Model):
    """Organization-wide default reminder configuration (7:00 AM Asia/Kolkata default)."""

    organization = models.OneToOneField(
        'organizations.Organization',
        on_delete=models.CASCADE,
        related_name='reminder_settings',
    )
    default_reminder_time = models.TimeField(default=time(7, 0))
    default_days_before = models.PositiveIntegerField(default=1)
    timezone = models.CharField(max_length=64, default='Asia/Kolkata')
    short_stay_max_hours = models.PositiveIntegerField(default=36)
    enable_short_stay_checkout_default = models.BooleanField(default=False)
    enable_in_app = models.BooleanField(default=True)
    enable_email = models.BooleanField(default=True)
    enable_push = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'ReminderSettings({self.organization.name})'


class UserNotificationPreference(models.Model):
    """Per-user channel preferences for email, push, and in-app notifications."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notification_preference',
    )
    in_app_enabled = models.BooleanField(default=True)
    email_enabled = models.BooleanField(default=True)
    push_enabled = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'NotificationPref({self.user.email})'


class BookingReminderRule(models.Model):
    """Customizable reminder rule per booking or individual hotel stay."""

    class EventType(models.TextChoices):
        TRIP_START = 'TRIP_START', 'Trip Start'
        HOTEL_CHECK_IN = 'HOTEL_CHECK_IN', 'Hotel Check-in'
        HOTEL_CHECK_OUT = 'HOTEL_CHECK_OUT', 'Hotel Check-out'

    class RuleType(models.TextChoices):
        DAYS_BEFORE = 'DAYS_BEFORE', 'Days Before'
        HOURS_BEFORE = 'HOURS_BEFORE', 'Hours Before'

    booking = models.ForeignKey(
        'bookings.Booking',
        on_delete=models.CASCADE,
        related_name='reminder_rules',
    )
    stop = models.ForeignKey(
        'bookings.ItineraryStop',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='reminder_rules',
    )
    event_type = models.CharField(max_length=24, choices=EventType.choices)
    rule_type = models.CharField(
        max_length=20,
        choices=RuleType.choices,
        default=RuleType.DAYS_BEFORE,
    )
    offset_value = models.PositiveIntegerField(default=1)
    delivery_time = models.TimeField(null=True, blank=True)
    is_enabled = models.BooleanField(default=True)
    is_explicit_override = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['event_type', 'rule_type', 'offset_value', 'id']

    def __str__(self):
        return f'{self.booking.booking_reference} {self.event_type} ({self.rule_type}:{self.offset_value})'


class Reminder(models.Model):
    """Concrete scheduled reminder instance tied to a booking and optional itinerary stop."""

    class Status(models.TextChoices):
        SCHEDULED = 'SCHEDULED', 'Scheduled'
        DUE = 'DUE', 'Due'
        SENT = 'SENT', 'Sent'
        SNOOZED = 'SNOOZED', 'Snoozed'
        ACKNOWLEDGED = 'ACKNOWLEDGED', 'Acknowledged'
        DISMISSED = 'DISMISSED', 'Dismissed'
        CANCELLED = 'CANCELLED', 'Cancelled'
        FAILED = 'FAILED', 'Failed'

    organization = models.ForeignKey(
        'organizations.Organization',
        on_delete=models.CASCADE,
        related_name='reminders',
    )
    sync_id = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )
    version = models.PositiveIntegerField(default=1)
    booking = models.ForeignKey(
        'bookings.Booking',
        on_delete=models.CASCADE,
        related_name='reminders',
    )
    stop = models.ForeignKey(
        'bookings.ItineraryStop',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='reminders',
    )
    rule = models.ForeignKey(
        BookingReminderRule,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reminders',
    )
    event_type = models.CharField(
        max_length=24,
        choices=BookingReminderRule.EventType.choices,
    )
    rule_type = models.CharField(
        max_length=20,
        choices=BookingReminderRule.RuleType.choices,
        default=BookingReminderRule.RuleType.DAYS_BEFORE,
    )
    event_datetime = models.DateTimeField()
    scheduled_for = models.DateTimeField(db_index=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.SCHEDULED,
        db_index=True,
    )
    snoozed_until = models.DateTimeField(null=True, blank=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    acknowledged_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='acknowledged_reminders',
    )
    dismissed_at = models.DateTimeField(null=True, blank=True)
    dismissed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='dismissed_reminders',
    )
    dedupe_key = models.CharField(max_length=160, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['scheduled_for', 'id']
        constraints = [
            models.UniqueConstraint(
                fields=['organization', 'dedupe_key'],
                condition=~Q(status='CANCELLED'),
                name='uniq_active_reminder_org_dedupe',
            ),
            models.CheckConstraint(
                condition=Q(version__gte=1),
                name='chk_reminder_version_pos',
            ),
        ]

    def __str__(self):
        return f'{self.booking.booking_reference} {self.event_type} @ {self.scheduled_for}'


class NotificationDelivery(models.Model):
    """Per-recipient, per-channel delivery audit log with retry/backoff support."""

    class Channel(models.TextChoices):
        IN_APP = 'IN_APP', 'In-App'
        EMAIL = 'EMAIL', 'Email'
        PUSH = 'PUSH', 'Push'

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        PROCESSING = 'PROCESSING', 'Processing'
        SENT = 'SENT', 'Sent'
        FAILED = 'FAILED', 'Failed'

    reminder = models.ForeignKey(
        Reminder,
        on_delete=models.CASCADE,
        related_name='deliveries',
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notification_deliveries',
    )
    channel = models.CharField(max_length=16, choices=Channel.choices)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
    )
    group_key = models.CharField(max_length=128, db_index=True)
    attempts = models.PositiveIntegerField(default=0)
    next_retry_at = models.DateTimeField(null=True, blank=True)
    claimed_at = models.DateTimeField(null=True, blank=True, db_index=True)
    claim_token = models.UUIDField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['reminder', 'recipient', 'channel'],
                name='uniq_delivery_reminder_recipient_channel',
            ),
            models.CheckConstraint(
                condition=(
                    Q(status='PROCESSING', claimed_at__isnull=False, claim_token__isnull=False)
                    | (~Q(status='PROCESSING') & Q(claimed_at__isnull=True, claim_token__isnull=True))
                ),
                name='chk_delivery_processing_claim',
            ),
        ]
        indexes = [
            models.Index(fields=['status', 'next_retry_at'], name='rem_deliv_status_retry_idx'),
        ]


class PushSubscription(models.Model):
    """Browser / PWA Web Push subscription."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='push_subscriptions',
    )
    organization = models.ForeignKey(
        'organizations.Organization',
        on_delete=models.CASCADE,
        related_name='push_subscriptions',
    )
    endpoint = models.URLField(unique=True, max_length=500)
    p256dh = models.CharField(max_length=255)
    auth = models.CharField(max_length=255)
    user_agent = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'PushSub({self.user.email})'
