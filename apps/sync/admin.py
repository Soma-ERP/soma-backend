from django.contrib import admin

from apps.sync.models import (
    DeviceSyncAlert,
    DeviceSyncState,
    NumberRange,
    PushReceipt,
    SyncChangeLog,
)


@admin.register(SyncChangeLog)
class SyncChangeLogAdmin(admin.ModelAdmin):
    list_display = ("entity", "entity_id", "action", "seq", "origin_device", "server_timestamp")
    list_filter = ("entity", "action")
    readonly_fields = ("payload",)


@admin.register(DeviceSyncState)
class DeviceSyncStateAdmin(admin.ModelAdmin):
    list_display = ("device", "watermark", "last_pull_at", "last_push_at")


@admin.register(DeviceSyncAlert)
class DeviceSyncAlertAdmin(admin.ModelAdmin):
    """Journal des alertes « poste non synchronisé » — lecture seule."""

    list_display = ("device", "tenant", "alert_key", "last_seen_ref", "sent_at")
    list_filter = ("alert_key", "tenant")
    search_fields = ("device__device_name", "tenant__name")
    readonly_fields = ("device", "tenant", "alert_key", "last_seen_ref", "sent_at")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(PushReceipt)
class PushReceiptAdmin(admin.ModelAdmin):
    list_display = ("device", "entity", "action", "device_seq", "status", "conflict_reason")
    list_filter = ("status", "entity")
    readonly_fields = ("idempotency_key",)


@admin.register(NumberRange)
class NumberRangeAdmin(admin.ModelAdmin):
    list_display = ("device", "document_type", "range_start", "range_end", "next_available")
    list_filter = ("document_type",)
