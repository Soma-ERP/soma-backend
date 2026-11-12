from django.core.management.base import BaseCommand

from apps.sync.alerts import send_stale_sync_alerts
from apps.tenants.reminders import send_subscription_reminders


class Command(BaseCommand):
    help = (
        "Rappels quotidiens SOMA : échéance d'abonnement (J-30/14/7/3/1) "
        "+ postes non synchronisés (email + SMS aux responsables/propriétaires)."
    )

    def handle(self, *args, **options):
        sent = send_subscription_reminders(stdout=self.stdout)
        self.stdout.write(self.style.SUCCESS(f"{sent} rappel(s) abonnement envoyé(s)."))
        alerts = send_stale_sync_alerts(stdout=self.stdout)
        self.stdout.write(self.style.SUCCESS(f"{alerts} alerte(s) sync envoyée(s)."))
