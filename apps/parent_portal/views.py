from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.response import Response

from apps.core.permissions import HasRole
from apps.core.schema import SchemaAPIView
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
from apps.students.models import Student


class IsParent(HasRole):
    allowed_roles = ("PARENT",)


def _parent_link_candidates(phone=None, matricule=None, school_code=None):
    qs = Student.all_objects.all()
    if phone:
        return qs.filter(parent_phone=phone)
    return qs.filter(matricule=matricule, tenant__display_name__iexact=school_code)


def _term_averages(child):
    """Moyennes par période + rang dans la classe — alimente la courbe
    de l'écran « Détail secondaire » (moyenne → moyenne, rang → rang)."""
    from django.db.models import Avg

    qs = Grade.all_objects.filter(
        student__classroom_id=child.classroom_id, published_at__isnull=False
    )
    per_student = (
        qs.values("evaluation__term", "student_id")
        .annotate(avg=Avg("score"))
        .order_by("evaluation__term")
    )
    terms = {}
    for row in per_student:
        terms.setdefault(row["evaluation__term"], []).append(
            (row["student_id"], float(row["avg"]))
        )
    out = []
    for term, avgs in terms.items():
        own = next((a for sid, a in avgs if sid == child.pk), None)
        if own is None:
            continue
        rank = 1 + sum(1 for _, a in avgs if a > own)
        out.append(
            {
                "term": term,
                "average": round(own, 2),
                "rank": rank,
                "classSize": len(avgs),
            }
        )
    return out


def _parent_children(user):
    """Enfants du parent — TOUS tenants confondus (famille multi-écoles).

    Périmètre = parent_user direct OU lien Guardian (co-parent délégué) ;
    on contourne le TenantScopedManager qui limiterait au tenant du compte.
    """
    from django.db.models import Q

    return Student.all_objects.filter(
        Q(parent_user=user) | Q(guardians__parent=user)
    ).distinct()


def _child_permissions(request, child):
    """Permissions effectives du demandeur sur cet enfant.

    parent_user direct → droits complets ; Guardian → selon son niveau.
    """
    if child.parent_user_id == request.user.pk:
        return {
            "viewGrades": True, "viewAttendance": True, "viewDiscipline": True,
            "viewHealth": True, "payFees": True, "bookAppointments": True,
            "messageStaff": True, "adminRequests": True,
        }
    guardian = child.guardians.filter(parent=request.user).first()
    if guardian:
        return guardian.effective_permissions()
    return {}


def _require_perm(request, child, perm):
    """403 si le guardian n'a pas la permission demandée."""
    if not _child_permissions(request, child).get(perm):
        return Response(
            {"message": "Permission refusée.", "code": "forbidden"},
            status=status.HTTP_403_FORBIDDEN,
        )
    return None


class ParentChildrenView(SchemaAPIView):
    """GET /parent/children — seulement les enfants du parent connecté."""

    permission_classes = [IsParent]

    def get(self, request):
        return Response(
            ChildSerializer(_parent_children(request.user), many=True).data
        )


