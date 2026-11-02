from django.contrib import admin

from apps.academics.models import AcademicYear, Classroom, Cycle, Subject


@admin.register(AcademicYear)
class AcademicYearAdmin(admin.ModelAdmin):
    list_display = ("name", "tenant", "status", "is_current", "start_date", "end_date")
    list_filter = ("status", "is_current")


@admin.register(Classroom)
class ClassroomAdmin(admin.ModelAdmin):
    list_display = ("name", "tenant", "level", "cycle", "capacity", "is_active")
    list_filter = ("level", "cycle")


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("name", "tenant", "code", "coefficient", "is_active")


admin.site.register(Cycle)
