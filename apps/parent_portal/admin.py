from django.contrib import admin

from apps.parent_portal.models import (
    Guardian,
    ParentAppointment,
    ParentMessage,
    ParentPayment,
    ParentPushToken,
    ParentRequest,
)


@admin.register(ParentRequest)
class ParentRequestAdmin(admin.ModelAdmin):
    list_display = ("parent", "child", "request_type", "status", "handled_by", "created_at")
    list_filter = ("request_type", "status")
    search_fields = ("parent__email", "details")


@admin.register(ParentAppointment)
class ParentAppointmentAdmin(admin.ModelAdmin):
    list_display = ("parent", "child", "staff_member", "requested_at", "confirmed_at", "status")
    list_filter = ("status", "requested_at")


@admin.register(ParentMessage)
class ParentMessageAdmin(admin.ModelAdmin):
    list_display = ("parent", "child", "motif", "from_parent", "read", "created_at")
    list_filter = ("from_parent", "read", "motif")


@admin.register(ParentPayment)
class ParentPaymentAdmin(admin.ModelAdmin):
    list_display = ("parent", "child", "amount", "method", "status", "provider_ref", "created_at")
    list_filter = ("method", "status", "tenant")
    search_fields = ("parent__email", "provider_ref", "child__name")
    readonly_fields = ("provider_ref",)


@admin.register(Guardian)
class GuardianAdmin(admin.ModelAdmin):
    list_display = ("parent", "child", "level", "tenant")
    list_filter = ("level", "tenant")
    search_fields = ("parent__email", "child__name")


@admin.register(ParentPushToken)
class ParentPushTokenAdmin(admin.ModelAdmin):
    list_display = ("parent", "platform", "tenant", "created_at")
    list_filter = ("platform", "tenant")
    search_fields = ("parent__email",)
