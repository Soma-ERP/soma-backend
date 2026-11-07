"""Envoi d'emails HTML — templates Django dans templates/emails/,
mise en page partagée (emails/base.html), fallback texte brut automatique."""

import logging

from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags

logger = logging.getLogger(__name__)


def send_html_mail(
    subject: str,
    template: str,
    context: dict,
    recipient_list: list[str],
    from_email: str | None = None,
) -> bool:
    """Rend `emails/{template}.html` et l'envoie en multipart (texte + HTML).

    Retourne True si envoyé ; logue l'erreur sinon (jamais d'exception).
    """
    context = {**context, "subject": subject}
    try:
        html_body = render_to_string(f"emails/{template}.html", context)
        text_body = strip_tags(html_body)
        email = EmailMultiAlternatives(
            subject=subject,
            body=text_body,
            from_email=from_email,
            to=recipient_list,
        )
        email.attach_alternative(html_body, "text/html")
        email.send(fail_silently=False)
        return True
    except Exception:
        logger.exception("Échec envoi email %s → %s", subject, recipient_list)
        return False
