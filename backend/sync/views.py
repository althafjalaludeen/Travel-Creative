import math
import uuid

from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from bookings.permissions import IsActiveOrganizationMember
from .models import OrganizationSyncState, SyncSnapshotItem, SyncSnapshotSession
from .serializers import (
    SyncChangeEventSerializer,
    SyncPullQuerySerializer,
    SyncPushBatchSerializer,
    SyncSnapshotCreateSerializer,
    SyncSnapshotItemSerializer,
    SyncSnapshotRetrieveQuerySerializer,
    SyncStatusResponseSerializer,
)
from .services import (
    SyncCursorAheadError,
    SyncCursorExpiredError,
    SyncStateCorruptedError,
    SyncStateMissingError,
    create_snapshot_session,
    get_pull_changes,
    process_push_batch,
)


class SyncStatusView(APIView):
    """Read-only endpoint returning the authenticated organization's sync cursor state."""

    permission_classes = [IsActiveOrganizationMember]
    http_method_names = ['get', 'head', 'options']

    def get(self, request):
        org_id = request.user.organization_id
        sync_state = OrganizationSyncState.objects.filter(organization_id=org_id).first()
        if sync_state is None:
            return Response(
                {
                    'code': 'SYNC_STATE_MISSING',
                    'detail': 'Organization synchronization state is missing.',
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        if sync_state.min_valid_cursor < 0 or sync_state.latest_cursor < sync_state.min_valid_cursor:
            return Response(
                {
                    'code': 'SYNC_STATE_CORRUPTED',
                    'detail': 'Organization synchronization cursor state is invalid.',
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        payload = SyncStatusResponseSerializer(
            {
                'organization_id': org_id,
                'latest_cursor': sync_state.latest_cursor,
                'min_valid_cursor': sync_state.min_valid_cursor,
                'server_time': timezone.now(),
            }
        ).data
        return Response(payload, status=status.HTTP_200_OK)


class SyncSnapshotCreateView(APIView):
    """Create a materialized, frozen initial synchronization snapshot for the user's organization."""

    permission_classes = [IsActiveOrganizationMember]
    http_method_names = ['post', 'options']

    def post(self, request):
        raw_data = request.data if isinstance(request.data, dict) else {}
        if request.data not in (None, {}) and not isinstance(request.data, dict):
            return Response(
                {'code': 'INVALID_REQUEST', 'detail': 'Request body must be a JSON object.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = SyncSnapshotCreateSerializer(data=raw_data)
        serializer.is_valid(raise_exception=True)
        page_size = serializer.validated_data['page_size']

        try:
            session, page_size, total_pages = create_snapshot_session(
                request.user,
                page_size=page_size,
            )
        except SyncStateMissingError:
            return Response(
                {
                    'code': 'SYNC_STATE_MISSING',
                    'detail': 'Organization synchronization state is missing.',
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        except SyncStateCorruptedError:
            return Response(
                {
                    'code': 'SYNC_STATE_CORRUPTED',
                    'detail': 'Organization synchronization cursor state is invalid.',
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(
            {
                'snapshot_id': str(session.id),
                'snapshot_cursor': session.snapshot_cursor,
                'total_items': session.total_items,
                'page_size': page_size,
                'total_pages': total_pages,
                'created_at': session.created_at.isoformat().replace('+00:00', 'Z'),
                'expires_at': session.expires_at.isoformat().replace('+00:00', 'Z'),
            },
            status=status.HTTP_201_CREATED,
        )


class SyncSnapshotPageView(APIView):
    """Retrieve a frozen page from a materialized SyncSnapshotSession owned by the user & org."""

    permission_classes = [IsActiveOrganizationMember]
    http_method_names = ['get', 'head', 'options']

    def get(self, request, snapshot_id):
        try:
            session_uuid = uuid.UUID(str(snapshot_id))
        except (ValueError, TypeError):
            return Response(
                {'code': 'INVALID_SNAPSHOT_ID', 'detail': 'Snapshot ID must be a valid UUID.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        query_serializer = SyncSnapshotRetrieveQuerySerializer(data=request.query_params)
        query_serializer.is_valid(raise_exception=True)
        page = query_serializer.validated_data['page']
        page_size = query_serializer.validated_data['page_size']

        session = SyncSnapshotSession.objects.filter(
            id=session_uuid,
            organization_id=request.user.organization_id,
            user_id=request.user.id,
        ).first()
        if session is None:
            return Response(
                {'code': 'SNAPSHOT_NOT_FOUND', 'detail': 'Snapshot session not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        now = timezone.now()
        if session.expires_at <= now:
            return Response(
                {
                    'code': 'SNAPSHOT_EXPIRED',
                    'detail': 'Snapshot session has expired. Create a new snapshot.',
                },
                status=status.HTTP_410_GONE,
            )

        total_pages = max(1, math.ceil(session.total_items / page_size))
        if page > total_pages:
            return Response(
                {
                    'code': 'INVALID_PAGE',
                    'detail': f'Requested page {page} exceeds total_pages {total_pages}.',
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        start_seq = (page - 1) * page_size + 1
        end_seq = page * page_size
        items = list(
            SyncSnapshotItem.objects.filter(
                session=session,
                seq__gte=start_seq,
                seq__lte=end_seq,
            ).order_by('seq')
        )

        has_next = page < total_pages
        return Response(
            {
                'snapshot_id': str(session.id),
                'snapshot_cursor': session.snapshot_cursor,
                'page': page,
                'page_size': page_size,
                'total_pages': total_pages,
                'total_items': session.total_items,
                'has_next': has_next,
                'next_page': page + 1 if has_next else None,
                'results': SyncSnapshotItemSerializer(items, many=True).data,
            },
            status=status.HTTP_200_OK,
        )


class SyncPullView(APIView):
    """Read-only incremental synchronization pull endpoint."""

    permission_classes = [IsActiveOrganizationMember]
    http_method_names = ['get', 'head', 'options']

    def get(self, request):
        query_serializer = SyncPullQuerySerializer(data=request.query_params)
        if not query_serializer.is_valid():
            return Response(
                {
                    'code': 'INVALID_CURSOR',
                    'detail': 'Invalid pull query parameters.',
                    'errors': query_serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        requested_cursor = query_serializer.validated_data['cursor']
        limit = query_serializer.validated_data['limit']

        try:
            pull_data = get_pull_changes(request.user, requested_cursor, limit=limit)
        except SyncStateMissingError:
            return Response(
                {
                    'code': 'SYNC_STATE_MISSING',
                    'detail': 'Organization synchronization state is missing.',
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        except SyncStateCorruptedError:
            return Response(
                {
                    'code': 'SYNC_STATE_CORRUPTED',
                    'detail': 'Organization synchronization cursor state is invalid.',
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        except SyncCursorExpiredError as exc:
            return Response(
                {
                    'code': 'SYNC_CURSOR_EXPIRED',
                    'detail': 'A new initial snapshot is required.',
                    'min_valid_cursor': exc.min_valid_cursor,
                    'latest_cursor': exc.latest_cursor,
                },
                status=status.HTTP_410_GONE,
            )
        except SyncCursorAheadError as exc:
            return Response(
                {
                    'code': 'INVALID_CURSOR',
                    'detail': 'The requested cursor is ahead of the organization synchronization state.',
                    'min_valid_cursor': exc.min_valid_cursor,
                    'latest_cursor': exc.latest_cursor,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                'from_cursor': pull_data['from_cursor'],
                'next_cursor': pull_data['next_cursor'],
                'latest_cursor': pull_data['latest_cursor'],
                'min_valid_cursor': pull_data['min_valid_cursor'],
                'has_more': pull_data['has_more'],
                'results': SyncChangeEventSerializer(pull_data['events'], many=True).data,
            },
            status=status.HTTP_200_OK,
        )


MAX_PUSH_BODY_BYTES = 1_048_576


class SyncPushView(APIView):
    """Push offline client mutations through authoritative business services."""

    permission_classes = [IsActiveOrganizationMember]
    http_method_names = ['post', 'options']

    def post(self, request):
        if len(request.body or b'') > MAX_PUSH_BODY_BYTES:
            return Response(
                {
                    'code': 'PAYLOAD_TOO_LARGE',
                    'detail': 'Push request body exceeds the 1 MB limit.',
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not isinstance(request.data, dict):
            return Response(
                {'code': 'INVALID_BATCH', 'detail': 'Push request body must be a JSON object.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = SyncPushBatchSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {
                    'code': 'INVALID_BATCH',
                    'detail': 'Invalid push mutation batch.',
                    'errors': serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        results = process_push_batch(
            request.user,
            serializer.validated_data['mutations'],
            request=request,
        )
        return Response({'results': results}, status=status.HTTP_200_OK)
