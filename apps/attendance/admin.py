from django.contrib import admin

from apps.attendance.models import AttendanceRecord, RollCall


class RecordInline(admin.TabularInline):
    model = AttendanceRecord
    extra = 0


@admin.register(RollCall)
class RollCallAdmin(admin.ModelAdmin):
    list_display = ("teacher", "class_name", "subject", "date", "time_slot")
    list_filter = ("date", "class_name")
    inlines = [RecordInline]


@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(admin.ModelAdmin):
    list_display = ("student", "roll_call", "status", "is_justified")
    list_filter = ("status", "is_justified")
