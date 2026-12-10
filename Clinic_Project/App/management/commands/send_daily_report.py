import datetime

from django.core.management.base import BaseCommand

from App.email_reports import send_daily_report


class Command(BaseCommand):
    help = "Email the daily clinic report. Run this once a day from Windows Task Scheduler."

    def add_arguments(self, parser):
        parser.add_argument(
            '--date',
            help="Report for this date instead of today, format YYYY-MM-DD. "
                 "Useful for testing or resending a missed report.",
        )

    def handle(self, *args, **options):
        for_date = None

        if options.get('date'):
            for_date = datetime.datetime.strptime(options['date'], '%Y-%m-%d').date()

        send_daily_report(for_date=for_date)

        self.stdout.write(self.style.SUCCESS(
            f"Daily report sent for {for_date or 'today'}."
        ))