from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Device, Invite, User


class UserSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    tenant_name = serializers.SerializerMethodField()
    tenant_type = serializers.SerializerMethodField()
    tenant_language_section = serializers.SerializerMethodField()
    has_pin = serializers.BooleanField(read_only=True)
    idle_lock_minutes = serializers.SerializerMethodField()
    pending_invite_id = serializers.SerializerMethodField()
    visible_modules = serializers.SerializerMethodField()
    type_profile = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "name",
            "first_name",
            "last_name",
            "phone",
            "role",
            "status",
            "tenant",
            "tenant_name",
            "tenant_type",
            "tenant_language_section",
            "must_change_password",
            "has_pin",
            "idle_lock_minutes",
            "pending_invite_id",
            "visible_modules",
            "type_profile",
            "date_joined",
        ]
        read_only_fields = fields

    def get_pending_invite_id(self, obj) -> str | None:
        invite = obj.invites.filter(status="pending").first()
        return str(invite.id) if invite else None

    def get_name(self, obj) -> str:
        return obj.get_full_name() or obj.email

    def get_tenant_name(self, obj) -> str | None:
        return str(obj.tenant) if obj.tenant else None

    def get_tenant_type(self, obj) -> str | None:
        return obj.tenant.type if obj.tenant else None

    def get_tenant_language_section(self, obj) -> str | None:
        return obj.tenant.language_section if obj.tenant else None

    def get_idle_lock_minutes(self, obj) -> int:
        return obj.tenant.idle_lock_minutes if obj.tenant else 10

    def get_visible_modules(self, obj) -> list:
        """Modules actifs ∩ droits du rôle — sidebar prête à l'emploi."""
        from apps.tenants.constants import ROLE_VISIBLE_MODULES

        if not obj.tenant:
            return ["dashboard"]
        active = set(
            obj.tenant.tenantmodule_set.filter(is_active=True).values_list(
                "module", flat=True
            )
        ) | {"dashboard"}
        visible = ROLE_VISIBLE_MODULES.get(obj.role)
        return sorted(active) if visible is None else sorted(active & visible)

    def get_type_profile(self, obj) -> dict:
        """Structure propre au type d'établissement (rôles, cycles,
        évaluation, périodes localisées) — le primaire ne voit jamais
        les éléments du secondaire, et inversement."""
        from apps.tenants.constants import get_type_profile

        return get_type_profile(obj.tenant) if obj.tenant else None


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(help_text="Email (ou téléphone à terme)")
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        identifier = attrs["identifier"].strip().lower()
        try:
            user = User.objects.select_related("tenant").get(email=identifier)
        except User.DoesNotExist:
            raise serializers.ValidationError({"identifier": "Identifiants invalides."}) from None

        if user.is_locked:
            raise serializers.ValidationError(
                {"identifier": "Compte verrouillé temporairement (trop d'échecs)."}
            )
        if not user.check_password(attrs["password"]):
            user.register_login_failure()
            raise serializers.ValidationError({"identifier": "Identifiants invalides."})
        if user.status != "active":
            raise serializers.ValidationError(
                {"identifier": "Compte non actif — vérifiez votre invitation."}
            )
        if user.tenant and user.tenant.is_suspended:
            raise serializers.ValidationError(
                {"identifier": "Établissement suspendu — contactez le support SOMA."}
            )

        user.register_login_success()
        attrs["user"] = user
        return attrs


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate_current_password(self, value):
        if not self.context["request"].user.check_password(value):
            raise serializers.ValidationError("Mot de passe actuel incorrect.")
        return value

    def validate_new_password(self, value):
        validate_password(value, user=self.context["request"].user)
        return value


class AcceptInviteSerializer(serializers.Serializer):
    invite_token = serializers.CharField()
    new_password = serializers.CharField(write_only=True)

    def validate_invite_token(self, value):
        try:
            invite = Invite.objects.select_related("user__tenant").get(token=value)
        except Invite.DoesNotExist:
            raise serializers.ValidationError("Invitation invalide.") from None
        if not invite.is_valid:
            raise serializers.ValidationError("Invitation expirée ou déjà utilisée.")
        self.invite = invite
        return value

    def validate_new_password(self, value):
        validate_password(value, user=self.invite.user)
        return value

    def save(self):
        user = self.invite.user
        user.set_password(self.validated_data["new_password"])
        user.status = "active"
        user.must_change_password = False
        user.save(update_fields=["password", "status", "must_change_password"])
        self.invite.status = "accepted"
        self.invite.save(update_fields=["status"])
        return user


class PasswordResetRequestSerializer(serializers.Serializer):
    identifier = serializers.CharField()
    channel = serializers.ChoiceField(choices=["email", "sms"], default="email")


