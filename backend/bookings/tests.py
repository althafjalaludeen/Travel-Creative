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


import importlib
from .models import Destination, Hotel, ItineraryStop


class MultiStopAndDirectoryTests(APITestCase):
    def setUp(self):
        self.today = timezone.now().astimezone(KOLKATA_TZ).date()

        self.admin_a = User.objects.create_user(
            email='admin.ms@bookings.test',
            username='admin_ms',
            first_name='Alice',
            last_name='Owner',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org_a = Organization.objects.create(
            name='MultiStop Agency',
            email='ms@bookings.test',
            owner=self.admin_a,
        )
        self.admin_a.organization = self.org_a
        self.admin_a.save(update_fields=['organization'])

        self.emp_a = User.objects.create_user(
            email='emp.ms@bookings.test',
            username='emp_ms',
            first_name='Liam',
            last_name='Staff',
            password='StrongPassword123!',
            role=User.Role.EMPLOYEE,
            organization=self.org_a,
        )

        self.admin_b = User.objects.create_user(
            email='admin.other@bookings.test',
            username='admin_other_ms',
            first_name='Bob',
            last_name='Owner',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org_b = Organization.objects.create(
            name='Other Agency MS',
            email='other@bookings.test',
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

    def test_multi_stop_booking_with_mixed_hotels_and_travel_gap(self):
        self._auth_as('emp.ms@bookings.test')
        d1 = self.today + timedelta(days=10)
        d2 = self.today + timedelta(days=12)
        d3 = self.today + timedelta(days=14)  # 2-day travel gap allowed
        d4 = self.today + timedelta(days=16)

        payload = {
            'category': 'COMBINED',
            'status': 'CONFIRMED',
            'customer_name': 'Rohan Kapoor',
            'customer_phone': '+91 98111 22334',
            'number_of_travellers': 2,
            'total_amount': '60000.00',
            'advance_amount': '20000.00',
            'stops': [
                {
                    'order': 1,
                    'destination_name': 'Delhi',
                    'arrival_date': str(d1),
                    'departure_date': str(d2),
                    'hotel_name': 'The Imperial',
                    'hotel_location': 'Janpath',
                    'check_in_date': str(d1),
                    'check_out_date': str(d2),
                    'number_of_rooms': 1,
                    'room_type': 'Heritage',
                    'save_hotel_to_directory': True,
                    'save_destination_to_directory': True,
                },
                {
                    'order': 2,
                    'destination_name': 'Rishikesh',
                    'arrival_date': str(d3),
                    'departure_date': str(d4),
                    # Destination without hotel
                },
            ],
        }
        res = self.client.post(reverse('booking-list-create'), payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(res.data['stops']), 2)
        self.assertEqual(res.data['destination'], 'Delhi → Rishikesh')
        self.assertEqual(Hotel.objects.filter(organization=self.org_a, name='The Imperial').count(), 1)
        self.assertEqual(Destination.objects.filter(organization=self.org_a, name='Delhi').count(), 1)

    def test_chronological_and_hotel_consistency_validation(self):
        self._auth_as('emp.ms@bookings.test')
        d1 = self.today + timedelta(days=5)
        d2 = self.today + timedelta(days=8)

        # Hotel check-out after stop departure must fail
        bad_hotel = {
            'category': 'COMBINED',
            'customer_name': 'Date Test',
            'customer_phone': '+91 98111 22334',
            'stops': [
                {
                    'order': 1,
                    'destination_name': 'Goa',
                    'arrival_date': str(d1),
                    'departure_date': str(d2),
                    'hotel_name': 'Taj Fort',
                    'check_in_date': str(d1),
                    'check_out_date': str(d2 + timedelta(days=1)),
                }
            ],
        }
        res1 = self.client.post(reverse('booking-list-create'), bad_hotel, format='json')
        self.assertEqual(res1.status_code, status.HTTP_400_BAD_REQUEST)

        # Overlapping stop 2 before stop 1 ends must fail
        overlap_stops = {
            'category': 'TRIP',
            'customer_name': 'Overlap Test',
            'customer_phone': '+91 98111 22334',
            'stops': [
                {
                    'order': 1,
                    'destination_name': 'Jaipur',
                    'arrival_date': str(d1),
                    'departure_date': str(d2),
                },
                {
                    'order': 2,
                    'destination_name': 'Udaipur',
                    'arrival_date': str(d1 + timedelta(days=1)),
                    'departure_date': str(d2 + timedelta(days=2)),
                },
            ],
        }
        res2 = self.client.post(reverse('booking-list-create'), overlap_stops, format='json')
        self.assertEqual(res2.status_code, status.HTTP_400_BAD_REQUEST)

    def test_shared_directory_visibility_isolation_and_snapshot_independence(self):
        self._auth_as('emp.ms@bookings.test')
        dest_res = self.client.post(
            reverse('destination-list-create'),
            {'name': 'Manali', 'state': 'Himachal Pradesh', 'country': 'India'},
            format='json',
        )
        self.assertEqual(dest_res.status_code, status.HTTP_201_CREATED)

        hotel_res = self.client.post(
            reverse('hotel-list-create'),
            {
                'destination': dest_res.data['id'],
                'name': 'Span Resort',
                'address': 'Kullu-Manali Highway',
                'contact_number': '+91 1902 240138',
                'available_room_types': 'Cottage, Suite',
            },
            format='json',
        )
        self.assertEqual(hotel_res.status_code, status.HTTP_201_CREATED)
        hotel_id = hotel_res.data['id']

        # Admin in same org sees and can use the hotel
        self._auth_as('admin.ms@bookings.test')
        list_hotels = self.client.get(reverse('hotel-list-create'))
        self.assertEqual(len(list_hotels.data), 1)

        d1 = self.today + timedelta(days=3)
        d2 = self.today + timedelta(days=6)
        bk_res = self.client.post(
            reverse('booking-list-create'),
            {
                'category': 'HOTEL',
                'customer_name': 'Snapshot Guest',
                'customer_phone': '+91 9876500001',
                'stops': [
                    {
                        'order': 1,
                        'destination': dest_res.data['id'],
                        'destination_name': 'Manali',
                        'hotel': hotel_id,
                        'hotel_name': 'Span Resort',
                        'hotel_location': 'Kullu-Manali Highway',
                        'hotel_contact_number': '+91 1902 240138',
                        'check_in_date': str(d1),
                        'check_out_date': str(d2),
                        'room_type': 'Cottage',
                    }
                ],
            },
            format='json',
        )
        self.assertEqual(bk_res.status_code, status.HTTP_201_CREATED)
        bk_id = bk_res.data['id']

        # Update master hotel -> existing booking snapshot must NOT change
        patch_hotel = self.client.patch(
            reverse('hotel-detail', kwargs={'pk': hotel_id}),
            {'name': 'Span Resort & Spa Updated', 'contact_number': '+91 1902 999999'},
            format='json',
        )
        self.assertEqual(patch_hotel.status_code, status.HTTP_200_OK)

        bk_detail = self.client.get(reverse('booking-detail', kwargs={'pk': bk_id}))
        self.assertEqual(bk_detail.data['stops'][0]['hotel_name'], 'Span Resort')
        self.assertEqual(bk_detail.data['stops'][0]['hotel_contact_number'], '+91 1902 240138')

        # Deleting referenced hotel is blocked (must deactivate instead)
        del_hotel = self.client.delete(reverse('hotel-detail', kwargs={'pk': hotel_id}))
        self.assertEqual(del_hotel.status_code, status.HTTP_400_BAD_REQUEST)

        # Other organization cannot access this hotel
        self._auth_as('admin.other@bookings.test')
        other_hotel = self.client.get(reverse('hotel-detail', kwargs={'pk': hotel_id}))
        self.assertEqual(other_hotel.status_code, status.HTTP_404_NOT_FOUND)

    def test_reverse_legacy_migration_preserves_employee_modified_stops(self):
        migration_mod = importlib.import_module(
            'bookings.migrations.0003_migrate_existing_bookings_to_stops'
        )
        from django.apps import apps

        bk = Booking.objects.create(
            category=Booking.Category.HOTEL,
            organization=self.org_a,
            created_by=self.admin_a,
            updated_by=self.admin_a,
            customer_name='Legacy Guest',
            customer_phone='+91 9800000001',
            destination='Shimla',
            hotel_name='Wildflower Hall',
            check_in_date=self.today + timedelta(days=2),
            check_out_date=self.today + timedelta(days=4),
        )
        unmodified_stop = ItineraryStop.objects.create(
            booking=bk,
            order=1,
            destination_name='Shimla',
            hotel_name='Wildflower Hall',
            is_migrated_legacy=True,
            migrated_modified=False,
        )
        modified_legacy_stop = ItineraryStop.objects.create(
            booking=bk,
            order=2,
            destination_name='Kufri',
            is_migrated_legacy=True,
            migrated_modified=True,
        )
        employee_created_stop = ItineraryStop.objects.create(
            booking=bk,
            order=3,
            destination_name='Chail',
            is_migrated_legacy=False,
            migrated_modified=False,
        )

        # Reverse migration must delete ONLY unmodified_stop
        migration_mod.backwards_remove_unmodified_legacy_stops(apps, None)

        self.assertFalse(ItineraryStop.objects.filter(pk=unmodified_stop.pk).exists())
        self.assertTrue(ItineraryStop.objects.filter(pk=modified_legacy_stop.pk).exists())
        self.assertTrue(ItineraryStop.objects.filter(pk=employee_created_stop.pk).exists())
