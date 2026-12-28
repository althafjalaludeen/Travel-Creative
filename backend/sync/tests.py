import uuid
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from bookings.models import Booking, Destination, Hotel, ItineraryStop
from organizations.models import Organization
from reminders.models import NotificationDelivery, Reminder
from .models import (
    OrganizationSyncState,
    SyncChange,
    SyncMutationLog,
    SyncSnapshotItem,
    SyncSnapshotSession,
)

User = get_user_model()


class Checkpoint2SchemaConstraintTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email='schema.admin@test.co',
            username='schema_admin',
            first_name='Schema',
            last_name='Admin',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org = Organization.objects.create(
            name='Schema Test Agency',
            email='schema@test.co',
            owner=self.user,
        )
        self.user.organization = self.org
        self.user.save(update_fields=['organization'])

    def test_org_sync_state_cursor_range_constraint(self):
        state = OrganizationSyncState.objects.get(organization=self.org)
        self.assertEqual(state.latest_cursor, 0)
        self.assertEqual(state.min_valid_cursor, 0)
        state.latest_cursor = 5
        state.min_valid_cursor = 2
        state.save()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                OrganizationSyncState.objects.filter(pk=state.pk).update(min_valid_cursor=10)

    def test_sync_change_constraints_and_upsert_payload(self):
        uid = uuid.uuid4()
        c1 = SyncChange.objects.create(
            organization=self.org,
            cursor=1,
            entity_type=SyncChange.EntityType.BOOKING,
            entity_sync_id=uid,
            operation=SyncChange.Operation.UPSERT,
            version=1,
            payload={'id': 1},
        )
        self.assertEqual(c1.cursor, 1)

        # Duplicate (organization, cursor) rejected
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SyncChange.objects.create(
                    organization=self.org,
                    cursor=1,
                    entity_type=SyncChange.EntityType.BOOKING,
                    entity_sync_id=uuid.uuid4(),
                    operation=SyncChange.Operation.DELETE,
                    version=1,
                    payload=None,
                )

        # UPSERT with null payload rejected
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SyncChange.objects.create(
                    organization=self.org,
                    cursor=2,
                    entity_type=SyncChange.EntityType.BOOKING,
                    entity_sync_id=uuid.uuid4(),
                    operation=SyncChange.Operation.UPSERT,
                    version=1,
                    payload=None,
                )

        # cursor < 1 rejected
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SyncChange.objects.create(
                    organization=self.org,
                    cursor=0,
                    entity_type=SyncChange.EntityType.BOOKING,
                    entity_sync_id=uuid.uuid4(),
                    operation=SyncChange.Operation.DELETE,
                    version=1,
                    payload=None,
                )

    def test_sync_mutation_log_uniqueness(self):
        cid = uuid.uuid4()
        SyncMutationLog.objects.create(
            organization=self.org,
            client_mutation_id=cid,
            user=self.user,
            entity_type=SyncChange.EntityType.BOOKING,
            entity_sync_id=uuid.uuid4(),
            request_hash='a' * 64,
            result_status=SyncMutationLog.ResultStatus.APPLIED,
            http_status=201,
            response_payload={'ok': True},
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SyncMutationLog.objects.create(
                    organization=self.org,
                    client_mutation_id=cid,
                    user=self.user,
                    entity_type=SyncChange.EntityType.BOOKING,
                    entity_sync_id=uuid.uuid4(),
                    request_hash='a' * 64,
                    result_status=SyncMutationLog.ResultStatus.APPLIED,
                    http_status=201,
                    response_payload={'ok': True},
                )

    def test_snapshot_session_and_item_constraints(self):
        sess = SyncSnapshotSession.objects.create(
            organization=self.org,
            user=self.user,
            snapshot_cursor=0,
            total_items=1,
            expires_at=timezone.now() + timedelta(minutes=15),
        )
        SyncSnapshotItem.objects.create(
            session=sess,
            seq=1,
            entity_type=SyncChange.EntityType.BOOKING,
            entity_sync_id=uuid.uuid4(),
            entity_version=1,
            payload={'ref': 'TC-1'},
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SyncSnapshotItem.objects.create(
                    session=sess,
                    seq=1,
                    entity_type=SyncChange.EntityType.BOOKING,
                    entity_sync_id=uuid.uuid4(),
                    entity_version=1,
                    payload={'ref': 'TC-2'},
                )

    def test_entity_sync_ids_version_checks_and_delivery_claim_constraint(self):
        dest = Destination.objects.create(
            organization=self.org,
            name='Munnar',
            created_by=self.user,
            updated_by=self.user,
        )
        hotel = Hotel.objects.create(
            organization=self.org,
            destination=dest,
            destination_name='Munnar',
            name='Tea Valley',
            created_by=self.user,
            updated_by=self.user,
        )
        bk = Booking.objects.create(
            organization=self.org,
            created_by=self.user,
            updated_by=self.user,
            customer_name='Test Sync',
            customer_phone='+91 9876543210',
        )
        stop = ItineraryStop.objects.create(
            booking=bk,
            order=1,
            destination=dest,
            destination_name='Munnar',
            hotel=hotel,
            hotel_name='Tea Valley',
        )
        rem = Reminder.objects.create(
            organization=self.org,
            booking=bk,
            stop=stop,
            event_type='HOTEL_CHECK_IN',
            event_datetime=timezone.now() + timedelta(days=2),
            scheduled_for=timezone.now() + timedelta(days=1),
            dedupe_key=f'test-{bk.id}',
        )
        self.assertIsNotNone(bk.sync_id)
        self.assertIsNotNone(stop.sync_id)
        self.assertIsNotNone(rem.sync_id)
        self.assertEqual(bk.version, 1)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Booking.objects.filter(pk=bk.pk).update(version=0)

        # PROCESSING without claim fields must fail
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                NotificationDelivery.objects.create(
                    reminder=rem,
                    recipient=self.user,
                    channel=NotificationDelivery.Channel.EMAIL,
                    status=NotificationDelivery.Status.PROCESSING,
                    group_key='g1',
                )


from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from django.contrib.admin.sites import site as admin_site
from django.db import connections
from django.test import RequestFactory, TransactionTestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from bookings.services import create_booking, update_booking
from reminders.delivery import dispatch_due_reminders
from sync.services import SyncConflictError, compute_request_hash, execute_idempotent_mutation


class Checkpoint3SharedServicesTests(APITestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.admin_a = User.objects.create_user(
            email='c3.admin@agency.test',
            username='c3_admin',
            first_name='Alice',
            last_name='Owner',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org_a = Organization.objects.create(
            name='Checkpoint 3 Agency',
            email='c3@agency.test',
            owner=self.admin_a,
        )
        self.admin_a.organization = self.org_a
        self.admin_a.save(update_fields=['organization'])

        self.emp_a = User.objects.create_user(
            email='c3.emp@agency.test',
            username='c3_emp',
            first_name='Liam',
            last_name='Advisor',
            password='StrongPassword123!',
            role=User.Role.EMPLOYEE,
            organization=self.org_a,
        )

        self.admin_b = User.objects.create_user(
            email='c3.adminb@agency.test',
            username='c3_adminb',
            first_name='Bob',
            last_name='Other',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org_b = Organization.objects.create(
            name='Checkpoint 3 Other',
            email='c3b@agency.test',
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

    def test_client_uuid_preservation_and_cross_org_reuse_rejected(self):
        self._auth_as('c3.emp@agency.test')
        bk_uid = str(uuid.uuid4())
        stop_uid = str(uuid.uuid4())
        dest_uid = str(uuid.uuid4())
        hotel_uid = str(uuid.uuid4())

        d_res = self.client.post(
            reverse('destination-list-create'),
            {'sync_id': dest_uid, 'name': 'Kochi'},
            format='json',
        )
        self.assertEqual(d_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(d_res.data['sync_id'], dest_uid)

        h_res = self.client.post(
            reverse('hotel-list-create'),
            {'sync_id': hotel_uid, 'destination': d_res.data['id'], 'name': 'Grand Hyatt'},
            format='json',
        )
        self.assertEqual(h_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(h_res.data['sync_id'], hotel_uid)

        b_res = self.client.post(
            reverse('booking-list-create'),
            {
                'sync_id': bk_uid,
                'category': 'HOTEL',
                'customer_name': 'UUID Guest',
                'customer_phone': '+91 9876543210',
                'stops': [
                    {
                        'sync_id': stop_uid,
                        'order': 1,
                        'destination': d_res.data['id'],
                        'destination_name': 'Kochi',
                        'hotel': h_res.data['id'],
                        'hotel_name': 'Grand Hyatt',
                        'check_in_date': str(self.today + timedelta(days=5)),
                        'check_out_date': str(self.today + timedelta(days=7)),
                    }
                ],
            },
            format='json',
        )
        self.assertEqual(b_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(b_res.data['sync_id'], bk_uid)
        self.assertEqual(b_res.data['stops'][0]['sync_id'], stop_uid)

        # Cross-org reuse of bk_uid must fail
        self._auth_as('c3.adminb@agency.test')
        reuse_res = self.client.post(
            reverse('booking-list-create'),
            {
                'sync_id': bk_uid,
                'category': 'TRIP',
                'customer_name': 'Other Org',
                'customer_phone': '+91 9876543211',
                'destination': 'Goa',
                'trip_start_date': str(self.today + timedelta(days=5)),
            },
            format='json',
        )
        self.assertEqual(reuse_res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_ordinary_patch_preserves_stops_replace_stops_and_noop_and_conflict(self):
        self._auth_as('c3.emp@agency.test')
        d1 = self.today + timedelta(days=4)
        d2 = self.today + timedelta(days=6)
        res = self.client.post(
            reverse('booking-list-create'),
            {
                'category': 'COMBINED',
                'customer_name': 'Patch Guest',
                'customer_phone': '+91 9876543210',
                'stops': [
                    {
                        'order': 1,
                        'destination_name': 'Jaipur',
                        'arrival_date': str(d1),
                        'departure_date': str(d2),
                        'hotel_name': 'Rambagh',
                        'check_in_date': str(d1),
                        'check_out_date': str(d2),
                    }
                ],
            },
            format='json',
        )
        bk_id = res.data['id']
        stop_sync_id = res.data['stops'][0]['sync_id']
        self.assertEqual(res.data['version'], 1)

        # Ordinary PATCH omitting stops preserves stops and bumps version to 2
        p1 = self.client.patch(
            reverse('booking-detail', kwargs={'pk': bk_id}),
            {'customer_name': 'Patch Guest Updated', 'expected_version': 1},
            format='json',
        )
        self.assertEqual(p1.status_code, status.HTTP_200_OK)
        self.assertEqual(p1.data['version'], 2)
        self.assertEqual(len(p1.data['stops']), 1)
        self.assertEqual(p1.data['stops'][0]['sync_id'], stop_sync_id)

        # No-op PATCH does not increment version
        noop = self.client.patch(
            reverse('booking-detail', kwargs={'pk': bk_id}),
            {'customer_name': 'Patch Guest Updated', 'expected_version': 2},
            format='json',
        )
        self.assertEqual(noop.status_code, status.HTTP_200_OK)
        self.assertEqual(noop.data['version'], 2)

        # Stale expected_version returns 409 CONFLICT
        stale = self.client.patch(
            reverse('booking-detail', kwargs={'pk': bk_id}),
            {'customer_name': 'Stale', 'expected_version': 1},
            format='json',
        )
        self.assertEqual(stale.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(stale.data['server_version'], 2)

        # Explicit replace_stops=true with new stop
        new_stop_uid = str(uuid.uuid4())
        rep = self.client.patch(
            reverse('booking-detail', kwargs={'pk': bk_id}),
            {
                'replace_stops': True,
                'expected_version': 2,
                'stops': [
                    {
                        'sync_id': stop_sync_id,
                        'order': 1,
                        'destination_name': 'Jaipur',
                        'arrival_date': str(d1),
                        'departure_date': str(d2),
                        'hotel_name': 'Rambagh',
                        'check_in_date': str(d1),
                        'check_out_date': str(d2),
                    },
                    {
                        'sync_id': new_stop_uid,
                        'order': 2,
                        'destination_name': 'Udaipur',
                        'arrival_date': str(d2 + timedelta(days=1)),
                        'departure_date': str(d2 + timedelta(days=3)),
                    },
                ],
            },
            format='json',
        )
        self.assertEqual(rep.status_code, status.HTTP_200_OK)
        self.assertEqual(rep.data['version'], 3)
        self.assertEqual(len(rep.data['stops']), 2)

    def test_soft_delete_tombstone_reminder_cancellation_and_filtering(self):
        self._auth_as('c3.admin@agency.test')
        d1 = self.today + timedelta(days=5)
        d2 = self.today + timedelta(days=7)
        res = self.client.post(
            reverse('booking-list-create'),
            {
                'category': 'HOTEL',
                'customer_name': 'Delete Guest',
                'customer_phone': '+91 9876543210',
                'stops': [
                    {
                        'order': 1,
                        'destination_name': 'Goa',
                        'hotel_name': 'Taj',
                        'check_in_date': str(d1),
                        'check_out_date': str(d2),
                    }
                ],
            },
            format='json',
        )
        bk_id = res.data['id']
        bk_sync_id = res.data['sync_id']
        self.assertGreater(Reminder.objects.filter(booking_id=bk_id, status='SCHEDULED').count(), 0)

        del_res = self.client.delete(reverse('booking-detail', kwargs={'pk': bk_id}))
        self.assertEqual(del_res.status_code, status.HTTP_204_NO_CONTENT)

        bk = Booking.objects.get(pk=bk_id)
        self.assertIsNotNone(bk.deleted_at)
        self.assertEqual(bk.version, 2)
        self.assertEqual(Reminder.objects.filter(booking_id=bk_id, status='SCHEDULED').count(), 0)
        self.assertTrue(
            SyncChange.objects.filter(
                organization=self.org_a,
                entity_type='BOOKING',
                entity_sync_id=bk_sync_id,
                operation='DELETE',
                payload__isnull=True,
            ).exists()
        )
        self.assertEqual(self.client.get(reverse('booking-list-create')).data['count'], 0)
        self.assertEqual(
            self.client.get(reverse('booking-detail', kwargs={'pk': bk_id})).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_idempotency_retry_hash_mismatch_and_cross_user_rejection(self):
        self._auth_as('c3.emp@agency.test')
        idem_key = str(uuid.uuid4())
        payload = {
            'category': 'TRIP',
            'customer_name': 'Idem Guest',
            'customer_phone': '+91 9876543210',
            'stops': [
                {
                    'order': 1,
                    'destination_name': 'Shimla',
                    'arrival_date': str(self.today + timedelta(days=3)),
                }
            ],
        }
        r1 = self.client.post(
            reverse('booking-list-create'),
            payload,
            format='json',
            HTTP_IDEMPOTENCY_KEY=idem_key,
        )
        self.assertEqual(r1.status_code, status.HTTP_201_CREATED)

        # Replay with same key + same payload -> returns stored response without duplicate booking
        r2 = self.client.post(
            reverse('booking-list-create'),
            payload,
            format='json',
            HTTP_IDEMPOTENCY_KEY=idem_key,
        )
        self.assertEqual(r2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r2.data['id'], r1.data['id'])
        self.assertEqual(Booking.objects.filter(organization=self.org_a).count(), 1)

        # Replay with different payload -> 409 IDEMPOTENCY_CONFLICT
        bad_payload = dict(payload, customer_name='Changed Name')
        r3 = self.client.post(
            reverse('booking-list-create'),
            bad_payload,
            format='json',
            HTTP_IDEMPOTENCY_KEY=idem_key,
        )
        self.assertEqual(r3.status_code, status.HTTP_409_CONFLICT)

        # Replay by different user in same org -> 403 IDEMPOTENCY_FORBIDDEN
        self._auth_as('c3.admin@agency.test')
        r4 = self.client.post(
            reverse('booking-list-create'),
            payload,
            format='json',
            HTTP_IDEMPOTENCY_KEY=idem_key,
        )
        self.assertEqual(r4.status_code, status.HTTP_403_FORBIDDEN)

    def test_atomic_rollback_on_injected_failure(self):
        before_bookings = Booking.objects.count()
        before_changes = SyncChange.objects.count()

        with patch('bookings.services.sync_booking_reminders', side_effect=RuntimeError('Injected failure')):
            with self.assertRaises(RuntimeError):
                create_booking(
                    self.emp_a,
                    {'category': 'TRIP', 'customer_name': 'Rollback Guest', 'customer_phone': '+91 9876543210'},
                    stops_data=[{'order': 1, 'destination_name': 'Leh', 'arrival_date': self.today + timedelta(days=2)}],
                )

        self.assertEqual(Booking.objects.count(), before_bookings)
        self.assertEqual(SyncChange.objects.count(), before_changes)

    def test_admin_readonly_protection_and_org_editable(self):
        superuser = User.objects.create_superuser(
            email='c3.super@agency.test',
            username='c3_super',
            first_name='Super',
            last_name='Admin',
            password='StrongPassword123!',
        )
        rf = RequestFactory()
        req = rf.get('/admin/')
        req.user = superuser

        for model_cls in (Booking, Destination, Hotel, Reminder, SyncChange, OrganizationSyncState):
            model_admin = admin_site._registry[model_cls]
            self.assertFalse(model_admin.has_add_permission(req))
            self.assertFalse(model_admin.has_change_permission(req))
            self.assertFalse(model_admin.has_delete_permission(req))

        org_admin = admin_site._registry[Organization]
        self.assertTrue(org_admin.has_change_permission(req))

    def test_outbox_stale_claim_recovery(self):
        bk = create_booking(
            self.emp_a,
            {'category': 'HOTEL', 'customer_name': 'Lease Guest', 'customer_phone': '+91 9876543210'},
            stops_data=[
                {
                    'order': 1,
                    'destination_name': 'Pune',
                    'hotel_name': 'Conrad',
                    'check_in_date': self.today + timedelta(days=2),
                    'check_out_date': self.today + timedelta(days=4),
                }
            ],
        )
        rem = Reminder.objects.filter(booking=bk).first()
        stale_delivery = NotificationDelivery.objects.create(
            reminder=rem,
            recipient=self.emp_a,
            channel=NotificationDelivery.Channel.EMAIL,
            status=NotificationDelivery.Status.PROCESSING,
            group_key='g-stale',
            claimed_at=timezone.now() - timedelta(minutes=10),
            claim_token=uuid.uuid4(),
        )

        # SMTP unconfigured -> fails cleanly, clears stale claim, increments attempts
        dispatch_due_reminders()
        stale_delivery.refresh_from_db()
        self.assertEqual(stale_delivery.status, NotificationDelivery.Status.FAILED)
        self.assertEqual(stale_delivery.attempts, 1)
        self.assertIsNone(stale_delivery.claimed_at)


class Checkpoint3PostgreSQLConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.admin_a = User.objects.create_user(
            email='conc.a@agency.test',
            username='conc_a',
            first_name='Conc',
            last_name='A',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org_a = Organization.objects.create(
            name='Concurrency Agency A',
            email='conca@agency.test',
            owner=self.admin_a,
        )
        self.admin_a.organization = self.org_a
        self.admin_a.save(update_fields=['organization'])

        self.admin_b = User.objects.create_user(
            email='conc.b@agency.test',
            username='conc_b',
            first_name='Conc',
            last_name='B',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org_b = Organization.objects.create(
            name='Concurrency Agency B',
            email='concb@agency.test',
            owner=self.admin_b,
        )
        self.admin_b.organization = self.org_b
        self.admin_b.save(update_fields=['organization'])

    def test_concurrent_cursor_allocation_and_booking_updates_and_idempotency(self):
        # 1. Concurrent booking creations in Org A + Org B -> contiguous unique cursors, no gaps/dups
        def worker_create(idx):
            connections.close_all()
            try:
                user = self.admin_a if idx < 4 else self.admin_b
                return create_booking(
                    user,
                    {
                        'category': 'TRIP',
                        'customer_name': f'Conc Guest {idx}',
                        'customer_phone': '+91 9876543210',
                    },
                    stops_data=[
                        {
                            'order': 1,
                            'destination_name': 'Goa',
                            'arrival_date': self.today + timedelta(days=5),
                        }
                    ],
                ).id
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=6) as pool:
            created_ids = list(pool.map(worker_create, range(6), timeout=30))

        self.assertEqual(len(created_ids), 6)
        org_a_cursors = list(
            SyncChange.objects.filter(organization=self.org_a)
            .order_by('cursor')
            .values_list('cursor', flat=True)
        )
        self.assertEqual(org_a_cursors, list(range(1, len(org_a_cursors) + 1)))

        # 2. Concurrent updates to same booking with expected_version=1 -> 1 succeeds, 1 conflicts
        target_bk_id = created_ids[0]

        def worker_update(idx):
            connections.close_all()
            try:
                bk = update_booking(
                    self.admin_a,
                    target_bk_id,
                    {'customer_name': f'Updated {idx}'},
                    expected_version=1,
                )
                return ('OK', bk.version)
            except SyncConflictError:
                return ('CONFLICT', None)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(worker_update, [1, 2], timeout=20))

        statuses = sorted(r[0] for r in results)
        self.assertEqual(statuses, ['CONFLICT', 'OK'])

        # 3. Concurrent duplicate idempotent mutations -> business logic runs once
        cid = uuid.uuid4()
        req_hash = compute_request_hash('POST', 'conc:test', 'BOOKING', body={'k': 'v'})
        exec_count = {'n': 0}

        def worker_idem(_):
            connections.close_all()
            try:
                def fn(org, sync_state):
                    exec_count['n'] += 1
                    return 201, {'created': True}, uuid.uuid4()
                return execute_idempotent_mutation(
                    self.org_a, self.admin_a, cid, 'BOOKING', None, req_hash, fn
                )
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=3) as pool:
            idem_results = list(pool.map(worker_idem, range(3), timeout=20))

        self.assertEqual(exec_count['n'], 1)
        self.assertEqual(sum(1 for _, _, dup in idem_results if not dup), 1)
        self.assertEqual(sum(1 for _, _, dup in idem_results if dup), 2)


class Checkpoint3AdminReadOnlyHTTPTests(TestCase):
    """Verify Django Admin enforces view-only access on all 11 synchronized/audit models."""

    def setUp(self):
        self.superuser = User.objects.create_superuser(
            email='c3.super@agency.test',
            username='c3_super',
            first_name='Super',
            last_name='Admin',
            password='StrongPassword123!',
        )
        self.org = Organization.objects.create(
            name='Admin Test Org',
            email='admintest@agency.test',
            owner=self.superuser,
        )
        self.superuser.organization = self.org
        self.superuser.save(update_fields=['organization'])

        from bookings.services import create_booking, create_destination, create_hotel
        self.dest = create_destination(self.superuser, {'name': 'Goa', 'country': 'India'})
        self.hotel = create_hotel(
            self.superuser,
            {'name': 'Taj Goa', 'address': 'Beach Rd', 'destination': self.dest, 'contact_number': '1234567890'},
        )
        today = timezone.localdate()
        self.booking = create_booking(
            self.superuser,
            {
                'category': 'HOTEL',
                'customer_name': 'Admin Guest',
                'customer_phone': '+91 9876543210',
            },
            stops_data=[
                {
                    'order': 1,
                    'destination': self.dest,
                    'destination_name': 'Goa',
                    'arrival_date': today + timedelta(days=5),
                    'departure_date': today + timedelta(days=7),
                    'hotel': self.hotel,
                    'hotel_name': 'Taj Goa',
                    'check_in_date': today + timedelta(days=5),
                    'check_out_date': today + timedelta(days=7),
                }
            ],
        )
        self.stop = self.booking.stops.first()
        self.reminder = Reminder.objects.filter(booking=self.booking).first()
        from reminders.models import BookingReminderRule
        self.rule = BookingReminderRule.objects.filter(booking=self.booking).first()
        self.sync_state = OrganizationSyncState.objects.get(organization=self.org)
        self.sync_change = SyncChange.objects.filter(organization=self.org).first()
        self.client.force_login(self.superuser)

    def test_all_11_sync_models_are_view_only_in_admin(self):
        from django.contrib import admin as django_admin
        from django.urls import reverse
        from bookings.admin import ItineraryStopInline

        readonly_targets = [
            ('bookings', 'booking', self.booking.pk),
            ('bookings', 'destination', self.dest.pk),
            ('bookings', 'hotel', self.hotel.pk),
            ('reminders', 'reminder', self.reminder.pk),
            ('reminders', 'bookingreminderrule', self.rule.pk),
            ('sync', 'organizationsyncstate', self.sync_state.pk),
            ('sync', 'syncchange', self.sync_change.pk),
            ('sync', 'syncmutationlog', None),
            ('sync', 'syncsnapshotsession', None),
            ('sync', 'syncsnapshotitem', None),
        ]

        for app_label, model_name, obj_pk in readonly_targets:
            changelist_url = reverse(f'admin:{app_label}_{model_name}_changelist')
            add_url = reverse(f'admin:{app_label}_{model_name}_add')

            self.assertEqual(self.client.get(changelist_url).status_code, 200, f'{app_label}.{model_name} changelist')
            self.assertEqual(self.client.get(add_url).status_code, 403, f'{app_label}.{model_name} GET add')
            self.assertEqual(self.client.post(add_url, {}).status_code, 403, f'{app_label}.{model_name} POST add')

            if obj_pk is not None:
                change_url = reverse(f'admin:{app_label}_{model_name}_change', args=[obj_pk])
                delete_url = reverse(f'admin:{app_label}_{model_name}_delete', args=[obj_pk])
                self.assertEqual(self.client.get(change_url).status_code, 200, f'{app_label}.{model_name} GET change')
                self.assertEqual(self.client.post(change_url, {}).status_code, 403, f'{app_label}.{model_name} POST change')
                self.assertEqual(self.client.post(delete_url, {'post': 'yes'}).status_code, 403, f'{app_label}.{model_name} POST delete')

                # Bulk delete action must not delete the record
                bulk_resp = self.client.post(
                    changelist_url,
                    {'action': 'delete_selected', '_selected_action': [str(obj_pk)]},
                )
                self.assertIn(bulk_resp.status_code, (200, 302, 403))

        # Verify ItineraryStopInline (11th model) is read-only inside BookingAdmin
        inline = ItineraryStopInline(Booking, django_admin.site)
        fake_req = self.client.request().wsgi_request if hasattr(self.client, 'request') else None
        self.assertFalse(inline.has_add_permission(fake_req, self.booking))
        self.assertFalse(inline.has_change_permission(fake_req, self.booking))
        self.assertFalse(inline.has_delete_permission(fake_req, self.booking))
        self.assertFalse(inline.can_delete)

        # Verify records still exist after attempted deletes
        self.assertTrue(Booking.objects.filter(pk=self.booking.pk).exists())
        self.assertTrue(Reminder.objects.filter(pk=self.reminder.pk).exists())

        # Verify OrganizationAdmin remains editable for superuser
        org_change_url = reverse('admin:organizations_organization_change', args=[self.org.pk])
        self.assertEqual(self.client.get(org_change_url).status_code, 200)


class Checkpoint3OrgSyncStateInitTests(TestCase):
    """Verify OrganizationSyncState automatic creation and preservation."""

    def test_org_creation_and_ensure_idempotency(self):
        from sync.services import ensure_org_sync_state

        owner = User.objects.create_user(
            email='init.owner@agency.test',
            username='init_owner',
            first_name='Init',
            last_name='Owner',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        org = Organization.objects.create(name='Init Org', email='init@agency.test', owner=owner)
        state = OrganizationSyncState.objects.get(organization=org)
        self.assertEqual(state.latest_cursor, 0)
        self.assertEqual(state.min_valid_cursor, 0)

        # Advance cursor and verify ensure_org_sync_state preserves it
        state.latest_cursor = 7
        state.min_valid_cursor = 2
        state.save()
        ensured = ensure_org_sync_state(org)
        self.assertEqual(ensured.latest_cursor, 7)
        self.assertEqual(ensured.min_valid_cursor, 2)


class Checkpoint3CompatibilityAndNoOpTests(APITestCase):
    """Verify Booking aggregate compatibility matrix, no-op guards, and Reminder Idempotency-Key."""

    def setUp(self):
        self.today = timezone.localdate()
        self.admin = User.objects.create_user(
            email='compat.admin@agency.test',
            username='compat_admin',
            first_name='Compat',
            last_name='Admin',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.emp = User.objects.create_user(
            email='compat.emp@agency.test',
            username='compat_emp',
            first_name='Compat',
            last_name='Emp',
            password='StrongPassword123!',
            role=User.Role.EMPLOYEE,
        )
        self.org = Organization.objects.create(name='Compat Org', email='compat@agency.test', owner=self.admin)
        self.admin.organization = self.org
        self.admin.save(update_fields=['organization'])
        self.emp.organization = self.org
        self.emp.save(update_fields=['organization'])

        self.other_admin = User.objects.create_user(
            email='compat.other@agency.test',
            username='compat_other',
            first_name='Other',
            last_name='Admin',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.other_org = Organization.objects.create(
            name='Other Compat Org', email='othercompat@agency.test', owner=self.other_admin
        )
        self.other_admin.organization = self.other_org
        self.other_admin.save(update_fields=['organization'])

        self.client.force_authenticate(user=self.admin)

    def test_booking_compatibility_matrix_and_noops(self):
        from django.urls import reverse

        d1 = self.today + timedelta(days=5)
        d2 = self.today + timedelta(days=7)
        create_res = self.client.post(
            reverse('booking-list-create'),
            {
                'category': 'COMBINED',
                'customer_name': 'Matrix Guest',
                'customer_phone': '+91 9876543210',
                'stops': [
                    {
                        'order': 1,
                        'destination_name': 'Munnar',
                        'arrival_date': str(d1),
                        'departure_date': str(d2),
                        'hotel_name': 'Tea Valley',
                        'check_in_date': str(d1),
                        'check_out_date': str(d2),
                    }
                ],
            },
            format='json',
        )
        self.assertEqual(create_res.status_code, 201)
        bk_id = create_res.data['id']
        stop_sync_id = create_res.data['stops'][0]['sync_id']
        cursor_before = OrganizationSyncState.objects.get(organization=self.org).latest_cursor

        # 1. replace_stops=true with duplicate sync_ids -> 400
        dup_res = self.client.patch(
            reverse('booking-detail', kwargs={'pk': bk_id}),
            {
                'replace_stops': True,
                'expected_version': 1,
                'stops': [
                    {'sync_id': stop_sync_id, 'order': 1, 'destination_name': 'A', 'arrival_date': str(d1)},
                    {'sync_id': stop_sync_id, 'order': 2, 'destination_name': 'B', 'arrival_date': str(d2)},
                ],
            },
            format='json',
        )
        self.assertEqual(dup_res.status_code, 400)

        # 2. replace_stops=true with foreign stop sync_id -> 400
        other_bk = self.client.post(
            reverse('booking-list-create'),
            {
                'category': 'TRIP',
                'customer_name': 'Second Guest',
                'customer_phone': '+91 9876543210',
                'stops': [{'order': 1, 'destination_name': 'Ooty', 'arrival_date': str(d1)}],
            },
            format='json',
        ).data
        foreign_stop_sync = other_bk['stops'][0]['sync_id']
        foreign_res = self.client.patch(
            reverse('booking-detail', kwargs={'pk': bk_id}),
            {
                'replace_stops': True,
                'expected_version': 1,
                'stops': [{'sync_id': foreign_stop_sync, 'order': 1, 'destination_name': 'X', 'arrival_date': str(d1)}],
            },
            format='json',
        )
        self.assertEqual(foreign_res.status_code, 400)

        # 3. replace_stops=true with empty list [] -> 400
        empty_res = self.client.patch(
            reverse('booking-detail', kwargs={'pk': bk_id}),
            {'replace_stops': True, 'expected_version': 1, 'stops': []},
            format='json',
        )
        self.assertEqual(empty_res.status_code, 400)

        # 4. Legacy PATCH containing stops (without replace_stops flag) -> 200
        legacy_res = self.client.patch(
            reverse('booking-detail', kwargs={'pk': bk_id}),
            {
                'stops': [
                    {
                        'sync_id': stop_sync_id,
                        'order': 1,
                        'destination_name': 'Munnar Hills',
                        'arrival_date': str(d1),
                        'departure_date': str(d2),
                        'hotel_name': 'Tea Valley',
                        'check_in_date': str(d1),
                        'check_out_date': str(d2),
                    }
                ]
            },
            format='json',
        )
        self.assertEqual(legacy_res.status_code, 200)
        self.assertEqual(legacy_res.data['version'], 2)
        self.assertEqual(legacy_res.data['stops'][0]['destination_name'], 'Munnar Hills')

        # 5. Reminder no-ops & Idempotency-Key
        rem = Reminder.objects.filter(booking_id=bk_id).first()
        idem_key = str(uuid.uuid4())
        ack1 = self.client.post(
            reverse('reminder-acknowledge', kwargs={'pk': rem.pk}),
            {'expected_version': rem.version},
            format='json',
            HTTP_IDEMPOTENCY_KEY=idem_key,
        )
        self.assertEqual(ack1.status_code, 200)
        ver_after_ack = ack1.data['version']
        cursor_after_ack = OrganizationSyncState.objects.get(organization=self.org).latest_cursor

        # Replay same Idempotency-Key
        ack_replay = self.client.post(
            reverse('reminder-acknowledge', kwargs={'pk': rem.pk}),
            {'expected_version': rem.version},
            format='json',
            HTTP_IDEMPOTENCY_KEY=idem_key,
        )
        self.assertEqual(ack_replay.status_code, 200)
        self.assertEqual(ack_replay.data['version'], ver_after_ack)

        # Different user with same Idempotency-Key -> 403
        self.client.force_authenticate(user=self.emp)
        ack_other_user = self.client.post(
            reverse('reminder-acknowledge', kwargs={'pk': rem.pk}),
            {'expected_version': rem.version},
            format='json',
            HTTP_IDEMPOTENCY_KEY=idem_key,
        )
        self.assertEqual(ack_other_user.status_code, 403)

        # Re-acknowledge without Idempotency-Key (true no-op) -> version and cursor unchanged
        self.client.force_authenticate(user=self.admin)
        ack_noop = self.client.post(
            reverse('reminder-acknowledge', kwargs={'pk': rem.pk}),
            {},
            format='json',
        )
        self.assertEqual(ack_noop.status_code, 200)
        self.assertEqual(ack_noop.data['version'], ver_after_ack)
        self.assertEqual(OrganizationSyncState.objects.get(organization=self.org).latest_cursor, cursor_after_ack)

        # Destination & Hotel no-op PATCH
        dest_res = self.client.post(reverse('destination-list-create'), {'name': 'Kochi', 'country': 'India'}, format='json')
        d_id = dest_res.data['id']
        cur_before_dest_noop = OrganizationSyncState.objects.get(organization=self.org).latest_cursor
        dest_noop = self.client.patch(
            reverse('destination-detail', kwargs={'pk': d_id}),
            {'name': 'Kochi', 'expected_version': 1},
            format='json',
        )
        self.assertEqual(dest_noop.status_code, 200)
        self.assertEqual(dest_noop.data['version'], 1)
        self.assertEqual(OrganizationSyncState.objects.get(organization=self.org).latest_cursor, cur_before_dest_noop)


class Checkpoint3AtomicRollbackMatrixTests(TestCase):
    """Verify atomic rollback on mid-transaction failures across Booking, Reminder, and Idempotency."""

    def setUp(self):
        self.today = timezone.localdate()
        self.admin = User.objects.create_user(
            email='rb.admin@agency.test',
            username='rb_admin',
            first_name='RB',
            last_name='Admin',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org = Organization.objects.create(name='RB Org', email='rb@agency.test', owner=self.admin)
        self.admin.organization = self.org
        self.admin.save(update_fields=['organization'])

    def test_atomic_rollback_on_injected_failures(self):
        from unittest.mock import patch
        from bookings.services import create_booking, update_booking
        from reminders.services import acknowledge_reminder
        from sync.services import compute_request_hash, execute_idempotent_mutation

        d1 = self.today + timedelta(days=5)

        # 1. Failure during cursor allocation on create_booking -> zero partial rows
        with patch('bookings.services.allocate_cursor_and_record_change', side_effect=RuntimeError('boom_cursor')):
            with self.assertRaises(RuntimeError):
                create_booking(
                    self.admin,
                    {'category': 'TRIP', 'customer_name': 'RB Guest', 'customer_phone': '+91 9876543210'},
                    stops_data=[{'order': 1, 'destination_name': 'Goa', 'arrival_date': d1}],
                )
        self.assertEqual(Booking.objects.filter(organization=self.org).count(), 0)
        self.assertEqual(ItineraryStop.objects.count(), 0)
        self.assertEqual(Reminder.objects.filter(organization=self.org).count(), 0)
        self.assertEqual(OrganizationSyncState.objects.get(organization=self.org).latest_cursor, 0)

        # Create a valid booking for update/reminder rollback checks
        bk = create_booking(
            self.admin,
            {'category': 'TRIP', 'customer_name': 'Valid Guest', 'customer_phone': '+91 9876543210'},
            stops_data=[{'order': 1, 'destination_name': 'Goa', 'arrival_date': d1}],
        )
        cursor_after_create = OrganizationSyncState.objects.get(organization=self.org).latest_cursor

        # 2. Failure during sync_booking_reminders on update_booking -> booking & cursor rolled back
        with patch('bookings.services.sync_booking_reminders', side_effect=RuntimeError('boom_rem')):
            with self.assertRaises(RuntimeError):
                update_booking(self.admin, bk.id, {'customer_name': 'Should Rollback'}, expected_version=1)
        bk.refresh_from_db()
        self.assertEqual(bk.customer_name, 'Valid Guest')
        self.assertEqual(bk.version, 1)
        self.assertEqual(OrganizationSyncState.objects.get(organization=self.org).latest_cursor, cursor_after_create)

        # 3. Failure during reminder SyncChange emission -> reminder status & version rolled back
        rem = Reminder.objects.filter(booking=bk).first()
        with patch('reminders.services._emit_reminder_sync_change', side_effect=RuntimeError('boom_rem_sync')):
            with self.assertRaises(RuntimeError):
                acknowledge_reminder(self.admin, rem.id, expected_version=rem.version)
        rem.refresh_from_db()
        self.assertNotEqual(rem.status, Reminder.Status.ACKNOWLEDGED)
        self.assertEqual(rem.version, 1)
        self.assertEqual(OrganizationSyncState.objects.get(organization=self.org).latest_cursor, cursor_after_create)

        # 4. Unexpected RuntimeError inside execute_idempotent_mutation -> no SyncMutationLog created
        cid = uuid.uuid4()
        req_hash = compute_request_hash('POST', 'rb:test', 'BOOKING', body={'a': 1})
        with self.assertRaises(RuntimeError):
            execute_idempotent_mutation(
                self.org,
                self.admin,
                cid,
                'BOOKING',
                None,
                req_hash,
                lambda org, state: (_ for _ in ()).throw(RuntimeError('boom_idem')),
            )
        self.assertFalse(SyncMutationLog.objects.filter(organization=self.org, client_mutation_id=cid).exists())


class Checkpoint3BookingSchedulerConcurrencyTests(TransactionTestCase):
    """Real PostgreSQL concurrency test: Booking schedule update vs Reminder scheduler dispatch."""

    def setUp(self):
        self.today = timezone.localdate()
        self.admin = User.objects.create_user(
            email='schedconc.admin@agency.test',
            username='schedconc_admin',
            first_name='Sched',
            last_name='Admin',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org = Organization.objects.create(name='Sched Conc Org', email='schedconc@agency.test', owner=self.admin)
        self.admin.organization = self.org
        self.admin.save(update_fields=['organization'])

    def test_booking_update_vs_scheduler_dispatch_concurrent(self):
        import threading
        from concurrent.futures import ThreadPoolExecutor
        from django.db import connections
        from bookings.services import create_booking, replace_booking_stops
        from reminders.delivery import dispatch_due_reminders

        d1 = self.today + timedelta(days=1)
        bk = create_booking(
            self.admin,
            {'category': 'TRIP', 'customer_name': 'Sched Guest', 'customer_phone': '+91 9876543210'},
            stops_data=[{'order': 1, 'destination_name': 'Munnar', 'arrival_date': d1}],
        )
        # Ensure reminder is due so scheduler attempts to publish it
        Reminder.objects.filter(booking=bk).update(
            scheduled_for=timezone.now() - timedelta(minutes=10),
            status=Reminder.Status.SCHEDULED,
        )

        barrier = threading.Barrier(2, timeout=10)

        def worker_update():
            connections.close_all()
            try:
                barrier.wait()
                return replace_booking_stops(
                    self.admin,
                    bk.id,
                    [
                        {
                            'order': 1,
                            'destination_name': 'Kochi',
                            'arrival_date': self.today + timedelta(days=10),
                        }
                    ],
                    expected_version=1,
                ).version
            finally:
                connections.close_all()

        def worker_dispatch():
            connections.close_all()
            try:
                barrier.wait()
                return dispatch_due_reminders()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_upd = pool.submit(worker_update)
            f_disp = pool.submit(worker_dispatch)
            new_ver = f_upd.result(timeout=20)
            disp_res = f_disp.result(timeout=20)

        self.assertEqual(new_ver, 2)
        self.assertIsInstance(disp_res, dict)

        # Verify cursors are contiguous and unique
        cursors = list(
            SyncChange.objects.filter(organization=self.org)
            .order_by('cursor')
            .values_list('cursor', flat=True)
        )
        self.assertEqual(cursors, list(range(1, len(cursors) + 1)))

        # Verify final reminder schedule matches committed booking state (arrival +10 days -> SCHEDULED)
        bk.refresh_from_db()
        self.assertEqual(bk.trip_start_date, self.today + timedelta(days=10))
        active_rem = Reminder.objects.filter(booking=bk).exclude(status=Reminder.Status.CANCELLED).first()
        self.assertIsNotNone(active_rem)
        self.assertEqual(active_rem.status, Reminder.Status.SCHEDULED)


class Checkpoint4ACanonicalSerializerTests(TestCase):
    """Verify Checkpoint 4A canonical entity serializers and UUID relationship fields."""

    def setUp(self):
        self.today = timezone.localdate()
        self.admin = User.objects.create_user(
            email='c4a.ser@agency.test',
            username='c4a_ser',
            first_name='Ser',
            last_name='Admin',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org = Organization.objects.create(name='C4A Ser Org', email='c4aser@agency.test', owner=self.admin)
        self.admin.organization = self.org
        self.admin.save(update_fields=['organization'])

    def test_canonical_serializers_and_uuid_relationships(self):
        from decimal import Decimal
        from bookings.serializers import BookingSerializer, DestinationSerializer, HotelSerializer
        from bookings.services import create_booking, create_destination, create_hotel
        from reminders.serializers import ReminderSerializer

        dest = create_destination(self.admin, {'name': 'Munnar', 'country': 'India'})
        hotel_with_dest = create_hotel(
            self.admin,
            {'name': 'Tea Valley', 'address': 'Hill Rd', 'destination': dest, 'contact_number': '9876543210'},
        )
        hotel_no_dest = create_hotel(
            self.admin,
            {'name': 'Independent Inn', 'address': 'Main Rd', 'destination': None, 'contact_number': '9876543211'},
        )

        # Destination
        dest_data = DestinationSerializer(dest).data
        self.assertEqual(dest_data['sync_id'], str(dest.sync_id))
        self.assertEqual(dest_data['version'], 1)

        # Hotel with & without destination
        h1_data = HotelSerializer(hotel_with_dest).data
        self.assertEqual(h1_data['destination'], dest.id)
        self.assertEqual(h1_data['destination_sync_id'], str(dest.sync_id))
        h2_data = HotelSerializer(hotel_no_dest).data
        self.assertIsNone(h2_data['destination'])
        self.assertIsNone(h2_data['destination_sync_id'])

        # Booking with two stops: one with hotel, one without hotel
        d1 = self.today + timedelta(days=5)
        d2 = self.today + timedelta(days=7)
        d3 = self.today + timedelta(days=9)
        booking = create_booking(
            self.admin,
            {
                'category': 'COMBINED',
                'customer_name': 'Canonical Guest',
                'customer_phone': '+91 9876543210',
                'total_amount': Decimal('15000.50'),
                'advance_amount': Decimal('5000.25'),
            },
            stops_data=[
                {
                    'order': 1,
                    'destination': dest,
                    'destination_name': 'Munnar',
                    'arrival_date': d1,
                    'departure_date': d2,
                    'hotel': hotel_with_dest,
                    'hotel_name': 'Tea Valley',
                    'check_in_date': d1,
                    'check_out_date': d2,
                },
                {
                    'order': 2,
                    'destination_name': 'Alleppey',
                    'arrival_date': d2,
                    'departure_date': d3,
                },
            ],
        )

        bk_data = BookingSerializer(booking).data
        self.assertEqual(bk_data['sync_id'], str(booking.sync_id))
        self.assertEqual(bk_data['version'], 1)
        self.assertEqual(bk_data['total_amount'], '15000.50')
        self.assertEqual(bk_data['advance_amount'], '5000.25')
        self.assertEqual(bk_data['remaining_amount'], '10000.25')
        self.assertEqual(len(bk_data['stops']), 2)

        s1, s2 = bk_data['stops'][0], bk_data['stops'][1]
        self.assertTrue(uuid.UUID(s1['sync_id']))
        self.assertEqual(s1['destination'], dest.id)
        self.assertEqual(s1['destination_sync_id'], str(dest.sync_id))
        self.assertEqual(s1['hotel'], hotel_with_dest.id)
        self.assertEqual(s1['hotel_sync_id'], str(hotel_with_dest.sync_id))
        self.assertIsNone(s2['destination'])
        self.assertIsNone(s2['destination_sync_id'])
        self.assertIsNone(s2['hotel'])
        self.assertIsNone(s2['hotel_sync_id'])

        # Reminders: TRIP_START (stop=None) & HOTEL_CHECK_IN (stop!=None)
        trip_rem = Reminder.objects.filter(booking=booking, stop__isnull=True).first()
        hotel_rem = Reminder.objects.filter(booking=booking, stop__isnull=False).first()
        self.assertIsNotNone(trip_rem)
        self.assertIsNotNone(hotel_rem)

        tr_data = ReminderSerializer(trip_rem).data
        self.assertEqual(tr_data['booking'], booking.id)
        self.assertEqual(tr_data['booking_sync_id'], str(booking.sync_id))
        self.assertIsNone(tr_data['stop'])
        self.assertIsNone(tr_data['stop_sync_id'])

        hr_data = ReminderSerializer(hotel_rem).data
        self.assertEqual(hr_data['booking'], booking.id)
        self.assertEqual(hr_data['booking_sync_id'], str(booking.sync_id))
        self.assertEqual(hr_data['stop'], hotel_rem.stop_id)
        self.assertEqual(hr_data['stop_sync_id'], str(hotel_rem.stop.sync_id))
        self.assertNotIn('claim_token', hr_data)
        self.assertNotIn('claimed_at', hr_data)


class Checkpoint4ASharedValidationTests(TestCase):
    """Verify shared synchronization validation serializers in sync/serializers.py."""

    def test_pull_and_snapshot_query_validation(self):
        from .serializers import (
            DEFAULT_SYNC_PAGE_SIZE,
            MAX_SYNC_PAGE_SIZE,
            SyncPullQuerySerializer,
            SyncSnapshotRetrieveQuerySerializer,
        )

        # Valid cursor 0 and positive cursor
        s0 = SyncPullQuerySerializer(data={'cursor': 0})
        self.assertTrue(s0.is_valid(), s0.errors)
        self.assertEqual(s0.validated_data['limit'], DEFAULT_SYNC_PAGE_SIZE)

        s_max = SyncPullQuerySerializer(data={'cursor': '15', 'limit': MAX_SYNC_PAGE_SIZE})
        self.assertTrue(s_max.is_valid(), s_max.errors)

        # Negative, boolean, malformed cursors
        for bad_cursor in (-1, True, False, 'true', 'abc', ''):
            bad = SyncPullQuerySerializer(data={'cursor': bad_cursor})
            self.assertFalse(bad.is_valid(), f'cursor={bad_cursor!r} should fail')

        # Oversized / zero / boolean limits
        for bad_limit in (0, -5, MAX_SYNC_PAGE_SIZE + 1, True, 'false'):
            bad = SyncSnapshotRetrieveQuerySerializer(data={'after_seq': 0, 'limit': bad_limit})
            self.assertFalse(bad.is_valid(), f'limit={bad_limit!r} should fail')

    def test_push_batch_and_mutation_envelope_validation(self):
        from .serializers import MAX_PUSH_BATCH_SIZE, SyncPushBatchSerializer

        uid1 = str(uuid.uuid4())
        uid2 = str(uuid.uuid4())

        # Valid batch
        ok = SyncPushBatchSerializer(
            data={
                'client_id': str(uuid.uuid4()),
                'mutations': [
                    {
                        'mutation_id': uid1,
                        'entity_type': 'BOOKING',
                        'operation': 'CREATE',
                        'entity_sync_id': uid2,
                        'payload': {'customer_name': 'Guest'},
                    },
                    {
                        'mutation_id': str(uuid.uuid4()),
                        'entity_type': 'REMINDER',
                        'operation': 'ACKNOWLEDGE',
                        'entity_sync_id': str(uuid.uuid4()),
                        'expected_version': 1,
                    },
                ],
            }
        )
        self.assertTrue(ok.is_valid(), ok.errors)

        # Empty mutations
        self.assertFalse(SyncPushBatchSerializer(data={'mutations': []}).is_valid())

        # Oversized batch (>50)
        too_many = [
            {
                'mutation_id': str(uuid.uuid4()),
                'entity_type': 'DESTINATION',
                'operation': 'CREATE',
                'entity_sync_id': str(uuid.uuid4()),
                'payload': {'name': f'D{i}'},
            }
            for i in range(MAX_PUSH_BATCH_SIZE + 1)
        ]
        self.assertFalse(SyncPushBatchSerializer(data={'mutations': too_many}).is_valid())

        # Invalid entity_type / invalid operation for entity / zero expected_version / non-dict payload
        bad_cases = [
            {
                'mutation_id': 'not-a-uuid',
                'entity_type': 'BOOKING',
                'operation': 'CREATE',
                'entity_sync_id': uid2,
                'payload': {},
            },
            {
                'mutation_id': uid1,
                'entity_type': 'INVALID',
                'operation': 'CREATE',
                'entity_sync_id': uid2,
                'payload': {},
            },
            {
                'mutation_id': uid1,
                'entity_type': 'BOOKING',
                'operation': 'ACKNOWLEDGE',
                'entity_sync_id': uid2,
                'expected_version': 1,
            },
            {
                'mutation_id': uid1,
                'entity_type': 'REMINDER',
                'operation': 'CREATE',
                'entity_sync_id': uid2,
                'payload': {},
            },
            {
                'mutation_id': uid1,
                'entity_type': 'BOOKING',
                'operation': 'UPDATE',
                'entity_sync_id': uid2,
                'expected_version': 0,
                'payload': {'customer_name': 'X'},
            },
            {
                'mutation_id': uid1,
                'entity_type': 'BOOKING',
                'operation': 'CREATE',
                'entity_sync_id': uid2,
                'payload': ['not-a-dict'],
            },
        ]
        for case in bad_cases:
            self.assertFalse(
                SyncPushBatchSerializer(data={'mutations': [case]}).is_valid(),
                f'case should fail: {case}',
            )


class Checkpoint4ASyncStatusAPITests(APITestCase):
    """Verify GET /api/sync/status/ permissions, isolation, read-only behavior, and error states."""

    def setUp(self):
        from django.urls import reverse
        self.url = reverse('sync-status')

        self.admin_a = User.objects.create_user(
            email='st.admina@agency.test',
            username='st_admina',
            first_name='Admin',
            last_name='A',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.emp_a = User.objects.create_user(
            email='st.empa@agency.test',
            username='st_empa',
            first_name='Emp',
            last_name='A',
            password='StrongPassword123!',
            role=User.Role.EMPLOYEE,
        )
        self.org_a = Organization.objects.create(name='Status Org A', email='sta@agency.test', owner=self.admin_a)
        self.admin_a.organization = self.org_a
        self.admin_a.save(update_fields=['organization'])
        self.emp_a.organization = self.org_a
        self.emp_a.save(update_fields=['organization'])

        self.admin_b = User.objects.create_user(
            email='st.adminb@agency.test',
            username='st_adminb',
            first_name='Admin',
            last_name='B',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org_b = Organization.objects.create(name='Status Org B', email='stb@agency.test', owner=self.admin_b)
        self.admin_b.organization = self.org_b
        self.admin_b.save(update_fields=['organization'])

        self.no_org_user = User.objects.create_user(
            email='st.noorg@agency.test',
            username='st_noorg',
            first_name='No',
            last_name='Org',
            password='StrongPassword123!',
            role=User.Role.EMPLOYEE,
        )
        self.inactive_user = User.objects.create_user(
            email='st.inactive@agency.test',
            username='st_inactive',
            first_name='In',
            last_name='Active',
            password='StrongPassword123!',
            role=User.Role.EMPLOYEE,
            organization=self.org_a,
            is_active=False,
        )

    def test_status_access_isolation_and_readonly_behavior(self):
        # Unauthenticated -> 401
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_401_UNAUTHORIZED)

        # User without org -> 403
        self.client.force_authenticate(user=self.no_org_user)
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_403_FORBIDDEN)

        # Inactive user -> 403 (or 401)
        self.client.force_authenticate(user=self.inactive_user)
        self.assertIn(self.client.get(self.url).status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

        # Employee A zero-cursor state
        self.client.force_authenticate(user=self.emp_a)
        res1 = self.client.get(self.url)
        self.assertEqual(res1.status_code, status.HTTP_200_OK)
        self.assertEqual(res1.data['organization_id'], self.org_a.id)
        self.assertEqual(res1.data['latest_cursor'], 0)
        self.assertEqual(res1.data['min_valid_cursor'], 0)
        self.assertIn('server_time', res1.data)

        # Advance Org A cursor, keep Org B at 0 -> isolation check
        OrganizationSyncState.objects.filter(organization=self.org_a).update(latest_cursor=12, min_valid_cursor=3)
        self.client.force_authenticate(user=self.admin_a)
        res_a = self.client.get(self.url)
        res_a_repeat = self.client.get(self.url)
        self.assertEqual(res_a.status_code, status.HTTP_200_OK)
        self.assertEqual(res_a.data['latest_cursor'], 12)
        self.assertEqual(res_a.data['min_valid_cursor'], 3)
        self.assertEqual(res_a_repeat.data['latest_cursor'], 12)
        self.assertEqual(SyncChange.objects.filter(organization=self.org_a).count(), 0)

        self.client.force_authenticate(user=self.admin_b)
        res_b = self.client.get(self.url)
        self.assertEqual(res_b.status_code, status.HTTP_200_OK)
        self.assertEqual(res_b.data['organization_id'], self.org_b.id)
        self.assertEqual(res_b.data['latest_cursor'], 0)

        # Unsupported methods -> 405
        self.assertEqual(self.client.post(self.url, {}).status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        self.assertEqual(self.client.patch(self.url, {}).status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        self.assertEqual(self.client.delete(self.url).status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

        # Missing OrganizationSyncState -> 500 SYNC_STATE_MISSING without recreating row
        OrganizationSyncState.objects.filter(organization=self.org_b).delete()
        missing_res = self.client.get(self.url)
        self.assertEqual(missing_res.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertEqual(missing_res.data['code'], 'SYNC_STATE_MISSING')
        self.assertFalse(OrganizationSyncState.objects.filter(organization=self.org_b).exists())


class Checkpoint4BSnapshotAPITests(APITestCase):
    """Verify Checkpoint 4B snapshot creation, frozen retrieval, security, expiry, and query scaling."""

    def setUp(self):
        from django.urls import reverse
        self.today = timezone.localdate()
        self.create_url = reverse('sync-snapshot-create')

        self.admin_a = User.objects.create_user(
            email='snap.admina@agency.test',
            username='snap_admina',
            first_name='Snap',
            last_name='AdminA',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.emp_a = User.objects.create_user(
            email='snap.empa@agency.test',
            username='snap_empa',
            first_name='Snap',
            last_name='EmpA',
            password='StrongPassword123!',
            role=User.Role.EMPLOYEE,
        )
        self.org_a = Organization.objects.create(name='Snap Org A', email='snapa@agency.test', owner=self.admin_a)
        self.admin_a.organization = self.org_a
        self.admin_a.save(update_fields=['organization'])
        self.emp_a.organization = self.org_a
        self.emp_a.save(update_fields=['organization'])

        self.admin_b = User.objects.create_user(
            email='snap.adminb@agency.test',
            username='snap_adminb',
            first_name='Snap',
            last_name='AdminB',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org_b = Organization.objects.create(name='Snap Org B', email='snapb@agency.test', owner=self.admin_b)
        self.admin_b.organization = self.org_b
        self.admin_b.save(update_fields=['organization'])

        self.no_org = User.objects.create_user(
            email='snap.noorg@agency.test',
            username='snap_noorg',
            first_name='No',
            last_name='Org',
            password='StrongPassword123!',
            role=User.Role.EMPLOYEE,
        )
        self.inactive_user = User.objects.create_user(
            email='snap.inactive@agency.test',
            username='snap_inactive',
            first_name='Inactive',
            last_name='User',
            password='StrongPassword123!',
            role=User.Role.EMPLOYEE,
            organization=self.org_a,
            is_active=False,
        )

    def _page_url(self, snapshot_id):
        from django.urls import reverse
        return reverse('sync-snapshot-page', kwargs={'snapshot_id': snapshot_id})

    def test_empty_snapshot_and_validation_and_security(self):
        # Unauthenticated
        self.assertEqual(self.client.post(self.create_url, {}, format='json').status_code, 401)
        # No org
        self.client.force_authenticate(user=self.no_org)
        self.assertEqual(self.client.post(self.create_url, {}, format='json').status_code, 403)
        # Inactive user
        self.client.force_authenticate(user=self.inactive_user)
        self.assertIn(self.client.post(self.create_url, {}, format='json').status_code, (401, 403))

        # Reject unexpected organization_id in body
        self.client.force_authenticate(user=self.admin_a)
        bad_org = self.client.post(self.create_url, {'organization_id': self.org_b.id}, format='json')
        self.assertEqual(bad_org.status_code, 400)

        # Empty snapshot -> 201, total_items=0, total_pages=1
        res = self.client.post(self.create_url, {}, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data['total_items'], 0)
        self.assertEqual(res.data['total_pages'], 1)
        self.assertEqual(res.data['snapshot_cursor'], 0)
        snap_id = res.data['snapshot_id']

        # Page 1 of empty snapshot -> 200 with empty results
        p1 = self.client.get(self._page_url(snap_id), {'page': 1, 'page_size': 100})
        self.assertEqual(p1.status_code, 200)
        self.assertEqual(p1.data['results'], [])
        self.assertFalse(p1.data['has_next'])
        self.assertIsNone(p1.data['next_page'])

        # Validation errors on page / page_size / snapshot_id
        self.assertEqual(self.client.get(self._page_url('not-a-uuid')).status_code, 400)
        self.assertEqual(self.client.get(self._page_url(uuid.uuid4())).status_code, 404)
        self.assertEqual(self.client.get(self._page_url(snap_id), {'page': 0}).status_code, 400)
        self.assertEqual(self.client.get(self._page_url(snap_id), {'page': -1}).status_code, 400)
        self.assertEqual(self.client.get(self._page_url(snap_id), {'page': 'true'}).status_code, 400)
        self.assertEqual(self.client.get(self._page_url(snap_id), {'page': 2}).status_code, 400)
        self.assertEqual(self.client.get(self._page_url(snap_id), {'page_size': 0}).status_code, 400)
        self.assertEqual(self.client.get(self._page_url(snap_id), {'page_size': 501}).status_code, 400)
        self.assertEqual(self.client.post(self._page_url(snap_id), {}).status_code, 405)

        # Inactive user on page retrieval -> 401/403
        self.client.force_authenticate(user=self.inactive_user)
        self.assertIn(self.client.get(self._page_url(snap_id)).status_code, (401, 403))

        # Cross-user (same org) and cross-org isolation -> 404
        self.client.force_authenticate(user=self.emp_a)
        self.assertEqual(self.client.get(self._page_url(snap_id)).status_code, 404)
        self.client.force_authenticate(user=self.admin_b)
        self.assertEqual(self.client.get(self._page_url(snap_id)).status_code, 404)

        # Missing OrganizationSyncState on snapshot create -> 500 SYNC_STATE_MISSING
        OrganizationSyncState.objects.filter(organization=self.org_b).delete()
        missing_snap = self.client.post(self.create_url, {}, format='json')
        self.assertEqual(missing_snap.status_code, 500)
        self.assertEqual(missing_snap.data['code'], 'SYNC_STATE_MISSING')

    def test_frozen_payload_entity_coverage_ordering_and_expiry(self):
        from bookings.services import (
            create_booking,
            create_destination,
            create_hotel,
            soft_delete_booking,
            soft_delete_destination,
            soft_delete_hotel,
            update_booking,
            update_hotel,
        )
        from reminders.services import acknowledge_reminder

        d1 = self.today + timedelta(days=5)
        d2 = self.today + timedelta(days=7)

        dest_active = create_destination(self.admin_a, {'name': 'Munnar', 'country': 'India'})
        dest_inactive = create_destination(self.admin_a, {'name': 'Inactive Dest', 'country': 'India', 'is_active': False})
        dest_deleted = create_destination(self.admin_a, {'name': 'Deleted Dest', 'country': 'India'})
        soft_delete_destination(self.admin_a, dest_deleted.id)

        hotel_active = create_hotel(
            self.admin_a,
            {'name': 'Tea Valley', 'address': 'Hill Rd', 'destination': dest_active, 'contact_number': '9876543210'},
        )
        hotel_inactive = create_hotel(
            self.admin_a,
            {'name': 'Closed Inn', 'address': 'Rd', 'destination': None, 'contact_number': '9876543211', 'is_active': False},
        )
        hotel_deleted = create_hotel(
            self.admin_a,
            {'name': 'Deleted Hotel', 'address': 'Rd', 'destination': None, 'contact_number': '9876543212'},
        )
        soft_delete_hotel(self.admin_a, hotel_deleted.id)

        bk_active = create_booking(
            self.admin_a,
            {'category': 'COMBINED', 'customer_name': 'Active Guest', 'customer_phone': '+91 9876543210'},
            stops_data=[
                {
                    'order': 1,
                    'destination': dest_active,
                    'destination_name': 'Munnar',
                    'arrival_date': d1,
                    'departure_date': d2,
                    'hotel': hotel_active,
                    'hotel_name': 'Tea Valley',
                    'check_in_date': d1,
                    'check_out_date': d2,
                }
            ],
        )
        bk_cancelled = create_booking(
            self.admin_a,
            {
                'category': 'TRIP',
                'status': Booking.Status.CANCELLED,
                'customer_name': 'Cancelled Guest',
                'customer_phone': '+91 9876543211',
            },
            stops_data=[{'order': 1, 'destination_name': 'Ooty', 'arrival_date': d1}],
        )
        bk_deleted = create_booking(
            self.admin_a,
            {'category': 'TRIP', 'customer_name': 'Deleted Guest', 'customer_phone': '+91 9876543212'},
            stops_data=[{'order': 1, 'destination_name': 'Goa', 'arrival_date': d1}],
        )
        soft_delete_booking(self.admin_a, bk_deleted.id)

        # Create snapshot with page_size=2 to force multi-page retrieval
        self.client.force_authenticate(user=self.admin_a)
        snap_res = self.client.post(self.create_url, {'page_size': 2}, format='json')
        self.assertEqual(snap_res.status_code, 201)
        snap_id = snap_res.data['snapshot_id']
        snap_cursor = snap_res.data['snapshot_cursor']
        total_pages = snap_res.data['total_pages']
        self.assertGreater(total_pages, 1)

        # Collect all pages before mutation
        all_items_before = []
        for p in range(1, total_pages + 1):
            pr = self.client.get(self._page_url(snap_id), {'page': p, 'page_size': 2})
            self.assertEqual(pr.status_code, 200)
            all_items_before.extend(pr.data['results'])

        # Verify deterministic entity-type ordering & contiguous sequence
        seqs = [item['sequence'] for item in all_items_before]
        self.assertEqual(seqs, list(range(1, len(all_items_before) + 1)))
        type_order = {'DESTINATION': 1, 'HOTEL': 2, 'BOOKING': 3, 'REMINDER': 4}
        ranks = [type_order[item['entity_type']] for item in all_items_before]
        self.assertEqual(ranks, sorted(ranks))

        # Verify inclusions/exclusions
        entity_ids = {(item['entity_type'], item['entity_sync_id']) for item in all_items_before}
        self.assertIn(('DESTINATION', str(dest_active.sync_id)), entity_ids)
        self.assertIn(('DESTINATION', str(dest_inactive.sync_id)), entity_ids)
        self.assertNotIn(('DESTINATION', str(dest_deleted.sync_id)), entity_ids)
        self.assertIn(('HOTEL', str(hotel_active.sync_id)), entity_ids)
        self.assertIn(('HOTEL', str(hotel_inactive.sync_id)), entity_ids)
        self.assertNotIn(('HOTEL', str(hotel_deleted.sync_id)), entity_ids)
        self.assertIn(('BOOKING', str(bk_active.sync_id)), entity_ids)
        self.assertIn(('BOOKING', str(bk_cancelled.sync_id)), entity_ids)
        self.assertNotIn(('BOOKING', str(bk_deleted.sync_id)), entity_ids)

        # Mutate live Booking, Hotel, Reminder AFTER snapshot creation
        update_booking(self.admin_a, bk_active.id, {'customer_name': 'Mutated Live Guest'}, expected_version=1)
        update_hotel(self.admin_a, hotel_active.id, {'name': 'Mutated Tea Valley'}, expected_version=1)
        rem = Reminder.objects.filter(booking=bk_active).first()
        acknowledge_reminder(self.admin_a, rem.id, expected_version=rem.version)

        # Re-retrieve snapshot pages -> frozen payloads and versions must be unchanged!
        all_items_after = []
        for p in range(1, total_pages + 1):
            pr = self.client.get(self._page_url(snap_id), {'page': p, 'page_size': 2})
            self.assertEqual(pr.status_code, 200)
            self.assertEqual(pr.data['snapshot_cursor'], snap_cursor)
            all_items_after.extend(pr.data['results'])

        self.assertEqual(all_items_before, all_items_after)
        self.assertGreater(OrganizationSyncState.objects.get(organization=self.org_a).latest_cursor, snap_cursor)

        # Changing page_size between requests keeps sequence and payloads identical
        re_paged = []
        p3_1 = self.client.get(self._page_url(snap_id), {'page': 1, 'page_size': 3})
        self.assertEqual(p3_1.status_code, 200)
        re_paged.extend(p3_1.data['results'])
        for p in range(2, p3_1.data['total_pages'] + 1):
            rp = self.client.get(self._page_url(snap_id), {'page': p, 'page_size': 3})
            self.assertEqual(rp.status_code, 200)
            re_paged.extend(rp.data['results'])
        self.assertEqual(re_paged, all_items_before)

        # Expiration -> 410 SNAPSHOT_EXPIRED, new snapshot still creatable
        SyncSnapshotSession.objects.filter(pk=snap_id).update(expires_at=timezone.now() - timedelta(seconds=1))
        exp_res = self.client.get(self._page_url(snap_id), {'page': 1, 'page_size': 2})
        self.assertEqual(exp_res.status_code, 410)
        self.assertEqual(exp_res.data['code'], 'SNAPSHOT_EXPIRED')

        new_snap = self.client.post(self.create_url, {}, format='json')
        self.assertEqual(new_snap.status_code, 201)

    def test_snapshot_query_scaling_no_n_plus_one(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        from bookings.services import create_booking, create_destination, create_hotel
        from .services import create_snapshot_session

        # 1. Empty dataset query count
        with CaptureQueriesContext(connection) as ctx_empty:
            s_empty, _, _ = create_snapshot_session(self.admin_a, page_size=100)
        s_empty.delete()

        dest = create_destination(self.admin_a, {'name': 'ScaleDest', 'country': 'India'})
        hotel = create_hotel(
            self.admin_a,
            {'name': 'ScaleHotel', 'address': 'Rd', 'destination': dest, 'contact_number': '9876543210'},
        )

        # 2. Small populated dataset (1 booking + 1 stop + 1 reminder)
        d0 = self.today + timedelta(days=4)
        create_booking(
            self.admin_a,
            {'category': 'COMBINED', 'customer_name': 'Small Guest', 'customer_phone': '+91 9876543210'},
            stops_data=[
                {
                    'order': 1,
                    'destination': dest,
                    'destination_name': 'ScaleDest',
                    'arrival_date': d0,
                    'departure_date': d0 + timedelta(days=1),
                    'hotel': hotel,
                    'hotel_name': 'ScaleHotel',
                    'check_in_date': d0,
                    'check_out_date': d0 + timedelta(days=1),
                }
            ],
        )
        with CaptureQueriesContext(connection) as ctx_small:
            s_small, _, _ = create_snapshot_session(self.admin_a, page_size=100)
        s_small.delete()

        # 3. Multiple bookings (7 bookings, stops, reminders)
        for i in range(6):
            d = self.today + timedelta(days=5 + i)
            create_booking(
                self.admin_a,
                {'category': 'COMBINED', 'customer_name': f'Scale Guest {i}', 'customer_phone': '+91 9876543210'},
                stops_data=[
                    {
                        'order': 1,
                        'destination': dest,
                        'destination_name': 'ScaleDest',
                        'arrival_date': d,
                        'departure_date': d + timedelta(days=1),
                        'hotel': hotel,
                        'hotel_name': 'ScaleHotel',
                        'check_in_date': d,
                        'check_out_date': d + timedelta(days=1),
                    }
                ],
            )

        with CaptureQueriesContext(connection) as ctx_create:
            session, _, _ = create_snapshot_session(self.admin_a, page_size=100)
        print(
            f'SNAPSHOT_QUERY_COUNTS empty={len(ctx_empty)} small={len(ctx_small)} multi={len(ctx_create)}'
        )
        # Fixed query count regardless of booking/stop/reminder count (<= 15 queries total)
        self.assertLessEqual(len(ctx_create), 15, f'Too many queries on snapshot create: {len(ctx_create)}')

        self.client.force_authenticate(user=self.admin_a)
        with CaptureQueriesContext(connection) as ctx_page:
            res = self.client.get(self._page_url(session.id), {'page': 1, 'page_size': 100})
        self.assertEqual(res.status_code, 200)
        self.assertLessEqual(len(ctx_page), 6, f'Too many queries on snapshot page: {len(ctx_page)}')


class Checkpoint4BSnapshotConcurrencyAndRollbackTests(TransactionTestCase):
    """Real PostgreSQL REPEATABLE READ, concurrent write, and atomic rollback tests."""

    def setUp(self):
        self.today = timezone.localdate()
        self.admin = User.objects.create_user(
            email='snapconc.admin@agency.test',
            username='snapconc_admin',
            first_name='Snap',
            last_name='Conc',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org = Organization.objects.create(name='Snap Conc Org', email='snapconc@agency.test', owner=self.admin)
        self.admin.organization = self.org
        self.admin.save(update_fields=['organization'])

    def test_repeatable_read_and_concurrent_booking_write_consistency(self):
        import threading
        from concurrent.futures import ThreadPoolExecutor
        from django.db import connection, connections
        from bookings.services import create_booking, update_booking
        from .services import create_snapshot_session

        bk = create_booking(
            self.admin,
            {'category': 'TRIP', 'customer_name': 'Initial Conc Guest', 'customer_phone': '+91 9876543210'},
            stops_data=[{'order': 1, 'destination_name': 'Kochi', 'arrival_date': self.today + timedelta(days=5)}],
        )
        initial_cursor = OrganizationSyncState.objects.get(organization=self.org).latest_cursor

        # Verify REPEATABLE READ is active inside create_snapshot_session on PostgreSQL
        seen_isolation = []
        orig_filter = OrganizationSyncState.objects.filter

        def capture_isolation(*args, **kwargs):
            with connection.cursor() as cur:
                cur.execute('SHOW transaction_isolation')
                seen_isolation.append(cur.fetchone()[0])
            return orig_filter(*args, **kwargs)

        from unittest.mock import patch
        with patch.object(OrganizationSyncState.objects, 'filter', side_effect=capture_isolation):
            s_check, _, _ = create_snapshot_session(self.admin, page_size=100)
        self.assertEqual(seen_isolation[0], 'repeatable read')
        s_check.delete()

        # Concurrent booking update vs snapshot creation across two separate DB connections
        barrier = threading.Barrier(2, timeout=10)

        def worker_snapshot():
            connections.close_all()
            try:
                barrier.wait()
                sess, _, _ = create_snapshot_session(self.admin, page_size=100)
                return sess.id
            finally:
                connections.close_all()

        def worker_mutate():
            connections.close_all()
            try:
                barrier.wait()
                return update_booking(
                    self.admin,
                    bk.id,
                    {'customer_name': 'Concurrent Updated Guest'},
                    expected_version=1,
                ).version
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_snap = pool.submit(worker_snapshot)
            f_mut = pool.submit(worker_mutate)
            snap_id = f_snap.result(timeout=20)
            mut_ver = f_mut.result(timeout=20)

        self.assertEqual(mut_ver, 2)
        sess = SyncSnapshotSession.objects.get(pk=snap_id)
        bk_item = SyncSnapshotItem.objects.get(
            session=sess,
            entity_type=SyncChange.EntityType.BOOKING,
            entity_sync_id=bk.sync_id,
        )
        # Consistency invariant: snapshot never observes new booking version + old cursor or old version + new cursor
        if sess.snapshot_cursor == initial_cursor:
            self.assertEqual(bk_item.entity_version, 1)
            self.assertEqual(bk_item.payload['customer_name'], 'Initial Conc Guest')
        else:
            self.assertGreater(sess.snapshot_cursor, initial_cursor)
            self.assertEqual(bk_item.entity_version, 2)
            self.assertEqual(bk_item.payload['customer_name'], 'Concurrent Updated Guest')

        # Deterministic mid-snapshot write test using Events:
        # 1. Snapshot establishes REPEATABLE READ view and reads OrganizationSyncState
        # 2. Concurrent connection updates booking & commits while snapshot transaction is open
        # 3. Snapshot resumes, reads entities, and still sees consistent pre-mutation version + cursor
        from bookings.models import Booking as BookingModel
        view_established = threading.Event()
        mutation_committed = threading.Event()
        orig_booking_filter = BookingModel.objects.filter

        def pause_before_booking_read(*args, **kwargs):
            view_established.set()
            assert mutation_committed.wait(timeout=10), 'Concurrent mutation was blocked or timed out'
            return orig_booking_filter(*args, **kwargs)

        def det_snapshot():
            connections.close_all()
            try:
                with patch.object(BookingModel.objects, 'filter', side_effect=pause_before_booking_read):
                    s_det, _, _ = create_snapshot_session(self.admin, page_size=100)
                    return s_det.id
            finally:
                connections.close_all()

        def det_mutate():
            connections.close_all()
            try:
                assert view_established.wait(timeout=10), 'Snapshot view did not start'
                ver = update_booking(
                    self.admin,
                    bk.id,
                    {'customer_name': 'Mid-Snapshot Committed Guest'},
                    expected_version=2,
                ).version
                mutation_committed.set()
                return ver
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_det_snap = pool.submit(det_snapshot)
            f_det_mut = pool.submit(det_mutate)
            det_snap_id = f_det_snap.result(timeout=20)
            det_mut_ver = f_det_mut.result(timeout=20)

        self.assertEqual(det_mut_ver, 3)
        det_sess = SyncSnapshotSession.objects.get(pk=det_snap_id)
        det_item = SyncSnapshotItem.objects.get(
            session=det_sess,
            entity_type=SyncChange.EntityType.BOOKING,
            entity_sync_id=bk.sync_id,
        )
        # Must see version 2 (pre-mutation), NOT version 3!
        self.assertEqual(det_item.entity_version, 2)
        self.assertEqual(det_item.payload['customer_name'], 'Concurrent Updated Guest')

    def test_atomic_rollback_on_snapshot_failures(self):
        from unittest.mock import patch
        from bookings.services import create_booking
        from .services import create_snapshot_session

        create_booking(
            self.admin,
            {'category': 'TRIP', 'customer_name': 'RB Snap Guest', 'customer_phone': '+91 9876543210'},
            stops_data=[{'order': 1, 'destination_name': 'Goa', 'arrival_date': self.today + timedelta(days=5)}],
        )
        cursor_before = OrganizationSyncState.objects.get(organization=self.org).latest_cursor
        changes_before = SyncChange.objects.filter(organization=self.org).count()

        # 1. Failure during serialization
        with patch('bookings.serializers.BookingSerializer.to_representation', side_effect=RuntimeError('ser_boom')):
            with self.assertRaises(RuntimeError):
                create_snapshot_session(self.admin)

        # 2. Failure during bulk_create of SyncSnapshotItem (after SyncSnapshotSession created)
        with patch('sync.models.SyncSnapshotItem.objects.bulk_create', side_effect=RuntimeError('bulk_boom')):
            with self.assertRaises(RuntimeError):
                create_snapshot_session(self.admin)

        self.assertEqual(SyncSnapshotSession.objects.filter(organization=self.org).count(), 0)
        self.assertEqual(SyncSnapshotItem.objects.count(), 0)
        self.assertEqual(OrganizationSyncState.objects.get(organization=self.org).latest_cursor, cursor_before)
        self.assertEqual(SyncChange.objects.filter(organization=self.org).count(), changes_before)


class Checkpoint4CPullAPITests(APITestCase):
    """Comprehensive tests A-I, L-O for GET /api/sync/pull/."""

    def setUp(self):
        from django.urls import reverse
        self.today = timezone.localdate()
        self.url = reverse('sync-pull')
        self.snap_url = reverse('sync-snapshot-create')

        self.admin_a = User.objects.create_user(
            email='pull.admina@agency.test',
            username='pull_admina',
            first_name='Pull',
            last_name='AdminA',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.emp_a = User.objects.create_user(
            email='pull.empa@agency.test',
            username='pull_empa',
            first_name='Pull',
            last_name='EmpA',
            password='StrongPassword123!',
            role=User.Role.EMPLOYEE,
        )
        self.org_a = Organization.objects.create(name='Pull Org A', email='pulla@agency.test', owner=self.admin_a)
        self.admin_a.organization = self.org_a
        self.admin_a.save(update_fields=['organization'])
        self.emp_a.organization = self.org_a
        self.emp_a.save(update_fields=['organization'])

        self.admin_b = User.objects.create_user(
            email='pull.adminb@agency.test',
            username='pull_adminb',
            first_name='Pull',
            last_name='AdminB',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org_b = Organization.objects.create(name='Pull Org B', email='pullb@agency.test', owner=self.admin_b)
        self.admin_b.organization = self.org_b
        self.admin_b.save(update_fields=['organization'])

        self.no_org = User.objects.create_user(
            email='pull.noorg@agency.test',
            username='pull_noorg',
            first_name='No',
            last_name='Org',
            password='StrongPassword123!',
            role=User.Role.EMPLOYEE,
        )
        self.inactive = User.objects.create_user(
            email='pull.inactive@agency.test',
            username='pull_inactive',
            first_name='In',
            last_name='Active',
            password='StrongPassword123!',
            role=User.Role.EMPLOYEE,
            organization=self.org_a,
            is_active=False,
        )

    def test_empty_org_validation_security_and_readonly(self):
        # Unauthenticated -> 401
        self.assertEqual(self.client.get(self.url, {'cursor': 0}).status_code, 401)
        # No org -> 403
        self.client.force_authenticate(user=self.no_org)
        self.assertEqual(self.client.get(self.url, {'cursor': 0}).status_code, 403)
        # Inactive -> 401/403
        self.client.force_authenticate(user=self.inactive)
        self.assertIn(self.client.get(self.url, {'cursor': 0}).status_code, (401, 403))

        # Test A: Empty organization 0..0
        self.client.force_authenticate(user=self.emp_a)
        res = self.client.get(self.url, {'cursor': 0})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['from_cursor'], 0)
        self.assertEqual(res.data['next_cursor'], 0)
        self.assertEqual(res.data['latest_cursor'], 0)
        self.assertEqual(res.data['min_valid_cursor'], 0)
        self.assertFalse(res.data['has_more'])
        self.assertEqual(res.data['results'], [])

        # Test I: Input validation & unsupported methods
        self.assertEqual(self.client.get(self.url).status_code, 400)  # missing cursor
        for bad_cursor in ('-1', 'true', 'false', '1.5', 'abc', str(10**25), '1'):
            r = self.client.get(self.url, {'cursor': bad_cursor})
            self.assertEqual(r.status_code, 400, f'cursor={bad_cursor!r} should be 400')
            self.assertEqual(r.data['code'], 'INVALID_CURSOR')

        for bad_limit in ('0', '-5', '501', 'true', 'abc'):
            self.assertEqual(self.client.get(self.url, {'cursor': 0, 'limit': bad_limit}).status_code, 400)

        self.assertEqual(self.client.get(self.url, {'cursor': 0, 'limit': 1}).status_code, 200)
        self.assertEqual(self.client.get(self.url, {'cursor': 0, 'limit': 500}).status_code, 200)
        self.assertEqual(self.client.post(self.url, {}).status_code, 405)
        self.assertEqual(self.client.patch(self.url, {}).status_code, 405)
        self.assertEqual(self.client.delete(self.url).status_code, 405)

        # Missing OrganizationSyncState -> 500 SYNC_STATE_MISSING
        self.client.force_authenticate(user=self.admin_b)
        OrganizationSyncState.objects.filter(organization=self.org_b).delete()
        missing = self.client.get(self.url, {'cursor': 0})
        self.assertEqual(missing.status_code, 500)
        self.assertEqual(missing.data['code'], 'SYNC_STATE_MISSING')

    def test_exclusive_cursor_historical_payloads_tombstones_aggregate_and_isolation(self):
        from bookings.services import (
            create_booking,
            create_destination,
            replace_booking_stops,
            soft_delete_booking,
            update_booking,
        )

        d1 = self.today + timedelta(days=5)
        d2 = self.today + timedelta(days=7)

        # Test D & F: 3 versions of a booking + stop replacement
        bk = create_booking(
            self.admin_a,
            {'category': 'TRIP', 'customer_name': 'Hist V1', 'customer_phone': '+91 9876543210'},
            stops_data=[{'order': 1, 'destination_name': 'Goa', 'arrival_date': d1}],
        )
        update_booking(self.admin_a, bk.id, {'customer_name': 'Hist V2'}, expected_version=1)
        replace_booking_stops(
            self.admin_a,
            bk.id,
            [
                {'order': 1, 'destination_name': 'Munnar', 'arrival_date': d1, 'departure_date': d2},
                {'order': 2, 'destination_name': 'Kochi', 'arrival_date': d2},
            ],
            expected_version=2,
            data={'customer_name': 'Hist V3'},
        )
        # Test E: Soft-delete tombstone
        soft_delete_booking(self.admin_a, bk.id, expected_version=3)

        # Overlapping Org B events with cursor 1..N (Test G)
        create_destination(self.admin_b, {'name': 'OrgB Dest', 'country': 'India'})

        self.client.force_authenticate(user=self.emp_a)

        # Test B: Exclusive cursor & historical immutability (Test D)
        all_a = self.client.get(self.url, {'cursor': 0, 'organization_id': self.org_b.id})
        self.assertEqual(all_a.status_code, 200)
        bk_events = [
            e for e in all_a.data['results'] if e['entity_type'] == 'BOOKING' and e['entity_sync_id'] == str(bk.sync_id)
        ]
        self.assertEqual([e['entity_version'] for e in bk_events], [1, 2, 3, 4])
        self.assertEqual(bk_events[0]['payload']['customer_name'], 'Hist V1')
        self.assertEqual(bk_events[1]['payload']['customer_name'], 'Hist V2')
        self.assertEqual(bk_events[2]['payload']['customer_name'], 'Hist V3')
        self.assertEqual(len(bk_events[2]['payload']['stops']), 2)
        self.assertEqual(bk_events[3]['operation'], 'DELETE')
        self.assertIsNone(bk_events[3]['payload'])

        # Exclusive cursor=2 -> returns only cursors > 2
        after2 = self.client.get(self.url, {'cursor': 2})
        self.assertEqual(after2.status_code, 200)
        self.assertTrue(all(e['cursor'] > 2 for e in after2.data['results']))
        self.assertEqual(after2.data['results'][0]['cursor'], 3)

        # Test G: Org B only sees Org B's destination event
        self.client.force_authenticate(user=self.admin_b)
        b_res = self.client.get(self.url, {'cursor': 0})
        self.assertEqual(b_res.status_code, 200)
        self.assertEqual(len(b_res.data['results']), 1)
        self.assertEqual(b_res.data['results'][0]['payload']['name'], 'OrgB Dest')

        # Test M: Network retry semantics (identical repeated pull)
        b_retry = self.client.get(self.url, {'cursor': 0})
        self.assertEqual(b_retry.data['results'], b_res.data['results'])
        self.assertEqual(b_retry.data['next_cursor'], b_res.data['next_cursor'])

        # Test L: Read-only check (no mutations from pull)
        self.assertEqual(OrganizationSyncState.objects.get(organization=self.org_b).latest_cursor, 1)
        self.assertEqual(SyncChange.objects.filter(organization=self.org_b).count(), 1)
        self.assertEqual(SyncSnapshotSession.objects.count(), 0)
        self.assertEqual(SyncMutationLog.objects.count(), 0)

        # Test H: Retention boundaries (min_valid_cursor)
        self.client.force_authenticate(user=self.admin_a)
        OrganizationSyncState.objects.filter(organization=self.org_a).update(min_valid_cursor=3)
        exp = self.client.get(self.url, {'cursor': 2})
        self.assertEqual(exp.status_code, 410)
        self.assertEqual(exp.data['code'], 'SYNC_CURSOR_EXPIRED')
        self.assertEqual(exp.data['min_valid_cursor'], 3)

        ok_bound = self.client.get(self.url, {'cursor': 3})
        self.assertEqual(ok_bound.status_code, 200)

    def test_pagination_250_events_snapshot_continuity_and_query_scaling(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        from bookings.services import create_booking, update_booking
        from sync.services import allocate_cursor_and_record_change, acquire_org_sync_lock
        from django.db import transaction

        self.client.force_authenticate(user=self.admin_a)

        # Test N: Snapshot-to-pull continuity
        bk = create_booking(
            self.admin_a,
            {'category': 'TRIP', 'customer_name': 'Snap Cont Guest', 'customer_phone': '+91 9876543210'},
            stops_data=[{'order': 1, 'destination_name': 'Goa', 'arrival_date': self.today + timedelta(days=5)}],
        )
        snap = self.client.post(self.snap_url, {}, format='json')
        snap_cursor = snap.data['snapshot_cursor']
        update_booking(self.admin_a, bk.id, {'customer_name': 'Post Snap Guest'}, expected_version=1)

        cont_pull = self.client.get(self.url, {'cursor': snap_cursor})
        self.assertEqual(cont_pull.status_code, 200)
        self.assertEqual(len(cont_pull.data['results']), 1)
        self.assertEqual(cont_pull.data['results'][0]['payload']['customer_name'], 'Post Snap Guest')

        # Test C & O: Bulk create 500 events to test 250-event pagination & query scaling
        with transaction.atomic():
            _, sync_state = acquire_org_sync_lock(self.org_b)
            for i in range(1, 501):
                allocate_cursor_and_record_change(
                    sync_state=sync_state,
                    entity_type=SyncChange.EntityType.DESTINATION,
                    entity_sync_id=uuid.uuid4(),
                    operation=SyncChange.Operation.UPSERT,
                    version=1,
                    payload={'name': f'Dest {i}', 'version': 1},
                )

        self.client.force_authenticate(user=self.admin_b)
        # Page 1..3 for 250 events with limit=100 (starting from cursor=250 -> 251..500)
        p1 = self.client.get(self.url, {'cursor': 250, 'limit': 100})
        self.assertEqual(p1.status_code, 200)
        self.assertEqual([e['cursor'] for e in p1.data['results']], list(range(251, 351)))
        self.assertEqual(p1.data['next_cursor'], 350)
        self.assertTrue(p1.data['has_more'])

        p2 = self.client.get(self.url, {'cursor': p1.data['next_cursor'], 'limit': 100})
        self.assertEqual([e['cursor'] for e in p2.data['results']], list(range(351, 451)))
        self.assertEqual(p2.data['next_cursor'], 450)
        self.assertTrue(p2.data['has_more'])

        p3 = self.client.get(self.url, {'cursor': p2.data['next_cursor'], 'limit': 100})
        self.assertEqual([e['cursor'] for e in p3.data['results']], list(range(451, 501)))
        self.assertEqual(p3.data['next_cursor'], 500)
        self.assertFalse(p3.data['has_more'])

        # Query scaling across 0, 1, 100, 500 events (must remain constant <= 4 queries)
        with CaptureQueriesContext(connection) as q_empty:
            self.client.get(self.url, {'cursor': 500, 'limit': 100})
        with CaptureQueriesContext(connection) as q_1:
            self.client.get(self.url, {'cursor': 499, 'limit': 100})
        with CaptureQueriesContext(connection) as q_100:
            self.client.get(self.url, {'cursor': 0, 'limit': 100})
        with CaptureQueriesContext(connection) as q_500:
            self.client.get(self.url, {'cursor': 0, 'limit': 500})
        print(
            f'PULL_QUERY_COUNTS empty={len(q_empty)} one={len(q_1)} c100={len(q_100)} c500={len(q_500)}'
        )
        self.assertLessEqual(len(q_500), 4)


class Checkpoint4CPullConcurrencyTests(TransactionTestCase):
    """Real PostgreSQL concurrent high-water mark & uncommitted-writer pull tests (Tests J & K)."""

    def setUp(self):
        self.today = timezone.localdate()
        self.admin = User.objects.create_user(
            email='pullconc.admin@agency.test',
            username='pullconc_admin',
            first_name='Pull',
            last_name='Conc',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org = Organization.objects.create(name='Pull Conc Org', email='pullconc@agency.test', owner=self.admin)
        self.admin.organization = self.org
        self.admin.save(update_fields=['organization'])

    def test_pull_high_water_mark_and_uncommitted_writer_isolation(self):
        import threading
        from concurrent.futures import ThreadPoolExecutor
        from unittest.mock import patch
        from django.db import connections, transaction
        from bookings.services import create_booking, update_booking
        from sync.services import acquire_org_sync_lock, allocate_cursor_and_record_change, get_pull_changes

        bk = create_booking(
            self.admin,
            {'category': 'TRIP', 'customer_name': 'Pull Conc V1', 'customer_phone': '+91 9876543210'},
            stops_data=[{'order': 1, 'destination_name': 'Goa', 'arrival_date': self.today + timedelta(days=5)}],
        )
        base_cursor = OrganizationSyncState.objects.get(organization=self.org).latest_cursor

        # Test J: Pull establishes high-water mark, pauses before SyncChange query,
        # concurrent booking update commits on another connection -> pull sees only <= high_water_mark,
        # then subsequent pull from next_cursor sees the new event!
        hwm_captured = threading.Event()
        writer_committed = threading.Event()
        orig_sc_filter = SyncChange.objects.filter

        def pause_before_events(*args, **kwargs):
            hwm_captured.set()
            assert writer_committed.wait(timeout=10), 'Concurrent writer timed out'
            return orig_sc_filter(*args, **kwargs)

        def worker_pull():
            connections.close_all()
            try:
                with patch.object(SyncChange.objects, 'filter', side_effect=pause_before_events):
                    return get_pull_changes(self.admin, 0, limit=100)
            finally:
                connections.close_all()

        def worker_write():
            connections.close_all()
            try:
                assert hwm_captured.wait(timeout=10)
                ver = update_booking(
                    self.admin,
                    bk.id,
                    {'customer_name': 'Pull Conc V2'},
                    expected_version=1,
                ).version
                writer_committed.set()
                return ver
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_pull = pool.submit(worker_pull)
            f_write = pool.submit(worker_write)
            pull1 = f_pull.result(timeout=20)
            ver2 = f_write.result(timeout=20)

        self.assertEqual(ver2, 2)
        self.assertEqual(pull1['latest_cursor'], base_cursor)
        self.assertEqual(pull1['next_cursor'], base_cursor)
        self.assertTrue(all(e.cursor <= base_cursor for e in pull1['events']))

        pull2 = get_pull_changes(self.admin, pull1['next_cursor'], limit=100)
        self.assertEqual(len(pull2['events']), 1)
        self.assertEqual(pull2['events'][0].payload['customer_name'], 'Pull Conc V2')

        # Test K: Uncommitted writer pauses after allocating cursor & inserting SyncChange
        # -> concurrent pull must NOT see uncommitted cursor or uncommitted event!
        uncommitted_ready = threading.Event()
        pull_checked = threading.Event()

        def uncommitted_writer():
            connections.close_all()
            try:
                with transaction.atomic():
                    _, sync_state = acquire_org_sync_lock(self.org)
                    allocate_cursor_and_record_change(
                        sync_state=sync_state,
                        entity_type=SyncChange.EntityType.DESTINATION,
                        entity_sync_id=uuid.uuid4(),
                        operation=SyncChange.Operation.UPSERT,
                        version=1,
                        payload={'name': 'Uncommitted Dest'},
                    )
                    uncommitted_ready.set()
                    assert pull_checked.wait(timeout=10)
            finally:
                connections.close_all()

        def reader_during_uncommitted():
            connections.close_all()
            try:
                assert uncommitted_ready.wait(timeout=10)
                res = get_pull_changes(self.admin, pull2['next_cursor'], limit=100)
                pull_checked.set()
                return res
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_uw = pool.submit(uncommitted_writer)
            f_rd = pool.submit(reader_during_uncommitted)
            during_res = f_rd.result(timeout=20)
            f_uw.result(timeout=20)

        self.assertEqual(during_res['events'], [])
        self.assertEqual(during_res['next_cursor'], pull2['next_cursor'])

        # After writer commits, pull sees the newly committed event!
        after_res = get_pull_changes(self.admin, pull2['next_cursor'], limit=100)
        self.assertEqual(len(after_res['events']), 1)
        self.assertEqual(after_res['events'][0].payload['name'], 'Uncommitted Dest')


class Checkpoint4DPushAPITests(APITestCase):
    """Comprehensive tests A-O for POST /api/sync/push/."""

    def setUp(self):
        from django.urls import reverse
        self.today = timezone.localdate()
        self.url = reverse('sync-push')
        self.pull_url = reverse('sync-pull')

        self.admin_a = User.objects.create_user(
            email='push.admina@agency.test',
            username='push_admina',
            first_name='Push',
            last_name='AdminA',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.emp_a = User.objects.create_user(
            email='push.empa@agency.test',
            username='push_empa',
            first_name='Push',
            last_name='EmpA',
            password='StrongPassword123!',
            role=User.Role.EMPLOYEE,
        )
        self.org_a = Organization.objects.create(name='Push Org A', email='pusha@agency.test', owner=self.admin_a)
        self.admin_a.organization = self.org_a
        self.admin_a.save(update_fields=['organization'])
        self.emp_a.organization = self.org_a
        self.emp_a.save(update_fields=['organization'])

        self.admin_b = User.objects.create_user(
            email='push.adminb@agency.test',
            username='push_adminb',
            first_name='Push',
            last_name='AdminB',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org_b = Organization.objects.create(name='Push Org B', email='pushb@agency.test', owner=self.admin_b)
        self.admin_b.organization = self.org_b
        self.admin_b.save(update_fields=['organization'])

        self.no_org = User.objects.create_user(
            email='push.noorg@agency.test',
            username='push_noorg',
            first_name='No',
            last_name='Org',
            password='StrongPassword123!',
            role=User.Role.EMPLOYEE,
        )
        self.inactive = User.objects.create_user(
            email='push.inactive@agency.test',
            username='push_inactive',
            first_name='In',
            last_name='Active',
            password='StrongPassword123!',
            role=User.Role.EMPLOYEE,
            organization=self.org_a,
            is_active=False,
        )

    def test_envelope_validation_and_limits(self):
        # Test A: Unauthenticated & no-org & inactive
        self.assertEqual(self.client.post(self.url, {'mutations': []}, format='json').status_code, 401)
        self.client.force_authenticate(user=self.no_org)
        self.assertEqual(self.client.post(self.url, {'mutations': []}, format='json').status_code, 403)
        self.client.force_authenticate(user=self.inactive)
        self.assertIn(self.client.post(self.url, {'mutations': []}, format='json').status_code, (401, 403))

        self.client.force_authenticate(user=self.emp_a)
        # Empty mutations
        self.assertEqual(self.client.post(self.url, {'mutations': []}, format='json').status_code, 400)
        # > 50 mutations
        too_many = [
            {
                'client_mutation_id': str(uuid.uuid4()),
                'entity_type': 'DESTINATION',
                'operation': 'CREATE',
                'entity_sync_id': str(uuid.uuid4()),
                'payload': {'name': f'D{i}'},
            }
            for i in range(51)
        ]
        self.assertEqual(self.client.post(self.url, {'mutations': too_many}, format='json').status_code, 400)
        # Duplicate client_mutation_id in same batch
        dup_id = str(uuid.uuid4())
        self.assertEqual(
            self.client.post(
                self.url,
                {
                    'mutations': [
                        {
                            'client_mutation_id': dup_id,
                            'entity_type': 'DESTINATION',
                            'operation': 'CREATE',
                            'entity_sync_id': str(uuid.uuid4()),
                            'payload': {'name': 'D1'},
                        },
                        {
                            'client_mutation_id': dup_id,
                            'entity_type': 'DESTINATION',
                            'operation': 'CREATE',
                            'entity_sync_id': str(uuid.uuid4()),
                            'payload': {'name': 'D2'},
                        },
                    ]
                },
                format='json',
            ).status_code,
            400,
        )
        # Invalid client_id / mutation_id / entity_sync_id / expected_version / unsupported op
        bad_batches = [
            {'client_id': 'bad-uuid', 'mutations': []},
            {
                'mutations': [
                    {
                        'client_mutation_id': 'bad',
                        'entity_type': 'BOOKING',
                        'operation': 'CREATE',
                        'entity_sync_id': str(uuid.uuid4()),
                        'payload': {},
                    }
                ]
            },
            {
                'mutations': [
                    {
                        'client_mutation_id': str(uuid.uuid4()),
                        'entity_type': 'REMINDER',
                        'operation': 'CREATE',
                        'entity_sync_id': str(uuid.uuid4()),
                        'payload': {},
                    }
                ]
            },
            {
                'mutations': [
                    {
                        'client_mutation_id': str(uuid.uuid4()),
                        'entity_type': 'BOOKING',
                        'operation': 'UPDATE',
                        'entity_sync_id': str(uuid.uuid4()),
                        'expected_version': 0,
                        'payload': {},
                    }
                ]
            },
        ]
        for b in bad_batches:
            self.assertEqual(self.client.post(self.url, b, format='json').status_code, 400)

        # Oversized > 1MB request body -> 400 PAYLOAD_TOO_LARGE
        big_payload = {'mutations': [{'note': 'x' * 1_100_000}]}
        big_res = self.client.post(self.url, big_payload, format='json')
        self.assertEqual(big_res.status_code, 400)
        self.assertEqual(big_res.data['code'], 'PAYLOAD_TOO_LARGE')

    def test_dependency_order_booking_create_partial_update_stops_conflict_delete_and_pull(self):
        dest_uid = str(uuid.uuid4())
        hotel_uid = str(uuid.uuid4())
        bk_uid = str(uuid.uuid4())
        stop1_uid = str(uuid.uuid4())
        stop2_uid = str(uuid.uuid4())
        d1 = str(self.today + timedelta(days=5))
        d2 = str(self.today + timedelta(days=7))
        d3 = str(self.today + timedelta(days=9))

        # Test M & B: Destination -> Hotel -> Booking with permanent UUIDs in one batch
        m_dest = str(uuid.uuid4())
        m_hotel = str(uuid.uuid4())
        m_bk = str(uuid.uuid4())
        self.client.force_authenticate(user=self.emp_a)
        batch1 = self.client.post(
            self.url,
            {
                'client_id': str(uuid.uuid4()),
                'mutations': [
                    {
                        'client_mutation_id': m_dest,
                        'entity_type': 'DESTINATION',
                        'operation': 'CREATE',
                        'entity_sync_id': dest_uid,
                        'payload': {'name': 'Munnar', 'country': 'India'},
                    },
                    {
                        'client_mutation_id': m_hotel,
                        'entity_type': 'HOTEL',
                        'operation': 'CREATE',
                        'entity_sync_id': hotel_uid,
                        'payload': {
                            'name': 'Tea Valley',
                            'address': 'Hill Rd',
                            'destination_sync_id': dest_uid,
                            'contact_number': '9876543210',
                        },
                    },
                    {
                        'client_mutation_id': m_bk,
                        'entity_type': 'BOOKING',
                        'operation': 'CREATE',
                        'entity_sync_id': bk_uid,
                        'payload': {
                            'category': 'COMBINED',
                            'customer_name': 'Offline Guest',
                            'customer_phone': '+91 9876543210',
                            'stops': [
                                {
                                    'sync_id': stop1_uid,
                                    'order': 1,
                                    'destination_sync_id': dest_uid,
                                    'arrival_date': d1,
                                    'departure_date': d2,
                                    'hotel_sync_id': hotel_uid,
                                    'check_in_date': d1,
                                    'check_out_date': d2,
                                }
                            ],
                        },
                    },
                ],
            },
            format='json',
        )
        self.assertEqual(batch1.status_code, 200)
        res_list = batch1.data['results']
        self.assertEqual([r['status'] for r in res_list], ['APPLIED', 'APPLIED', 'APPLIED'])
        self.assertEqual(res_list[2]['entity_sync_id'], bk_uid)
        self.assertEqual(res_list[2]['payload']['stops'][0]['sync_id'], stop1_uid)
        self.assertEqual(res_list[2]['payload']['stops'][0]['destination_sync_id'], dest_uid)
        self.assertEqual(res_list[2]['payload']['stops'][0]['hotel_sync_id'], hotel_uid)

        # Retry identical batch1 -> all replayed, no duplicate booking
        batch1_retry = self.client.post(
            self.url,
            {
                'mutations': [
                    {
                        'client_mutation_id': m_bk,
                        'entity_type': 'BOOKING',
                        'operation': 'CREATE',
                        'entity_sync_id': bk_uid,
                        'payload': {
                            'category': 'COMBINED',
                            'customer_name': 'Offline Guest',
                            'customer_phone': '+91 9876543210',
                            'stops': [
                                {
                                    'sync_id': stop1_uid,
                                    'order': 1,
                                    'destination_sync_id': dest_uid,
                                    'arrival_date': d1,
                                    'departure_date': d2,
                                    'hotel_sync_id': hotel_uid,
                                    'check_in_date': d1,
                                    'check_out_date': d2,
                                }
                            ],
                        },
                    }
                ]
            },
            format='json',
        )
        self.assertEqual(batch1_retry.data['results'][0]['replayed'], True)
        self.assertEqual(Booking.objects.filter(sync_id=bk_uid).count(), 1)

        # Test C: Partial scalar update preserves stops; no-op returns NO_CHANGE
        m_upd = str(uuid.uuid4())
        m_noop = str(uuid.uuid4())
        upd_res = self.client.post(
            self.url,
            {
                'mutations': [
                    {
                        'client_mutation_id': m_upd,
                        'entity_type': 'BOOKING',
                        'operation': 'UPDATE',
                        'entity_sync_id': bk_uid,
                        'expected_version': 1,
                        'payload': {'customer_name': 'Offline Guest V2', 'replace_stops': False},
                    },
                    {
                        'client_mutation_id': m_noop,
                        'entity_type': 'BOOKING',
                        'operation': 'UPDATE',
                        'entity_sync_id': bk_uid,
                        'expected_version': 2,
                        'payload': {'customer_name': 'Offline Guest V2', 'replace_stops': False},
                    },
                ]
            },
            format='json',
        )
        self.assertEqual(upd_res.data['results'][0]['status'], 'APPLIED')
        self.assertEqual(upd_res.data['results'][0]['entity_version'], 2)
        self.assertEqual(len(upd_res.data['results'][0]['payload']['stops']), 1)
        self.assertEqual(upd_res.data['results'][1]['status'], 'NO_CHANGE')
        self.assertEqual(upd_res.data['results'][1]['entity_version'], 2)

        # Strict mobile contract: stops without replace_stops=true -> INVALID
        bad_stops = self.client.post(
            self.url,
            {
                'mutations': [
                    {
                        'client_mutation_id': str(uuid.uuid4()),
                        'entity_type': 'BOOKING',
                        'operation': 'UPDATE',
                        'entity_sync_id': bk_uid,
                        'expected_version': 2,
                        'payload': {'stops': [{'sync_id': stop1_uid, 'order': 1, 'destination_name': 'X'}]},
                    }
                ]
            },
            format='json',
        )
        self.assertEqual(bad_stops.data['results'][0]['status'], 'INVALID')

        # Test D: Explicit replace_stops=true
        rep_res = self.client.post(
            self.url,
            {
                'mutations': [
                    {
                        'client_mutation_id': str(uuid.uuid4()),
                        'entity_type': 'BOOKING',
                        'operation': 'UPDATE',
                        'entity_sync_id': bk_uid,
                        'expected_version': 2,
                        'payload': {
                            'replace_stops': True,
                            'stops': [
                                {
                                    'sync_id': stop1_uid,
                                    'order': 1,
                                    'destination_sync_id': dest_uid,
                                    'arrival_date': d1,
                                    'departure_date': d2,
                                    'hotel_sync_id': hotel_uid,
                                    'check_in_date': d1,
                                    'check_out_date': d2,
                                },
                                {
                                    'sync_id': stop2_uid,
                                    'order': 2,
                                    'destination_name': 'Alleppey',
                                    'arrival_date': d2,
                                    'departure_date': d3,
                                },
                            ],
                        },
                    }
                ]
            },
            format='json',
        )
        self.assertEqual(rep_res.data['results'][0]['status'], 'APPLIED')
        self.assertEqual(rep_res.data['results'][0]['entity_version'], 3)
        self.assertEqual(len(rep_res.data['results'][0]['payload']['stops']), 2)

        # Test E: Stale version conflict
        stale_res = self.client.post(
            self.url,
            {
                'mutations': [
                    {
                        'client_mutation_id': str(uuid.uuid4()),
                        'entity_type': 'BOOKING',
                        'operation': 'UPDATE',
                        'entity_sync_id': bk_uid,
                        'expected_version': 2,
                        'payload': {'customer_name': 'Stale'},
                    }
                ]
            },
            format='json',
        )
        self.assertEqual(stale_res.data['results'][0]['status'], 'CONFLICT')
        self.assertEqual(stale_res.data['results'][0]['error']['code'], 'VERSION_CONFLICT')
        self.assertEqual(stale_res.data['results'][0]['current']['entity_version'], 3)

        # Test F: Employee delete -> FORBIDDEN; Admin delete -> APPLIED + DELETE tombstone in pull
        emp_del = self.client.post(
            self.url,
            {
                'mutations': [
                    {
                        'client_mutation_id': str(uuid.uuid4()),
                        'entity_type': 'BOOKING',
                        'operation': 'DELETE',
                        'entity_sync_id': bk_uid,
                        'expected_version': 3,
                    }
                ]
            },
            format='json',
        )
        self.assertEqual(emp_del.data['results'][0]['status'], 'FORBIDDEN')

        self.client.force_authenticate(user=self.admin_a)
        adm_del = self.client.post(
            self.url,
            {
                'mutations': [
                    {
                        'client_mutation_id': str(uuid.uuid4()),
                        'entity_type': 'BOOKING',
                        'operation': 'DELETE',
                        'entity_sync_id': bk_uid,
                        'expected_version': 3,
                    }
                ]
            },
            format='json',
        )
        self.assertEqual(adm_del.data['results'][0]['status'], 'APPLIED')

        # Test N: Pull continuity confirms DELETE tombstone at end
        pull_res = self.client.get(self.pull_url, {'cursor': 0})
        self.assertEqual(pull_res.status_code, 200)
        last_bk_evt = [
            e for e in pull_res.data['results'] if e['entity_type'] == 'BOOKING' and e['entity_sync_id'] == bk_uid
        ][-1]
        self.assertEqual(last_bk_evt['operation'], 'DELETE')
        self.assertIsNone(last_bk_evt['payload'])

    def test_directory_reminders_cross_org_idempotency_and_partial_batch(self):
        from bookings.services import create_booking, create_destination

        d1 = self.today + timedelta(days=5)
        dest_b = create_destination(self.admin_b, {'name': 'OrgB Dest', 'country': 'India'})
        bk_a = create_booking(
            self.admin_a,
            {'category': 'TRIP', 'customer_name': 'Rem Guest', 'customer_phone': '+91 9876543210'},
            stops_data=[{'order': 1, 'destination_name': 'Goa', 'arrival_date': d1}],
        )
        rem_a = Reminder.objects.filter(booking=bk_a).first()

        self.client.force_authenticate(user=self.admin_a)

        # Test H: Reminder ACKNOWLEDGE, no-op repeat, SNOOZE, DISMISS
        m_ack = str(uuid.uuid4())
        r1 = self.client.post(
            self.url,
            {
                'mutations': [
                    {
                        'client_mutation_id': m_ack,
                        'entity_type': 'REMINDER',
                        'operation': 'ACKNOWLEDGE',
                        'entity_sync_id': str(rem_a.sync_id),
                        'expected_version': 1,
                    },
                    {
                        'client_mutation_id': str(uuid.uuid4()),
                        'entity_type': 'REMINDER',
                        'operation': 'ACKNOWLEDGE',
                        'entity_sync_id': str(rem_a.sync_id),
                        'expected_version': 2,
                    },
                    {
                        'client_mutation_id': str(uuid.uuid4()),
                        'entity_type': 'REMINDER',
                        'operation': 'SNOOZE',
                        'entity_sync_id': str(rem_a.sync_id),
                        'expected_version': 2,
                        'payload': {'minutes': 30},
                    },
                    {
                        'client_mutation_id': str(uuid.uuid4()),
                        'entity_type': 'REMINDER',
                        'operation': 'DISMISS',
                        'entity_sync_id': str(rem_a.sync_id),
                        'expected_version': 3,
                    },
                ]
            },
            format='json',
        )
        self.assertEqual([x['status'] for x in r1.data['results']], ['APPLIED', 'NO_CHANGE', 'APPLIED', 'APPLIED'])

        # Test J: Idempotency mismatch & cross-user replay
        mismatch = self.client.post(
            self.url,
            {
                'mutations': [
                    {
                        'client_mutation_id': m_ack,
                        'entity_type': 'REMINDER',
                        'operation': 'DISMISS',
                        'entity_sync_id': str(rem_a.sync_id),
                        'expected_version': 1,
                    }
                ]
            },
            format='json',
        )
        self.assertEqual(mismatch.data['results'][0]['status'], 'IDEMPOTENCY_MISMATCH')

        self.client.force_authenticate(user=self.emp_a)
        cross_user = self.client.post(
            self.url,
            {
                'mutations': [
                    {
                        'client_mutation_id': m_ack,
                        'entity_type': 'REMINDER',
                        'operation': 'ACKNOWLEDGE',
                        'entity_sync_id': str(rem_a.sync_id),
                        'expected_version': 1,
                    }
                ]
            },
            format='json',
        )
        self.assertEqual(cross_user.data['results'][0]['status'], 'FORBIDDEN')

        # Test I & K: Cross-org UUID reuse, foreign target, partial batch isolation
        good_dest_uid = str(uuid.uuid4())
        good_dest_uid2 = str(uuid.uuid4())
        partial = self.client.post(
            self.url,
            {
                'mutations': [
                    {
                        'client_mutation_id': str(uuid.uuid4()),
                        'entity_type': 'DESTINATION',
                        'operation': 'CREATE',
                        'entity_sync_id': good_dest_uid,
                        'payload': {'name': 'Kochi', 'country': 'India'},
                    },
                    {
                        'client_mutation_id': str(uuid.uuid4()),
                        'entity_type': 'DESTINATION',
                        'operation': 'CREATE',
                        'entity_sync_id': str(dest_b.sync_id),  # foreign org UUID
                        'payload': {'name': 'Collide', 'country': 'India'},
                    },
                    {
                        'client_mutation_id': str(uuid.uuid4()),
                        'entity_type': 'HOTEL',
                        'operation': 'CREATE',
                        'entity_sync_id': str(uuid.uuid4()),
                        'payload': {
                            'name': 'Foreign Dest Hotel',
                            'address': 'Rd',
                            'destination_sync_id': str(dest_b.sync_id),  # foreign org dest
                        },
                    },
                    {
                        'client_mutation_id': str(uuid.uuid4()),
                        'entity_type': 'DESTINATION',
                        'operation': 'CREATE',
                        'entity_sync_id': good_dest_uid2,
                        'payload': {'name': 'Varkala', 'country': 'India'},
                    },
                ]
            },
            format='json',
        )
        self.assertEqual(
            [x['status'] for x in partial.data['results']],
            ['APPLIED', 'CONFLICT', 'NOT_FOUND', 'APPLIED'],
        )
        self.assertTrue(Destination.objects.filter(organization=self.org_a, sync_id=good_dest_uid).exists())
        self.assertTrue(Destination.objects.filter(organization=self.org_a, sync_id=good_dest_uid2).exists())


class Checkpoint4DPushConcurrencyAndRollbackTests(TransactionTestCase):
    """Real PostgreSQL concurrency & atomic rollback tests for POST /api/sync/push/."""

    def setUp(self):
        self.today = timezone.localdate()
        self.admin = User.objects.create_user(
            email='pushconc.admin@agency.test',
            username='pushconc_admin',
            first_name='Push',
            last_name='Conc',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org = Organization.objects.create(name='Push Conc Org', email='pushconc@agency.test', owner=self.admin)
        self.admin.organization = self.org
        self.admin.save(update_fields=['organization'])

    def test_concurrent_duplicate_mutation_and_concurrent_updates_and_rollback(self):
        import threading
        from concurrent.futures import ThreadPoolExecutor
        from unittest.mock import patch
        from django.db import connections
        from bookings.services import create_booking
        from sync.services import process_push_batch

        bk = create_booking(
            self.admin,
            {'category': 'TRIP', 'customer_name': 'Push Conc Guest', 'customer_phone': '+91 9876543210'},
            stops_data=[{'order': 1, 'destination_name': 'Goa', 'arrival_date': self.today + timedelta(days=5)}],
        )

        # 1. Concurrent duplicate client_mutation_id -> executes once, 1 applied + 1 replayed
        dup_cid = uuid.uuid4()
        barrier = threading.Barrier(2, timeout=10)

        def worker_dup():
            connections.close_all()
            try:
                barrier.wait()
                return process_push_batch(
                    self.admin,
                    [
                        {
                            'client_mutation_id': dup_cid,
                            'entity_type': 'BOOKING',
                            'operation': 'UPDATE',
                            'entity_sync_id': bk.sync_id,
                            'expected_version': 1,
                            'payload': {'customer_name': 'Dup Winner'},
                        }
                    ],
                )[0]
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(worker_dup)
            f2 = pool.submit(worker_dup)
            r1 = f1.result(timeout=20)
            r2 = f2.result(timeout=20)

        self.assertEqual(sorted([r1['replayed'], r2['replayed']]), [False, True])
        self.assertEqual(r1['status'], 'APPLIED')
        self.assertEqual(r2['status'], 'APPLIED')
        bk.refresh_from_db()
        self.assertEqual(bk.version, 2)

        # 2. Concurrent updates from same expected_version=2 -> 1 APPLIED, 1 CONFLICT
        barrier2 = threading.Barrier(2, timeout=10)

        def worker_race(idx):
            connections.close_all()
            try:
                barrier2.wait()
                return process_push_batch(
                    self.admin,
                    [
                        {
                            'client_mutation_id': uuid.uuid4(),
                            'entity_type': 'BOOKING',
                            'operation': 'UPDATE',
                            'entity_sync_id': bk.sync_id,
                            'expected_version': 2,
                            'payload': {'customer_name': f'Race {idx}'},
                        }
                    ],
                )[0]
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            fr1 = pool.submit(worker_race, 1)
            fr2 = pool.submit(worker_race, 2)
            rr1 = fr1.result(timeout=20)
            rr2 = fr2.result(timeout=20)

        self.assertEqual(sorted([rr1['status'], rr2['status']]), ['APPLIED', 'CONFLICT'])

        # 3. Test L: Atomic rollback on unexpected RuntimeError during SyncMutationLog.create
        cursor_before = OrganizationSyncState.objects.get(organization=self.org).latest_cursor
        err_cid = uuid.uuid4()
        with patch('sync.models.SyncMutationLog.objects.create', side_effect=RuntimeError('log_boom')):
            res_err = process_push_batch(
                self.admin,
                [
                    {
                        'client_mutation_id': err_cid,
                        'entity_type': 'DESTINATION',
                        'operation': 'CREATE',
                        'entity_sync_id': uuid.uuid4(),
                        'payload': {'name': 'Should Rollback', 'country': 'India'},
                    }
                ],
            )[0]
        self.assertEqual(res_err['status'], 'ERROR')
        self.assertFalse(Destination.objects.filter(name='Should Rollback').exists())
        self.assertEqual(OrganizationSyncState.objects.get(organization=self.org).latest_cursor, cursor_before)
        self.assertFalse(SyncMutationLog.objects.filter(client_mutation_id=err_cid).exists())


class Checkpoint4EIntegrationAndContractTests(APITestCase):
    """End-to-end Snapshot->Pull->Status, Push->Pull, offline queue scenarios, and security gates."""

    def setUp(self):
        from django.urls import reverse
        self.today = timezone.localdate()
        self.status_url = reverse('sync-status')
        self.snap_create_url = reverse('sync-snapshot-create')
        self.pull_url = reverse('sync-pull')
        self.push_url = reverse('sync-push')

        self.admin = User.objects.create_user(
            email='e2e.admin@agency.test',
            username='e2e_admin',
            first_name='E2E',
            last_name='Admin',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.emp = User.objects.create_user(
            email='e2e.emp@agency.test',
            username='e2e_emp',
            first_name='E2E',
            last_name='Emp',
            password='StrongPassword123!',
            role=User.Role.EMPLOYEE,
        )
        self.org = Organization.objects.create(name='E2E Org', email='e2e@agency.test', owner=self.admin)
        self.admin.organization = self.org
        self.admin.save(update_fields=['organization'])
        self.emp.organization = self.org
        self.emp.save(update_fields=['organization'])

    def _snap_page_url(self, snap_id):
        from django.urls import reverse
        return reverse('sync-snapshot-page', kwargs={'snapshot_id': snap_id})

    def test_e2e_snapshot_to_pull_and_status_coherence(self):
        from bookings.services import create_booking, create_destination, create_hotel, update_booking

        d1 = self.today + timedelta(days=5)
        d2 = self.today + timedelta(days=7)
        dest = create_destination(self.admin, {'name': 'Kochi', 'country': 'India'})
        hotel = create_hotel(
            self.admin,
            {'name': 'Brunton', 'address': 'Fort Kochi', 'destination': dest, 'contact_number': '9876543210'},
        )
        bk = create_booking(
            self.admin,
            {'category': 'COMBINED', 'customer_name': 'E2E Guest', 'customer_phone': '+91 9876543210'},
            stops_data=[
                {
                    'order': 1,
                    'destination': dest,
                    'destination_name': 'Kochi',
                    'arrival_date': d1,
                    'departure_date': d2,
                    'hotel': hotel,
                    'hotel_name': 'Brunton',
                    'check_in_date': d1,
                    'check_out_date': d2,
                }
            ],
        )

        self.client.force_authenticate(user=self.emp)
        snap = self.client.post(self.snap_create_url, {'page_size': 2}, format='json')
        self.assertEqual(snap.status_code, 201)
        snap_id = snap.data['snapshot_id']
        snap_cursor = snap.data['snapshot_cursor']

        # Retrieve all snapshot pages
        before_items = []
        for p in range(1, snap.data['total_pages'] + 1):
            pr = self.client.get(self._snap_page_url(snap_id), {'page': p, 'page_size': 2})
            self.assertEqual(pr.status_code, 200)
            before_items.extend(pr.data['results'])

        # Post-snapshot mutations
        update_booking(self.admin, bk.id, {'customer_name': 'E2E Guest Updated'}, expected_version=1)
        update_booking(self.admin, bk.id, {'customer_name': 'E2E Guest Final'}, expected_version=2)

        # Snapshot remains frozen
        after_items = []
        for p in range(1, snap.data['total_pages'] + 1):
            pr = self.client.get(self._snap_page_url(snap_id), {'page': p, 'page_size': 2})
            after_items.extend(pr.data['results'])
        self.assertEqual(before_items, after_items)

        # Pull strictly after snapshot_cursor with limit=1 (multi-page)
        pulled = []
        cur = snap_cursor
        while True:
            pl = self.client.get(self.pull_url, {'cursor': cur, 'limit': 1})
            self.assertEqual(pl.status_code, 200)
            pulled.extend(pl.data['results'])
            cur = pl.data['next_cursor']
            if not pl.data['has_more']:
                break

        self.assertEqual([e['cursor'] for e in pulled], [snap_cursor + 1, snap_cursor + 2])
        self.assertEqual([e['payload']['customer_name'] for e in pulled], ['E2E Guest Updated', 'E2E Guest Final'])

        # Status matches final cursor
        st = self.client.get(self.status_url)
        self.assertEqual(st.status_code, 200)
        self.assertEqual(st.data['latest_cursor'], cur)

    def test_offline_queue_scenarios_and_security_edge_cases(self):
        from rest_framework_simplejwt.tokens import AccessToken
        from bookings.services import create_booking, soft_delete_booking

        d1 = str(self.today + timedelta(days=5))
        d2 = str(self.today + timedelta(days=7))

        # 1. Invalid & expired JWT tokens -> 401
        self.client.credentials(HTTP_AUTHORIZATION='Bearer invalid.token.here')
        self.assertEqual(self.client.get(self.status_url).status_code, 401)
        expired_tok = AccessToken.for_user(self.emp)
        expired_tok.set_exp(lifetime=timedelta(seconds=-10))
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {str(expired_tok)}')
        self.assertEqual(self.client.get(self.status_url).status_code, 401)
        self.client.credentials()

        self.client.force_authenticate(user=self.emp)

        # 2. Malformed JSON -> 400
        mal_res = self.client.post(self.push_url, data='{bad json', content_type='application/json')
        self.assertEqual(mal_res.status_code, 400)

        # 3. Conflicting vs identical client_mutation_id + mutation_id
        uid = str(uuid.uuid4())
        conflict_alias = self.client.post(
            self.push_url,
            {
                'mutations': [
                    {
                        'client_mutation_id': uid,
                        'mutation_id': str(uuid.uuid4()),
                        'entity_type': 'DESTINATION',
                        'operation': 'CREATE',
                        'entity_sync_id': str(uuid.uuid4()),
                        'payload': {'name': 'Bad', 'country': 'India'},
                    }
                ]
            },
            format='json',
        )
        self.assertEqual(conflict_alias.status_code, 400)

        same_alias = self.client.post(
            self.push_url,
            {
                'client_id': str(uuid.uuid4()),
                'mutations': [
                    {
                        'client_mutation_id': uid,
                        'mutation_id': uid,
                        'entity_type': 'DESTINATION',
                        'operation': 'CREATE',
                        'entity_sync_id': str(uuid.uuid4()),
                        'payload': {'name': 'AliasOK', 'country': 'India'},
                    }
                ],
            },
            format='json',
        )
        self.assertEqual(same_alias.status_code, 200)
        self.assertEqual(same_alias.data['results'][0]['status'], 'APPLIED')

        # 4. Read-only field injection & integer FK injection
        bk = create_booking(
            self.admin,
            {'category': 'TRIP', 'customer_name': 'Sec Guest', 'customer_phone': '+91 9876543210'},
            stops_data=[{'order': 1, 'destination_name': 'Goa', 'arrival_date': self.today + timedelta(days=5)}],
        )
        orig_ref = bk.booking_reference
        inj_res = self.client.post(
            self.push_url,
            {
                'mutations': [
                    {
                        'client_mutation_id': str(uuid.uuid4()),
                        'entity_type': 'BOOKING',
                        'operation': 'UPDATE',
                        'entity_sync_id': str(bk.sync_id),
                        'expected_version': 1,
                        'payload': {
                            'booking_reference': 'HACKED-REF',
                            'version': 999,
                            'customer_name': 'Coalesced Guest',
                        },
                    },
                    {
                        'client_mutation_id': str(uuid.uuid4()),
                        'entity_type': 'HOTEL',
                        'operation': 'CREATE',
                        'entity_sync_id': str(uuid.uuid4()),
                        'payload': {'name': 'IntFK', 'address': 'Rd', 'destination': 1},
                    },
                ]
            },
            format='json',
        )
        self.assertEqual(inj_res.data['results'][0]['status'], 'APPLIED')
        self.assertEqual(inj_res.data['results'][0]['payload']['booking_reference'], orig_ref)
        self.assertEqual(inj_res.data['results'][0]['entity_version'], 2)
        self.assertEqual(inj_res.data['results'][1]['status'], 'INVALID')

        # 5. Scenario A: Uncoalesced stale version rejected (expected_version=2 after it became 2 -> 3, second with 2 conflicts)
        uncoalesced = self.client.post(
            self.push_url,
            {
                'mutations': [
                    {
                        'client_mutation_id': str(uuid.uuid4()),
                        'entity_type': 'BOOKING',
                        'operation': 'UPDATE',
                        'entity_sync_id': str(bk.sync_id),
                        'expected_version': 2,
                        'payload': {'customer_name': 'Edit 1'},
                    },
                    {
                        'client_mutation_id': str(uuid.uuid4()),
                        'entity_type': 'BOOKING',
                        'operation': 'UPDATE',
                        'entity_sync_id': str(bk.sync_id),
                        'expected_version': 2,
                        'payload': {'customer_name': 'Edit 2'},
                    },
                ]
            },
            format='json',
        )
        self.assertEqual([r['status'] for r in uncoalesced.data['results']], ['APPLIED', 'CONFLICT'])

        # 6. Scenario D: Server-side deletion while client is offline -> ENTITY_DELETED conflict + tombstone in pull
        soft_delete_booking(self.admin, bk.id, expected_version=3)
        offline_edit = self.client.post(
            self.push_url,
            {
                'mutations': [
                    {
                        'client_mutation_id': str(uuid.uuid4()),
                        'entity_type': 'BOOKING',
                        'operation': 'UPDATE',
                        'entity_sync_id': str(bk.sync_id),
                        'expected_version': 3,
                        'payload': {'customer_name': 'Resurrect Attempt'},
                    }
                ]
            },
            format='json',
        )
        self.assertEqual(offline_edit.data['results'][0]['status'], 'CONFLICT')
        self.assertEqual(offline_edit.data['results'][0]['error']['code'], 'ENTITY_DELETED')
        bk.refresh_from_db()
        self.assertIsNotNone(bk.deleted_at)


class Checkpoint4EPerformanceBaselineTests(APITestCase):
    """Measure representative Snapshot, Pull, and Push query counts, sizes, and timings."""

    def setUp(self):
        from django.urls import reverse
        self.today = timezone.localdate()
        self.snap_url = reverse('sync-snapshot-create')
        self.pull_url = reverse('sync-pull')
        self.push_url = reverse('sync-push')

        self.admin = User.objects.create_user(
            email='perf.admin@agency.test',
            username='perf_admin',
            first_name='Perf',
            last_name='Admin',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org = Organization.objects.create(name='Perf Org', email='perf@agency.test', owner=self.admin)
        self.admin.organization = self.org
        self.admin.save(update_fields=['organization'])
        self.client.force_authenticate(user=self.admin)

    def test_measure_snapshot_pull_push_baseline(self):
        import json
        import time
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        # 1. Push 1 mutation, 10 mutations, and 50 mutations
        t0 = time.perf_counter()
        with CaptureQueriesContext(connection) as q_push1:
            r_p1 = self.client.post(
                self.push_url,
                {
                    'mutations': [
                        {
                            'client_mutation_id': str(uuid.uuid4()),
                            'entity_type': 'DESTINATION',
                            'operation': 'CREATE',
                            'entity_sync_id': str(uuid.uuid4()),
                            'payload': {'name': 'PerfDest0', 'country': 'India'},
                        }
                    ]
                },
                format='json',
            )
        dt_p1 = (time.perf_counter() - t0) * 1000
        self.assertEqual(r_p1.status_code, 200)

        muts_10 = [
            {
                'client_mutation_id': str(uuid.uuid4()),
                'entity_type': 'DESTINATION',
                'operation': 'CREATE',
                'entity_sync_id': str(uuid.uuid4()),
                'payload': {'name': f'PerfDest10_{i}', 'country': 'India'},
            }
            for i in range(10)
        ]
        t0 = time.perf_counter()
        with CaptureQueriesContext(connection) as q_push10:
            r_p10 = self.client.post(self.push_url, {'mutations': muts_10}, format='json')
        dt_p10 = (time.perf_counter() - t0) * 1000
        self.assertEqual(r_p10.status_code, 200)

        muts_50 = [
            {
                'client_mutation_id': str(uuid.uuid4()),
                'entity_type': 'DESTINATION',
                'operation': 'CREATE',
                'entity_sync_id': str(uuid.uuid4()),
                'payload': {'name': f'PerfDest50_{i}', 'country': 'India'},
            }
            for i in range(50)
        ]
        t0 = time.perf_counter()
        with CaptureQueriesContext(connection) as q_push50:
            r_p50 = self.client.post(self.push_url, {'mutations': muts_50}, format='json')
        dt_p50 = (time.perf_counter() - t0) * 1000
        self.assertEqual(r_p50.status_code, 200)

        # 2. Snapshot create & page retrieval on 61 destinations
        t0 = time.perf_counter()
        with CaptureQueriesContext(connection) as q_snap_create:
            r_snap = self.client.post(self.snap_url, {'page_size': 100}, format='json')
        dt_snap_create = (time.perf_counter() - t0) * 1000
        self.assertEqual(r_snap.status_code, 201)

        from django.urls import reverse
        page_url = reverse('sync-snapshot-page', kwargs={'snapshot_id': r_snap.data['snapshot_id']})
        t0 = time.perf_counter()
        with CaptureQueriesContext(connection) as q_snap_page:
            r_page = self.client.get(page_url, {'page': 1, 'page_size': 100})
        dt_snap_page = (time.perf_counter() - t0) * 1000
        self.assertEqual(r_page.status_code, 200)

        # 3. Pull 61 events
        t0 = time.perf_counter()
        with CaptureQueriesContext(connection) as q_pull:
            r_pull = self.client.get(self.pull_url, {'cursor': 0, 'limit': 100})
        dt_pull = (time.perf_counter() - t0) * 1000
        self.assertEqual(r_pull.status_code, 200)

        print(
            f'PERF_BASELINE '
            f'push1=({len(q_push1)}q,{dt_p1:.1f}ms) '
            f'push10=({len(q_push10)}q,{dt_p10:.1f}ms) '
            f'push50=({len(q_push50)}q,{dt_p50:.1f}ms,{len(json.dumps(r_p50.data))}B) '
            f'snap_create=({len(q_snap_create)}q,{dt_snap_create:.1f}ms) '
            f'snap_page=({len(q_snap_page)}q,{dt_snap_page:.1f}ms,{len(json.dumps(r_page.data))}B) '
            f'pull61=({len(q_pull)}q,{dt_pull:.1f}ms,{len(json.dumps(r_pull.data))}B)'
        )
