import secrets
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from apps.accounts.models import Invite, PasswordResetToken


def create_invite(user, invited_by, channel="both"):
    """Crée l'invitation et déclenche email + SMS selon le canal."""
    invite = Invite.objects.create(user=user, invited_by=invited_by, channel=channel)
    send_invite(invite)
    return invite


def send_invite(invite):
    user = invite.user
    if invite.channel in ("email", "both"):
        send_mail(
            subject=f"SOMA — Accès à {user.tenant}",
            message=(
                f"Bonjour {user.first_name},\n\n"
                f"Votre compte {user.get_role_display()} a été créé.\n"
                f"Lien d'activation (72 h) : /accept-invite?token={invite.token}\n"
            ),
            from_email=None,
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
        send_mail(
            subject="SOMA — Réinitialisation du mot de passe",
            message=f"Lien à usage unique (15 min) : /reset-password?token={reset.token}",
            from_email=None,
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
