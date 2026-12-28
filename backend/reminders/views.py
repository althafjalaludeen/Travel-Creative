from collections import defaultdict
from zoneinfo import ZoneInfo

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdminRole
from bookings.models import Booking
from bookings.permissions import IsActiveOrganizationMember
from sync.models import SyncChange
from sync.services import (
    IdempotencyConflictError,
    IdempotencyPermissionError,
    SyncConflictError,
    acquire_org_sync_lock,
    compute_request_hash,
    execute_idempotent_mutation,
)
from .models import (
    BookingReminderRule,
    PushSubscription,
    Reminder,
    UserNotificationPreference,
)
from .serializers import (
    BookingReminderRuleSerializer,
    OrganizationReminderSettingsSerializer,
    PushSubscriptionSerializer,
    ReminderSerializer,
    SnoozeSerializer,
    UserNotificationPreferenceSerializer,
)
from .services import (
    acknowledge_reminder,
    dismiss_reminder,
    get_or_create_org_settings,
    snooze_reminder,
    sync_booking_reminders,
)

KOLKATA_TZ = ZoneInfo('Asia/Kolkata')


class ReminderListView(generics.ListAPIView):
    """List organization reminders with view/status/booking/event filters."""

    serializer_class = ReminderSerializer
    permission_classes = [IsActiveOrganizationMember]

    def get_queryset(self):
        qs = (
            Reminder.objects.filter(
                organization=self.request.user.organization,
                booking__deleted_at__isnull=True,
            )
            .select_related('booking', 'stop')
            .prefetch_related('deliveries', 'deliveries__recipient')
        )
        params = self.request.query_params
        view_filter = (params.get('view') or '').strip().lower()
        now = timezone.now()

        if view_filter == 'due':
            qs = qs.filter(
                Q(status__in=[Reminder.Status.DUE, Reminder.Status.SENT])
                | Q(status=Reminder.Status.SCHEDULED, scheduled_for__lte=now)
                | Q(status=Reminder.Status.SNOOZED, snoozed_until__lte=now)
            )
        elif view_filter == 'upcoming':
            qs = qs.filter(status=Reminder.Status.SCHEDULED, scheduled_for__gt=now)
        elif view_filter == 'history':
            qs = qs.filter(
                status__in=[
                    Reminder.Status.ACKNOWLEDGED,
                    Reminder.Status.DISMISSED,
                    Reminder.Status.CANCELLED,
                    Reminder.Status.FAILED,
                ]
            )

        status_filter = (params.get('status') or '').strip().upper()
        if status_filter and status_filter in Reminder.Status.values:
            qs = qs.filter(status=status_filter)

        booking_id = params.get('booking')
        if booking_id:
            qs = qs.filter(booking_id=booking_id)

        event_type = (params.get('event_type') or '').strip().upper()
        if event_type and event_type in BookingReminderRule.EventType.values:
            qs = qs.filter(event_type=event_type)

        return qs


class DueReminderCardsView(APIView):
    """Return active due reminders for the app-open card carousel and header bell."""

    permission_classes = [IsActiveOrganizationMember]

    def get(self, request):
        now = timezone.now()
        qs = (
            Reminder.objects.filter(
                organization=request.user.organization,
                booking__deleted_at__isnull=True,
            )
            .exclude(booking__status__in=['CANCELLED', 'COMPLETED'])
            .filter(
                Q(status__in=[Reminder.Status.DUE, Reminder.Status.SENT])
                | Q(status=Reminder.Status.SCHEDULED, scheduled_for__lte=now)
                | Q(status=Reminder.Status.SNOOZED, snoozed_until__lte=now)
            )
            .select_related('booking', 'stop')
            .prefetch_related('deliveries', 'deliveries__recipient')
            .order_by('scheduled_for', 'id')
        )

        serialized = ReminderSerializer(qs, many=True).data

        # Group same-day events per booking without losing individual event details
        grouped = defaultdict(list)
        for item in serialized:
            dt = timezone.datetime.fromisoformat(item['scheduled_for'].replace('Z', '+00:00'))
            local_day = dt.astimezone(KOLKATA_TZ).date().isoformat()
            grouped[(item['booking'], local_day)].append(item)

        grouped_cards = []
        for (booking_id, day_iso), events in grouped.items():
            first = events[0]
            grouped_cards.append({
                'group_key': f'b:{booking_id}:d:{day_iso}',
                'booking_id': booking_id,
                'booking_reference': first['booking_reference'],
                'customer_name': first['customer_name'],
                'customer_phone': first['customer_phone'],
                'date': day_iso,
                'event_count': len(events),
                'events': events,
            })

        return Response(
            {
                'count': len(serialized),
                'reminders': serialized,
                'grouped_cards': grouped_cards,
            },
            status=status.HTTP_200_OK,
        )


