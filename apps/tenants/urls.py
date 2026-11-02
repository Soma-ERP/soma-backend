from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.tenants.extra_views import (
    InstallerLatestView,
    LicenseStatusView,
    ResendInviteView,
    TenantActivationFileView,
    TenantExportView,
    TenantSubjectCoefficientsView,
    TenantTypeView,
)
from apps.tenants.views import (
    ModuleCatalogView,
    OnboardingView,
    TenantModuleViewSet,
    TenantViewSet,
)

router = DefaultRouter()
router.register("tenants", TenantViewSet, basename="tenant")
router.register("tenant/modules", TenantModuleViewSet, basename="tenant-module")

urlpatterns = [
    path("modules", ModuleCatalogView.as_view()),
    path("onboarding/status", OnboardingView.as_view()),
    path("onboarding/profile", OnboardingView.as_view(), name="onboarding-profile"),
    path("onboarding/structure", OnboardingView.as_view(), name="onboarding-structure"),
    path("onboarding/complete", OnboardingView.as_view()),
    path("license/status", LicenseStatusView.as_view()),
    path("installers/latest", InstallerLatestView.as_view()),
    path("invites/<uuid:invite_id>/resend", ResendInviteView.as_view()),
    path("tenants/<uuid:tenant_id>/export", TenantExportView.as_view()),
    path("tenants/<uuid:tenant_id>/activation-file", TenantActivationFileView.as_view()),
    path("tenant/type", TenantTypeView.as_view()),
    path("tenant/subject-coefficients", TenantSubjectCoefficientsView.as_view()),
]
urlpatterns += router.urls
