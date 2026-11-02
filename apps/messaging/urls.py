from django.urls import path

from apps.messaging.views import BatchSmsView, SendSmsView

urlpatterns = [
    path("messaging/sms", SendSmsView.as_view()),
    path("messaging/sms/batch", BatchSmsView.as_view()),
]
