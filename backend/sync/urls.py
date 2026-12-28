from django.urls import path
from .views import (
    SyncPullView,
    SyncPushView,
    SyncSnapshotCreateView,
    SyncSnapshotPageView,
    SyncStatusView,
)

urlpatterns = [
    path('status/', SyncStatusView.as_view(), name='sync-status'),
    path('snapshots/', SyncSnapshotCreateView.as_view(), name='sync-snapshot-create'),
    path('snapshots/<str:snapshot_id>/', SyncSnapshotPageView.as_view(), name='sync-snapshot-page'),
    path('pull/', SyncPullView.as_view(), name='sync-pull'),
    path('push/', SyncPushView.as_view(), name='sync-push'),
]
