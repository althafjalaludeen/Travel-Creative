from datetime import timedelta
from django.utils import timezone
from rest_framework import serializers
from .models import (
    BookingReminderRule,
    NotificationDelivery,
    OrganizationReminderSettings,
    PushSubscription,
    Reminder,
    UserNotificationPreference,
)


class OrganizationReminderSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrganizationReminderSettings
        fields = (
            'default_reminder_time',
            'default_days_before',
            'timezone',
            'short_stay_max_hours',
            'enable_short_stay_checkout_default',
            'enable_in_app',
            'enable_email',
            'enable_push',
            'updated_at',
        )
        read_only_fields = ('updated_at',)


class UserNotificationPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserNotificationPreference
        fields = (
            'in_app_enabled',
            'email_enabled',
            'push_enabled',
            'updated_at',
        )
        read_only_fields = ('updated_at',)


class BookingReminderRuleSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False)
    stop_destination = serializers.CharField(source='stop.destination_name', read_only=True)
    stop_hotel = serializers.CharField(source='stop.hotel_name', read_only=True)

    class Meta:
        model = BookingReminderRule
        fields = (
            'id',
            'stop',
            'stop_destination',
            'stop_hotel',
            'event_type',
            'rule_type',
            'offset_value',
            'delivery_time',
            'is_enabled',
            'is_explicit_override',
        )

    def validate(self, attrs):
        if attrs.get('offset_value', 1) < 1:
            raise serializers.ValidationError({'offset_value': 'Offset must be at least 1.'})
        return attrs


class NotificationDeliverySerializer(serializers.ModelSerializer):
    recipient_email = serializers.EmailField(source='recipient.email', read_only=True)

    class Meta:
        model = NotificationDelivery
        fields = (
            'id',
            'recipient_email',
            'channel',
            'status',
            'attempts',
            'sent_at',
            'error_message',
        )


class ReminderSerializer(serializers.ModelSerializer):
    booking_reference = serializers.CharField(source='booking.booking_reference', read_only=True)
    booking_sync_id = serializers.SerializerMethodField()
    customer_name = serializers.CharField(source='booking.customer_name', read_only=True)
    customer_phone = serializers.CharField(source='booking.customer_phone', read_only=True)
    booking_status = serializers.CharField(source='booking.status', read_only=True)
    stop_sync_id = serializers.SerializerMethodField()
    destination_name = serializers.SerializerMethodField()
    hotel_name = serializers.SerializerMethodField()
    deliveries = NotificationDeliverySerializer(many=True, read_only=True)

    class Meta:
        model = Reminder
        fields = (
            'id',
            'sync_id',
            'version',
            'booking',
            'booking_sync_id',
            'booking_reference',
            'customer_name',
            'customer_phone',
            'booking_status',
            'stop',
            'stop_sync_id',
            'destination_name',
            'hotel_name',
            'event_type',
            'rule_type',
            'event_datetime',
            'scheduled_for',
            'status',
            'snoozed_until',
            'acknowledged_at',
            'dismissed_at',
            'deliveries',
            'created_at',
        )

    def get_booking_sync_id(self, obj):
        return str(obj.booking.sync_id) if obj.booking_id else None

    def get_stop_sync_id(self, obj):
        return str(obj.stop.sync_id) if obj.stop_id else None

    def get_destination_name(self, obj):
        if obj.stop and obj.stop.destination_name:
            return obj.stop.destination_name
        return obj.booking.destination or ''

    def get_hotel_name(self, obj):
        if obj.stop and obj.stop.hotel_name:
            return obj.stop.hotel_name
        return obj.booking.hotel_name or ''


class SnoozeSerializer(serializers.Serializer):
    minutes = serializers.IntegerField(required=False, min_value=5, max_value=10080)
    snoozed_until = serializers.DateTimeField(required=False)

    def validate(self, attrs):
        if not attrs.get('minutes') and not attrs.get('snoozed_until'):
            attrs['minutes'] = 60
        if attrs.get('snoozed_until') and attrs['snoozed_until'] <= timezone.now():
            raise serializers.ValidationError({'snoozed_until': 'Snooze time must be in the future.'})
        return attrs

    def get_snoozed_until(self):
        if self.validated_data.get('snoozed_until'):
            return self.validated_data['snoozed_until']
        return timezone.now() + timedelta(minutes=self.validated_data['minutes'])


class PushSubscriptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PushSubscription
        fields = ('id', 'endpoint', 'p256dh', 'auth', 'user_agent', 'is_active', 'created_at')
        read_only_fields = ('id', 'is_active', 'created_at')
