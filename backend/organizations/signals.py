from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import Organization


@receiver(post_save, sender=Organization, dispatch_uid='init_org_sync_state')
def initialize_organization_sync_state(sender, instance, created, **kwargs):
    """Automatically initialize OrganizationSyncState when an Organization is saved."""
    if created:
        from sync.services import ensure_org_sync_state
        ensure_org_sync_state(instance)
