from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.accounts.views import (
    AcceptInviteView,
    ChangePasswordView,
    DeviceViewSet,
    LoginView,
    LogoutAllView,
    LogoutView,
    MeView,
    ParentRequestOtpView,
    ParentVerifyOtpView,
    PasswordResetConfirmView,
    PasswordResetView,
    PinUnlockView,
    RefreshView,
    SetPinView,
)

router = DefaultRouter()
router.register("devices", DeviceViewSet, basename="device")

urlpatterns = [
    path("auth/login", LoginView.as_view()),
    path("auth/refresh", RefreshView.as_view()),
    path("auth/logout", LogoutView.as_view()),
    path("auth/logout-all", LogoutAllView.as_view()),
    path("auth/me", MeView.as_view()),
    path("auth/change-password", ChangePasswordView.as_view()),
    path("auth/accept-invite", AcceptInviteView.as_view()),
    path("auth/password-reset", PasswordResetView.as_view()),
    path("auth/password-reset/confirm", PasswordResetConfirmView.as_view()),
    path("auth/pin", SetPinView.as_view()),
    path("auth/unlock", PinUnlockView.as_view()),
    path("auth/parent/request-otp", ParentRequestOtpView.as_view()),
    path("auth/parent/verify-otp", ParentVerifyOtpView.as_view()),
]

urlpatterns += router.urls
