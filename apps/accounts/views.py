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

from apps.accounts.models import Device, OtpCode, OtpPurpose, PasswordResetToken, User
from apps.accounts.serializers import (
    AcceptInviteSerializer,
    ChangePasswordSerializer,
    DeviceCreateSerializer,
    DeviceSerializer,
    LoginSerializer,
    LogoutSerializer,
    OtpRequestSerializer,
    OtpVerifySerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    PinUnlockSerializer,
    SetPinSerializer,
    UserSerializer,
    build_token_pair,
)
from apps.accounts.services import create_password_reset


@extend_schema(tags=["auth"])
def _client_ip(request):
    """IP réelle derrière proxy (X-Forwarded-For) sinon REMOTE_ADDR."""
    xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return (xff.split(",")[0].strip() or request.META.get("REMOTE_ADDR")) or None


class LoginView(APIView):
    serializer_class = LoginSerializer
    permission_classes = [AllowAny]
    throttle_scope = "login"  # anti brute-force : 10 tentatives/min/IP

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]

        # Traçabilité + activation : la 1re connexion d'un utilisateur du
        # tenant marque l'activation réelle de l'établissement.
        now = timezone.now()
        user.last_login = now
        user.last_login_ip = _client_ip(request)
        user.save(update_fields=["last_login", "last_login_ip"])
        tenant = user.tenant
        if tenant and tenant.activated_at is None:
            tenant.activated_at = now
            tenant.save(update_fields=["activated_at"])

        return Response(build_token_pair(user))


@extend_schema(tags=["auth"])
class ParentRequestOtpView(APIView):
    serializer_class = OtpRequestSerializer
    """POST /auth/parent/request-otp — code SMS 6 chiffres (login passwordless / liaison).

    Réponse toujours générique : on ne révèle ni l'existence du compte ni
    l'éligibilité du numéro. Le SMS n'est envoyé que si le numéro correspond :
    - purpose=login → un compte PARENT avec ce téléphone ;
    - purpose=link  → un élève dont le contact parent est ce numéro.
    """

    permission_classes = [AllowAny]
    throttle_scope = "otp"

    def post(self, request):
        serializer = OtpRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        phone = serializer.validated_data["phone"].strip()
        purpose = serializer.validated_data["purpose"]

        if OtpCode.resend_allowed(phone, purpose) and self._eligible(phone, purpose):
            code = OtpCode.issue(phone, purpose)
            from apps.messaging.services import dispatch_sms

            dispatch_sms(
                to=phone,
                template="SOMA : votre code de vérification est {code} (valide 5 min).",
                params={"code": code},
            )
            data = {
                "message": "Si ce numéro est connu, un code a été envoyé.",
                "resendAfter": OtpCode.RESEND_COOLDOWN_SECONDS,
            }
            if settings.DEBUG:
                data["devCode"] = code
            return Response(data)
        return Response(
            {
                "message": "Si ce numéro est connu, un code a été envoyé.",
                "resendAfter": OtpCode.RESEND_COOLDOWN_SECONDS,
            }
        )

    @staticmethod
    def _eligible(phone, purpose):
        if purpose == OtpPurpose.LINK:
            from apps.students.models import Student

            return Student.all_objects.filter(parent_phone=phone).exists()
        return User.objects.filter(phone=phone, role="PARENT").exists()


@extend_schema(tags=["auth"])
class ParentVerifyOtpView(APIView):
    serializer_class = OtpVerifySerializer
    """POST /auth/parent/verify-otp — échange le code contre une session JWT.

    purpose=login → {token, refreshToken, user} (même contrat que /auth/login)
    purpose=link  → {verified: true} — la liaison se fait ensuite via
                    POST /parent/children/link (fenêtre de 10 min).
    """

    permission_classes = [AllowAny]
    throttle_scope = "otp"

    def post(self, request):
        serializer = OtpVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        phone = serializer.validated_data["phone"].strip()
        purpose = serializer.validated_data["purpose"]

        otp = OtpCode.objects.filter(
            phone=phone, purpose=purpose, consumed_at__isnull=True
        ).first()
        if otp is None or not otp.verify(serializer.validated_data["code"]):
            return Response(
                {"message": "Code invalide ou expiré.", "code": "invalid_otp"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if purpose == OtpPurpose.LINK:
            return Response({"verified": True})

        user = User.objects.filter(phone=phone, role="PARENT").first()
        if user is None:
            return Response(
                {"message": "Aucun compte parent pour ce numéro.", "code": "not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        user.register_login_success()
        return Response(build_token_pair(user))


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
    serializer_class = LogoutSerializer
    def post(self, request):
        refresh_token = request.data.get("refresh_token")
        if refresh_token:
            # Token déjà invalide → logout idempotent
            with contextlib.suppress(Exception):
                RefreshToken(refresh_token).blacklist()
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=["auth"])
class LogoutAllView(APIView):
    serializer_class = LogoutSerializer
    """POST /auth/logout-all — déconnexion globale : refresh blacklisté +
    tous les postes de l'utilisateur révoqués (poste volé/perdu)."""

    def post(self, request):
        refresh_token = request.data.get("refreshToken") or request.data.get("refresh_token")
        if refresh_token:
            with contextlib.suppress(Exception):
                RefreshToken(refresh_token).blacklist()
        Device.objects.filter(user=request.user, revoked_at__isnull=True).update(
            revoked_at=timezone.now()
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=["auth"])
class MeView(APIView):
    serializer_class = UserSerializer
    def get(self, request):
        return Response(UserSerializer(request.user).data)


@extend_schema(tags=["auth"])
class ChangePasswordView(APIView):
    serializer_class = ChangePasswordSerializer
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.must_change_password = False
        request.user.save(update_fields=["password", "must_change_password"])
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=["auth"])
class AcceptInviteView(APIView):
    serializer_class = AcceptInviteSerializer
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = AcceptInviteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(build_token_pair(user))


@extend_schema(tags=["auth"])
class PasswordResetView(APIView):
    serializer_class = PasswordResetRequestSerializer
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
    serializer_class = PasswordResetConfirmSerializer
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
    serializer_class = SetPinSerializer
    """PUT /auth/pin — définit/remplace le PIN (exige le mot de passe)."""

    def put(self, request):
        serializer = SetPinSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({"hasPin": True})


@extend_schema(tags=["auth"])
class PinUnlockView(APIView):
    serializer_class = PinUnlockSerializer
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
        if getattr(self, "swagger_fake_view", False):
            return Device.objects.none()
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
        # Activation atomique : l'app desktop reçoit sa licence signée
        # (modules, quota, fenêtre hors-ligne) dans la même réponse.
        from apps.tenants.license import issue_license_token

        return Response(
            {
                "deviceId": device.device_id,
                "licenseToken": issue_license_token(request.user),
                "offlineDaysAllowed": settings.SOMA["OFFLINE_MAX_DAYS"],
            },
            status=status.HTTP_201_CREATED,
        )

    def destroy(self, request, *args, **kwargs):
        device = self.get_object()
        device.revoke()
        return Response(status=status.HTTP_204_NO_CONTENT)
