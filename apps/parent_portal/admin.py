from django.contrib import admin

from apps.parent_portal.models import ParentAppointment, ParentMessage, ParentRequest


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
    list_display = ("parent", "from_parent", "read", "created_at")
    list_filter = ("from_parent", "read")
