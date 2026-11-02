from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.parent_portal.views import (
    ChildAttendanceView,
    ChildBulletinsView,
    ChildDashboardView,
    ChildDocumentsView,
    ChildGradesView,
    ChildPaymentsView,
    ParentAppointmentViewSet,
    ParentChildrenView,
    ParentMessageViewSet,
    ParentNotificationsView,
    ParentRequestViewSet,
)

router = DefaultRouter()
router.register("parent/requests", ParentRequestViewSet, basename="parent-request")
router.register("parent/appointments", ParentAppointmentViewSet, basename="parent-appointment")
router.register("parent/messages", ParentMessageViewSet, basename="parent-message")

urlpatterns = [
    path("parent/children", ParentChildrenView.as_view()),
    path("parent/children/<uuid:child_id>/dashboard", ChildDashboardView.as_view()),
    path("parent/children/<uuid:child_id>/attendance", ChildAttendanceView.as_view()),
    path("parent/children/<uuid:child_id>/grades", ChildGradesView.as_view()),
    path("parent/children/<uuid:child_id>/bulletins", ChildBulletinsView.as_view()),
    path("parent/children/<uuid:child_id>/payments", ChildPaymentsView.as_view()),
    path("parent/children/<uuid:child_id>/documents", ChildDocumentsView.as_view()),
    path("parent/notifications", ParentNotificationsView.as_view()),
]
urlpatterns += router.urls
