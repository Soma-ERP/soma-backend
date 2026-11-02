from rest_framework.routers import DefaultRouter

from apps.discipline.views import DisciplineSanctionViewSet

router = DefaultRouter()
router.register("discipline/sanctions", DisciplineSanctionViewSet, basename="sanction")

urlpatterns = router.urls
