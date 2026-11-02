from rest_framework.routers import DefaultRouter

from apps.teachers.views import TeacherMeViewSet, TeacherViewSet

router = DefaultRouter()
router.register("teachers", TeacherViewSet, basename="teacher")
router.register("teachers/me", TeacherMeViewSet, basename="teacher-me")

urlpatterns = router.urls
