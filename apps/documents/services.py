"""Génération PDF — WeasyPrint (HTML → PDF officiel MINESEC).

L'import est paresseux : sur Windows dev sans GTK3 installé, l'app tourne
quand même (les endpoints PDF lèveront une 503 explicite). En prod (Linux),
installer : `apt-get install weasyprint` suffit — wheels fournies.
"""

import logging
from io import BytesIO

from django.http import HttpResponse
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)


class PdfUnavailableError(RuntimeError):
    pass


def render_pdf(template_name, context, filename="document.pdf"):
    """Rend un template HTML en PDF → HttpResponse application/pdf."""
    try:
        from weasyprint import HTML
    except (ImportError, OSError) as exc:
        logger.error("WeasyPrint indisponible : %s", exc)
        raise PdfUnavailableError(
            "Génération PDF indisponible sur ce serveur (dépendance système)."
        ) from exc

    html = render_to_string(template_name, context)
    buffer = BytesIO()
    HTML(string=html).write_pdf(buffer)
    buffer.seek(0)

    response = HttpResponse(buffer.read(), content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="{filename}"'
    return response
