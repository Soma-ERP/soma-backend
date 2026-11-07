from django.contrib import admin

from apps.teachers.models import (
    PedagogicalFollowUp,
    Teacher,
    TeacherAssignment,
    TimetableSlot,
)


class AssignmentInline(admin.TabularInline):
    model = TeacherAssignment
    extra = 0


@admin.register(Teacher)
class TeacherAdmin(admin.ModelAdmin):
    list_display = ("name", "matricule", "tenant", "department", "status", "quota_hours")
    list_filter = ("department", "status")
    search_fields = ("name", "matricule")
    inlines = [AssignmentInline]


admin.site.register(TimetableSlot)
admin.site.register(PedagogicalFollowUp)


admin.site.register(TeacherAssignment)
