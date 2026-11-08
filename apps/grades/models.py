from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from simple_history.models import HistoricalRecords

from apps.core.models import TenantScopedModel


class Term(models.TextChoices):
    T1 = "T1", "Trimestre 1"
    T2 = "T2", "Trimestre 2"
    T3 = "T3", "Trimestre 3"


class EvaluationStatus(models.TextChoices):
    PENDING = "pending", "En attente"
    VALIDATED = "validated", "Validée"
    LATE = "late", "En retard"


class Evaluation(TenantScopedModel):
    """Évaluation harmonisée d'une classe pour une matière et un trimestre."""

    title = models.CharField(max_length=200)
    classroom = models.ForeignKey("academics.Classroom", on_delete=models.CASCADE)
    subject = models.ForeignKey("academics.Subject", on_delete=models.CASCADE)
    teacher = models.ForeignKey("teachers.Teacher", on_delete=models.CASCADE)
    term = models.CharField(max_length=2, choices=Term.choices)
    academic_year = models.ForeignKey("academics.AcademicYear", on_delete=models.CASCADE)
    date = models.DateField()
    status = models.CharField(
        max_length=10, choices=EvaluationStatus.choices, default=EvaluationStatus.PENDING
    )
    validated_by = models.ForeignKey(
        "accounts.User", on_delete=models.SET_NULL, null=True, blank=True
    )
    grades_locked = models.BooleanField(default=False)


class Grade(TenantScopedModel):
    """Note sur 20 — saisie enseignant, correction avant publication, audit."""

    evaluation = models.ForeignKey(Evaluation, on_delete=models.CASCADE, related_name="grades")
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="grades")
    score = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(0), MaxValueValidator(20)],
    )
    created_by = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True)
    published_at = models.DateTimeField(null=True, blank=True)
    change_reason = models.CharField(
        max_length=300,
        blank=True,
        help_text="Justification obligatoire à chaque modification de la note.",
    )
    history = HistoricalRecords()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["evaluation", "student"], name="uniq_eval_student_grade"
            )
        ]


class ExamPaperStatus(models.TextChoices):
    VISA_PENDING = "visa_pending", "En attente de visa"
    VISA_APPROVED = "visa_approved", "Visa accordé"
    VISA_REFUSED = "visa_refused", "Visa refusé"


class ExamPaper(TenantScopedModel):
    """Épreuve harmonisée déposée par l'enseignant → visa du censeur."""

    teacher = models.ForeignKey("teachers.Teacher", on_delete=models.CASCADE)
    classroom = models.ForeignKey("academics.Classroom", on_delete=models.CASCADE)
    sequence = models.CharField(max_length=2, choices=Term.choices)
    title = models.CharField(max_length=200)
    file_url = models.URLField()
    status = models.CharField(
        max_length=15,
        choices=ExamPaperStatus.choices,
        default=ExamPaperStatus.VISA_PENDING,
    )
    reviewed_by = models.ForeignKey(
        "accounts.User", on_delete=models.SET_NULL, null=True, blank=True
    )
    review_note = models.TextField(blank=True)


class BulletinTemplate(models.TextChoices):
    OFFICIAL = "official", "Officiel MINESEC"
    SYNTHETIC = "synthetic", "Condensé"
    DETAILED = "detailed", "Détaillé"


class BulletinConfig(TenantScopedModel):
    """Modèle de bulletin choisi par l'établissement — un seul par tenant."""

    template = models.CharField(
        max_length=10,
        choices=BulletinTemplate.choices,
        default=BulletinTemplate.OFFICIAL,
    )
    show_conduct = models.BooleanField(default=True)
    show_absences = models.BooleanField(default=True)
    show_signature = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant"], name="uniq_bulletin_config")]
