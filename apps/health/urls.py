from rest_framework.routers import DefaultRouter

from apps.health.views import MedicalRecordViewSet, NurseConsultationViewSet

router = DefaultRouter()
router.register("health/medical-records", MedicalRecordViewSet, basename="medical-record")
router.register("health/consultations", NurseConsultationViewSet, basename="consultation")

urlpatterns = router.urls
