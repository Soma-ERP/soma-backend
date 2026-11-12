import uuid

from django.conf import settings
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.response import Response

from apps.core.permissions import HasRole
from apps.core.schema import SchemaAPIView
from apps.documents.services import PdfUnavailableError, render_pdf
from apps.students.models import AdmissionRequest, Student
from apps.students.serializers import (
    AdmissionRequestSerializer,
    EntryTicketSerializer,
    PublicAdmissionSerializer,
    StudentSerializer,
)
from apps.tenants.models import Tenant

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

    def perform_create(self, serializer):
        from apps.students.services import check_student_quota

        check_student_quota(self.request.user.tenant)
        student = serializer.save()
        if student.parent_email:
            self._notify_parent(student)

    def _notify_parent(self, student):
        """Mail de confirmation d'inscription + lien app mobile (env PARENT_APP_URL)."""
        from apps.core.emails import send_html_mail

        tenant = student.tenant
        lang = {"anglophone": "en", "bilingue": "bi"}.get(
            tenant.language_section, "fr"
        )
        subjects = {
            "fr": f"Inscription de {student.name} — {tenant}",
            "en": f"{student.name} enrolment — {tenant}",
            "bi": f"Inscription de {student.name} / Enrolment — {tenant}",
        }
        send_html_mail(
            subject=subjects[lang],
            template="parent_welcome",
            context={
                "tenant_name": str(tenant),
                "parent_name": student.parent_name,
                "student_name": student.name,
                "class_name": student.class_name,
                "app_url": getattr(settings, "PARENT_APP_URL", ""),
                "lang": lang,
            },
            recipient_list=[student.parent_email],
        )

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


@extend_schema(tags=["students"], request=PublicAdmissionSerializer)
class PublicAdmissionView(SchemaAPIView):
    """POST /public/{tenant_id}/admissions — candidature depuis le site web (sans auth)."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def post(self, request, tenant_id):
        tenant = Tenant.objects.filter(pk=tenant_id, is_active=True).first()
        if tenant is None:
            return Response(
                {"message": "Établissement introuvable.", "code": "tenant_not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = PublicAdmissionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(tenant=tenant)
        return Response(
            {"message": "Votre demande a bien été transmise à l'établissement."},
            status=status.HTTP_201_CREATED,
        )


@extend_schema(tags=["students"])
class AdmissionRequestViewSet(viewsets.ModelViewSet):
    """GET/PATCH /admissions — demandes d'inscription à traiter (admin/secrétariat)."""

    serializer_class = AdmissionRequestSerializer
    permission_classes = [HasRole.with_roles("ADMIN_ETABLISSEMENT", "SECRETAIRE")]
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        return AdmissionRequest.objects.select_related("tenant")
