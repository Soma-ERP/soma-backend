from django.db.models import Count, F, Q, Sum
from django.db.models.functions import Coalesce, TruncMonth
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response

from apps.academics.models import AcademicYear
from apps.core.schema import SchemaAPIView


@extend_schema(tags=["dashboard"])
class DashboardStatsView(SchemaAPIView):
    """GET /dashboard/stats?academicYear= — agrégats de l'écran d'accueil.

    Tous les compteurs sont calculés sur les modèles tenant-scopés réels
    (contextvar tenant posée par le middleware JWT).
    """

    def get(self, request):
        from apps.academics.models import Classroom, Subject
        from apps.accounts.models import User
        from apps.attendance.models import AttendanceRecord, RollCall
        from apps.discipline.models import DisciplineSanction
        from apps.finance.models import PaymentReceipt
        from apps.grades.models import Evaluation, ExamPaper
        from apps.health.models import NurseConsultation
        from apps.students.models import Student

        tenant = request.user.tenant
        today = timezone.now().date()
        year_name = request.query_params.get("academicYear")
        year = AcademicYear.objects.filter(name=year_name).first() if year_name else None
        year_filter = {"academic_year": year} if year else {}

        staff = User.objects.filter(tenant=tenant)
        role_counts = staff.aggregate(
            teachers=Count("pk", filter=Q(role__in=("ENSEIGNANT", "INSTITUTEUR"))),
            users=Count("pk"),
        )

        students = Student.objects.filter(**year_filter)
        gender = students.aggregate(
            girls=Count("pk", filter=Q(gender="F")),
            boys=Count("pk", filter=Q(gender="M")),
        )
        arrears = (
            students.annotate(paid=Coalesce(Sum("payments__amount"), 0))
            .filter(paid__lt=F("tuition_total"))
            .count()
        )
        due = students.aggregate(due=Coalesce(Sum("tuition_total"), 0))["due"]
        collected = PaymentReceipt.objects.filter(**year_filter).aggregate(
            total=Coalesce(Sum("amount"), 0)
        )["total"]

        today_records = AttendanceRecord.objects.filter(roll_call__date=today)
        attendance = today_records.aggregate(
            presents=Count("pk", filter=Q(status="present")),
            absents=Count("pk", filter=Q(status="absent")),
            lates=Count("pk", filter=Q(status="retard")),
        )
        enrolled = students.count()
        presents = attendance["presents"]
        presence_rate = round(presents * 100 / enrolled, 1) if enrolled else 0

        monthly = (
            PaymentReceipt.objects.filter(**year_filter)
            .annotate(month=TruncMonth("date"))
            .values("month")
            .annotate(
                total=Sum("amount"),
                bank=Coalesce(Sum("amount", filter=Q(payment_method="Virement / Banque")), 0),
            )
            .order_by("month")
        )
        monthly_receipts = [
            {
                "month": row["month"].strftime("%Y-%m"),
                "label": row["month"].strftime("%b."),
                "total": row["total"],
                "bank": row["bank"],
                "cash": row["total"] - row["bank"],
            }
            for row in monthly
        ]

        return Response(
            {
                "academicYear": year.name if year else tenant.current_academic_year,
                "serverDate": today.isoformat(),
                # Effectifs
                "studentsTotal": enrolled,
                "studentsGirls": gender["girls"],
                "studentsBoys": gender["boys"],
                "classroomsTotal": Classroom.objects.count(),
                "subjectsTotal": Subject.objects.count(),
                "teachersTotal": role_counts["teachers"],
                "usersTotal": role_counts["users"],
                # Présence du jour
                "presentsToday": presents,
                "absentsToday": attendance["absents"],
                "latesToday": attendance["lates"],
                "rollCallsToday": RollCall.objects.filter(date=today).count(),
                "presenceRatePercent": presence_rate,
                "absencesToJustify": AttendanceRecord.objects.filter(
                    status="absent", is_justified=False
                ).count(),
                # Finances
                "totalDue": due,
                "totalCollected": collected,
                "recoveryRatePercent": round(collected * 100 / due, 1) if due else 0,
                "arrearsCount": arrears,
                "monthlyReceipts": monthly_receipts,
                # Alertes métier
                "disciplineAlerts": DisciplineSanction.objects.exclude(
                    status="Levé"
                ).count(),
                "evaluationsTotal": Evaluation.objects.count(),
                "evaluationsValidated": Evaluation.objects.filter(
                    status="validated"
                ).count(),
                "pendingEvaluations": Evaluation.objects.filter(status="pending").count(),
                "papersPendingVisa": ExamPaper.objects.filter(
                    status="visa_pending"
                ).count(),
                "healthVisitsToday": NurseConsultation.objects.filter(date=today).count(),
            }
        )
