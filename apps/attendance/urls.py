from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.attendance.views import AbsenceViewSet, RollCallView

router = DefaultRouter()
router.register("attendance/absences", AbsenceViewSet, basename="absence")

urlpatterns = [
    path("attendance/roll-calls", RollCallView.as_view()),
]
urlpatterns += router.urls
