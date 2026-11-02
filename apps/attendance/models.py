from django.db import models

from apps.core.models import TenantScopedModel


class RollCall(TenantScopedModel):
    """Appel validé par l'enseignant pour un cours donné."""

    teacher = models.ForeignKey("teachers.Teacher", on_delete=models.CASCADE)
    classroom = models.ForeignKey(
        "academics.Classroom", on_delete=models.SET_NULL, null=True, blank=True
    )
    class_name = models.CharField(max_length=100)  # snapshot pour l'audit
    subject = models.CharField(max_length=120)
    date = models.DateField()
    time_slot = models.CharField(max_length=20)  # "07:30-09:30"
    duration_hours = models.PositiveSmallIntegerField()
    course_topic = models.CharField(max_length=200, blank=True)
    notify_parents = models.BooleanField(default=False)
    registered_by = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True)

    class Meta:
        ordering = ["-date", "-created_at"]


class RecordStatus(models.TextChoices):
    PRESENT = "present", "Présent"
    ABSENT = "absent", "Absent"
    RETARD = "retard", "Retard"
    INFIRMERIE = "infirmerie", "Infirmerie"


class AttendanceRecord(TenantScopedModel):
    """Ligne d'appel — statut d'un élève pour ce cours."""

    roll_call = models.ForeignKey(RollCall, on_delete=models.CASCADE, related_name="records")
    student = models.ForeignKey(
        "students.Student", on_delete=models.CASCADE, related_name="attendance"
    )
    status = models.CharField(max_length=12, choices=RecordStatus.choices)
    motif = models.CharField(max_length=200, blank=True)
    late_minutes = models.PositiveSmallIntegerField(default=0)
    hours_count = models.PositiveSmallIntegerField(default=0)
    is_justified = models.BooleanField(default=False)
    ticket_issued = models.BooleanField(default=False)

    class Meta:
        ordering = ["-roll_call__date"]
        constraints = [
            models.UniqueConstraint(fields=["roll_call", "student"], name="uniq_rollcall_student")
        ]
