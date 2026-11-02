import uuid

from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.response import Response

from apps.core.permissions import HasRole
from apps.documents.services import PdfUnavailableError, render_pdf
from apps.students.models import Student
from apps.students.serializers import EntryTicketSerializer, StudentSerializer

DOC_ROLES = (
    "SUPER_ADMIN_SOMA",
    "ADMIN_ETABLISSEMENT",
    "PROVISEUR",
    "CENSEUR",
    "SECRETAIRE",
)


@extend_schema(tags=["students"])
class StudentViewSet(viewsets.ModelViewSet):
    """CRUD /students + documents officiels PDF."""

    serializer_class = StudentSerializer
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    search_fields = ["name", "matricule"]
    filterset_fields = ["status", "gender", "classroom"]
    ordering_fields = ["name", "matricule", "created_at"]

    def get_queryset(self):
        qs = Student.objects.select_related("classroom")
        # Filtres du contrat : ?q= &className= &tuitionStatus=
        if q := self.request.query_params.get("q"):
            qs = qs.filter(name__icontains=q) | qs.filter(matricule__icontains=q)
        if class_name := self.request.query_params.get("className"):
            qs = qs.filter(classroom__name__icontains=class_name)
        if tuition := self.request.query_params.get("tuitionStatus"):
            paid_ids = [s.pk for s in qs.only("pk", "tuition_total") if s.tuition_status == tuition]
            qs = qs.filter(pk__in=paid_ids)
        return qs

    def get_permissions(self):
        if self.action in ("card", "certificate", "entry_ticket"):
            return [HasRole.with_roles(*DOC_ROLES)()]
        return super().get_permissions()

    def _pdf_or_503(self, template, context, filename):
        try:
            return render_pdf(template, context, filename)
        except PdfUnavailableError as exc:
            return Response(
                {"message": str(exc), "code": "pdf_unavailable"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

    @action(detail=True, methods=["get"], url_path="card")
    def card(self, request, pk=None):
        student = self.get_object()
        return self._pdf_or_503(
            "documents/student_card.html",
            {"student": student, "tenant": student.tenant},
            f"carte-eleve-{student.matricule}.pdf",
        )

    @action(detail=True, methods=["get"], url_path="certificate")
    def certificate(self, request, pk=None):
        student = self.get_object()
        return self._pdf_or_503(
            "documents/certificate.html",
            {
                "student": student,
                "tenant": student.tenant,
                "year": student.tenant.current_academic_year,
                "today": timezone.now().date().isoformat(),
                "number": uuid.uuid4().hex[:8].upper(),
            },
            f"certificat-{student.matricule}.pdf",
        )

    @action(detail=True, methods=["post"], url_path="entry-ticket")
    def entry_ticket(self, request, pk=None):
        student = self.get_object()
        serializer = EntryTicketSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return self._pdf_or_503(
            "documents/entry_ticket.html",
            {
                "student": student,
                "date": serializer.validated_data.get("date") or timezone.now().date(),
                "motif": serializer.validated_data.get("motif"),
                "issued_by": request.user.get_full_name(),
            },
            f"billet-entree-{student.matricule}.pdf",
        )
