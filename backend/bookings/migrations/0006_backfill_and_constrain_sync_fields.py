import uuid
from django.db import migrations, models
from django.db.models import Q


def backfill_booking_sync_ids(apps, schema_editor):
    for model_name in ('Booking', 'Destination', 'Hotel', 'ItineraryStop'):
        Model = apps.get_model('bookings', model_name)
        rows = list(Model.objects.filter(sync_id__isnull=True))
        for row in rows:
            row.sync_id = uuid.uuid4()
        if rows:
            Model.objects.bulk_update(rows, ['sync_id'], batch_size=200)

        null_count = Model.objects.filter(sync_id__isnull=True).count()
        if null_count != 0:
            raise RuntimeError(f'{model_name} still has {null_count} NULL sync_id rows.')

        total = Model.objects.count()
        distinct = Model.objects.values('sync_id').distinct().count()
        if total != distinct:
            raise RuntimeError(f'{model_name} has duplicate sync_id values ({distinct} != {total}).')


class Migration(migrations.Migration):

    dependencies = [
        ('bookings', '0005_add_sync_fields'),
    ]

    operations = [
        migrations.RunPython(backfill_booking_sync_ids, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='booking',
            name='sync_id',
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
        ),
        migrations.AlterField(
            model_name='destination',
            name='sync_id',
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
        ),
        migrations.AlterField(
            model_name='hotel',
            name='sync_id',
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
        ),
        migrations.AlterField(
            model_name='itinerarystop',
            name='sync_id',
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
        ),
        migrations.AddConstraint(
            model_name='booking',
            constraint=models.CheckConstraint(
                condition=Q(version__gte=1),
                name='chk_booking_version_pos',
            ),
        ),
        migrations.AddConstraint(
            model_name='destination',
            constraint=models.CheckConstraint(
                condition=Q(version__gte=1),
                name='chk_destination_version_pos',
            ),
        ),
        migrations.AddConstraint(
            model_name='hotel',
            constraint=models.CheckConstraint(
                condition=Q(version__gte=1),
                name='chk_hotel_version_pos',
            ),
        ),
    ]
