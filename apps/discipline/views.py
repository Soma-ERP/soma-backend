from django.db.models import F
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.response import Response

from apps.core.permissions import HasRole
from apps.discipline.models import DisciplineSanction, SanctionStatus
from apps.discipline.serializers import (
    DisciplineSanctionSerializer,
    SanctionCreateSerializer,
)
from apps.students.models import Student

DISCIPLINE_WRITE_ROLES = (
    "SUPER_ADMIN_SOMA",
    "ADMIN_ETABLISSEMENT",
    "PROVISEUR",
    "CENSEUR",
    "PREFET",
    "SURVEILLANT",
    "SECRETAIRE",
)


@extend_schema(tags=["discipline"])
class DisciplineSanctionViewSet(viewsets.ModelViewSet):
    """GET/POST /discipline/sanctions + PATCH statut (Appliqué/En attente/Levé)."""

    filter_backends = [DjangoFilterBackend]
    http_method_names = ["get", "post", "patch"]

    def get_serializer_class(self):
        if self.action == "create":
            return SanctionCreateSerializer
        return DisciplineSanctionSerializer

    def get_permissions(self):
        if self.action in ("create", "partial_update"):
            return [HasRole.with_roles(*DISCIPLINE_WRITE_ROLES)()]
        return super().get_permissions()

    def get_queryset(self):
        qs = DisciplineSanction.objects.select_related("student", "issued_by")
        if class_name := self.request.query_params.get("className"):
            qs = qs.filter(student__classroom__name__icontains=class_name)
        if sanction_status := self.request.query_params.get("status"):
            qs = qs.filter(status=sanction_status)
        return qs

    def create(self, request, *args, **kwargs):
        """Renvoie l'objet complet (id, noms) pas juste les champs d'entrée."""
        serializer = SanctionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        sanction = self._save_sanction(serializer)
        return Response(
            DisciplineSanctionSerializer(sanction).data,
            status=status.HTTP_201_CREATED,
        )

    def _save_sanction(self, serializer):
        from apps.core.context import get_current_tenant

        sanction = serializer.save(tenant=get_current_tenant(), issued_by=self.request.user)
        # Déduit les points de la note de conduite quand la sanction s'applique
        if sanction.status == SanctionStatus.APPLIQUE and sanction.points_deducted:
            Student.objects.filter(pk=sanction.student_id).update(
                conduct_score=F("conduct_score") - sanction.points_deducted
            )
        return sanction

    def perform_update(self, serializer):
        old_status = self.get_object().status
        sanction = serializer.save()
        if (
            old_status != SanctionStatus.APPLIQUE
            and sanction.status == SanctionStatus.APPLIQUE
            and sanction.points_deducted
        ):
            Student.objects.filter(pk=sanction.student_id).update(
                conduct_score=F("conduct_score") - sanction.points_deducted
            )
