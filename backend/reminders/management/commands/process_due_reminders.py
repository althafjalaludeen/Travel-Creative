from django.core.management.base import BaseCommand
from reminders.delivery import dispatch_due_reminders


class Command(BaseCommand):
    help = 'Process due TravelCreative reminders and deliver In-App, Email, and Push notifications.'

    def handle(self, *args, **options):
        result = dispatch_due_reminders()
        self.stdout.write(
            self.style.SUCCESS(
                f"Processed {result['processed_reminders']} reminder(s); "
                f"sent={result['deliveries_sent']}, failed={result['deliveries_failed']}."
            )
        )
