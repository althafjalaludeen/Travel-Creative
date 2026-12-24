from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from bookings.models import Booking
from organizations.models import Organization
from .delivery import dispatch_due_reminders
from .models import (
    BookingReminderRule,
    NotificationDelivery,
    OrganizationReminderSettings,
    Reminder,
    UserNotificationPreference,
)
from .services import is_qualifying_short_stay

User = get_user_model()
KOLKATA_TZ = ZoneInfo('Asia/Kolkata')


class ReminderEngineTests(APITestCase):
    def setUp(self):
        self.today = timezone.now().astimezone(KOLKATA_TZ).date()

        self.admin_a = User.objects.create_user(
            email='admin.rem@agency.test',
            username='admin_rem',
            first_name='Alice',
            last_name='Owner',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org_a = Organization.objects.create(
            name='Reminder Agency',
            email='rem@agency.test',
            owner=self.admin_a,
        )
        self.admin_a.organization = self.org_a
        self.admin_a.save(update_fields=['organization'])

        self.emp_a = User.objects.create_user(
            email='emp.rem@agency.test',
            username='emp_rem',
            first_name='Liam',
            last_name='Advisor',
            password='StrongPassword123!',
            role=User.Role.EMPLOYEE,
            organization=self.org_a,
        )

        self.admin_b = User.objects.create_user(
            email='admin.otherrem@agency.test',
            username='admin_otherrem',
            first_name='Bob',
            last_name='Other',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org_b = Organization.objects.create(
            name='Other Reminder Agency',
            email='otherrem@agency.test',
            owner=self.admin_b,
        )
        self.admin_b.organization = self.org_b
        self.admin_b.save(update_fields=['organization'])

    def _auth_as(self, email):
        res = self.client.post(
            reverse('auth-login'),
            {'email': email, 'password': 'StrongPassword123!'},
            format='json',
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")

    def test_default_7am_asia_kolkata_reminders_and_combined_time_validation(self):
        self._auth_as('emp.rem@agency.test')
        ci_date = self.today + timedelta(days=5)
        co_date = self.today + timedelta(days=7)

        # Same-day check_out_time <= check_in_time must fail
        bad_res = self.client.post(
            reverse('booking-list-create'),
            {
                'category': 'HOTEL',
                'customer_name': 'Time Validation Guest',
                'customer_phone': '+91 9876543210',
                'stops': [
                    {
                        'order': 1,
                        'destination_name': 'Goa',
                        'hotel_name': 'Taj Fort',
                        'check_in_date': str(ci_date),
                        'check_in_time': '14:00:00',
                        'check_out_date': str(ci_date),
                        'check_out_time': '11:00:00',
                    }
                ],
            },
            format='json',
        )
        self.assertEqual(bad_res.status_code, status.HTTP_400_BAD_REQUEST)

        # Valid combined booking creates TRIP_START, HOTEL_CHECK_IN, HOTEL_CHECK_OUT at 7:00 AM IST
        res = self.client.post(
            reverse('booking-list-create'),
            {
                'category': 'COMBINED',
                'customer_name': 'Default 7AM Guest',
                'customer_phone': '+91 9876543210',
                'stops': [
                    {
                        'order': 1,
                        'destination_name': 'Goa',
                        'arrival_date': str(ci_date),
                        'departure_date': str(co_date),
                        'hotel_name': 'Taj Fort',
                        'check_in_date': str(ci_date),
                        'check_in_time': '14:00:00',
                        'check_out_date': str(co_date),
                        'check_out_time': '11:00:00',
                    }
                ],
            },
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        bk_id = res.data['id']

        reminders = Reminder.objects.filter(booking_id=bk_id).order_by('event_type')
        self.assertEqual(reminders.count(), 3)
        for r in reminders:
            local_sched = r.scheduled_for.astimezone(KOLKATA_TZ)
            self.assertEqual(local_sched.hour, 7)
            self.assertEqual(local_sched.minute, 0)

    def test_short_stay_two_hour_checkout_and_reschedule(self):
        self._auth_as('emp.rem@agency.test')
        ci_date = self.today + timedelta(days=4)
        co_date = self.today + timedelta(days=5)

        res = self.client.post(
            reverse('booking-list-create'),
            {
                'category': 'HOTEL',
                'customer_name': 'Short Stay Guest',
                'customer_phone': '+91 9876543210',
                'stops': [
                    {
                        'order': 1,
                        'destination_name': 'Mumbai',
                        'hotel_name': 'Taj Mahal Palace',
                        'check_in_date': str(ci_date),
                        'check_in_time': '14:00:00',
                        'check_out_date': str(co_date),
                        'check_out_time': '11:00:00',
                    }
                ],
            },
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        bk_id = res.data['id']
        stop_id = res.data['stops'][0]['id']
        booking = Booking.objects.get(pk=bk_id)
        stop = booking.stops.first()
        self.assertTrue(is_qualifying_short_stay(stop, 36, KOLKATA_TZ))

        # Enable 2-hour checkout reminder alongside normal 7 AM day-before rule
        rules_res = self.client.get(
            reverse('booking-reminder-rules', kwargs={'booking_id': bk_id})
        )
        rules_payload = rules_res.data + [
            {
                'stop': stop_id,
                'event_type': 'HOTEL_CHECK_OUT',
                'rule_type': 'HOURS_BEFORE',
                'offset_value': 2,
                'is_enabled': True,
            }
        ]
        put_res = self.client.put(
            reverse('booking-reminder-rules', kwargs={'booking_id': bk_id}),
            rules_payload,
            format='json',
        )
        self.assertEqual(put_res.status_code, status.HTTP_200_OK)

        co_reminders = Reminder.objects.filter(
            booking_id=bk_id,
            event_type='HOTEL_CHECK_OUT',
        ).order_by('rule_type')
        self.assertEqual(co_reminders.count(), 2)

        day_before = co_reminders.get(rule_type='DAYS_BEFORE')
        two_hour = co_reminders.get(rule_type='HOURS_BEFORE')
        self.assertEqual(day_before.scheduled_for.astimezone(KOLKATA_TZ).hour, 7)
        self.assertEqual(two_hour.scheduled_for.astimezone(KOLKATA_TZ).hour, 9)
        self.assertEqual(two_hour.scheduled_for.astimezone(KOLKATA_TZ).date(), co_date)

        # Reschedule check_out_time from 11:00 to 13:00 -> 2-hour reminder moves to 11:00
        patch_res = self.client.patch(
            reverse('booking-detail', kwargs={'pk': bk_id}),
            {
                'stops': [
                    {
                        'id': stop_id,
                        'order': 1,
                        'destination_name': 'Mumbai',
                        'hotel_name': 'Taj Mahal Palace',
                        'check_in_date': str(ci_date),
                        'check_in_time': '14:00:00',
                        'check_out_date': str(co_date),
                        'check_out_time': '13:00:00',
                    }
                ]
            },
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        two_hour.refresh_from_db()
        self.assertEqual(two_hour.scheduled_for.astimezone(KOLKATA_TZ).hour, 11)

    @override_settings(EMAIL_HOST='localhost', EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_scheduler_delivery_dedup_actions_and_cancellation(self):
        self._auth_as('emp.rem@agency.test')
        ci_date = self.today + timedelta(days=1)
        co_date = self.today + timedelta(days=3)

        # User preference: disable email for emp_a, keep for admin_a
        UserNotificationPreference.objects.create(
            user=self.emp_a,
            in_app_enabled=True,
            email_enabled=False,
            push_enabled=False,
        )

        res = self.client.post(
            reverse('booking-list-create'),
            {
                'category': 'HOTEL',
                'customer_name': 'Scheduler Guest',
                'customer_phone': '+91 9876543210',
                'stops': [
                    {
                        'order': 1,
                        'destination_name': 'Jaipur',
                        'hotel_name': 'Rambagh Palace',
                        'check_in_date': str(ci_date),
                        'check_in_time': '15:00:00',
                        'check_out_date': str(co_date),
                        'check_out_time': '11:00:00',
                    }
                ],
            },
            format='json',
        )
        bk_id = res.data['id']

        # Force check-in reminder due now
        ci_rem = Reminder.objects.get(booking_id=bk_id, event_type='HOTEL_CHECK_IN')
        ci_rem.scheduled_for = timezone.now() - timedelta(minutes=5)
        ci_rem.status = Reminder.Status.SCHEDULED
        ci_rem.save(update_fields=['scheduled_for', 'status'])

        # Run scheduler twice -> must not duplicate deliveries
        call_command('process_due_reminders')
        first_delivery_count = NotificationDelivery.objects.filter(
            reminder=ci_rem, status=NotificationDelivery.Status.SENT
        ).count()
        # Both admin_a & emp_a get IN_APP (2), only admin_a gets EMAIL (1) => 3 sent
        self.assertEqual(first_delivery_count, 3)

        dispatch_due_reminders()
        second_delivery_count = NotificationDelivery.objects.filter(
            reminder=ci_rem, status=NotificationDelivery.Status.SENT
        ).count()
        self.assertEqual(second_delivery_count, 3)

        # Due cards API returns the due reminders (both TRIP_START and HOTEL_CHECK_IN for tomorrow)
        cards_res = self.client.get(reverse('reminder-due-cards'))
        self.assertEqual(cards_res.status_code, status.HTTP_200_OK)
        self.assertEqual(cards_res.data['count'], 2)

        # Snooze & Acknowledge never modify booking
        snooze_res = self.client.post(
            reverse('reminder-snooze', kwargs={'pk': ci_rem.id}),
            {'minutes': 30},
            format='json',
        )
        self.assertEqual(snooze_res.status_code, status.HTTP_200_OK)
        self.assertEqual(snooze_res.data['status'], 'SNOOZED')

        ack_res = self.client.post(
            reverse('reminder-acknowledge', kwargs={'pk': ci_rem.id}),
            {},
            format='json',
        )
        self.assertEqual(ack_res.status_code, status.HTTP_200_OK)
        self.assertEqual(ack_res.data['status'], 'ACKNOWLEDGED')

        bk = Booking.objects.get(pk=bk_id)
        self.assertEqual(bk.status, 'PENDING')

        # Other organization cannot access reminder
        self._auth_as('admin.otherrem@agency.test')
        other_ack = self.client.post(
            reverse('reminder-acknowledge', kwargs={'pk': ci_rem.id}),
            {},
            format='json',
        )
        self.assertEqual(other_ack.status_code, status.HTTP_404_NOT_FOUND)

        # Cancelling booking cancels remaining future reminders
        self._auth_as('admin.rem@agency.test')
        self.client.patch(
            reverse('booking-detail', kwargs={'pk': bk_id}),
            {'status': 'CANCELLED'},
            format='json',
        )
        co_rem = Reminder.objects.get(booking_id=bk_id, event_type='HOTEL_CHECK_OUT')
        self.assertEqual(co_rem.status, Reminder.Status.CANCELLED)

    def test_org_settings_change_does_not_overwrite_explicit_booking_override(self):
        self._auth_as('admin.rem@agency.test')
        ci_date = self.today + timedelta(days=5)
        co_date = self.today + timedelta(days=7)

        res = self.client.post(
            reverse('booking-list-create'),
            {
                'category': 'HOTEL',
                'customer_name': 'Override Guest',
                'customer_phone': '+91 9876543210',
                'stops': [
                    {
                        'order': 1,
                        'destination_name': 'Ooty',
                        'hotel_name': 'Savoy',
                        'check_in_date': str(ci_date),
                        'check_out_date': str(co_date),
                    }
                ],
            },
            format='json',
        )
        bk_id = res.data['id']
        rules = list(self.client.get(reverse('booking-reminder-rules', kwargs={'booking_id': bk_id})).data)
        rules[0]['delivery_time'] = '08:30:00'
        self.client.put(
            reverse('booking-reminder-rules', kwargs={'booking_id': bk_id}),
            rules,
            format='json',
        )

        # Update org default to 06:00 -> explicit 08:30 override must stay 08:30
        self.client.patch(
            reverse('org-reminder-settings'),
            {'default_reminder_time': '06:00:00'},
            format='json',
        )
        rule_obj = BookingReminderRule.objects.get(pk=rules[0]['id'])
        self.assertEqual(rule_obj.delivery_time, time(8, 30))
        self.assertTrue(rule_obj.is_explicit_override)
