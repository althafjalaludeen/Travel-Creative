import uuid
from django.conf import settings
from django.db import models
from django.db.models import F, Q


class OrganizationSyncState(models.Model):
    """Per-organization monotonic cursor state and retention watermark."""

    organization = models.OneToOneField(
        'organizations.Organization',
        on_delete=models.CASCADE,
        related_name='sync_state',
    )
    latest_cursor = models.BigIntegerField(default=0)
    min_valid_cursor = models.BigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(min_valid_cursor__gte=0) & Q(latest_cursor__gte=F('min_valid_cursor')),
                name='chk_org_sync_state_cursor_range',
            )
        ]

    def __str__(self):
        return f'SyncState({self.organization_id}: {self.min_valid_cursor}..{self.latest_cursor})'


class SyncChange(models.Model):
    """Commit-ordered, organization-scoped synchronization change feed."""

    class EntityType(models.TextChoices):
        BOOKING = 'BOOKING', 'Booking'
        DESTINATION = 'DESTINATION', 'Destination'
        HOTEL = 'HOTEL', 'Hotel'
        REMINDER = 'REMINDER', 'Reminder'

    class Operation(models.TextChoices):
        UPSERT = 'UPSERT', 'Upsert'
        DELETE = 'DELETE', 'Delete'

    organization = models.ForeignKey(
        'organizations.Organization',
        on_delete=models.CASCADE,
        related_name='sync_changes',
    )
    cursor = models.BigIntegerField()
    entity_type = models.CharField(max_length=24, choices=EntityType.choices)
    entity_sync_id = models.UUIDField()
    operation = models.CharField(max_length=12, choices=Operation.choices)
    version = models.PositiveIntegerField(default=1)
    payload = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['cursor']
        constraints = [
            models.UniqueConstraint(
                fields=['organization', 'cursor'],
                name='uniq_sync_change_org_cursor',
            ),
            models.CheckConstraint(
                condition=Q(cursor__gte=1),
                name='chk_sync_change_cursor_pos',
            ),
            models.CheckConstraint(
                condition=Q(version__gte=1),
                name='chk_sync_change_version_pos',
            ),
            models.CheckConstraint(
                condition=Q(entity_type__in=['BOOKING', 'DESTINATION', 'HOTEL', 'REMINDER']),
                name='chk_sync_change_entity_type',
            ),
            models.CheckConstraint(
                condition=Q(operation__in=['UPSERT', 'DELETE']),
                name='chk_sync_change_operation',
            ),
            models.CheckConstraint(
                condition=(
                    Q(operation='UPSERT', payload__isnull=False)
                    | Q(operation='DELETE', payload__isnull=True)
                ),
                name='chk_sync_change_upsert_payload',
            ),
        ]
        indexes = [
            models.Index(fields=['organization', 'cursor'], name='sync_chg_org_cursor_idx'),
            models.Index(
                fields=['organization', 'entity_type', 'entity_sync_id'],
                name='sync_chg_org_entity_idx',
            ),
            models.Index(fields=['organization', 'created_at'], name='sync_chg_org_created_idx'),
        ]

    def __str__(self):
        return f'SyncChange({self.organization_id}#{self.cursor} {self.entity_type} {self.operation})'


class SyncMutationLog(models.Model):
    """Idempotency receipt for pushed client mutations."""

    class ResultStatus(models.TextChoices):
        APPLIED = 'APPLIED', 'Applied'
        CONFLICT = 'CONFLICT', 'Conflict'
        VALIDATION_ERROR = 'VALIDATION_ERROR', 'Validation Error'
        FORBIDDEN = 'FORBIDDEN', 'Forbidden'

    organization = models.ForeignKey(
        'organizations.Organization',
        on_delete=models.CASCADE,
        related_name='sync_mutations',
    )
    client_mutation_id = models.UUIDField()
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sync_mutations',
    )
    entity_type = models.CharField(max_length=24, choices=SyncChange.EntityType.choices)
    entity_sync_id = models.UUIDField()
    request_hash = models.CharField(max_length=64)
    result_status = models.CharField(max_length=24, choices=ResultStatus.choices)
    http_status = models.PositiveSmallIntegerField(default=200)
    response_payload = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['organization', 'client_mutation_id'],
                name='uniq_sync_mutation_org_client_id',
            ),
        ]
        indexes = [
            models.Index(fields=['organization', 'created_at'], name='sync_mut_org_created_idx'),
        ]

    def __str__(self):
        return f'SyncMutation({self.organization_id}:{self.client_mutation_id} {self.result_status})'


class SyncSnapshotSession(models.Model):
    """Materialized initial-sync snapshot session bound to an organization and user."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        'organizations.Organization',
        on_delete=models.CASCADE,
        related_name='sync_snapshot_sessions',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='sync_snapshot_sessions',
    )
    snapshot_cursor = models.BigIntegerField(default=0)
    total_items = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=['organization', 'user'], name='sync_snap_org_user_idx'),
        ]

    def __str__(self):
        return f'SnapshotSession({self.id}, cursor={self.snapshot_cursor})'


class SyncSnapshotItem(models.Model):
    """Frozen serialized record belonging to a materialized SyncSnapshotSession."""

    session = models.ForeignKey(
        SyncSnapshotSession,
        on_delete=models.CASCADE,
        related_name='items',
    )
    seq = models.PositiveIntegerField()
    entity_type = models.CharField(max_length=24, choices=SyncChange.EntityType.choices)
    entity_sync_id = models.UUIDField()
    entity_version = models.PositiveIntegerField(default=1)
    payload = models.JSONField()

    class Meta:
        ordering = ['seq']
        constraints = [
            models.UniqueConstraint(
                fields=['session', 'seq'],
                name='uniq_sync_snapshot_session_seq',
            ),
            models.CheckConstraint(
                condition=Q(seq__gte=1),
                name='chk_sync_snapshot_seq_pos',
            ),
            models.CheckConstraint(
                condition=Q(entity_version__gte=1),
                name='chk_sync_snapshot_ver_pos',
            ),
        ]

    def __str__(self):
        return f'SnapshotItem({self.session_id}#{self.seq} {self.entity_type})'
