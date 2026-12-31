from django.core.management.base import BaseCommand

from rates.cron import refresh_and_send_monthly_notice
from rates.services.monthly_notice import build_monthly_notice


class Command(BaseCommand):
    help = "Refresh rates and send this month's payment estimate to Telegram."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Print the message using the stored rates. Sends nothing to Telegram.",
        )

    def handle(self, *args, **options):
        if options["dry_run"]:
            self.stdout.write(build_monthly_notice())
            return
        refresh_and_send_monthly_notice()
