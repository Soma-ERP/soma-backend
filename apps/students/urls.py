from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.students.views import (
    AdmissionRequestViewSet,
    PublicAdmissionView,
    StudentViewSet,
)

router = DefaultRouter()
router.register("students", StudentViewSet, basename="student")

router.register("admissions", AdmissionRequestViewSet, basename="admission")

urlpatterns = router.urls + [
    path(
        "public/<uuid:tenant_id>/admissions",
        PublicAdmissionView.as_view(),
        name="public-admission",
    ),
]
