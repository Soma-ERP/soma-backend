from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.parent_portal.views import (
    ChildAttendanceView,
    ChildBulletinsView,
    ChildDashboardView,
    ChildDetailView,
    ChildDisciplineView,
    ChildDocumentsView,
    ChildGradesView,
    ChildGuardiansView,
    ChildHistoryView,
    ChildPaymentInitiateView,
    ChildPaymentsView,
    ChildTimetableView,
    ParentAppointmentViewSet,
    ParentChildrenView,
    ParentLinkChildView,
    ParentMessageViewSet,
    ParentNotificationsView,
    ParentPaymentStatusView,
    ParentPushTokenView,
    ParentRequestViewSet,
)

router = DefaultRouter()
router.register("parent/requests", ParentRequestViewSet, basename="parent-request")
router.register("parent/appointments", ParentAppointmentViewSet, basename="parent-appointment")
router.register("parent/messages", ParentMessageViewSet, basename="parent-message")

urlpatterns = [
    path("parent/children", ParentChildrenView.as_view()),
    path("parent/children/link", ParentLinkChildView.as_view()),
    path("parent/children/<uuid:child_id>", ChildDetailView.as_view()),
    path("parent/children/<uuid:child_id>/dashboard", ChildDashboardView.as_view()),
    path("parent/children/<uuid:child_id>/discipline", ChildDisciplineView.as_view()),
    path("parent/children/<uuid:child_id>/attendance", ChildAttendanceView.as_view()),
    path("parent/children/<uuid:child_id>/grades", ChildGradesView.as_view()),
    path("parent/children/<uuid:child_id>/bulletins", ChildBulletinsView.as_view()),
    path("parent/children/<uuid:child_id>/payments", ChildPaymentsView.as_view()),
    path("parent/children/<uuid:child_id>/documents", ChildDocumentsView.as_view()),
    path("parent/children/<uuid:child_id>/timetable", ChildTimetableView.as_view()),
    path("parent/children/<uuid:child_id>/history", ChildHistoryView.as_view()),
    path("parent/children/<uuid:child_id>/guardians", ChildGuardiansView.as_view()),
    path(
        "parent/children/<uuid:child_id>/payments/initiate",
        ChildPaymentInitiateView.as_view(),
    ),
    path("parent/payments/<uuid:payment_id>/status", ParentPaymentStatusView.as_view()),
    path("parent/push-token", ParentPushTokenView.as_view()),
    path("parent/notifications", ParentNotificationsView.as_view()),
]
urlpatterns += router.urls
