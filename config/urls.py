from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.core.views import DashboardStatsView

admin.site.site_header = "SOMA Éducation — Administration"
admin.site.site_title = "SOMA Admin"
admin.site.index_title = "Pilotage de la plateforme"

urlpatterns = [
    path("admin/", admin.site.urls),
    # OpenAPI
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema")),
    # API v1
    path("api/v1/", include("apps.accounts.urls")),
    path("api/v1/", include("apps.tenants.urls")),
    path("api/v1/", include("apps.academics.urls")),
    path("api/v1/", include("apps.students.urls")),
    path("api/v1/", include("apps.teachers.urls")),
    path("api/v1/", include("apps.attendance.urls")),
    path("api/v1/", include("apps.discipline.urls")),
    path("api/v1/", include("apps.finance.urls")),
    path("api/v1/", include("apps.health.urls")),
    path("api/v1/", include("apps.notifications.urls")),
    path("api/v1/", include("apps.library.urls")),
    path("api/v1/", include("apps.grades.urls")),
    path("api/v1/", include("apps.parent_portal.urls")),
    path("api/v1/", include("apps.sync.urls")),
    path("api/v1/", include("apps.messaging.urls")),
    path(
        "api/v1/dashboard/stats",
        DashboardStatsView.as_view(),
        name="dashboard-stats",
    ),
]
