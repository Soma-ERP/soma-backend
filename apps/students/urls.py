from rest_framework.routers import DefaultRouter

from apps.students.views import StudentViewSet

router = DefaultRouter()
router.register("students", StudentViewSet, basename="student")

urlpatterns = router.urls
