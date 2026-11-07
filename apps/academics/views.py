from django.db.models import Count
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.academics.models import AcademicYear, Classroom, Cycle, Subject, YearStatus
from apps.academics.serializers import (
    AcademicYearCreateSerializer,
    AcademicYearSerializer,
    ClassroomSerializer,
    CycleSerializer,
    SubjectSerializer,
)
from apps.core.permissions import IsAdminEtablissement


@extend_schema(tags=["academics"])
class CycleViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /cycles — cycles/sections de l'établissement."""

    queryset = Cycle.objects.all()
    serializer_class = CycleSerializer
    permission_classes = [IsAuthenticated]


@extend_schema(tags=["academics"])
class ClassroomViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /classrooms — classes avec cycle, PP et effectif."""

    serializer_class = ClassroomSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return (
            Classroom.objects.select_related("cycle", "head_teacher", "academic_year")
            .annotate(students_count=Count("students"))
            .order_by("cycle__name", "name")
        )


@extend_schema(tags=["academics"])
class SubjectViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /subjects — matières avec coefficients."""

    queryset = Subject.objects.all()
    serializer_class = SubjectSerializer
    permission_classes = [IsAuthenticated]


@extend_schema(tags=["academic-years"])
class AcademicYearViewSet(viewsets.GenericViewSet):
    """GET /academic-years · /current · POST création · POST /{id}/close."""

    queryset = AcademicYear.objects.all()
    serializer_class = AcademicYearSerializer
    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.action in ("create", "close", "promote"):
            return [IsAdminEtablissement()]
        return [IsAuthenticated()]

    def list(self, request):
        qs = self.get_queryset().order_by("-start_date")
        page = self.paginate_queryset(qs)
        if page is not None:
            return self.get_paginated_response(AcademicYearSerializer(page, many=True).data)
        return Response(AcademicYearSerializer(qs, many=True).data)

    @action(detail=False, methods=["get"], url_path="current")
    def current(self, request):
        year = self.get_queryset().filter(is_current=True).first() or (
            self.get_queryset().filter(status=YearStatus.ACTIVE).first()
        )
        if year is None:
            return Response(
                {"message": "Aucune année académique courante.", "code": "no_current_year"},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(AcademicYearSerializer(year).data)

    def create(self, request):
        serializer = AcademicYearCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # Le contrat : une nouvelle année se crée à partir d'une année clôturée —
        # sauf la toute première année de l'établissement (onboarding).
        has_years = AcademicYear.objects.exists()
        has_open = AcademicYear.objects.exclude(status=YearStatus.CLOSED).exists()
        if has_years and has_open and request.data.get("is_current"):
            return Response(
                {
                    "message": "Clôturez l'année en cours avant d'en ouvrir une nouvelle.",
                    "code": "current_year_open",
                },
                status=status.HTTP_409_CONFLICT,
            )
        year = serializer.save(status=YearStatus.DRAFT)
        if year.is_current:
            self.get_queryset().exclude(pk=year.pk).update(is_current=False)
            year.status = YearStatus.ACTIVE
            year.save(update_fields=["status"])
        return Response(AcademicYearSerializer(year).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="close")
    def close(self, request, pk=None):
        """Verrouille notes, décisions et opérations de l'année."""
        year = self.get_object()
        if year.status == YearStatus.CLOSED:
            return Response(
                {"message": "Année déjà clôturée.", "code": "already_closed"},
                status=status.HTTP_409_CONFLICT,
            )
        year.status = YearStatus.CLOSED
        year.closed_at = timezone.now()
        year.closed_by = request.user
        year.is_current = False
        year.save(update_fields=["status", "closed_at", "closed_by", "is_current"])
        return Response(AcademicYearSerializer(year).data)

    @action(detail=True, methods=["post"], url_path="promote")
    def promote(self, request, pk=None):
        """POST /academic-years/{id}/promote — preview puis publication.

        dryRun=True  → prévisualisation des décisions sans écriture.
        dryRun=False → publie : applique chaque décision (promoted/repeat/
        graduated/transferred), garde l'audit (élève, classes, auteur).
        """
        from apps.academics.models import Promotion, PromotionDecision
        from apps.students.models import Student

        year = self.get_object()
        if year.status != YearStatus.CLOSED:
            return Response(
                {
                    "message": "Clôturez l'année avant de publier la promotion.",
                    "code": "year_not_closed",
                },
                status=status.HTTP_409_CONFLICT,
            )
        if Promotion.objects.filter(source_year=year, status="published").exists():
            return Response(
                {"message": "Promotion déjà publiée.", "code": "already_published"},
                status=status.HTTP_409_CONFLICT,
            )

        decisions = request.data.get("decisions", [])
        dry_run = request.data.get("dryRun", True)
        if not decisions:
            return Response(
                {
                    "message": "Aucune décision fournie.",
                    "code": "no_decisions",
                    "fieldErrors": {"decisions": "Requis."},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Résolution + validation de chaque décision
        resolved, errors = [], {}
        valid_statuses = {c for c, _ in PromotionDecision._meta.get_field("status").choices}
        for i, d in enumerate(decisions):
            student = Student.objects.filter(pk=d.get("studentId"), academic_year=year).first()
            if student is None:
                errors[f"decisions[{i}]"] = "Élève introuvable pour cette année."
                continue
            if d.get("status") not in valid_statuses:
                errors[f"decisions[{i}]"] = f"Statut invalide ({sorted(valid_statuses)})."
                continue
            to_class = None
            if d.get("toClassroomId"):
                to_class = Classroom.objects.filter(pk=d["toClassroomId"]).first()
                if to_class is None:
                    errors[f"decisions[{i}]"] = "Classe cible introuvable."
                    continue
            resolved.append((student, d["status"], to_class, d.get("note", "")))
        if errors:
            return Response(
                {"message": "Décisions invalides.", "code": "invalid_decisions", "fieldErrors": errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if dry_run:
            return Response(
                {
                    "dryRun": True,
                    "year": year.name,
                    "decisions": [
                        {
                            "studentId": str(s.pk),
                            "studentName": s.name,
                            "fromClassroom": s.class_name,
                            "toClassroom": c.name if c else None,
                            "status": st,
                            "note": n,
                        }
                        for s, st, c, n in resolved
                    ],
                }
            )

        # Publication : cible = année suivante (créée si absente)
        target_year = (
            AcademicYear.objects.exclude(pk=year.pk)
            .exclude(status=YearStatus.CLOSED)
            .order_by("start_date")
            .first()
        )
        promotion = Promotion.objects.create(
            source_year=year, target_year=target_year, published_by=request.user
        )
        for student, st, to_class, note in resolved:
            PromotionDecision.objects.create(
                promotion=promotion,
                student=student,
                from_classroom=student.classroom,
                to_classroom=to_class,
                status=st,
                note=note,
                decided_by=request.user,
            )
            if st == "promoted":
                student.classroom = to_class or student.classroom
                student.academic_year = target_year
                student.status = "Ancien"
            elif st == "repeat":
                student.academic_year = target_year
                student.status = "Redoublant"
            else:  # graduated / transferred → archivés, année d'origine conservée
                student.is_archived = True
            student.save()

        promotion.status = "published"
        promotion.published_at = timezone.now()
        promotion.save(update_fields=["status", "published_at"])
        return Response(
            {
                "promotionId": str(promotion.pk),
                "status": "published",
                "decisionsApplied": len(resolved),
            },
            status=status.HTTP_201_CREATED,
        )
