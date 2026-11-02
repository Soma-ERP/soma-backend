from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from apps.accounts.models import Device, Invite, PasswordResetToken, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ("email",)
    list_display = ("email", "first_name", "last_name", "role", "tenant", "status")
    list_filter = ("role", "status", "tenant")
    search_fields = ("email", "first_name", "last_name")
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


@admin.register(Invite)
class InviteAdmin(admin.ModelAdmin):
    list_display = ("user", "channel", "status", "expires_at", "created_at")
    list_filter = ("status", "channel")


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("device_name", "user", "platform", "last_seen_at", "revoked_at")
    list_filter = ("platform",)


@admin.register(PasswordResetToken)
class PasswordResetTokenAdmin(admin.ModelAdmin):
    list_display = ("user", "channel", "expires_at", "used_at")
    readonly_fields = ("token", "otp")
