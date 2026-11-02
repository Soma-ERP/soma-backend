from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.finance.views import ArrearsView, PaymentViewSet, SmsRemindersView

router = DefaultRouter()
router.register("finance/payments", PaymentViewSet, basename="payment")

urlpatterns = [
    path("finance/arrears", ArrearsView.as_view()),
    path("finance/sms-reminders", SmsRemindersView.as_view()),
]
urlpatterns += router.urls
