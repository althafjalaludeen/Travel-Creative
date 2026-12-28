from django.contrib import admin
from .models import (
    OrganizationSyncState,
    SyncChange,
    SyncMutationLog,
    SyncSnapshotItem,
    SyncSnapshotSession,
)


class ReadOnlySyncAdminMixin:
    actions = None

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(OrganizationSyncState)
class OrganizationSyncStateAdmin(ReadOnlySyncAdminMixin, admin.ModelAdmin):
    list_display = ('organization', 'min_valid_cursor', 'latest_cursor', 'updated_at')


@admin.register(SyncChange)
class SyncChangeAdmin(ReadOnlySyncAdminMixin, admin.ModelAdmin):
    list_display = ('organization', 'cursor', 'entity_type', 'entity_sync_id', 'operation', 'version', 'created_at')
    list_filter = ('entity_type', 'operation', 'organization')


@admin.register(SyncMutationLog)
class SyncMutationLogAdmin(ReadOnlySyncAdminMixin, admin.ModelAdmin):
    list_display = ('organization', 'client_mutation_id', 'entity_type', 'result_status', 'http_status', 'created_at')
    list_filter = ('result_status', 'entity_type', 'organization')


@admin.register(SyncSnapshotSession)
class SyncSnapshotSessionAdmin(ReadOnlySyncAdminMixin, admin.ModelAdmin):
    list_display = ('id', 'organization', 'user', 'snapshot_cursor', 'total_items', 'expires_at', 'completed_at')


@admin.register(SyncSnapshotItem)
class SyncSnapshotItemAdmin(ReadOnlySyncAdminMixin, admin.ModelAdmin):
    list_display = ('session', 'seq', 'entity_type', 'entity_sync_id', 'entity_version')