def _handle_idempotent_or_direct(
    request,
    route_key,
    entity_type,
    entity_sync_id,
    expected_version,
    fn,
):
    idempotency_key = request.headers.get('Idempotency-Key')
    if idempotency_key:
        req_hash = compute_request_hash(
            method=request.method,
            route_key=route_key,
            entity_type=entity_type,
            entity_sync_id=entity_sync_id,
            expected_version=expected_version,
            body=request.data,
        )
        try:
            http_status, payload, _ = execute_idempotent_mutation(
                organization=request.user.organization,
                user=request.user,
                client_mutation_id=idempotency_key,
                entity_type=entity_type,
                entity_sync_id=entity_sync_id,
                request_hash=req_hash,
                fn=lambda org, sync_state: fn(),
            )
            return Response(payload, status=http_status)
        except IdempotencyConflictError as exc:
            return Response({'code': 'IDEMPOTENCY_CONFLICT', 'detail': exc.detail}, status=status.HTTP_409_CONFLICT)
        except IdempotencyPermissionError as exc:
            return Response({'code': 'IDEMPOTENCY_FORBIDDEN', 'detail': exc.detail}, status=status.HTTP_403_FORBIDDEN)
        except SyncConflictError as exc:
            return Response(exc.to_dict(), status=status.HTTP_409_CONFLICT)

    try:
        http_status, payload, _ = fn()
        return Response(payload, status=http_status)
    except SyncConflictError as exc:
        return Response(exc.to_dict(), status=status.HTTP_409_CONFLICT)


class ReminderAcknowledgeView(APIView):
    permission_classes = [IsActiveOrganizationMember]

    def post(self, request, pk):
        raw_ver = request.data.get('expected_version') if isinstance(request.data, dict) else None
        expected_version = int(raw_ver) if raw_ver is not None else None

        def _do():
            reminder = acknowledge_reminder(request.user, pk, expected_version=expected_version)
            return status.HTTP_200_OK, ReminderSerializer(reminder).data, reminder.sync_id

        return _handle_idempotent_or_direct(
            request=request,
            route_key=f'reminders:acknowledge:{pk}',
            entity_type=SyncChange.EntityType.REMINDER,
            entity_sync_id=None,
            expected_version=expected_version,
            fn=_do,
        )


class ReminderDismissView(APIView):
    permission_classes = [IsActiveOrganizationMember]

    def post(self, request, pk):
        raw_ver = request.data.get('expected_version') if isinstance(request.data, dict) else None
        expected_version = int(raw_ver) if raw_ver is not None else None

        def _do():
            reminder = dismiss_reminder(request.user, pk, expected_version=expected_version)
            return status.HTTP_200_OK, ReminderSerializer(reminder).data, reminder.sync_id

        return _handle_idempotent_or_direct(
            request=request,
            route_key=f'reminders:dismiss:{pk}',
            entity_type=SyncChange.EntityType.REMINDER,
            entity_sync_id=None,
            expected_version=expected_version,
            fn=_do,
        )


class ReminderSnoozeView(APIView):
    permission_classes = [IsActiveOrganizationMember]

    def post(self, request, pk):
        serializer = SnoozeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        raw_ver = request.data.get('expected_version') if isinstance(request.data, dict) else None
        expected_version = int(raw_ver) if raw_ver is not None else None

        def _do():
            reminder = snooze_reminder(
                request.user,
                pk,
                serializer.get_snoozed_until(),
                expected_version=expected_version,
            )
            return status.HTTP_200_OK, ReminderSerializer(reminder).data, reminder.sync_id

        return _handle_idempotent_or_direct(
            request=request,
            route_key=f'reminders:snooze:{pk}',
            entity_type=SyncChange.EntityType.REMINDER,
            entity_sync_id=None,
            expected_version=expected_version,
            fn=_do,
        )


