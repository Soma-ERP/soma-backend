from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.grades.views import (
    BulletinConfigView,
    BulletinViewSet,
    EvaluationViewSet,
)

router = DefaultRouter()
router.register("bulletins", BulletinViewSet, basename="bulletin")
router.register("evaluations", EvaluationViewSet, basename="evaluation")

urlpatterns = [
    path("bulletins/config", BulletinConfigView.as_view()),
]
urlpatterns += router.urls
