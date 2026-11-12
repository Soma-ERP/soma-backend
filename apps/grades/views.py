from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.permissions import HasRole
from apps.core.schema import SchemaAPIView
from apps.documents.services import PdfUnavailableError, render_pdf
from apps.grades.models import BulletinConfig, Evaluation, ExamPaper, Grade
from apps.grades.serializers import (
    BulletinConfigSerializer,
    EvaluationSerializer,
    ExamPaperSerializer,
    GradeSerializer,
)
from apps.students.models import Student
from apps.teachers.models import Teacher

BULLETIN_CONFIG_ROLES = ("SUPER_ADMIN_SOMA", "ADMIN_ETABLISSEMENT", "PROVISEUR", "CENSEUR")
BULLETIN_PRINT_ROLES = (
    "SUPER_ADMIN_SOMA",
    "ADMIN_ETABLISSEMENT",
    "PROVISEUR",
    "CENSEUR",
    "SECRETAIRE",
)


PAPER_SUBMIT_ROLES = ("SUPER_ADMIN_SOMA", "ADMIN_ETABLISSEMENT", "ENSEIGNANT", "INSTITUTEUR")
PAPER_REVIEW_ROLES = ("SUPER_ADMIN_SOMA", "ADMIN_ETABLISSEMENT", "PROVISEUR", "DIRECTEUR_PRIMAIRE", "CENSEUR")


