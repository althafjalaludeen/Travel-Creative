import uuid
from django.db import migrations, models
from django.db.models import Q


def backfill_reminder_sync_ids(apps, schema_editor):
    Reminder = apps.get_model('reminders', 'Reminder')
    rows = list(Reminder.objects.filter(sync_id__isnull=True))
    for row in rows:
        row.sync_id = uuid.uuid4()
    if rows:
        Reminder.objects.bulk_update(rows, ['sync_id'], batch_size=200)

    null_count = Reminder.objects.filter(sync_id__isnull=True).count()
    if null_count != 0:
        raise RuntimeError(f'Reminder still has {null_count} NULL sync_id rows.')

    total = Reminder.objects.count()
    distinct = Reminder.objects.values('sync_id').distinct().count()
    if total != distinct:
        raise RuntimeError(f'Reminder has duplicate sync_id values ({distinct} != {total}).')


class Migration(migrations.Migration):

    dependencies = [
        ('reminders', '0002_add_sync_and_delivery_claim_fields'),
    ]

    operations = [
        migrations.RunPython(backfill_reminder_sync_ids, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='reminder',
            name='sync_id',
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
        ),
        migrations.AddConstraint(
            model_name='reminder',
            constraint=models.CheckConstraint(
                condition=Q(version__gte=1),
                name='chk_reminder_version_pos',
            ),
        ),
    ]
