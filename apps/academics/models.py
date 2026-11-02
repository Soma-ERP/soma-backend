from django.db import models

from apps.core.models import TenantScopedModel


class YearStatus(models.TextChoices):
    DRAFT = "draft", "Future"
    ACTIVE = "active", "En cours"
    CLOSED = "closed", "Clôturée"


class AcademicYear(TenantScopedModel):
    """Année académique — jamais supprimée, les archives restent consultables."""

    name = models.CharField(max_length=20)  # ex. "2025-2026"
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=10, choices=YearStatus.choices, default=YearStatus.DRAFT)
    is_current = models.BooleanField(default=False)
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        ordering = ["-start_date"]
        constraints = [
            models.UniqueConstraint(fields=["tenant", "name"], name="uniq_tenant_year_name")
        ]

    def __str__(self):
        return self.name


class PromotionStatus(models.TextChoices):
    PROMOTED = "promoted", "Admis"
    REPEAT = "repeat", "Redoublant"
    GRADUATED = "graduated", "Diplômé"
    TRANSFERRED = "transferred", "Sortant/Transfert"


class Promotion(TenantScopedModel):
    """Promotion d'une année vers la suivante — auditée, jamais destructive."""

    source_year = models.ForeignKey(
        AcademicYear, on_delete=models.CASCADE, related_name="promotions_from"
    )
    target_year = models.ForeignKey(
        AcademicYear,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="promotions_to",
    )
    status = models.CharField(
        max_length=10,
        choices=[("draft", "Brouillon"), ("published", "Publiée")],
        default="draft",
    )
    published_at = models.DateTimeField(null=True, blank=True)
    published_by = models.ForeignKey(
        "accounts.User", on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta:
        ordering = ["-created_at"]


class PromotionDecision(TenantScopedModel):
    """Décision individuelle par élève — conservée avec l'année d'origine
    et l'auteur (exigence audit du contrat)."""

    promotion = models.ForeignKey(
        Promotion, on_delete=models.CASCADE, related_name="decisions"
    )
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE)
    from_classroom = models.ForeignKey(
        "Classroom",
        on_delete=models.SET_NULL,
        null=True,
        related_name="promotions_out",
    )
    to_classroom = models.ForeignKey(
        "Classroom",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="promotions_in",
    )
    status = models.CharField(max_length=12, choices=PromotionStatus.choices)
    note = models.CharField(max_length=300, blank=True)
    decided_by = models.ForeignKey(
        "accounts.User", on_delete=models.SET_NULL, null=True
    )


class Cycle(TenantScopedModel):
    """Cycle / faculté / filière — regroupe des classes selon le type d'établissement."""

    name = models.CharField(max_length=100)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["tenant", "name"], name="uniq_tenant_cycle")]

    def __str__(self):
        return self.name


class Classroom(TenantScopedModel):
    """Classe — ex. « Terminale C ». Rattachée au cycle et à l'année."""

    name = models.CharField(max_length=100)
    level = models.CharField(max_length=100, blank=True)  # ex. "Terminale", "L3"
    cycle = models.ForeignKey(
        Cycle, on_delete=models.SET_NULL, null=True, blank=True, related_name="classrooms"
    )
    academic_year = models.ForeignKey(
        AcademicYear,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="classrooms",
    )
    capacity = models.PositiveIntegerField(default=0)
    head_teacher = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="head_classes",
        help_text="Professeur principal",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Subject(TenantScopedModel):
    """Matière / UE avec coefficient pour le calcul pondéré des bulletins."""

    name = models.CharField(max_length=120)
    code = models.CharField(max_length=20, blank=True)
    coefficient = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["tenant", "name"], name="uniq_tenant_subject")
        ]

    def __str__(self):
        return self.name
