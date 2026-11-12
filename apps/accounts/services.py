import secrets
from datetime import timedelta

from django.conf import settings
from django.conf import settings as django_settings
from django.utils import timezone

from apps.accounts.models import Invite, PasswordResetToken
from apps.core.emails import send_html_mail

FRONTEND_URL = getattr(django_settings, "FRONTEND_URL", "http://localhost:4200")


def create_invite(user, invited_by, channel="both", temp_password=None):
    """Crée l'invitation et déclenche email + SMS selon le canal.

    `temp_password` n'est transmis qu'au responsable provisionné par
    SUPER_ADMIN_SOMA — il bascule l'email sur le template complet
    (identifiants, lien .exe, abonnement, étapes d'installation).
    """
    invite = Invite.objects.create(user=user, invited_by=invited_by, channel=channel)
    send_invite(invite, temp_password=temp_password)
    return invite


def _tenant_lang(tenant):
    """fr | en | bi selon language_section de l'établissement."""
    return {"anglophone": "en", "bilingue": "bi"}.get(
        getattr(tenant, "language_section", "francophone"), "fr"
    )


def send_invite(invite, temp_password=None):
    user = invite.user
    if invite.channel in ("email", "both"):
        tenant = user.tenant
        context = {
            "first_name": user.first_name,
            "role_label": user.get_role_display(),
            "tenant_name": str(tenant),
            "email": user.email,
            "invite_url": f"{FRONTEND_URL}/accept-invite?token={invite.token}",
            "installer_url": getattr(settings, "SOMA_INSTALLER_URL", ""),
            "installer_version": getattr(settings, "SOMA_INSTALLER_VERSION", ""),
            # Langue du tenant : francophone → fr, anglophone → en, bilingue → bi
            "lang": _tenant_lang(tenant),
        }
        template = "invite"
        if temp_password:
            template = "responsible_invite"
            context.update(
                temp_password=temp_password,
                plan=tenant.get_plan_display() if tenant else "",
                subscription_ends_at=tenant.subscription_ends_at if tenant else None,
            )
        subjects = {
            "fr": f"SOMA — Accès à {tenant}",
            "en": f"SOMA — Access to {tenant}",
            "bi": f"SOMA — Accès à {tenant} / Access to {tenant}",
        }
        send_html_mail(
            subject=subjects[context["lang"]],
            template=template,
            context=context,
            recipient_list=[user.email],
        )
    if invite.channel in ("sms", "both") and user.phone:
        # La passerelle SMS abstraite arrive avec apps.messaging.
        from apps.messaging.services import dispatch_sms

        dispatch_sms(
            to=user.phone,
            template="invite",
            params={"tenant": str(user.tenant), "token": invite.token},
            tenant_id=str(user.tenant_id),
        )


def create_password_reset(user, channel="email"):
    """Lien email 15 min ou OTP SMS 6 chiffres 10 min."""
    minutes = (
        settings.SOMA["PASSWORD_RESET_OTP_TTL_MINUTES"]
        if channel == "sms"
        else settings.SOMA["PASSWORD_RESET_LINK_TTL_MINUTES"]
    )
    reset = PasswordResetToken.objects.create(
        user=user,
        token=secrets.token_urlsafe(32),
        otp=f"{secrets.randbelow(10**6):06d}" if channel == "sms" else "",
        channel=channel,
        expires_at=timezone.now() + timedelta(minutes=minutes),
    )
    if channel == "email":
        lang = _tenant_lang(user.tenant)
        subjects = {
            "fr": "SOMA — Réinitialisation du mot de passe",
            "en": "SOMA — Password reset",
            "bi": "SOMA — Réinitialisation du mot de passe / Password reset",
        }
        send_html_mail(
            subject=subjects[lang],
            template="password_reset",
            context={
                "first_name": user.first_name,
                "tenant_name": str(user.tenant) if user.tenant_id else "SOMA",
                "reset_url": f"{FRONTEND_URL}/reset-password?token={reset.token}",
                "lang": lang,
            },
            recipient_list=[user.email],
        )
    elif user.phone:
        from apps.messaging.services import dispatch_sms

        dispatch_sms(
            to=user.phone,
            template="password_reset_otp",
            params={"otp": reset.otp},
            tenant_id=str(user.tenant_id),
        )
    return reset
