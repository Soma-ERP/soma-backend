from django.db import models

from apps.core.models import TenantScopedModel


class NotificationType(models.TextChoices):
    URGENT = "urgent", "Urgent"
    WARNING = "warning", "Avertissement"
    INFO = "info", "Info"


class Notification(TenantScopedModel):
    """Alerte interne destinée à un utilisateur — avec action typée."""

    user = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="notifications"
    )
    type = models.CharField(max_length=10, choices=NotificationType.choices)
    title = models.CharField(max_length=200)
    description = models.CharField(max_length=500, blank=True)
    read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    # Action typée — renvoie vers l'écran concerné côté client
    action_text = models.CharField(max_length=100, blank=True)
    action = models.JSONField(
        default=dict,
        blank=True,
        help_text='ex. {"screen": "teachers", "filter": "late_evaluations"}',
    )

    class Meta:
        ordering = ["-created_at"]
