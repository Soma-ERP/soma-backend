from django.db import models

from apps.core.models import TenantScopedModel


class StudentStatus(models.TextChoices):
    NOUVEAU = "Nouveau"
    ANCIEN = "Ancien"
    REDOUBLANT = "Redoublant"


class Student(TenantScopedModel):
    """Élève inscrit au répertoire officiel."""

    name = models.CharField(max_length=200)
    matricule = models.CharField(max_length=30, db_index=True)
    classroom = models.ForeignKey(
        "academics.Classroom",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="students",
    )
    academic_year = models.ForeignKey(
        "academics.AcademicYear",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="students",
    )
    gender = models.CharField(max_length=1, choices=[("M", "Masculin"), ("F", "Féminin")])
    dob = models.DateField()
    pob = models.CharField(max_length=120, help_text="Lieu de naissance")
    status = models.CharField(
        max_length=15, choices=StudentStatus.choices, default=StudentStatus.NOUVEAU
    )

    parent_name = models.CharField(max_length=200)
    parent_phone = models.CharField(max_length=20)
    parent_email = models.EmailField(blank=True)
    # Compte parent rattaché (app mobile) — nullable tant qu'il n'existe pas
    parent_user = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="children",
        limit_choices_to={"role": "PARENT"},
    )

    tuition_total = models.PositiveIntegerField(
        default=0, help_text="Scolarité annuelle en FCFA (entiers)"
    )
    blood_group = models.CharField(max_length=5, blank=True)
    photo_url = models.URLField(blank=True)

    # Dénormalisés — mis à jour par attendance/discipline/finance
    conduct_score = models.PositiveSmallIntegerField(default=20)
    unjustified_absences_hours = models.PositiveIntegerField(default=0)
    is_archived = models.BooleanField(default=False)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["tenant", "matricule"], name="uniq_tenant_matricule")
        ]

    def __str__(self):
        return f"{self.name} ({self.matricule})"

    @property
    def class_name(self):
        return self.classroom.name if self.classroom else ""

    @property
    def tuition_paid(self):
        from django.db.models import Sum

        return self.payments.aggregate(total=Sum("amount"))["total"] or 0

    @property
    def tuition_status(self):
        if self.tuition_paid >= self.tuition_total:
            return "soldé"
        return "partiel" if self.tuition_paid > 0 else "insolvable"


class AdmissionRequest(TenantScopedModel):
    """Demande d'inscription publique (site web de l'établissement → sans auth)."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"

    name = models.CharField(max_length=120)
    gender = models.CharField(max_length=1, choices=(("M", "Garçon"), ("F", "Fille")), blank=True)
    dob = models.DateField(null=True, blank=True)
    desired_class = models.CharField(max_length=60, blank=True)
    parent_name = models.CharField(max_length=120, blank=True)
    parent_phone = models.CharField(max_length=30)
    message = models.TextField(blank=True)
    status = models.CharField(
        max_length=10,
        choices=((PENDING, "En attente"), (ACCEPTED, "Acceptée"), (REJECTED, "Rejetée")),
        default=PENDING,
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} ({self.desired_class or '?'})"