class ParentLinkChildView(SchemaAPIView):
    """POST /parent/children/link — rattacher un enfant à son compte.

    Deux preuves acceptées (maquette écran 24) :
    - {"phone": "+237..."} : un OTP purpose=link consommé < 10 min sur ce numéro ;
    - {"matricule": "E-001", "schoolCode": "LBY"} : connaissance du matricule
      + code de l'école (tenant.display_name, insensible à la casse).
    """

    permission_classes = [IsParent]
    throttle_scope = "otp"

    def post(self, request):
        phone = (request.data.get("phone") or "").strip()
        matricule = (request.data.get("matricule") or "").strip()
        school_code = (request.data.get("school_code") or "").strip()

        if phone:
            if not self._recent_link_otp(phone):
                return Response(
                    {"message": "Vérifiez d'abord ce numéro par code SMS.", "code": "otp_required"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            students = _parent_link_candidates(phone=phone)
        elif matricule and school_code:
            students = _parent_link_candidates(
                matricule=matricule, school_code=school_code
            )
        else:
            return Response(
                {"message": "Fournir phone, ou matricule + schoolCode.", "code": "validation_error"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        students = list(students)
        if not students:
            return Response(
                {"message": "Aucun enfant trouvé.", "code": "child_not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        already = [s for s in students if s.parent_user_id not in (None, request.user.pk)]
        if already:
            return Response(
                {"message": "Enfant déjà rattaché à un autre compte.", "code": "already_linked"},
                status=status.HTTP_409_CONFLICT,
            )
        linked = []
        for s in students:
            if s.parent_user_id is None:
                s.parent_user = request.user
                s.save(update_fields=["parent_user"])
            linked.append(s)
        return Response(
            {"linked": ChildSerializer(linked, many=True).data},
            status=status.HTTP_200_OK,
        )

    @staticmethod
    def _recent_link_otp(phone):
        from datetime import timedelta

        from apps.accounts.models import OtpCode, OtpPurpose

        return OtpCode.objects.filter(
            phone=phone,
            purpose=OtpPurpose.LINK,
            consumed_at__gte=timezone.now() - timedelta(minutes=10),
        ).exists()


class ChildScopedView(SchemaAPIView):
    """Base : résout l'enfant scopé au parent — jamais d'accès croisé."""

    permission_classes = [IsParent]

    def _child(self, request, child_id):
        return _parent_children(request.user).filter(pk=child_id).first()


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

        absences = AttendanceRecord.all_objects.filter(
            student=child, status=RecordStatus.ABSENT
        ).count()
        latest_grades = (
            Grade.all_objects.filter(student=child, published_at__isnull=False)
            .select_related("evaluation__subject")
            .order_by("-published_at")[:5]
        )
        return Response(
            {
                "child": ChildSerializer(child).data,
                "absencesCount": absences,
                "termAverages": _term_averages(child),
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
        from apps.attendance.models import AttendanceRecord
        from apps.attendance.serializers import AbsenceRecordSerializer

        records = AttendanceRecord.all_objects.filter(student=child).exclude(
            status="present"
        )
        return Response(AbsenceRecordSerializer(records, many=True).data)


class ChildGradesView(ChildScopedView):
    def get(self, request, child_id):
        child = self._child(request, child_id)
        if child is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        grades = (
            Grade.all_objects.filter(student=child, published_at__isnull=False)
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
            Grade.all_objects.filter(student=child, published_at__isnull=False)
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
        from apps.finance.models import PaymentReceipt
        from apps.finance.serializers import PaymentReceiptSerializer

        receipts = PaymentReceipt.all_objects.filter(student=child)
        return Response(
            {
                "balance": child.tuition_total - child.tuition_paid,
                "tuitionStatus": child.tuition_status,
                "receipts": PaymentReceiptSerializer(receipts, many=True).data,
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
        if getattr(self, "swagger_fake_view", False):
            return ParentRequest.all_objects.none()
        return ParentRequest.all_objects.filter(parent=self.request.user)

    def perform_create(self, serializer):
        child = serializer.validated_data.get("child")
        if child is not None:
            denied = _require_perm(self.request, child, "adminRequests")
            if denied:
                from rest_framework.exceptions import PermissionDenied

                raise PermissionDenied("Permission refusée.")
        # Le tenant = l'école de l'enfant → le staff concerné voit la demande
        serializer.save(
            parent=self.request.user,
            tenant=child.tenant if child else self.request.user.tenant,
        )


class ParentAppointmentViewSet(viewsets.ModelViewSet):
    serializer_class = ParentAppointmentSerializer
    permission_classes = [IsParent]
    http_method_names = ["get", "post"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ParentAppointment.all_objects.none()
        return ParentAppointment.all_objects.filter(parent=self.request.user)

    def perform_create(self, serializer):
        child = serializer.validated_data.get("child")
        if child is not None:
            denied = _require_perm(self.request, child, "bookAppointments")
            if denied:
                from rest_framework.exceptions import PermissionDenied

                raise PermissionDenied("Permission refusée.")
        serializer.save(
            parent=self.request.user,
            tenant=child.tenant if child else self.request.user.tenant,
        )


class ParentMessageViewSet(viewsets.ModelViewSet):
    serializer_class = ParentMessageSerializer
    permission_classes = [IsParent]
    http_method_names = ["get", "post"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ParentMessage.all_objects.none()
        return ParentMessage.all_objects.filter(parent=self.request.user)

    def perform_create(self, serializer):
        child = serializer.validated_data.get("child")
        if child is not None:
            denied = _require_perm(self.request, child, "messageStaff")
            if denied:
                from rest_framework.exceptions import PermissionDenied

                raise PermissionDenied("Permission refusée.")
        serializer.save(
            parent=self.request.user,
            tenant=child.tenant if child else self.request.user.tenant,
            from_parent=True,
        )


class ParentNotificationsView(SchemaAPIView):
    """GET /parent/notifications — notifications push du parent."""

    permission_classes = [IsParent]

    def get(self, request):
        from apps.notifications.models import Notification
        from apps.notifications.serializers import NotificationSerializer

        notifs = Notification.all_objects.filter(user=request.user).order_by(
            "-created_at"
        )[:50]
        return Response(NotificationSerializer(notifs, many=True).data)


class ChildDetailView(ChildScopedView):
    """GET /parent/children/{id} — fiche enfant + permissions déléguées."""

    def get(self, request, child_id):
        child = self._child(request, child_id)
        if child is None:
            return Response(
                {"message": "Enfant introuvable.", "code": "not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        data = ChildSerializer(child).data
        data["classroom"] = child.class_name
        data["conductScore"] = child.conduct_score
        data["unjustifiedAbsencesHours"] = float(child.unjustified_absences_hours)
        data["permissions"] = _child_permissions(request, child)
        data["school"] = {
            "name": child.tenant.name,
            "country": child.tenant.country,
            "currency": child.tenant.currency,
            "timezoneName": child.tenant.timezone_name,
            "locale": child.tenant.locale,
            "languageSection": child.tenant.language_section,
            "type": child.tenant.type,
        }
        return Response(data)


class ChildTimetableView(ChildScopedView):
    """GET /parent/children/{id}/timetable — emploi du temps de la classe."""

    def get(self, request, child_id):
        child = self._child(request, child_id)
        if child is None:
            return Response(
                {"message": "Enfant introuvable.", "code": "not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        if child.classroom_id is None:
            return Response([])
        from apps.teachers.models import TimetableSlot

        slots = (
            TimetableSlot.all_objects.filter(classroom_id=child.classroom_id)
            .select_related("subject", "teacher")
            .order_by("day", "start_time")
        )
        teacher_name = lambda s: (  # noqa: E731
            getattr(s.teacher, "name", "")
            or f"{s.teacher.first_name} {s.teacher.last_name}".strip()
        )
        return Response(
            [
                {
                    "day": s.day,
                    "startTime": s.start_time,
                    "endTime": s.end_time,
                    "subject": s.subject.name,
                    "room": s.room,
                    "teacherName": teacher_name(s),
                }
                for s in slots
            ]
        )


class ChildHistoryView(ChildScopedView):
    """GET /parent/children/{id}/history — parcours toutes années,
    y compris dans d'anciennes écoles (lecture seule)."""

    def get(self, request, child_id):
        child = self._child(request, child_id)
        if child is None:
            return Response(
                {"message": "Enfant introuvable.", "code": "not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        from apps.academics.models import PromotionDecision

        decisions = (
            PromotionDecision.all_objects.filter(student=child)
            .select_related(
                "promotion__source_year", "from_classroom", "to_classroom", "tenant"
            )
            .order_by("-promotion__source_year__name")
        )
        history = [
            {
                "academicYear": d.promotion.source_year.name,
                "className": d.from_classroom.name if d.from_classroom else "",
                "schoolName": d.tenant.name,
                "decision": d.status,
                "toClassName": d.to_classroom.name if d.to_classroom else "",
                "status": "closed",
                "readOnly": d.tenant_id != child.tenant_id,
            }
            for d in decisions
        ]
        # Année en cours en tête
        history.insert(
            0,
            {
                "academicYear": child.academic_year.name
                if child.academic_year
                else child.tenant.current_academic_year,
                "className": child.class_name,
                "schoolName": child.tenant.name,
                "decision": None,
                "toClassName": "",
                "status": "current",
                "readOnly": False,
            },
        )
        return Response(history)


class ChildDisciplineView(ChildScopedView):
    """GET /parent/children/{id}/discipline — sanctions de l'enfant."""

    def get(self, request, child_id):
        child = self._child(request, child_id)
        if child is None:
            return Response(
                {"message": "Enfant introuvable.", "code": "not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        from apps.discipline.models import DisciplineSanction
        from apps.discipline.serializers import DisciplineSanctionSerializer

        sanctions = DisciplineSanction.all_objects.filter(student=child).order_by(
            "-date"
        )
        return Response(
            {
                "childId": str(child.pk),
                "conductScore": child.conduct_score,
                "sanctions": DisciplineSanctionSerializer(sanctions, many=True).data,
            }
        )


class ChildPaymentInitiateView(ChildScopedView):
    """POST /parent/children/{id}/payments/initiate — MoMo / Orange / carte.

    Stub agrégateur : la transaction reste « pending » jusqu'au branchement
    d'un vrai prestataire (CinetPay/NotchPay). Le reçu officiel est émis
    uniquement après confirmation.
    """

    def post(self, request, child_id):
        child = self._child(request, child_id)
        if child is None:
            return Response(
                {"message": "Enfant introuvable.", "code": "not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        denied = _require_perm(request, child, "payFees")
        if denied:
            return denied
        from apps.parent_portal.models import ParentPayment

        amount = request.data.get("amount")
        method = request.data.get("method")
        phone = (request.data.get("phone") or "").strip()
        if not amount or method not in ParentPayment.Method.values or not phone:
            return Response(
                {
                    "message": "amount, method (momo|orange|card) et phone requis.",
                    "code": "validation_error",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        payment = ParentPayment.objects.create(
            parent=request.user,
            child=child,
            tenant=child.tenant,
            amount=int(amount),
            method=method,
            phone=phone,
        )
        return Response(
            {
                "paymentId": str(payment.pk),
                "status": payment.status,
                "providerRef": payment.provider_ref,
            },
            status=status.HTTP_202_ACCEPTED,
        )


class ParentPaymentStatusView(SchemaAPIView):
    """GET /parent/payments/{id}/status — suivi de la transaction."""

    permission_classes = [IsParent]

    def get(self, request, payment_id):
        from apps.parent_portal.models import ParentPayment

        payment = ParentPayment.all_objects.filter(
            pk=payment_id, parent=request.user
        ).first()
        if payment is None:
            return Response(
                {"message": "Paiement introuvable.", "code": "not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(
            {
                "paymentId": str(payment.pk),
                "status": payment.status,
                "amount": payment.amount,
                "method": payment.method,
                "providerRef": payment.provider_ref,
                "createdAt": payment.created_at,
            }
        )


class ChildGuardiansView(ChildScopedView):
    """GET/POST /parent/children/{id}/guardians — co-parents & tuteurs."""

    def _get_or_404(self, request, child_id):
        child = self._child(request, child_id)
        if child is None:
            return None, Response(
                {"message": "Enfant introuvable.", "code": "not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        return child, None

    def get(self, request, child_id):
        from apps.parent_portal.serializers import GuardianSerializer

        child, err = self._get_or_404(request, child_id)
        if err:
            return err
        return Response(
            GuardianSerializer(child.guardians.all(), many=True).data
        )

    def post(self, request, child_id):
        from apps.accounts.models import User
        from apps.parent_portal.models import Guardian
        from apps.parent_portal.serializers import GuardianSerializer

        child, err = self._get_or_404(request, child_id)
        if err:
            return err
        # Seul le parent principal (ou un guardian admin) peut déléguer
        if not _child_permissions(request, child).get("adminRequests"):
            return Response(
                {"message": "Permission refusée.", "code": "forbidden"},
                status=status.HTTP_403_FORBIDDEN,
            )
        phone = (request.data.get("phone") or "").strip()
        level = request.data.get("level") or Guardian.Level.READONLY
        guardian_user = User.objects.filter(phone=phone, role="PARENT").first()
        if guardian_user is None:
            return Response(
                {"message": "Aucun compte parent pour ce numéro.", "code": "not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        if guardian_user.pk == request.user.pk:
            return Response(
                {"message": "Vous êtes déjà le parent principal.", "code": "validation_error"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        guardian, created = Guardian.all_objects.get_or_create(
            parent=guardian_user,
            child=child,
            defaults={
                "tenant": child.tenant,
                "level": level,
                "permissions": request.data.get("permissions") or {},
            },
        )
        if not created:
            guardian.level = level
            if request.data.get("permissions"):
                guardian.permissions = request.data["permissions"]
            guardian.save()
        return Response(
            GuardianSerializer(guardian).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class ParentPushTokenView(SchemaAPIView):
    """POST /parent/push-token — enregistre le token FCM/APNs (upsert).
    DELETE /parent/push-token — désenregistre {token}."""

    permission_classes = [IsParent]

    def post(self, request):
        from apps.parent_portal.models import ParentPushToken

        token = (request.data.get("token") or "").strip()
        platform = request.data.get("platform") or "android"
        if not token:
            return Response(
                {"message": "token requis.", "code": "validation_error"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        ParentPushToken.all_objects.update_or_create(
            token=token,
            defaults={
                "parent": request.user,
                "platform": platform,
                "tenant": request.user.tenant,
            },
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    def delete(self, request):
        from apps.parent_portal.models import ParentPushToken

        ParentPushToken.all_objects.filter(
            token=request.data.get("token"), parent=request.user
        ).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
