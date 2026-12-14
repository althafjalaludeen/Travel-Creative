from datetime import timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from organizations.models import Organization
from .models import Booking

User = get_user_model()
KOLKATA_TZ = ZoneInfo('Asia/Kolkata')


class BookingAPITests(APITestCase):
    def setUp(self):
        self.today = timezone.now().astimezone(KOLKATA_TZ).date()
        self.tomorrow = self.today + timedelta(days=1)

        self.admin_a = User.objects.create_user(
            email='admin.a@bookings.test',
            username='admin_a_bk',
            first_name='Alice',
            last_name='Owner',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org_a = Organization.objects.create(
            name='Alpha Travels',
            email='alpha@bookings.test',
            owner=self.admin_a,
        )
        self.admin_a.organization = self.org_a
        self.admin_a.save(update_fields=['organization'])

        self.emp_a = User.objects.create_user(
            email='emp.a@bookings.test',
            username='emp_a_bk',
            first_name='Liam',
            last_name='Staff',
            password='StrongPassword123!',
            role=User.Role.EMPLOYEE,
            organization=self.org_a,
        )

        self.admin_b = User.objects.create_user(
            email='admin.b@bookings.test',
            username='admin_b_bk',
            first_name='Bob',
            last_name='Owner',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org_b = Organization.objects.create(
            name='Beta Travels',
            email='beta@bookings.test',
            owner=self.admin_b,
        )
        self.admin_b.organization = self.org_b
        self.admin_b.save(update_fields=['organization'])

        self.booking_a = Booking.objects.create(
            category=Booking.Category.COMBINED,
            status=Booking.Status.CONFIRMED,
            organization=self.org_a,
            created_by=self.emp_a,
            updated_by=self.emp_a,
            customer_name='Sophia Lindqvist',
            customer_phone='+91 9876543210',
            customer_email='sophia@example.com',
            destination='Venice, Italy',
            trip_start_date=self.tomorrow,
            trip_end_date=self.tomorrow + timedelta(days=4),
            number_of_travellers=2,
            hotel_name='Hotel Danieli',
            hotel_location='Venice',
            check_in_date=self.tomorrow,
            check_out_date=self.tomorrow + timedelta(days=4),
            number_of_rooms=1,
            total_amount=Decimal('5000.00'),
            advance_amount=Decimal('1500.00'),
        )

        self.booking_b = Booking.objects.create(
            category=Booking.Category.TRIP,
            status=Booking.Status.PENDING,
            organization=self.org_b,
            created_by=self.admin_b,
            updated_by=self.admin_b,
            customer_name='Other Org Customer',
            customer_phone='+91 9998887776',
            destination='Paris, France',
            trip_start_date=self.tomorrow,
            trip_end_date=self.tomorrow + timedelta(days=3),
            total_amount=Decimal('3000.00'),
            advance_amount=Decimal('500.00'),
        )

    def _auth_as(self, email):
        res = self.client.post(
            reverse('auth-login'),
            {'email': email, 'password': 'StrongPassword123!'},
            format='json',
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")

    def test_authentication_required(self):
        res = self.client.get(reverse('booking-list-create'))
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_employee_can_create_booking_with_remaining_amount_and_audit(self):
        self._auth_as('emp.a@bookings.test')
        payload = {
            'category': 'HOTEL',
            'status': 'PENDING',
            'customer_name': 'Marcus Vance',
            'customer_phone': '+1 415 555 0199',
            'customer_email': 'marcus@example.com',
            'hotel_name': 'Park Hyatt Tokyo',
            'hotel_location': 'Shinjuku, Tokyo',
            'check_in_date': str(self.today + timedelta(days=5)),
            'check_out_date': str(self.today + timedelta(days=9)),
            'number_of_rooms': 2,
            'room_type': 'Deluxe Twin',
            'total_amount': '4200.00',
            'advance_amount': '1200.00',
        }
        res = self.client.post(reverse('booking-list-create'), payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertTrue(res.data['booking_reference'].startswith('TC-'))
        self.assertEqual(res.data['remaining_amount'], '3000.00')
        self.assertEqual(res.data['created_by'], self.emp_a.id)
        self.assertEqual(res.data['organization'], self.org_a.id)

    def test_invalid_dates_and_payment_rejected(self):
        self._auth_as('emp.a@bookings.test')
        payload = {
            'category': 'COMBINED',
            'customer_name': 'Invalid Dates',
            'customer_phone': '+1 415 555 0111',
            'destination': 'Goa',
            'trip_start_date': str(self.today + timedelta(days=5)),
            'trip_end_date': str(self.today + timedelta(days=2)),
            'hotel_name': 'Taj Fort',
            'check_in_date': str(self.today + timedelta(days=6)),
            'check_out_date': str(self.today + timedelta(days=4)),
            'total_amount': '1000.00',
            'advance_amount': '1500.00',
        }
        res = self.client.post(reverse('booking-list-create'), payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('trip_end_date', res.data)
        self.assertIn('check_out_date', res.data)
        self.assertIn('advance_amount', res.data)

    def test_organization_isolation(self):
        self._auth_as('emp.a@bookings.test')

        list_res = self.client.get(reverse('booking-list-create'))
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        ids = [item['id'] for item in list_res.data['results']]
        self.assertIn(self.booking_a.id, ids)
        self.assertNotIn(self.booking_b.id, ids)

        other_detail = self.client.get(
            reverse('booking-detail', kwargs={'pk': self.booking_b.id})
        )
        self.assertEqual(other_detail.status_code, status.HTTP_404_NOT_FOUND)

    def test_update_and_cancellation_workflow(self):
        self._auth_as('emp.a@bookings.test')
        patch_res = self.client.patch(
            reverse('booking-detail', kwargs={'pk': self.booking_a.id}),
            {'status': 'CANCELLED'},
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.data['status'], 'CANCELLED')

        # Cancelled booking remains searchable in cancelled view
        cancelled_res = self.client.get(f"{reverse('booking-list-create')}?view=cancelled")
        self.assertEqual(cancelled_res.data['count'], 1)

        # Cannot transition directly from CANCELLED to CONFIRMED
        invalid_transition = self.client.patch(
            reverse('booking-detail', kwargs={'pk': self.booking_a.id}),
            {'status': 'CONFIRMED'},
            format='json',
        )
        self.assertEqual(invalid_transition.status_code, status.HTTP_400_BAD_REQUEST)

    def test_delete_restricted_to_admin(self):
        self._auth_as('emp.a@bookings.test')
        emp_del = self.client.delete(
            reverse('booking-detail', kwargs={'pk': self.booking_a.id})
        )
        self.assertEqual(emp_del.status_code, status.HTTP_403_FORBIDDEN)

        self._auth_as('admin.a@bookings.test')
        admin_del = self.client.delete(
            reverse('booking-detail', kwargs={'pk': self.booking_a.id})
        )
        self.assertEqual(admin_del.status_code, status.HTTP_204_NO_CONTENT)

    def test_search_filters_and_pagination(self):
        self._auth_as('admin.a@bookings.test')
        for idx in range(12):
            Booking.objects.create(
                category=Booking.Category.TRIP,
                status=Booking.Status.PENDING,
                organization=self.org_a,
                created_by=self.admin_a,
                updated_by=self.admin_a,
                customer_name=f'Guest {idx}',
                customer_phone=f'+91 90000000{idx:02d}',
                destination='Jaipur' if idx % 2 == 0 else 'Udaipur',
                trip_start_date=self.today,
                trip_end_date=self.today + timedelta(days=2),
                total_amount=Decimal('2000.00'),
                advance_amount=Decimal('500.00'),
            )

        page1 = self.client.get(f"{reverse('booking-list-create')}?page=1&page_size=5")
        self.assertEqual(page1.status_code, status.HTTP_200_OK)
        self.assertEqual(len(page1.data['results']), 5)
        self.assertEqual(page1.data['count'], 13)

        search_res = self.client.get(f"{reverse('booking-list-create')}?search=Sophia")
        self.assertEqual(search_res.data['count'], 1)

        tomorrow_res = self.client.get(f"{reverse('booking-list-create')}?view=tomorrow")
        self.assertEqual(tomorrow_res.data['count'], 1)

        stats_res = self.client.get(reverse('booking-stats'))
        self.assertEqual(stats_res.status_code, status.HTTP_200_OK)
        self.assertEqual(stats_res.data['total'], 13)
