from django.urls import path

from apps.sync.views import NumberRangesView, SyncPullView, SyncPushView

urlpatterns = [
    path("sync/push", SyncPushView.as_view()),
    path("sync/pull", SyncPullView.as_view()),
    path("sync/number-ranges", NumberRangesView.as_view()),
]
