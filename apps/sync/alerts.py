"""Alertes « poste non synchronisé » — protection contre la perte de données.

Un poste desktop qui ne se connecte plus accumule des saisies locales
non sauvegardées : crash ou vol du PC = perte. Ce service, exécuté
quotidiennement (même cron que les rappels d'abonnement), alerte par
email + SMS le propriétaire du poste, puis les responsables si le
retard s'aggrave.

Langue selon `tenant.language_section` — FR / EN / bilingue.
"""

import logging

from django.conf import settings
from django.utils import timezone

from apps.accounts.models import Device, User
from apps.core.emails import send_html_mail
from apps.core.permissions import RESPONSIBLE_ROLES
from apps.sync.models import DeviceSyncAlert

logger = logging.getLogger(__name__)

# Jours d'inactivité déclenchant une alerte ; au-delà du dernier seuil,
# une alerte quotidienne (fenêtre hors-ligne proche de l'expiration).
SYNC_ALERT_THRESHOLDS = (5, 10, 15, 20)

SMS_TEMPLATES = {
    "fr": "SOMA : le poste « {device} » n'a pas synchronisé depuis {days} j. Connectez-le à Internet pour sauvegarder les données.",
    "en": "SOMA: device '{device}' has not synced for {days} day(s). Connect it to the Internet to back up data.",
}


def _lang(tenant):
    return {"anglophone": "en", "bilingue": "bi"}.get(tenant.language_section, "fr")


def _last_contact(device):
    """Dernier contact du poste : push/pull ou enregistrement."""
    state = device.devicesyncstate_set.first()
    dates = [
        d
        for d in (
            device.last_seen_at,
            getattr(state, "last_push_at", None),
            getattr(state, "last_pull_at", None),
        )
        if d
    ]
    return max(dates) if dates else device.created_at


def sync_alert_level(days_stale):
    """Niveau d'alerte pour l'API (/license/status) et l'app."""
    limit = settings.SOMA["OFFLINE_MAX_DAYS"]
    if days_stale >= limit - 3:
        return "critical"
    if days_stale >= 10:
        return "urgent"
    if days_stale >= SYNC_ALERT_THRESHOLDS[0]:
        return "reminder"
    return "ok"


def device_sync_state(device, now=None):
    """État de sync d'un poste pour l'API : lastSyncAt, jours, niveau."""
    now = now or timezone.now()
    last = _last_contact(device)
    days = (now - last).days if last else 0
    return {
        "lastSyncAt": last.isoformat() if last else None,
        "daysSinceSync": days,
        "syncAlert": sync_alert_level(days),
    }


def send_stale_sync_alerts(now=None, stdout=None):
    """Alerte les postes dont la dernière sync dépasse un seuil. Idempotent."""
    from apps.messaging.services import dispatch_sms

    now = now or timezone.now()
    sent = 0
    devices = Device.objects.select_related("user__tenant").filter(revoked_at__isnull=True)
    for device in devices:
        last = _last_contact(device)
        days_stale = (now - last).days
        if days_stale < SYNC_ALERT_THRESHOLDS[0]:
            continue

        level = sync_alert_level(days_stale)
        threshold = max((t for t in SYNC_ALERT_THRESHOLDS if days_stale >= t), default=None)
        if threshold is None:
            continue
        # Zone critique : alerte quotidienne ; sinon une alerte par seuil.
        alert_key = (
            f"critical-{now.date().isoformat()}"
            if level == "critical"
            else str(threshold)
        )
        if DeviceSyncAlert.objects.filter(
            device=device, alert_key=alert_key, last_seen_ref=last
        ).exists():
            continue

        tenant = device.user.tenant
        lang = _lang(tenant)
        owner = device.user

        # Destinataires : le propriétaire du poste ; les responsables
        # rejoignent la boucle à partir du niveau « urgent ».
        recipients = {owner}
        if level in ("urgent", "critical"):
            recipients |= set(
                User.objects.filter(
                    tenant=tenant, role__in=RESPONSIBLE_ROLES, is_active=True
                ).exclude(status="suspended")
            )
        emails = [u.email for u in recipients if u.email]
        phones = [u.phone for u in recipients if u.phone]

        ctx = {
            "tenant_name": str(tenant),
            "device_name": device.device_name,
            "user_name": owner.get_full_name() or owner.email,
            "days_stale": days_stale,
            "last_seen": last,
            "lang": lang,
            "level": level,
            "offline_max": settings.SOMA["OFFLINE_MAX_DAYS"],
        }
        if emails:
            subjects = {
                "fr": f"SOMA — poste non synchronisé depuis {days_stale} j.",
                "en": f"SOMA — device not synced for {days_stale} day(s).",
                "bi": f"SOMA — poste non synchronisé {days_stale} j / not synced {days_stale} day(s).",
            }
            if not send_html_mail(
                subject=subjects[lang],
                template="sync_reminder",
                context=ctx,
                recipient_list=emails,
            ):
                logger.warning("Alerte sync email échouée -> %s", device.device_name)
        for phone in phones:
            dispatch_sms(
                to=phone,
                template=SMS_TEMPLATES["en" if lang == "en" else "fr"],
                params={
                    "device": device.device_name,
                    "days": days_stale,
                },
                tenant_id=str(tenant.pk),
            )

        DeviceSyncAlert.objects.create(
            tenant=tenant,
            device=device,
            alert_key=alert_key,
            last_seen_ref=last,
        )
        sent += 1
        if stdout:
            stdout.write(
                f"  {tenant.name} / {device.device_name}: {days_stale} j sans sync ({level}) -> {len(emails)} email(s), {len(phones)} SMS"
            )
    return sent
