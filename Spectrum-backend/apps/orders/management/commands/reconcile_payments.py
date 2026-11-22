from django.core.management.base import BaseCommand

from apps.orders.reconcile import enabled, reconcile_recent


class Command(BaseCommand):
    help = ("Asks Razorpay about every unpaid photo order and ID card request from the last N days, and marks "
            "paid the ones it took money for. The worker does this by itself for the last two days.")

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=30)

    def handle(self, *args, days, **options):
        if not enabled():
            self.stderr.write("Razorpay isn't configured (or payments are in test mode): nothing to check.")
            return
        fixed = reconcile_recent(hours=days * 24, limit=None)
        self.stdout.write(f"{fixed} paid on Razorpay and now marked paid.")
