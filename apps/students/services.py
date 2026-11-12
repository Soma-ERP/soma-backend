"""Règles métier élèves."""

from rest_framework.exceptions import ValidationError

from apps.students.models import Student


def check_student_quota(tenant):
    """Plafond technique du plan : `quotaStudents` élèves max par tenant.

    Lève ValidationError (400 quota_exceeded) — appliqué sur POST /students/
    ET sur la création via sync offline (même règle des deux côtés).
    """
    quota = tenant.quota_students
    if quota and Student.objects.filter(tenant=tenant).count() >= quota:
        raise ValidationError(
            {
                "message": f"Quota d'élèves atteint ({quota}). Contactez SOMA pour augmenter le plafond.",
                "code": "quota_exceeded",
            }
        )
