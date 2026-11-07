from rest_framework.routers import DefaultRouter

from apps.academics.views import (
    AcademicYearViewSet,
    ClassroomViewSet,
    CycleViewSet,
    SubjectViewSet,
)

router = DefaultRouter()
router.register("academic-years", AcademicYearViewSet, basename="academic-year")
router.register("cycles", CycleViewSet, basename="cycle")
router.register("classrooms", ClassroomViewSet, basename="classroom")
router.register("subjects", SubjectViewSet, basename="subject")

urlpatterns = router.urls
