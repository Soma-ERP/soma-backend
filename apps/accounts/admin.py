from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from apps.accounts.models import Device, Invite, PasswordResetToken, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ("email",)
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

    @admin.action(description="Débloquer les comptes (échecs de connexion)")
    def debloquer(self, request, queryset):
        updated = queryset.update(failed_login_attempts=0, locked_until=None)
        self.message_user(request, f"{updated} compte(s) débloqué(s).")

    @admin.action(description="Désactiver les comptes sélectionnés")
    def desactiver(self, request, queryset):
        updated = queryset.update(status="suspended")
        self.message_user(request, f"{updated} compte(s) désactivé(s).")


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
    list_display = ("device_name", "user", "platform", "last_seen_at", "revoked_at")
    list_filter = ("platform",)


@admin.register(PasswordResetToken)
class PasswordResetTokenAdmin(admin.ModelAdmin):
    list_display = ("user", "channel", "expires_at", "used_at")
    readonly_fields = ("token", "otp")
