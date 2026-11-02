from drf_spectacular.utils import extend_schema
from rest_framework import viewsets

from apps.core.permissions import HasRole
from apps.health.models import MedicalRecord, NurseConsultation
from apps.health.serializers import (
    MedicalRecordSerializer,
    NurseConsultationSerializer,
)

HEALTH_ROLES = (
    "SUPER_ADMIN_SOMA",
    "ADMIN_ETABLISSEMENT",
    "PROVISEUR",
    "CENSEUR",
    "INFIRMIERE",
)


@extend_schema(tags=["health"])
class MedicalRecordViewSet(viewsets.ModelViewSet):
    """GET/POST /health/medical-records + GET/PUT /{id}."""

    serializer_class = MedicalRecordSerializer
    permission_classes = [HasRole.with_roles(*HEALTH_ROLES)]
    http_method_names = ["get", "post", "put"]

    def get_queryset(self):
        return MedicalRecord.objects.select_related("student", "student__classroom")


@extend_schema(tags=["health"])
class NurseConsultationViewSet(viewsets.ModelViewSet):
    """GET/POST /health/consultations."""

    serializer_class = NurseConsultationSerializer
    permission_classes = [HasRole.with_roles(*HEALTH_ROLES)]
    http_method_names = ["get", "post"]

    def get_queryset(self):
        return NurseConsultation.objects.select_related("student")

    def perform_create(self, serializer):
        from apps.core.context import get_current_tenant

        serializer.save(tenant=get_current_tenant(), nurse=self.request.user)
