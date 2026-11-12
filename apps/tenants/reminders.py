"""Rappels d'échéance d'abonnement — email + SMS aux responsables.

Conçu pour être exécuté quotidiennement (cron / tâche planifiée
PythonAnywhere) : `python manage.py send_subscription_reminders`.

Langue : selon `tenant.language_section` —
  francophone → français, anglophone → anglais, bilingue → les deux.
"""

import logging

from django.utils import timezone

from apps.accounts.models import User
from apps.core.emails import send_html_mail
from apps.core.permissions import RESPONSIBLE_ROLES
from apps.tenants.models import SubscriptionReminder, Tenant

logger = logging.getLogger(__name__)

REMINDER_THRESHOLDS = (30, 14, 7, 3, 1)

SMS_TEMPLATES = {
    "fr": "SOMA : l'abonnement de {tenant} expire dans {days} j ({ends_at}). Contactez SOMA pour renouveler.",
    "en": "SOMA: {tenant} subscription expires in {days} day(s) ({ends_at}). Contact SOMA to renew.",
}


def _lang(tenant):
    return {"anglophone": "en", "bilingue": "bi"}.get(tenant.language_section, "fr")


def _responsible_emails_phones(tenant):
    users = User.objects.filter(
        tenant=tenant, role__in=RESPONSIBLE_ROLES, is_active=True
    ).exclude(status="suspended")
    emails = [u.email for u in users if u.email]
    phones = [u.phone for u in users if u.phone]
    return emails, phones


def send_subscription_reminders(now=None, stdout=None):
    """Envoie les rappels pour chaque seuil atteint. Retourne le nb envoyés."""
    from apps.messaging.services import dispatch_sms

    now = now or timezone.now()
    sent = 0
    candidates = Tenant.objects.filter(
        subscription_ends_at__isnull=False, is_active=True
    ) | Tenant.objects.filter(
        subscription_ends_at__isnull=True,
        trial_ends_at__isnull=False,
        is_active=True,
        subscription_status="trial",
    )
    for tenant in candidates.distinct():
        ends_at = tenant.subscription_ends_at or tenant.trial_ends_at
        days_left = (ends_at.date() - now.date()).days
        if days_left < 0 or days_left > max(REMINDER_THRESHOLDS):
            continue  # hors fenêtre de rappel
        # Seuil le plus proche de l'échéance (le plus pertinent maintenant)
        threshold = min(t for t in REMINDER_THRESHOLDS if days_left <= t)
        already = set(
            SubscriptionReminder.objects.filter(
                tenant=tenant, ends_at=ends_at
            ).values_list("threshold_days", flat=True)
        )
        if threshold in already:
            continue  # déjà rappelé pour cette échéance

        emails, phones = _responsible_emails_phones(tenant)
        lang = _lang(tenant)
        is_trial = tenant.subscription_status == "trial"
        ctx = {
            "tenant_name": str(tenant),
            "days_left": days_left,
            "threshold": threshold,
            "ends_at": ends_at,
            "lang": lang,
            "is_trial": is_trial,
        }
        if emails:
            label = "Essai" if is_trial else "Abonnement"
            subjects = {
                "fr": f"SOMA — {label} : expiration dans {days_left} j.",
                "en": f"SOMA — Subscription expires in {days_left} day(s).",
                "bi": f"SOMA — Expiration dans {days_left} j. / Expires in {days_left} day(s).",
            }
            ok = send_html_mail(
                subject=subjects[lang],
                template="subscription_reminder",
                context=ctx,
                recipient_list=emails,
            )
            if not ok:
                logger.warning("Rappel email échoué → %s", tenant)
        for phone in phones:
            dispatch_sms(
                to=phone,
                template=SMS_TEMPLATES["en" if lang == "en" else "fr"],
                params={
                    "tenant": str(tenant),
                    "days": days_left,
                    "ends_at": ends_at.date().isoformat(),
                },
                tenant_id=str(tenant.pk),
            )
        # Le seuil envoyé couvre aussi les seuils plus larges non passés
        # (ex. cron lancé tard : J-7 envoyé à J-5 → J-30/J-14 obsolètes).
        SubscriptionReminder.objects.bulk_create(
            [
                SubscriptionReminder(
                    tenant=tenant,
                    threshold_days=t,
                    ends_at=ends_at,
                    sent_to=",".join(emails or phones)[:200],
                )
                for t in REMINDER_THRESHOLDS
                if t >= threshold
            ],
            ignore_conflicts=True,
        )
        sent += 1
        if stdout:
            stdout.write(
                f"  {tenant.name}: J-{threshold} ({days_left} j restants) -> {len(emails)} email(s), {len(phones)} SMS"
            )
    return sent
