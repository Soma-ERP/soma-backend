from django.contrib import admin

from apps.messaging.models import SmsMessage


@admin.register(SmsMessage)
class SmsMessageAdmin(admin.ModelAdmin):
    list_display = ("to", "template", "status", "sent_at", "created_at")
    list_filter = ("status", "template")
    search_fields = ("to", "body")
    readonly_fields = ("created_at", "updated_at")
