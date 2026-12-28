from django.db import migrations


def backfill_org_sync_states(apps, schema_editor):
    Organization = apps.get_model('organizations', 'Organization')
    OrganizationSyncState = apps.get_model('sync', 'OrganizationSyncState')

    for org in Organization.objects.all():
        OrganizationSyncState.objects.get_or_create(
            organization_id=org.id,
            defaults={'latest_cursor': 0, 'min_valid_cursor': 0},
        )


def reverse_org_sync_states(apps, schema_editor):
    OrganizationSyncState = apps.get_model('sync', 'OrganizationSyncState')
    OrganizationSyncState.objects.filter(latest_cursor=0, min_valid_cursor=0).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('sync', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(backfill_org_sync_states, reverse_org_sync_states),
    ]