@extend_schema(tags=["grades"])
class ExamPaperViewSet(viewsets.ModelViewSet):
    """Épreuves harmonisées : POST par l'enseignant, visa par la hiérarchie."""

    serializer_class = ExamPaperSerializer
    http_method_names = ["get", "post", "patch"]

    def get_permissions(self):
        if self.request.method == "POST":
            return [HasRole.with_roles(*PAPER_SUBMIT_ROLES)()]
        if self.action == "review":
            return [HasRole.with_roles(*PAPER_REVIEW_ROLES)()]
        return super().get_permissions()

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ExamPaper.objects.none()
        qs = ExamPaper.objects.select_related("teacher", "classroom")
        if self.request.user.role in ("ENSEIGNANT", "INSTITUTEUR"):
            teacher = Teacher.objects.filter(user=self.request.user).first()
            qs = qs.filter(teacher=teacher) if teacher else qs.none()
        return qs.order_by("-created_at")

    def perform_create(self, serializer):
        teacher = Teacher.objects.filter(user=self.request.user).first()
        if self.request.user.role in ("ENSEIGNANT", "INSTITUTEUR") and teacher is None:
            from rest_framework.exceptions import ValidationError

            raise ValidationError({"teacher": "Aucune fiche enseignant liée à ce compte."})
        serializer.save(teacher=teacher or serializer.validated_data.get("teacher"))

    @action(detail=True, methods=["patch"], url_path="review")
    def review(self, request, pk=None):
        """PATCH /exam-papers/{id}/review — visa : visa_approved | visa_refused."""
        paper = self.get_object()
        decision = request.data.get("status")
        if decision not in ("visa_approved", "visa_refused"):
            return Response(
                {"message": "Décision attendue : visa_approved ou visa_refused.", "code": "invalid"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        paper.status = decision
        paper.review_note = request.data.get("review_note", "")
        paper.reviewed_by = request.user
        paper.save(update_fields=["status", "review_note", "reviewed_by"])
        return Response(ExamPaperSerializer(paper).data)


@extend_schema(tags=["grades"])
class GradeViewSet(viewsets.ModelViewSet):
    """Notes — saisie en période ouverte ; toute modification exige une raison (audit)."""

    serializer_class = GradeSerializer
    http_method_names = ["get", "patch"]

    def get_queryset(self):
        return Grade.objects.select_related("evaluation", "student").order_by("student__name")

    def partial_update(self, request, *args, **kwargs):
        grade = self.get_object()
        evaluation = grade.evaluation
        if evaluation.grades_locked or grade.published_at:
            return Response(
                {
                    "message": "Période clôturée : cette note est publiée/verrouillée.",
                    "code": "period_closed",
                },
                status=status.HTTP_409_CONFLICT,
            )
        if evaluation.status == "validated":
            return Response(
                {
                    "message": "Évaluation déjà validée — demandez au censeur de rouvrir.",
                    "code": "evaluation_validated",
                },
                status=status.HTTP_409_CONFLICT,
            )
        reason = str(request.data.get("reason", "")).strip()
        if "score" in request.data and not reason:
            return Response(
                {
                    "message": "La modification d'une note exige une justification.",
                    "code": "reason_required",
                    "fieldErrors": {"reason": "Motif obligatoire."},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        grade.change_reason = reason
        grade.save(update_fields=["change_reason"])
        return super().partial_update(request, *args, **kwargs)


@extend_schema(tags=["bulletins"])
class BulletinConfigView(SchemaAPIView):
    """GET/PUT /bulletins/config — modèle choisi par l'établissement."""

    def get_permissions(self):
        if self.request.method == "PUT":
            return [HasRole.with_roles(*BULLETIN_CONFIG_ROLES)()]
        return super().get_permissions()

    def _config(self, tenant):
        config, _ = BulletinConfig.objects.get_or_create(tenant=tenant)
        return config

    def get(self, request):
        return Response(BulletinConfigSerializer(self._config(request.user.tenant)).data)

    def put(self, request):
        config = self._config(request.user.tenant)
        serializer = BulletinConfigSerializer(config, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


@extend_schema(tags=["bulletins"])
class BulletinViewSet(viewsets.GenericViewSet):
    """GET /bulletins/{studentId}?term= · POST /{id}/generate · GET /period/{termId}."""

    lookup_url_kwarg = "student_id"
    lookup_field = "student_id"
    serializer_class = GradeSerializer
    queryset = Grade.objects.none()

    def get_permissions(self):
        if self.action in ("generate", "period"):
            return [HasRole.with_roles(*BULLETIN_PRINT_ROLES)()]
        return super().get_permissions()

    def _bulletin_data(self, student, term):
        """Notes par matière pondérées + moyenne + appréciation."""
        grades = Grade.objects.filter(
            student=student,
            evaluation__term=term,
            published_at__isnull=False,
        ).select_related("evaluation__subject")
        subjects = {}
        for grade in grades:
            subject = grade.evaluation.subject
            entry = subjects.setdefault(
                subject.pk,
                {"subject": subject.name, "coefficient": subject.coefficient, "scores": []},
            )
            entry["scores"].append(float(grade.score))

        lines, total_weighted, total_coefs = [], 0.0, 0
        for entry in subjects.values():
            avg = sum(entry["scores"]) / len(entry["scores"])
            total_weighted += avg * entry["coefficient"]
            total_coefs += entry["coefficient"]
            lines.append(
                {
                    "subject": entry["subject"],
                    "coefficient": entry["coefficient"],
                    "average": round(avg, 2),
                }
            )
        overall = round(total_weighted / total_coefs, 2) if total_coefs else None

        appreciation = (
            "Excellent"
            if overall and overall >= 18
            else "Très bien"
            if overall and overall >= 16
            else "Bien"
            if overall and overall >= 14
            else "Assez bien"
            if overall and overall >= 12
            else "Passable"
            if overall and overall >= 10
            else "Insuffisant"
        )
        return {
            "studentId": str(student.pk),
            "studentName": student.name,
            "matricule": student.matricule,
            "className": student.class_name,
            "term": term,
            "subjects": lines,
            "overallAverage": overall,
            "conductScore": student.conduct_score,
            "unjustifiedAbsencesHours": student.unjustified_absences_hours,
            "appreciation": appreciation,
        }

    def retrieve(self, request, student_id=None):
        term = request.query_params.get("term", "T1")
        student = Student.objects.filter(pk=student_id).first()
        if student is None:
            return Response(
                {"message": "Élève introuvable.", "code": "not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(self._bulletin_data(student, term))

    @action(detail=True, methods=["post"], url_path="generate")
    def generate(self, request, student_id=None):
        """Génère le PDF officiel du bulletin."""
        student = Student.objects.filter(pk=student_id).first()
        if student is None:
            return Response(
                {"message": "Élève introuvable.", "code": "not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        term = request.data.get("term", "T1")
        config = BulletinConfig.objects.filter(tenant=student.tenant).first()
        try:
            return render_pdf(
                "documents/bulletin.html",
                {
                    "bulletin": self._bulletin_data(student, term),
                    "config": config,
                    "tenant": student.tenant,
                },
                f"bulletin-{student.matricule}-{term}.pdf",
            )
        except PdfUnavailableError as exc:
            return Response(
                {"message": str(exc), "code": "pdf_unavailable"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

    @extend_schema(
        parameters=[OpenApiParameter("term", OpenApiTypes.UUID, OpenApiParameter.PATH)]
    )
    @action(detail=False, methods=["get"], url_path=r"period/(?P<term>[^/.]+)")
    def period(self, request, term=None):
        """GET /bulletins/period/{termId} — bulletins d'un trimestre + statut."""
        students = Student.objects.filter(is_archived=False).select_related("classroom")
        data = []
        for student in students:
            graded = Grade.objects.filter(student=student, evaluation__term=term).exists()
            published = Grade.objects.filter(
                student=student, evaluation__term=term, published_at__isnull=False
            ).exists()
            data.append(
                {
                    "studentId": str(student.pk),
                    "name": student.name,
                    "className": student.class_name,
                    "hasGrades": graded,
                    "published": published,
                    "status": "published" if published else ("draft" if graded else "missing"),
                }
            )
        return Response({"term": term, "data": data})


@extend_schema(tags=["evaluations"])
class EvaluationViewSet(viewsets.ModelViewSet):
    """CRUD /evaluations — journal d'évaluations (validation censeur)."""

    serializer_class = EvaluationSerializer
    http_method_names = ["get", "post", "patch"]

    def get_queryset(self):
        qs = Evaluation.objects.select_related("classroom", "subject", "teacher")
        if class_name := self.request.query_params.get("className"):
            qs = qs.filter(classroom__name__icontains=class_name)
        if term := self.request.query_params.get("term"):
            qs = qs.filter(term=term)
        if eval_status := self.request.query_params.get("status"):
            qs = qs.filter(status=eval_status)
        return qs.order_by("-date")

    @action(detail=True, methods=["post"], url_path="validate")
    def validate(self, request, pk=None):
        """Validation censeur → verrouille la saisie."""
        if request.user.role not in (
            "CENSEUR",
            "PROVISEUR",
            "ADMIN_ETABLISSEMENT",
            "SUPER_ADMIN_SOMA",
        ):
            return Response(status=status.HTTP_403_FORBIDDEN)
        evaluation = self.get_object()
        evaluation.status = "validated"
        evaluation.validated_by = request.user
        evaluation.grades_locked = True
        evaluation.save(update_fields=["status", "validated_by", "grades_locked"])
        return Response(EvaluationSerializer(evaluation).data)
