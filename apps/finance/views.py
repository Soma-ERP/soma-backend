from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.permissions import HasRole
from apps.core.schema import SchemaAPIView
from apps.documents.services import PdfUnavailableError, render_pdf
from apps.finance.models import PaymentReceipt
from apps.finance.serializers import (
    PaymentCreateSerializer,
    PaymentReceiptSerializer,
    SmsReminderSerializer,
)
from apps.students.models import Student

FINANCE_ROLES = (
    "SUPER_ADMIN_SOMA",
    "ADMIN_ETABLISSEMENT",
    "PROVISEUR",
    "INTENDANT",
    "CAISSIER",
    "SECRETAIRE",
)


@extend_schema(tags=["finance"])
class PaymentViewSet(viewsets.GenericViewSet):
    """GET/POST /finance/payments + reçu PDF — append-only."""

    filter_backends = [DjangoFilterBackend]
    permission_classes = [HasRole.with_roles(*FINANCE_ROLES)]
    serializer_class = PaymentReceiptSerializer

    def get_queryset(self):
        qs = PaymentReceipt.objects.select_related("student", "cashier")
        if class_name := self.request.query_params.get("className"):
            qs = qs.filter(student__classroom__name__icontains=class_name)
        if installment := self.request.query_params.get("installment"):
            qs = qs.filter(installment=installment)
        return qs

    def list(self, request):
        qs = self.get_queryset()
        page = self.paginate_queryset(qs)
        if page is not None:
            return self.get_paginated_response(PaymentReceiptSerializer(page, many=True).data)
        return Response(PaymentReceiptSerializer(qs, many=True).data)

    def create(self, request):
        serializer = PaymentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        receipt = serializer.save(
            tenant=request.user.tenant,
            cashier=request.user,
            receipt_number=PaymentReceipt.next_receipt_number(request.user.tenant),
            date=serializer.validated_data.get("date") or timezone.now().date(),
        )
        return Response(PaymentReceiptSerializer(receipt).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"], url_path="receipt")
    def receipt(self, request, pk=None):
        receipt = self.get_object()
        try:
            return render_pdf(
                "documents/receipt.html",
                {"receipt": receipt, "tenant": receipt.tenant},
                f"recu-{receipt.receipt_number}.pdf",
            )
        except PdfUnavailableError as exc:
            return Response(
                {"message": str(exc), "code": "pdf_unavailable"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

    @action(detail=True, methods=["patch"], url_path="verify")
    def verify(self, request, pk=None):
        """Marque un reçu hors-ligne comme vérifié par l'admin."""
        receipt = self.get_object()
        receipt.pending_verification = False
        receipt.verified_by = request.user
        receipt.save(update_fields=["pending_verification", "verified_by"])
        return Response(PaymentReceiptSerializer(receipt).data)


@extend_schema(tags=["finance"])
class ArrearsView(SchemaAPIView):
    """GET /finance/arrears — élèves insolvables / en retard de paiement."""

    permission_classes = [HasRole.with_roles(*FINANCE_ROLES)]

    def get(self, request):
        students = Student.objects.select_related("classroom").filter(
            tuition_total__gt=0, is_archived=False
        )
        data = [
            {
                "studentId": str(s.pk),
                "name": s.name,
                "matricule": s.matricule,
                "className": s.class_name,
                "tuitionTotal": s.tuition_total,
                "tuitionPaid": s.tuition_paid,
                "balance": s.tuition_total - s.tuition_paid,
                "tuitionStatus": s.tuition_status,
                "parentPhone": s.parent_phone,
            }
            for s in students
            if s.tuition_paid < s.tuition_total
        ]
        return Response({"data": data, "meta": {"total": len(data)}})


@extend_schema(tags=["finance"])
class SmsRemindersView(SchemaAPIView):
    """POST /finance/sms-reminders — relance mise en demeure aux parents."""

    permission_classes = [HasRole.with_roles(*FINANCE_ROLES)]

    def post(self, request):
        serializer = SmsReminderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        from apps.messaging.services import dispatch_sms

        students = Student.objects.filter(pk__in=serializer.validated_data["student_ids"])
        queued = 0
        for student in students:
            dispatch_sms(
                to=student.parent_phone,
                template="payment_reminder",
                params={
                    "student": student.name,
                    "amount": student.tuition_total - student.tuition_paid,
                },
                tenant_id=str(student.tenant_id),
            )
            queued += 1
        return Response({"queued": queued}, status=status.HTTP_202_ACCEPTED)
