from django.db.models import Count, Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import AcademicYear


@extend_schema(tags=["dashboard"])
class DashboardStatsView(APIView):
    """GET /dashboard/stats?academicYear= — agrégats de l'écran d'accueil.

    Les compteurs reflètent les modèles déjà implémentés ; les indicateurs
    des modules non encore livrés (élèves, paiements, absences) renvoient 0
    et seront câblés avec leurs apps respectives.
    """

    def get(self, request):
        tenant = request.user.tenant
        year = None
        if year_name := request.query_params.get("academicYear"):
            year = AcademicYear.objects.filter(name=year_name).first()

        from apps.accounts.models import User

        staff = User.objects.filter(tenant=tenant)
        role_counts = staff.aggregate(
            teachers=Count("pk", filter=Q(role__in=("ENSEIGNANT", "INSTITUTEUR"))),
            users=Count("pk"),
        )

        return Response(
            {
                "academicYear": year.name if year else tenant.current_academic_year,
                "studentsTotal": 0,  # app students — à câbler
                "studentsGirls": 0,
                "studentsBoys": 0,
                "teachersTotal": role_counts["teachers"],
                "usersTotal": role_counts["users"],
                "recoveryRatePercent": 0,  # app finance — à câbler
                "absencesToday": 0,  # app attendance — à câbler
                "lateEvaluations": 0,  # app grades — à câbler
                "disciplineAlerts": 0,  # app discipline — à câbler
                "serverDate": timezone.now().date().isoformat(),
            }
        )
