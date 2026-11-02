from django.db import models

from apps.core.models import TenantScopedModel


class SmsMessage(TenantScopedModel):
    """Journal des SMS sortants — statuts de livraison exigés par le contrat."""

    # Nullable : certains SMS sont envoyés hors contexte tenant (tâches Celery,
    # comptes plateforme). On conserve la FK pour l'audit par établissement.
    tenant = models.ForeignKey(
        "tenants.Tenant",
        on_delete=models.CASCADE,
        related_name="%(class)s_set",
        null=True,
        blank=True,
    )

    class Status(models.TextChoices):
        QUEUED = "queued", "En file"
        SENT = "sent", "Envoyé"
        DELIVERED = "delivered", "Distribué"
        FAILED = "failed", "Échoué"

    to = models.CharField(max_length=20)
    template = models.CharField(max_length=60)
    params = models.JSONField(default=dict, blank=True)
    body = models.TextField(blank=True)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.QUEUED)
    provider_ref = models.CharField(max_length=120, blank=True)
    error = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
