from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.academics.models import AcademicYear, YearStatus
from apps.academics.serializers import (
    AcademicYearCreateSerializer,
    AcademicYearSerializer,
)
from apps.core.permissions import IsAdminEtablissement


@extend_schema(tags=["academic-years"])
class AcademicYearViewSet(viewsets.GenericViewSet):
    """GET /academic-years · /current · POST création · POST /{id}/close."""

    queryset = AcademicYear.objects.all()
    serializer_class = AcademicYearSerializer
    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.action in ("create", "close"):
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