class PasswordResetConfirmSerializer(serializers.Serializer):
    token = serializers.CharField(required=False)
    otp = serializers.CharField(required=False, max_length=6)
    new_password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        if not attrs.get("token") and not attrs.get("otp"):
            raise serializers.ValidationError("token ou otp requis.")
        return attrs

    def validate_new_password(self, value):
        validate_password(value)
        return value


class SetPinSerializer(serializers.Serializer):
    """PUT /auth/pin — définit ou change le PIN. Exige le mot de passe :

    une session déverrouillée seule ne suffit pas à créer/modifier le PIN,
    sinon n'importe qui passant sur un poste ouvert pourrait le voler.
    """

    pin = serializers.RegexField(r"^\d{4,8}$")
    current_password = serializers.CharField(write_only=True)

    def validate_current_password(self, value):
        if not self.context["request"].user.check_password(value):
            raise serializers.ValidationError("Mot de passe incorrect.")
        return value

    def save(self):
        user = self.context["request"].user
        user.set_pin(self.validated_data["pin"])
        return user


class PinUnlockSerializer(serializers.Serializer):
    """POST /auth/unlock — {refreshToken, pin} → {token}.

    Le refresh prouve la session du poste (coffre système), le PIN prouve
    l'utilisateur. Le PIN seul ne crée jamais de session.
    """

    refresh_token = serializers.CharField()
    pin = serializers.CharField()

    def validate(self, attrs):
        from rest_framework_simplejwt.exceptions import TokenError
        from rest_framework_simplejwt.tokens import RefreshToken

        try:
            refresh = RefreshToken(attrs["refresh_token"])
        except TokenError:
            raise serializers.ValidationError(
                {"refreshToken": "Session expirée — reconnectez-vous avec votre mot de passe."}
            ) from None

        try:
            user = User.objects.select_related("tenant").get(pk=refresh["user_id"])
        except User.DoesNotExist:
            raise serializers.ValidationError(
                {"refreshToken": "Utilisateur introuvable."}
            ) from None

        if user.status != "active":
            raise serializers.ValidationError({"pin": "Compte non actif."})
        if not user.has_pin:
            raise serializers.ValidationError(
                {"pin": "Aucun PIN défini — utilisez votre mot de passe."},
                code="pin_not_set",
            )
        if user.pin_is_locked:
            raise serializers.ValidationError(
                {"pin": "PIN verrouillé temporairement (trop d'échecs)."}
            )
        if not user.check_pin(attrs["pin"]):
            user.register_pin_failure()
            raise serializers.ValidationError({"pin": "PIN incorrect."})

        user.register_pin_success()
        attrs["user"] = user
        attrs["refresh"] = refresh
        return attrs


class DeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Device
        fields = ["id", "device_id", "device_name", "platform", "last_seen_at", "created_at"]
        read_only_fields = ["id", "device_id", "last_seen_at", "created_at"]


class DeviceCreateSerializer(serializers.Serializer):
    device_name = serializers.CharField(max_length=120)
    platform = serializers.CharField(max_length=30)


class AdminCreateUserSerializer(serializers.Serializer):
    """POST /tenants/{id}/users — crée un compte invité."""

    name = serializers.CharField(max_length=200)
    email = serializers.EmailField()
    role = serializers.ChoiceField(choices=[c for c in User._meta.get_field("role").choices])
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Un compte existe déjà avec cet email.")
        return value.lower()

    def validate_role(self, value):
        from apps.core.permissions import RESPONSIBLE_ROLES

        if value == "SUPER_ADMIN_SOMA" or value in RESPONSIBLE_ROLES:
            raise serializers.ValidationError(
                "Les rôles de direction sont attribués par SOMA uniquement."
            )
        return value

    def create_user_for_tenant(self, tenant, invited_by):
        first, _, last = self.validated_data["name"].partition(" ")
        return User.objects.create_user(
            email=self.validated_data["email"],
            first_name=first,
            last_name=last,
            phone=self.validated_data.get("phone", ""),
            role=self.validated_data["role"],
            tenant=tenant,
            status="invited",
            must_change_password=True,
        )


def build_token_pair(user):
    """Contract login response: {token, refreshToken, user, mustChangePassword?}"""
    refresh = RefreshToken.for_user(user)
    refresh["role"] = user.role
    refresh["tenant_id"] = str(user.tenant_id) if user.tenant_id else None
    return {
        "token": str(refresh.access_token),
        "refreshToken": str(refresh),
        "user": UserSerializer(user).data,
        "mustChangePassword": user.must_change_password,
    }


class OtpRequestSerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=20)
    purpose = serializers.ChoiceField(
        choices=["login", "link"], required=False, default="login"
    )


class OtpVerifySerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=20)
    code = serializers.CharField(max_length=6, min_length=6)
    purpose = serializers.ChoiceField(
        choices=["login", "link"], required=False, default="login"
    )


class LogoutSerializer(serializers.Serializer):
    """Corps du logout : refresh token à blacklister (optionnel — idempotent)."""

    refresh_token = serializers.CharField(required=False, allow_blank=True)
