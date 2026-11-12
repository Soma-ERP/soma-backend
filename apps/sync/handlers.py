"""Dispatchers d'entités — appliquent les changements poussés par les postes.

Chaque handler prend (tenant, user, payload) → (entity_id ou None, error ou None).
Append-only en priorité (paiements, absences, sanctions = jamais écrasés).
"""

import logging

logger = logging.getLogger(__name__)


def handle_payment_create(tenant, user, payload):
    """Reçu émis hors-ligne → pending_verification (revue admin < 72 h)."""
    from apps.finance.models import PaymentReceipt
    from apps.students.models import Student

    student = Student.objects.filter(pk=payload.get("student_id")).first()
    if student is None:
        return None, "Élève introuvable"
    receipt = PaymentReceipt.objects.create(
        tenant=tenant,
        student=student,
        receipt_number=payload.get("receipt_number") or PaymentReceipt.next_receipt_number(tenant),
        date=payload["date"],
        amount=payload["amount"],
        payment_method=payload["payment_method"],
        installment=payload["installment"],
        cashier=user,
        pending_verification=True,
        created_offline=True,
        device_id=payload.get("device_id", ""),
    )
    return str(receipt.pk), None


def handle_student_create(tenant, user, payload):
    from apps.students.models import Student

    if Student.objects.filter(matricule=payload["matricule"]).exists():
        return None, "Matricule déjà utilisé"
    quota = tenant.quota_students
    if quota and Student.objects.filter(tenant=tenant).count() >= quota:
        return None, "quota_exceeded"
    student = Student.objects.create(
        tenant=tenant,
        name=payload["name"],
        matricule=payload["matricule"],
        gender=payload["gender"],
        dob=payload["dob"],
        pob=payload.get("pob", ""),
        parent_name=payload.get("parent_name", ""),
        parent_phone=payload.get("parent_phone", ""),
        tuition_total=payload.get("tuition_total", 0),
        status=payload.get("status", "Nouveau"),
    )
    return str(student.pk), None


def handle_grade_create(tenant, user, payload):
    from apps.grades.models import Evaluation, Grade

    evaluation = Evaluation.objects.filter(pk=payload["evaluation_id"], grades_locked=False).first()
    if evaluation is None:
        return None, "Évaluation introuvable ou verrouillée"
    grade, _ = Grade.objects.update_or_create(
        tenant=tenant,
        evaluation=evaluation,
        student_id=payload["student_id"],
        defaults={"score": payload["score"], "created_by": user},
    )
    return str(grade.pk), None


def handle_sanction_create(tenant, user, payload):
    from apps.discipline.models import DisciplineSanction
    from apps.students.models import Student

    student = Student.objects.filter(pk=payload.get("student_id")).first()
    if student is None:
        return None, "Élève introuvable"
    sanction = DisciplineSanction.objects.create(
        tenant=tenant,
        student=student,
        date=payload["date"],
        motif=payload["motif"],
        sanction_type=payload["sanction_type"],
        points_deducted=payload.get("points_deducted", 0),
        issued_by=user,
    )
    return str(sanction.pk), None


HANDLERS = {
    ("payment", "create"): handle_payment_create,
    ("student", "create"): handle_student_create,
    ("grade", "create"): handle_grade_create,
    ("sanction", "create"): handle_sanction_create,
}
