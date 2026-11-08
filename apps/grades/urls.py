from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.grades.views import (
    BulletinConfigView,
    BulletinViewSet,
    EvaluationViewSet,
    GradeViewSet,
    ExamPaperViewSet,
)

router = DefaultRouter()
router.register("bulletins", BulletinViewSet, basename="bulletin")
router.register("evaluations", EvaluationViewSet, basename="evaluation")
router.register("grades", GradeViewSet, basename="grade")
router.register("exam-papers", ExamPaperViewSet, basename="exam-paper")

urlpatterns = [
    path("bulletins/config", BulletinConfigView.as_view()),
]
urlpatterns += router.urls
