from django.db import models

from apps.core.models import TenantScopedModel


class TeacherStatus(models.TextChoices):
    PLEG = "pleg", "Permanent Lycée Ens. Général"
    VAC = "vac", "Vacataire"
    PP = "pp", "Professeur Principal"
    CHEF = "chef", "Chef de département"


class Department(models.TextChoices):
    INFO = "info", "Informatique"
    MATH = "math", "Mathématiques"
    PHYS = "phys", "Physique-Chimie"
    SVT = "svt", "SVT"
    LETTRES = "lettres", "Lettres"
    PHILO = "philo", "Philosophie"
    HISTOIRE = "histoire", "Histoire-Géo"
    ANGLAIS = "anglais", "Anglais"


class Teacher(TenantScopedModel):
    """Enseignant — fiche 360° corps pédagogique."""

    user = models.OneToOneField(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="teacher_profile",
    )
    name = models.CharField(max_length=200)
    gender = models.CharField(max_length=4, choices=[("M.", "M."), ("Mme", "Mme"), ("Dr.", "Dr.")])
    matricule = models.CharField(max_length=30, db_index=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    avatar_url = models.URLField(blank=True)
    department = models.CharField(max_length=20, choices=Department.choices)
    grade = models.CharField(max_length=60, blank=True)  # PCEG, PCES…
    status = models.CharField(
        max_length=5, choices=TeacherStatus.choices, default=TeacherStatus.PLEG
    )
    is_chef_dept = models.BooleanField(default=False)
    quota_hours = models.PositiveSmallIntegerField(default=18)
    seniority_years = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["tenant", "matricule"], name="uniq_tenant_teacher_mat")
        ]

    def __str__(self):
        return f"{self.gender} {self.name}"

    @property
    def initials(self):
        parts = self.name.split()
        return "".join(p[0] for p in parts[:2]).upper()

    @property
    def assigned_hours(self):
        return self.assignments.aggregate(total=models.Sum("hours_per_week"))["total"] or 0

    @property
    def quota_status(self):
        if self.assigned_hours > self.quota_hours:
            return "overtime"
        if self.assigned_hours < self.quota_hours:
            return "under"
        return "normal"


class TeacherAssignment(TenantScopedModel):
    """Affectation d'un enseignant à une classe pour une matière."""

    teacher = models.ForeignKey(Teacher, on_delete=models.CASCADE, related_name="assignments")
    classroom = models.ForeignKey(
        "academics.Classroom", on_delete=models.CASCADE, related_name="assignments"
    )
    subject = models.ForeignKey("academics.Subject", on_delete=models.CASCADE)
    academic_year = models.ForeignKey(
        "academics.AcademicYear", on_delete=models.SET_NULL, null=True, blank=True
    )
    is_pp = models.BooleanField(default=False, help_text="Professeur principal")
    hours_per_week = models.PositiveSmallIntegerField(default=2)
    note = models.CharField(max_length=100, blank=True)  # ex. "(TD)"

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["teacher", "classroom", "subject", "academic_year"],
                name="uniq_assignment",
            )
        ]


class TimetableSlot(TenantScopedModel):
    """Créneau hebdomadaire de l'emploi du temps."""

    class Day(models.TextChoices):
        MONDAY = "monday", "Lundi"
        TUESDAY = "tuesday", "Mardi"
        WEDNESDAY = "wednesday", "Mercredi"
        THURSDAY = "thursday", "Jeudi"
        FRIDAY = "friday", "Vendredi"
        SATURDAY = "saturday", "Samedi"

    teacher = models.ForeignKey(Teacher, on_delete=models.CASCADE, related_name="timetable")
    classroom = models.ForeignKey("academics.Classroom", on_delete=models.CASCADE)
    subject = models.ForeignKey("academics.Subject", on_delete=models.CASCADE)
    day = models.CharField(max_length=10, choices=Day.choices, default=Day.MONDAY)
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    room = models.CharField(max_length=50, blank=True)
    role = models.CharField(max_length=30, blank=True)  # CM, TD, TP…
    hours_per_week = models.PositiveSmallIntegerField(default=2)


class PedagogicalFollowUp(TenantScopedModel):
    """Suivi APC : statut notes T1, cahier de texte, dernière relance."""

    teacher = models.OneToOneField(Teacher, on_delete=models.CASCADE, related_name="follow_up")
    notes_t1_status = models.CharField(
        max_length=10,
        choices=[("valid", "Validé"), ("pending", "En attente"), ("late", "En retard")],
        default="pending",
    )
    textbook_status = models.CharField(max_length=60, blank=True)
    last_reminder_sent = models.DateTimeField(null=True, blank=True)
