from rest_framework import serializers
from .models import SyncChange

DEFAULT_SYNC_PAGE_SIZE = 100
MIN_SYNC_PAGE_SIZE = 1
MAX_SYNC_PAGE_SIZE = 500
MAX_PUSH_BATCH_SIZE = 50

ENTITY_ALLOWED_OPERATIONS = {
    SyncChange.EntityType.BOOKING: {'CREATE', 'UPDATE', 'DELETE'},
    SyncChange.EntityType.DESTINATION: {'CREATE', 'UPDATE', 'DELETE'},
    SyncChange.EntityType.HOTEL: {'CREATE', 'UPDATE', 'DELETE'},
    SyncChange.EntityType.REMINDER: {'ACKNOWLEDGE', 'DISMISS', 'SNOOZE'},
}

ALL_PUSH_OPERATIONS = sorted(
    {op for ops in ENTITY_ALLOWED_OPERATIONS.values() for op in ops}
)

VERSION_REQUIRED_OPERATIONS = {'UPDATE', 'DELETE', 'ACKNOWLEDGE', 'DISMISS', 'SNOOZE'}
PAYLOAD_REQUIRED_OPERATIONS = {'CREATE', 'UPDATE'}


POSTGRES_BIGINT_MAX = 9223372036854775807


class StrictNonNegativeIntField(serializers.IntegerField):
    """IntegerField that explicitly rejects booleans masquerading as integers."""

    def to_internal_value(self, data):
        if isinstance(data, bool) or str(data).strip().lower() in ('true', 'false'):
            self.fail('invalid')
        return super().to_internal_value(data)


class SyncStatusResponseSerializer(serializers.Serializer):
    organization_id = serializers.IntegerField(min_value=1, read_only=True)
    latest_cursor = serializers.IntegerField(min_value=0, read_only=True)
    min_valid_cursor = serializers.IntegerField(min_value=0, read_only=True)
    server_time = serializers.DateTimeField(read_only=True)


class SyncPullQuerySerializer(serializers.Serializer):
    cursor = StrictNonNegativeIntField(
        min_value=0,
        max_value=POSTGRES_BIGINT_MAX,
        required=True,
    )
    limit = StrictNonNegativeIntField(
        min_value=MIN_SYNC_PAGE_SIZE,
        max_value=MAX_SYNC_PAGE_SIZE,
        required=False,
        default=DEFAULT_SYNC_PAGE_SIZE,
    )


class SyncSnapshotCreateSerializer(serializers.Serializer):
    page_size = StrictNonNegativeIntField(
        min_value=MIN_SYNC_PAGE_SIZE,
        max_value=MAX_SYNC_PAGE_SIZE,
        required=False,
        default=DEFAULT_SYNC_PAGE_SIZE,
    )

    def validate(self, attrs):
        if hasattr(self, 'initial_data') and isinstance(self.initial_data, dict):
            unexpected = set(self.initial_data.keys()) - {'page_size'}
            if unexpected:
                raise serializers.ValidationError(
                    {k: 'Unexpected field in snapshot creation request.' for k in sorted(unexpected)}
                )
        return attrs


class SyncSnapshotRetrieveQuerySerializer(serializers.Serializer):
    page = StrictNonNegativeIntField(min_value=1, required=False, default=1)
    page_size = StrictNonNegativeIntField(
        min_value=MIN_SYNC_PAGE_SIZE,
        max_value=MAX_SYNC_PAGE_SIZE,
        required=False,
        default=DEFAULT_SYNC_PAGE_SIZE,
    )
    after_seq = StrictNonNegativeIntField(min_value=0, required=False, default=0)
    limit = StrictNonNegativeIntField(
        min_value=MIN_SYNC_PAGE_SIZE,
        max_value=MAX_SYNC_PAGE_SIZE,
        required=False,
        default=DEFAULT_SYNC_PAGE_SIZE,
    )


class SyncSnapshotItemSerializer(serializers.Serializer):
    sequence = serializers.IntegerField(source='seq', read_only=True)
    entity_type = serializers.CharField(read_only=True)
    entity_sync_id = serializers.UUIDField(read_only=True)
    entity_version = serializers.IntegerField(read_only=True)
    payload = serializers.JSONField(read_only=True)


class SyncChangeEventSerializer(serializers.ModelSerializer):
    entity_version = serializers.IntegerField(source='version', read_only=True)

    class Meta:
        model = SyncChange
        fields = (
            'cursor',
            'entity_type',
            'entity_sync_id',
            'entity_version',
            'operation',
            'payload',
            'created_at',
        )
        read_only_fields = fields


class SyncErrorSerializer(serializers.Serializer):
    code = serializers.CharField()
    detail = serializers.CharField()
    entity_type = serializers.ChoiceField(
        choices=SyncChange.EntityType.choices,
        required=False,
        allow_null=True,
    )
    entity_sync_id = serializers.UUIDField(required=False, allow_null=True)
    expected_version = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    server_version = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    server_record = serializers.DictField(required=False, allow_null=True)


class SyncPushMutationSerializer(serializers.Serializer):
    client_mutation_id = serializers.UUIDField(required=False)
    mutation_id = serializers.UUIDField(required=False)
    entity_type = serializers.ChoiceField(choices=SyncChange.EntityType.choices)
    operation = serializers.ChoiceField(choices=[(op, op) for op in ALL_PUSH_OPERATIONS])
    entity_sync_id = serializers.UUIDField()
    expected_version = StrictNonNegativeIntField(min_value=1, required=False, allow_null=True)
    payload = serializers.DictField(required=False, allow_null=True)

    def validate(self, attrs):
        cmid = attrs.get('client_mutation_id')
        mid = attrs.get('mutation_id')
        if cmid is None and mid is None:
            raise serializers.ValidationError(
                {'client_mutation_id': 'client_mutation_id is required.'}
            )
        if cmid is not None and mid is not None and cmid != mid:
            raise serializers.ValidationError(
                {'client_mutation_id': 'Conflicting client_mutation_id and mutation_id values.'}
            )
        attrs['client_mutation_id'] = cmid or mid

        entity_type = attrs['entity_type']
        operation = attrs['operation']
        allowed = ENTITY_ALLOWED_OPERATIONS.get(entity_type, set())
        if operation not in allowed:
            raise serializers.ValidationError(
                {
                    'operation': (
                        f'Operation {operation} is not valid for entity_type {entity_type}.'
                    )
                }
            )

        if operation in VERSION_REQUIRED_OPERATIONS and attrs.get('expected_version') is None:
            raise serializers.ValidationError(
                {'expected_version': f'expected_version is required for {operation}.'}
            )

        if operation in PAYLOAD_REQUIRED_OPERATIONS and not isinstance(attrs.get('payload'), dict):
            raise serializers.ValidationError(
                {'payload': f'payload must be a JSON object for {operation}.'}
            )

        return attrs


class SyncPushBatchSerializer(serializers.Serializer):
    client_id = serializers.UUIDField(required=False, allow_null=True)
    mutations = serializers.ListField(
        child=SyncPushMutationSerializer(),
        allow_empty=False,
        min_length=1,
        max_length=MAX_PUSH_BATCH_SIZE,
    )

    def validate_mutations(self, value):
        seen = set()
        for item in value:
            cid = item['client_mutation_id']
            if cid in seen:
                raise serializers.ValidationError(
                    f'Duplicate client_mutation_id {cid} in batch.'
                )
            seen.add(cid)
        return value
