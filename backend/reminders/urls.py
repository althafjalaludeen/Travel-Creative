from django.urls import path
from .views import (
    BookingReminderRulesView,
    DueReminderCardsView,
    OrganizationReminderSettingsView,
    PushSubscriptionView,
    ReminderAcknowledgeView,
    ReminderDismissView,
    ReminderListView,
    ReminderSnoozeView,
    UserNotificationPreferenceView,
)

urlpatterns = [
    path('reminders/', ReminderListView.as_view(), name='reminder-list'),
    path('reminders/due-cards/', DueReminderCardsView.as_view(), name='reminder-due-cards'),
    path('reminders/<int:pk>/acknowledge/', ReminderAcknowledgeView.as_view(), name='reminder-acknowledge'),
    path('reminders/<int:pk>/snooze/', ReminderSnoozeView.as_view(), name='reminder-snooze'),
    path('reminders/<int:pk>/dismiss/', ReminderDismissView.as_view(), name='reminder-dismiss'),
    path('bookings/<int:booking_id>/reminder-rules/', BookingReminderRulesView.as_view(), name='booking-reminder-rules'),
    path('settings/reminders/', OrganizationReminderSettingsView.as_view(), name='org-reminder-settings'),
    path('settings/notifications/', UserNotificationPreferenceView.as_view(), name='user-notification-prefs'),
    path('push-subscriptions/', PushSubscriptionView.as_view(), name='push-subscriptions'),
]
