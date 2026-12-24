from django.contrib import admin
from .models import (
    BookingReminderRule,
    NotificationDelivery,
    OrganizationReminderSettings,
    PushSubscription,
    Reminder,
    UserNotificationPreference,
)


@admin.register(OrganizationReminderSettings)
class OrganizationReminderSettingsAdmin(admin.ModelAdmin):
    list_display = ('organization', 'default_reminder_time', 'default_days_before', 'short_stay_max_hours', 'timezone')


@admin.register(UserNotificationPreference)
class UserNotificationPreferenceAdmin(admin.ModelAdmin):
    list_display = ('user', 'in_app_enabled', 'email_enabled', 'push_enabled')


@admin.register(BookingReminderRule)
class BookingReminderRuleAdmin(admin.ModelAdmin):
    list_display = ('booking', 'stop', 'event_type', 'rule_type', 'offset_value', 'delivery_time', 'is_enabled')


@admin.register(Reminder)
class ReminderAdmin(admin.ModelAdmin):
    list_display = ('booking', 'event_type', 'rule_type', 'scheduled_for', 'status', 'organization')
    list_filter = ('status', 'event_type', 'organization')


@admin.register(NotificationDelivery)
class NotificationDeliveryAdmin(admin.ModelAdmin):
    list_display = ('reminder', 'recipient', 'channel', 'status', 'attempts', 'sent_at')
    list_filter = ('channel', 'status')


@admin.register(PushSubscription)
class PushSubscriptionAdmin(admin.ModelAdmin):
    list_display = ('user', 'organization', 'is_active', 'created_at')
