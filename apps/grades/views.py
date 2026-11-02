from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import HasRole
from apps.documents.services import PdfUnavailableError, render_pdf
from apps.grades.models import BulletinConfig, Evaluation, Grade
from apps.grades.serializers import BulletinConfigSerializer, EvaluationSerializer
from apps.students.models import Student

BULLETIN_CONFIG_ROLES = ("SUPER_ADMIN_SOMA", "ADMIN_ETABLISSEMENT", "PROVISEUR", "CENSEUR")
BULLETIN_PRINT_ROLES = (
    "SUPER_ADMIN_SOMA",
    "ADMIN_ETABLISSEMENT",
    "PROVISEUR",
    "CENSEUR",
    "SECRETAIRE",
)


@extend_schema(tags=["bulletins"])
class BulletinConfigView(APIView):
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
