from django.contrib import admin

from apps.academics.models import (
    AcademicYear,
    Classroom,
    Cycle,
    Promotion,
    PromotionDecision,
    Subject,
)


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


@admin.register(Promotion)
class PromotionAdmin(admin.ModelAdmin):
    list_display = ("id", "source_year", "target_year", "status", "published_at", "tenant")
    list_filter = ("status", "source_year")


@admin.register(PromotionDecision)
class PromotionDecisionAdmin(admin.ModelAdmin):
    list_display = ("student", "from_classroom", "to_classroom", "status", "promotion")
    list_filter = ("status",)
    search_fields = ("student__name",)
