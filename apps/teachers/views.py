import csv
from io import StringIO

from django.http import HttpResponse
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.response import Response

from apps.core.permissions import HasRole
from apps.documents.services import PdfUnavailableError, render_pdf
from apps.grades.models import Evaluation, EvaluationStatus, Grade
from apps.grades.serializers import (
    EvaluationSerializer,
    ExamPaperSerializer,
    GradeInputSerializer,
    GradeSerializer,
)
from apps.teachers.models import (
    PedagogicalFollowUp,
    Teacher,
    TimetableSlot,
)
from apps.teachers.serializers import (
    PedagogicalFollowUpSerializer,
    TeacherAssignmentSerializer,
    TeacherSerializer,
    TimetableSlotSerializer,
)

TEACHER_WRITE_ROLES = (
    "SUPER_ADMIN_SOMA",
    "ADMIN_ETABLISSEMENT",
    "PROVISEUR",
    "CENSEUR",
    "SECRETAIRE",
)


@extend_schema(tags=["teachers"])
class TeacherViewSet(viewsets.ModelViewSet):
    """CRUD /teachers + affectations + suivi pédagogique + exports."""

    serializer_class = TeacherSerializer
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    search_fields = ["name", "matricule"]
    filterset_fields = ["status", "department", "is_active"]

    def get_queryset(self):
        qs = Teacher.objects.prefetch_related("assignments__classroom", "assignments__subject")
        if q := self.request.query_params.get("q"):
            qs = qs.filter(name__icontains=q) | qs.filter(matricule__icontains=q)
        if dept := self.request.query_params.get("departmentId"):
            qs = qs.filter(department=dept)
        return qs

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [HasRole.with_roles(*TEACHER_WRITE_ROLES)()]
        return super().get_permissions()

    @action(detail=True, methods=["get", "put"], url_path="assignments")
    def assignments(self, request, pk=None):
        teacher = self.get_object()
        if request.method == "GET":
            return Response(TeacherAssignmentSerializer(teacher.assignments.all(), many=True).data)
        serializer = TeacherAssignmentSerializer(
            data=request.data, many=isinstance(request.data, list)
        )
        serializer.is_valid(raise_exception=True)
        serializer.save(teacher=teacher)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"], url_path="pedagogical-follow-up")
    def pedagogical_follow_up(self, request, pk=None):
        follow_up, _ = PedagogicalFollowUp.objects.get_or_create(teacher=self.get_object())
        return Response(PedagogicalFollowUpSerializer(follow_up).data)

    @action(detail=True, methods=["get"], url_path="timetable")
    def timetable(self, request, pk=None):
        slots = TimetableSlot.objects.filter(teacher=self.get_object())
        return Response(TimetableSlotSerializer(slots, many=True).data)

    @action(detail=False, methods=["get"], url_path="me/timetable")
    def my_timetable(self, request):
        """GET /teachers/me/timetable — l'emploi du temps de l'enseignant connecté."""
        teacher = Teacher.objects.filter(user=request.user).first()
        if teacher is None:
            return Response(
                {"message": "Aucune fiche enseignant liée à ce compte.", "code": "no_teacher"},
                status=status.HTTP_404_NOT_FOUND,
            )
        slots = TimetableSlot.objects.filter(teacher=teacher)
        return Response(TimetableSlotSerializer(slots, many=True).data)

    @action(detail=True, methods=["get"], url_path="evaluations")
    def evaluations(self, request, pk=None):
        evals = Evaluation.objects.filter(teacher=self.get_object()).order_by("-date")
        return Response(EvaluationSerializer(evals, many=True).data)

    @action(detail=False, methods=["get"], url_path="quota-audit")
    def quota_audit(self, request):
        """Audit quotas horaires / heures supplémentaires."""
        data = [
            {
                "teacherId": str(t.pk),
                "name": t.name,
                "matricule": t.matricule,
                "assignedHours": t.assigned_hours,
                "quotaHours": t.quota_hours,
                "delta": t.assigned_hours - t.quota_hours,
                "quotaStatus": t.quota_status,
            }
            for t in self.get_queryset()
        ]
        return Response({"data": data})

    @action(detail=False, methods=["get"], url_path="export")
    def export(self, request):
        """GET /teachers/export?format=csv|pdf"""
        fmt = request.query_params.get("format", "csv")
        qs = self.get_queryset()
        if fmt == "csv":
            buffer = StringIO()
            writer = csv.writer(buffer)
            writer.writerow(
                ["Matricule", "Nom", "Département", "Statut", "Heures assignées", "Quota"]
            )
            for t in qs:
                writer.writerow(
                    [
                        t.matricule,
                        t.name,
                        t.get_department_display(),
                        t.status,
                        t.assigned_hours,
                        t.quota_hours,
                    ]
                )
            response = HttpResponse(buffer.getvalue(), content_type="text/csv")
            response["Content-Disposition"] = 'attachment; filename="corps-enseignant.csv"'
            return response
        try:
            return render_pdf(
                "documents/teachers_export.html",
                {"teachers": qs, "tenant": request.user.tenant},
                "corps-enseignant.pdf",
            )
        except PdfUnavailableError as exc:
            return Response(
                {"message": str(exc), "code": "pdf_unavailable"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

    @action(detail=False, methods=["get"], url_path="emargement")
    def emargement(self, request):
        try:
            return render_pdf(
                "documents/emargement.html",
                {
                    "teachers": self.get_queryset(),
                    "tenant": request.user.tenant,
                    "month": request.query_params.get("month", ""),
                },
                "emargement.pdf",
            )
        except PdfUnavailableError as exc:
            return Response(
                {"message": str(exc), "code": "pdf_unavailable"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

    @action(detail=False, methods=["get"], url_path="inspection-dossier")
    def inspection_dossier(self, request):
        try:
            return render_pdf(
                "documents/inspection_dossier.html",
                {"teachers": self.get_queryset(), "tenant": request.user.tenant},
                "dossier-inspection.pdf",
            )
        except PdfUnavailableError as exc:
            return Response(
                {"message": str(exc), "code": "pdf_unavailable"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )


@extend_schema(tags=["teacher-space"])
class TeacherMeViewSet(viewsets.GenericViewSet):
    serializer_class = TeacherSerializer
    """Espace enseignant : /teachers/me — ses classes, sa charge, ses notes."""

    permission_classes = [HasRole.with_roles("ENSEIGNANT", "INSTITUTEUR")]

    def _teacher(self, request):
        try:
            return request.user.teacher_profile
        except Teacher.DoesNotExist:
            return None

    @action(detail=False, methods=["get"], url_path="")
    def me(self, request):
        teacher = self._teacher(request)
        if teacher is None:
            return Response(
                {"message": "Aucun profil enseignant lié à ce compte.", "code": "no_teacher"},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(TeacherSerializer(teacher).data)

    @action(detail=False, methods=["post"], url_path="exam-papers")
    def exam_papers(self, request):
        """POST /teachers/me/exam-papers — dépôt épreuve → visa_pending."""
        teacher = self._teacher(request)
        if teacher is None:
            return Response(
                {"message": "Aucun profil enseignant lié.", "code": "no_teacher"},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = ExamPaperSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        paper = serializer.save(teacher=teacher)
        return Response(ExamPaperSerializer(paper).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], url_path="grades")
    def grades(self, request):
        """POST /teachers/me/grades — saisie d'une note (re-poussable via sync)."""
        teacher = self._teacher(request)
        if teacher is None:
            return Response(
                {"message": "Aucun profil enseignant lié.", "code": "no_teacher"},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = GradeInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        evaluation = Evaluation.objects.filter(pk=data["evaluation_id"], teacher=teacher).first()
        if evaluation is None:
            return Response(
                {"message": "Évaluation introuvable ou non assignée.", "code": "not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        if evaluation.grades_locked:
            return Response(
                {"message": "Saisie verrouillée par le censeur.", "code": "grades_locked"},
                status=status.HTTP_423_LOCKED,
            )

        existing = Grade.objects.filter(
            evaluation=evaluation, student_id=data["student_id"]
        ).first()
        reason = str(request.data.get("reason", "")).strip()
        if existing and existing.score != data["score"] and not reason:
            return Response(
                {
                    "message": "La modification d'une note exige une justification.",
                    "code": "reason_required",
                    "fieldErrors": {"reason": "Motif obligatoire."},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        grade, created = Grade.objects.update_or_create(
            evaluation=evaluation,
            student_id=data["student_id"],
            defaults={
                "score": data["score"],
                "created_by": request.user,
                "change_reason": reason or (existing.change_reason if existing else ""),
            },
        )
        return Response(
            GradeSerializer(grade).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @extend_schema(
        parameters=[
            OpenApiParameter("grade_id", OpenApiTypes.UUID, OpenApiParameter.PATH)
        ]
    )
    @action(detail=False, methods=["put"], url_path=r"grades/(?P<grade_id>[^/.]+)")
    def update_grade(self, request, grade_id=None):
        """PUT /teachers/me/grades/{id} — correction avant publication."""
        teacher = self._teacher(request)
        grade = Grade.objects.filter(pk=grade_id, evaluation__teacher=teacher).first()
        if grade is None:
            return Response(
                {"message": "Note introuvable.", "code": "not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        if grade.published_at or grade.evaluation.grades_locked:
            return Response(
                {"message": "Note publiée ou verrouillée.", "code": "grades_locked"},
                status=status.HTTP_423_LOCKED,
            )
        serializer = GradeInputSerializer(
            data={
                "studentId": str(grade.student_id),
                "evaluationId": str(grade.evaluation_id),
                "score": request.data.get("score"),
            }
        )
        serializer.is_valid(raise_exception=True)
        grade.score = serializer.validated_data["score"]
        grade.save(update_fields=["score"])
        return Response(GradeSerializer(grade).data)

    @action(detail=False, methods=["post"], url_path="grades/publish")
    def publish_grades(self, request):
        """POST /teachers/me/grades/publish — {evaluationId} publie les notes."""
        teacher = self._teacher(request)
        evaluation = Evaluation.objects.filter(
            pk=request.data.get("evaluationId"), teacher=teacher
        ).first()
        if evaluation is None:
            return Response(
                {"message": "Évaluation introuvable.", "code": "not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        now = timezone.now()
        evaluation.grades.filter(published_at__isnull=True).update(published_at=now)
        evaluation.status = EvaluationStatus.VALIDATED
        evaluation.grades_locked = True
        evaluation.save(update_fields=["status", "grades_locked"])
        return Response({"published": evaluation.grades.count()})
