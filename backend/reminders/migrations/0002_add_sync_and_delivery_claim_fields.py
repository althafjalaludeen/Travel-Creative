from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):

    dependencies = [
        ('reminders', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='reminder',
            name='sync_id',
            field=models.UUIDField(blank=True, editable=False, null=True),
        ),
        migrations.AddField(
            model_name='reminder',
            name='version',
            field=models.PositiveIntegerField(default=1),
        ),
        migrations.AddField(
            model_name='notificationdelivery',
            name='claim_token',
            field=models.UUIDField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='notificationdelivery',
            name='claimed_at',
            field=models.DateTimeField(blank=True, db_index=True, null=True),
        ),
        migrations.AlterField(
            model_name='notificationdelivery',
            name='status',
            field=models.CharField(
                choices=[
                    ('PENDING', 'Pending'),
                    ('PROCESSING', 'Processing'),
                    ('SENT', 'Sent'),
                    ('FAILED', 'Failed'),
                ],
                default='PENDING',
                max_length=16,
            ),
        ),
        migrations.AddIndex(
            model_name='notificationdelivery',
            index=models.Index(
                fields=['status', 'next_retry_at'],
                name='rem_deliv_status_retry_idx',
            ),
        ),
        migrations.AddConstraint(
            model_name='notificationdelivery',
            constraint=models.CheckConstraint(
                condition=(
                    Q(status='PROCESSING', claimed_at__isnull=False, claim_token__isnull=False)
                    | (~Q(status='PROCESSING') & Q(claimed_at__isnull=True, claim_token__isnull=True))
                ),
                name='chk_delivery_processing_claim',
            ),
        ),
    ]
