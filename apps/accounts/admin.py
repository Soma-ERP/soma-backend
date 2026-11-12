from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from apps.accounts.models import Device, Invite, OtpCode, PasswordResetToken, User

# Gouvernance : l'équipe SOMA gère uniquement les responsables d'établissement
# (ses clients). Les sous-comptes (secrétaire, censeur, enseignant…) sont
# créés et administrés par le responsable — visibles ici en lecture seule.
MANAGED_BY_SOMA = ("SUPER_ADMIN_SOMA", "ADMIN_ETABLISSEMENT")


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ("tenant", "role", "email")
    list_display = (
        "email",
        "first_name",
        "last_name",
        "role",
        "etablissement",
        "type_etablissement",
        "section",
        "ville",
        "status",
    )
    list_filter = ("role", "status", "tenant__type", "tenant__language_section", "tenant")
    search_fields = ("email", "first_name", "last_name", "tenant__name", "tenant__display_name")
    list_select_related = ("tenant",)
    actions = ("debloquer", "desactiver")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Identité", {"fields": ("first_name", "last_name", "phone")}),
        ("SOMA", {"fields": ("role", "tenant", "status", "must_change_password")}),
        ("Sécurité", {"fields": ("failed_login_attempts", "locked_until", "last_login_ip")}),
        (
            "Permissions",
            {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "role", "tenant", "password1", "password2"),
            },
        ),
    )

    @admin.display(description="Établissement", ordering="tenant__name")
    def etablissement(self, obj):
        return obj.tenant or "—"

    @admin.display(description="Type", ordering="tenant__type")
    def type_etablissement(self, obj):
        return obj.tenant.get_type_display() if obj.tenant_id else "—"

    @admin.display(description="Section", ordering="tenant__language_section")
    def section(self, obj):
        return obj.tenant.get_language_section_display() if obj.tenant_id else "—"

    @admin.display(description="Ville", ordering="tenant__city")
    def ville(self, obj):
        return obj.tenant.city if obj.tenant_id else "—"

    def _managed(self, queryset):
        """Comptes gérés par SOMA : responsables d'établissement uniquement."""
        return queryset.filter(role__in=MANAGED_BY_SOMA)

    def has_change_permission(self, request, obj=None):
        if (
            obj is not None
            and obj.pk != request.user.pk
            and obj.role not in MANAGED_BY_SOMA
        ):
            return False
        return super().has_change_permission(request, obj)

    def formfield_for_choice_field(self, db_field, request, **kwargs):
        if db_field.name == "role":
            kwargs["choices"] = [
                choice for choice in db_field.choices if choice[0] in MANAGED_BY_SOMA
            ]
        return super().formfield_for_choice_field(db_field, request, **kwargs)

    @admin.action(description="Débloquer les responsables (échecs de connexion)")
    def debloquer(self, request, queryset):
        updated = self._managed(queryset).update(
            failed_login_attempts=0, locked_until=None
        )
        self.message_user(
            request,
            f"{updated} responsable(s) débloqué(s) — les sous-comptes relèvent de leur établissement.",
        )

    @admin.action(description="Désactiver les responsables sélectionnés")
    def desactiver(self, request, queryset):
        updated = self._managed(queryset).update(status="suspended")
        self.message_user(
            request,
            f"{updated} responsable(s) désactivé(s) — les sous-comptes relèvent de leur établissement.",
        )


@admin.register(Invite)
class InviteAdmin(admin.ModelAdmin):
    list_display = ("user", "channel", "status", "expires_at", "created_at")
    list_filter = ("status", "channel")
    actions = ("renvoyer",)

    @admin.action(description="Renvoyer les invitations sélectionnées")
    def renvoyer(self, request, queryset):
        from apps.accounts.services import send_invite

        for invite in queryset:
            send_invite(invite)
        self.message_user(request, f"{queryset.count()} invitation(s) renvoyée(s).")


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("device_name", "user", "tenant_display", "platform", "last_seen_at", "revoked_at")
    list_filter = ("platform", "revoked_at")
    search_fields = ("device_name", "device_id", "user__email", "user__tenant__name")
    actions = ("revoquer",)
    readonly_fields = ("device_id",)

    @admin.display(description="Établissement")
    def tenant_display(self, obj):
        return obj.user.tenant

    @admin.action(description="Révoquer les postes sélectionnés")
    def revoquer(self, request, queryset):
        from django.utils import timezone

        updated = queryset.filter(revoked_at__isnull=True).update(
            revoked_at=timezone.now()
        )
        self.message_user(request, f"{updated} poste(s) révoqué(s).")


@admin.register(PasswordResetToken)
class PasswordResetTokenAdmin(admin.ModelAdmin):
    list_display = ("user", "channel", "expires_at", "used_at")
    readonly_fields = ("token", "otp")


@admin.register(OtpCode)
class OtpCodeAdmin(admin.ModelAdmin):
    """Audit des codes OTP — lecture seule (les codes restent hashés)."""

    list_display = ("phone", "purpose", "attempts", "consumed_at", "expires_at", "created_at")
    list_filter = ("purpose",)
    search_fields = ("phone",)
    readonly_fields = ("phone", "purpose", "code_hash", "attempts", "consumed_at", "expires_at")

    def has_add_permission(self, request, obj=None):
        return False
