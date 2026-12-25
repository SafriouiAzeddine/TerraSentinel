"""Management command to seed specialized badges and recompute reputation."""

from django.core.management.base import BaseCommand

from apps.community_alerts.reputation import backfill_all_reputation


class Command(BaseCommand):
    help = "Idempotently seed specialized badges and recompute XP/reputation for all existing reports and users."

    def handle(self, *args, **options):
        stats = backfill_all_reputation()
        self.stdout.write(
            self.style.SUCCESS(
                f"Reputation sync complete: {stats['reports']} report(s), {stats['users']} user(s) processed."
            )
        )
