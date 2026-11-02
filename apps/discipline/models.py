from django.db import models

from apps.core.models import TenantScopedModel


class SanctionType(models.TextChoices):
    AVERTISSEMENT = "Avertissement"
    BLAME = "Blâme"
    RETENUE = "Retenue 2h"
    EXCLUSION = "Exclusion 3 jours"
    CONSEIL = "Conseil de discipline"


class SanctionStatus(models.TextChoices):
    APPLIQUE = "Appliqué"
    EN_ATTENTE = "En attente"
    LEVE = "Levé"


class DisciplineSanction(TenantScopedModel):
    """Sanction disciplinaire — déduit des points de la note de conduite."""

    student = models.ForeignKey(
        "students.Student", on_delete=models.CASCADE, related_name="sanctions"
    )
    date = models.DateField()
    motif = models.CharField(max_length=300)
    sanction_type = models.CharField(max_length=30, choices=SanctionType.choices)
    status = models.CharField(
        max_length=15,
        choices=SanctionStatus.choices,
        default=SanctionStatus.EN_ATTENTE,
    )
    issued_by = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True)
    points_deducted = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["-date", "-created_at"]
