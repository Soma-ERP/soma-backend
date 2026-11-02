import contextlib
import uuid

from django.conf import settings
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from apps.accounts.models import Device, PasswordResetToken, User
from apps.accounts.serializers import (
    AcceptInviteSerializer,
    ChangePasswordSerializer,
    DeviceCreateSerializer,
    DeviceSerializer,
    LoginSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    PinUnlockSerializer,
    SetPinSerializer,
    UserSerializer,
    build_token_pair,
)
from apps.accounts.services import create_password_reset


@extend_schema(tags=["auth"])
class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(build_token_pair(serializer.validated_data["user"]))


@extend_schema(tags=["auth"])
class RefreshView(TokenRefreshView):
    """Contract: {refreshToken} → {token, refreshToken?}"""

    def post(self, request, *args, **kwargs):
        # Le parser camelCase convertit refreshToken → refresh_token
        serializer = self.get_serializer(data={"refresh": request.data.get("refresh_token")})
        serializer.is_valid(raise_exception=True)
        data = {"token": serializer.validated_data["access"]}
        # ROTATE_REFRESH_TOKENS=True → un nouveau refresh est émis à chaque appel.
        if "refresh" in serializer.validated_data:
            data["refreshToken"] = serializer.validated_data["refresh"]
        return Response(data)


@extend_schema(tags=["auth"])
class LogoutView(APIView):
    def post(self, request):
        refresh_token = request.data.get("refresh_token")
        if refresh_token:
            # Token déjà invalide → logout idempotent
            with contextlib.suppress(Exception):
                RefreshToken(refresh_token).blacklist()
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=["auth"])
class MeView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)


@extend_schema(tags=["auth"])
class ChangePasswordView(APIView):
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.must_change_password = False
        request.user.save(update_fields=["password", "must_change_password"])
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=["auth"])
class AcceptInviteView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = AcceptInviteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(build_token_pair(user))


@extend_schema(tags=["auth"])
class PasswordResetView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        # Réponse identique que le compte existe ou non (anti-énumération).
        user = User.objects.filter(
            email__iexact=serializer.validated_data["identifier"].strip()
        ).first()
        if user:
            create_password_reset(user, channel=serializer.validated_data["channel"])
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=["auth"])
class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        lookup = (
            {"token": serializer.validated_data["token"]}
            if serializer.validated_data.get("token")
            else {"otp": serializer.validated_data["otp"], "channel": "sms"}
        )
        reset = PasswordResetToken.objects.filter(**lookup).first()
        if not reset or not reset.is_valid:
            return Response(
                {"message": "Token expiré ou invalide.", "code": "invalid_token"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        reset.user.set_password(serializer.validated_data["new_password"])
        reset.user.save(update_fields=["password"])
        reset.used_at = timezone.now()
        reset.save(update_fields=["used_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=["auth"])
class SetPinView(APIView):
    """PUT /auth/pin — définit/remplace le PIN (exige le mot de passe)."""

    def put(self, request):
        serializer = SetPinSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({"hasPin": True})


@extend_schema(tags=["auth"])
class PinUnlockView(APIView):
    """POST /auth/unlock — déverrouille l'interface après verrouillage idle.

    {refreshToken, pin} → {token, refreshToken}. Le PIN seul ne suffit pas :
    le refresh du poste est toujours requis.
    """

    permission_classes = [AllowAny]

    def post(self, request):
        serializer = PinUnlockSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        refresh = serializer.validated_data["refresh"]
        return Response(
            {
                "token": str(refresh.access_token),
                "refreshToken": str(refresh),
            }
        )


@extend_schema(tags=["devices"])
class DeviceViewSet(viewsets.GenericViewSet, mixins.CreateModelMixin, mixins.DestroyModelMixin):
    """POST /devices (max 3 postes/utilisateur), DELETE /devices/{id}."""

    serializer_class = DeviceSerializer

    def get_queryset(self):
        user = self.request.user
        if user.role in ("SUPER_ADMIN_SOMA", "ADMIN_ETABLISSEMENT"):
            qs = Device.objects.select_related("user")
            return qs if user.role == "SUPER_ADMIN_SOMA" else qs.filter(user__tenant=user.tenant)
        return Device.objects.filter(user=user)

    def create(self, request, *args, **kwargs):
        serializer = DeviceCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        active = Device.objects.filter(user=request.user, revoked_at__isnull=True).count()
        if active >= settings.SOMA["MAX_DEVICES_PER_USER"]:
            return Response(
                {"message": "Nombre maximum de postes atteint.", "code": "device_limit"},
                status=status.HTTP_409_CONFLICT,
            )
        device = Device.objects.create(
            user=request.user,
            device_id=uuid.uuid4().hex,
            last_seen_at=timezone.now(),
            **serializer.validated_data,
        )
        return Response({"deviceId": device.device_id}, status=status.HTTP_201_CREATED)

    def destroy(self, request, *args, **kwargs):
        device = self.get_object()
        device.revoke()
        return Response(status=status.HTTP_204_NO_CONTENT)
