import secrets
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from django.conf import settings as django_settings

from apps.accounts.models import Invite, PasswordResetToken
from apps.core.emails import send_html_mail

FRONTEND_URL = getattr(django_settings, "FRONTEND_URL", "http://localhost:4200")


def create_invite(user, invited_by, channel="both"):
    """Crée l'invitation et déclenche email + SMS selon le canal."""
    invite = Invite.objects.create(user=user, invited_by=invited_by, channel=channel)
    send_invite(invite)
    return invite


def send_invite(invite):
    user = invite.user
    if invite.channel in ("email", "both"):
        send_html_mail(
            subject=f"SOMA — Accès à {user.tenant}",
            template="invite",
            context={
                "first_name": user.first_name,
                "role_label": user.get_role_display(),
                "tenant_name": str(user.tenant),
                "invite_url": f"{FRONTEND_URL}/accept-invite?token={invite.token}",
            },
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
        send_html_mail(
            subject="SOMA — Réinitialisation du mot de passe",
            template="password_reset",
            context={
                "first_name": user.first_name,
                "tenant_name": str(user.tenant) if user.tenant_id else "SOMA",
                "reset_url": f"{FRONTEND_URL}/reset-password?token={reset.token}",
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