class BookingReminderRulesView(APIView):
    """Get or update custom reminder rules for a booking and its stops."""

    permission_classes = [IsActiveOrganizationMember]

    def get(self, request, booking_id):
        booking = get_object_or_404(
            Booking,
            pk=booking_id,
            organization=request.user.organization,
            deleted_at__isnull=True,
        )
        rules = BookingReminderRule.objects.filter(booking=booking).select_related('stop')
        return Response(BookingReminderRuleSerializer(rules, many=True).data)

    def put(self, request, booking_id):
        if not isinstance(request.data, list):
            return Response(
                {'detail': 'Expected a list of reminder rules.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = BookingReminderRuleSerializer(data=request.data, many=True)
        serializer.is_valid(raise_exception=True)

        def _do():
            with transaction.atomic():
                _, sync_state = acquire_org_sync_lock(request.user.organization)
                booking = get_object_or_404(
                    Booking.objects.select_for_update(),
                    pk=booking_id,
                    organization=request.user.organization,
                    deleted_at__isnull=True,
                )

                valid_stop_ids = set(booking.stops.values_list('id', flat=True))
                kept_ids = set()

                for item in serializer.validated_data:
                    rule_id = item.get('id')
                    stop = item.get('stop')
                    if stop and stop.id not in valid_stop_ids:
                        raise ValidationError({'detail': 'Stop does not belong to this booking.'})

                    defaults = {
                        'stop': stop,
                        'event_type': item['event_type'],
                        'rule_type': item['rule_type'],
                        'offset_value': item['offset_value'],
                        'delivery_time': item.get('delivery_time'),
                        'is_enabled': item.get('is_enabled', True),
                        'is_explicit_override': True,
                    }

                    if rule_id:
                        rule_obj = BookingReminderRule.objects.filter(
                            pk=rule_id,
                            booking=booking,
                        ).first()
                        if rule_obj:
                            for k, v in defaults.items():
                                setattr(rule_obj, k, v)
                            rule_obj.save()
                            kept_ids.add(rule_obj.id)
                            continue

                    created = BookingReminderRule.objects.create(booking=booking, **defaults)
                    kept_ids.add(created.id)

                BookingReminderRule.objects.filter(booking=booking).exclude(id__in=kept_ids).delete()
                sync_booking_reminders(booking, sync_state=sync_state)

                updated_rules = BookingReminderRule.objects.filter(booking=booking).select_related('stop')
                return status.HTTP_200_OK, BookingReminderRuleSerializer(updated_rules, many=True).data, booking.sync_id

        return _handle_idempotent_or_direct(
            request=request,
            route_key=f'reminders:booking_rules:{booking_id}',
            entity_type=SyncChange.EntityType.BOOKING,
            entity_sync_id=None,
            expected_version=None,
            fn=_do,
        )


class OrganizationReminderSettingsView(APIView):
    """Retrieve (all org members) or update (ADMIN only) organization reminder defaults."""

    def get_permissions(self):
        if self.request.method == 'PATCH':
            return [IsActiveOrganizationMember(), IsAdminRole()]
        return [IsActiveOrganizationMember()]

    def get(self, request):
        obj = get_or_create_org_settings(request.user.organization)
        return Response(OrganizationReminderSettingsSerializer(obj).data)

    def patch(self, request):
        obj = get_or_create_org_settings(request.user.organization)
        serializer = OrganizationReminderSettingsSerializer(obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class UserNotificationPreferenceView(APIView):
    """Retrieve or update the current user's email/push/in-app notification preferences."""

    permission_classes = [IsActiveOrganizationMember]

    def get(self, request):
        pref, _ = UserNotificationPreference.objects.get_or_create(user=request.user)
        return Response(UserNotificationPreferenceSerializer(pref).data)

    def patch(self, request):
        pref, _ = UserNotificationPreference.objects.get_or_create(user=request.user)
        serializer = UserNotificationPreferenceSerializer(pref, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class PushSubscriptionView(APIView):
    """Register or deactivate a browser Web Push subscription for the current user."""

    permission_classes = [IsActiveOrganizationMember]

    def post(self, request):
        serializer = PushSubscriptionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        sub, _ = PushSubscription.objects.update_or_create(
            endpoint=serializer.validated_data['endpoint'],
            defaults={
                'user': request.user,
                'organization': request.user.organization,
                'p256dh': serializer.validated_data['p256dh'],
                'auth': serializer.validated_data['auth'],
                'user_agent': serializer.validated_data.get('user_agent', ''),
                'is_active': True,
            },
        )
        return Response(PushSubscriptionSerializer(sub).data, status=status.HTTP_201_CREATED)

    def delete(self, request):
        endpoint = (request.data.get('endpoint') or '').strip()
        if endpoint:
            PushSubscription.objects.filter(
                user=request.user,
                endpoint=endpoint,
            ).update(is_active=False)
        return Response(status=status.HTTP_204_NO_CONTENT)
