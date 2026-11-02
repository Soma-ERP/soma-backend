import logging

from celery import shared_task
from django.utils import timezone

from apps.messaging.models import SmsMessage
from apps.messaging.providers import get_provider

logger = logging.getLogger(__name__)

# Templates FR/EN — le corps est rendu côté serveur.
TEMPLATES = {
    "invite": "SOMA: bienvenue chez {tenant}. Activez votre compte : {token}",
    "password_reset_otp": "SOMA: votre code de réinitialisation est {otp} (10 min).",
    "absence_alert": "SOMA: {student} absent(e) le {date} — {class_name}.",
    "payment_reminder": "SOMA: rappel scolarité {student} — solde {amount} FCFA.",
}


def render(template, params):
    return TEMPLATES.get(template, template).format(**params)


def dispatch_sms(to, template, params=None, tenant_id=None):
    """Enfile un SMS sans jamais bloquer le flux métier.

    Un broker indisponible (Redis down, réseau coupé) ne doit pas faire échouer
    l'opération métier (création de compte, appel, paiement…).
    """
    try:
        send_sms.delay_on_commit(
            to=to, template=template, params=params or {}, tenant_id=tenant_id
        )
    except Exception as exc:
        logger.error("SMS dispatch failed to %s (%s): %s", to, template, exc)


@shared_task(bind=True, max_retries=3)
def send_sms(self, to, template, params=None, tenant_id=None):
    """Dans une tâche Celery il n'y a pas de contexte tenant — il faut le passer."""
    params = params or {}
    body = render(template, params)
    msg = SmsMessage.objects.create(
        to=to, template=template, params=params, body=body, tenant_id=tenant_id
    )
    try:
        msg.provider_ref = get_provider().send(to, body)
        msg.status = SmsMessage.Status.SENT
        msg.sent_at = timezone.now()
    except Exception as exc:
        msg.status = SmsMessage.Status.FAILED
        msg.error = str(exc)
        msg.save(update_fields=["status", "error"])
        raise self.retry(exc=exc, countdown=60 * (2**self.request.retries)) from exc
    msg.save(update_fields=["provider_ref", "status", "sent_at"])
    return msg.provider_ref
