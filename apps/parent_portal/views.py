from rest_framework import status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import HasRole
from apps.grades.models import Grade
from apps.parent_portal.models import (
    ParentAppointment,
    ParentMessage,
    ParentRequest,
)
from apps.parent_portal.serializers import (
    ChildSerializer,
    ParentAppointmentSerializer,
    ParentMessageSerializer,
    ParentRequestSerializer,
)


class IsParent(HasRole):
    allowed_roles = ("PARENT",)


class ParentChildrenView(APIView):
    """GET /parent/children — seulement les enfants du parent connecté."""

    permission_classes = [IsParent]

    def get(self, request):
        return Response(ChildSerializer(request.user.children.all(), many=True).data)


class ChildScopedView(APIView):
    """Base : résout l'enfant scopé au parent — jamais d'accès croisé."""

    permission_classes = [IsParent]

    def _child(self, request, child_id):
        return request.user.children.filter(pk=child_id).first()


class ChildDashboardView(ChildScopedView):
    """GET /parent/children/{id}/dashboard — synthèse enfant."""

    def get(self, request, child_id):
        child = self._child(request, child_id)
        if child is None:
            return Response(
                {"message": "Enfant introuvable.", "code": "not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        from apps.attendance.models import AttendanceRecord, RecordStatus

        absences = AttendanceRecord.objects.filter(
            student=child, status=RecordStatus.ABSENT
        ).count()
        latest_grades = (
            Grade.objects.filter(student=child, published_at__isnull=False)
            .select_related("evaluation__subject")
            .order_by("-published_at")[:5]
        )
        return Response(
            {
                "child": ChildSerializer(child).data,
                "absencesCount": absences,
                "latestGrades": [
                    {
                        "subject": g.evaluation.subject.name,
                        "score": float(g.score),
                        "date": str(g.published_at.date()),
                    }
                    for g in latest_grades
                ],
                "tuitionTotal": child.tuition_total,
                "tuitionPaid": child.tuition_paid,
                "balance": child.tuition_total - child.tuition_paid,
                "tuitionStatus": child.tuition_status,
            }
        )


class ChildAttendanceView(ChildScopedView):
    def get(self, request, child_id):
        child = self._child(request, child_id)
        if child is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        from apps.attendance.serializers import AbsenceRecordSerializer

        records = child.attendance.exclude(status="present")
        return Response(AbsenceRecordSerializer(records, many=True).data)


class ChildGradesView(ChildScopedView):
    def get(self, request, child_id):
        child = self._child(request, child_id)
        if child is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        grades = (
            Grade.objects.filter(student=child, published_at__isnull=False)
            .select_related("evaluation__subject")
            .order_by("-published_at")
        )
        return Response(
            [
                {
                    "subject": g.evaluation.subject.name,
                    "title": g.evaluation.title,
                    "term": g.evaluation.term,
                    "score": float(g.score),
                    "publishedAt": g.published_at,
                }
                for g in grades
            ]
        )


class ChildBulletinsView(ChildScopedView):
    def get(self, request, child_id):
        child = self._child(request, child_id)
        if child is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        # Bulletins disponibles = trimestres avec au moins une note publiée
        terms = (
            Grade.objects.filter(student=child, published_at__isnull=False)
            .values_list("evaluation__term", flat=True)
            .distinct()
        )
        return Response(
            [{"term": t, "url": f"/api/v1/bulletins/{child.pk}/generate"} for t in terms]
        )


class ChildPaymentsView(ChildScopedView):
    def get(self, request, child_id):
        child = self._child(request, child_id)
        if child is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        from apps.finance.serializers import PaymentReceiptSerializer

        return Response(
            {
                "balance": child.tuition_total - child.tuition_paid,
                "tuitionStatus": child.tuition_status,
                "receipts": PaymentReceiptSerializer(child.payments.all(), many=True).data,
            }
        )


class ChildDocumentsView(ChildScopedView):
    def get(self, request, child_id):
        child = self._child(request, child_id)
        if child is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response(
            [
                {"type": "card", "url": f"/api/v1/students/{child.pk}/card"},
                {"type": "certificate", "url": f"/api/v1/students/{child.pk}/certificate"},
            ]
        )


class ParentRequestViewSet(viewsets.ModelViewSet):
    """GET/POST /parent/requests — demandes admin du parent."""

    serializer_class = ParentRequestSerializer
    permission_classes = [IsParent]
    http_method_names = ["get", "post"]

    def get_queryset(self):
        return ParentRequest.objects.filter(parent=self.request.user)

    def perform_create(self, serializer):
        serializer.save(parent=self.request.user)


class ParentAppointmentViewSet(viewsets.ModelViewSet):
    serializer_class = ParentAppointmentSerializer
    permission_classes = [IsParent]
    http_method_names = ["get", "post"]

    def get_queryset(self):
        return ParentAppointment.objects.filter(parent=self.request.user)

    def perform_create(self, serializer):
        serializer.save(parent=self.request.user)


class ParentMessageViewSet(viewsets.ModelViewSet):
    serializer_class = ParentMessageSerializer
    permission_classes = [IsParent]
    http_method_names = ["get", "post"]

    def get_queryset(self):
        return ParentMessage.objects.filter(parent=self.request.user)

    def perform_create(self, serializer):
        serializer.save(parent=self.request.user, from_parent=True)


class ParentNotificationsView(APIView):
    """GET /parent/notifications — notifications push du parent."""

    permission_classes = [IsParent]

    def get(self, request):
        from apps.notifications.serializers import NotificationSerializer

        notifs = request.user.notifications.order_by("-created_at")[:50]
        return Response(NotificationSerializer(notifs, many=True).data)
