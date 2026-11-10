from django.contrib import admin

from apps.grades.models import (
    BulletinConfig,
    Evaluation,
    ExamPaper,
    Grade,
    HistoricalGrade,
)


@admin.register(Evaluation)
class EvaluationAdmin(admin.ModelAdmin):
    list_display = ("title", "classroom", "subject", "teacher", "date", "status", "grades_locked")
    list_filter = ("status", "term", "academic_year", "grades_locked")
    search_fields = ("title", "classroom__name", "teacher__name")
    actions = ("verrouiller",)

    @admin.action(description="Verrouiller les notes des évaluations")
    def verrouiller(self, request, queryset):
        queryset.update(grades_locked=True)


@admin.register(Grade)
class GradeAdmin(admin.ModelAdmin):
    list_display = ("student", "evaluation", "score", "created_by", "published_at")
    list_filter = ("evaluation__term", "evaluation__academic_year")
    search_fields = ("student__name",)


@admin.register(ExamPaper)
class ExamPaperAdmin(admin.ModelAdmin):
    list_display = ("title", "teacher", "classroom", "sequence", "status")
    list_filter = ("status", "sequence")
    search_fields = ("title", "teacher__name")


@admin.register(BulletinConfig)
class BulletinConfigAdmin(admin.ModelAdmin):
    list_display = ("template", "show_conduct", "show_absences", "show_signature")


@admin.register(HistoricalGrade)
class HistoricalGradeAdmin(admin.ModelAdmin):
    """Journal d'audit des notes — LECTURE SEULE. Chaque modification de
    note (enseignant, correction, publication) y est tracée avec l'auteur."""

    list_display = (
        "student",
        "evaluation",
        "score",
        "history_date",
        "history_user",
        "history_type",
        "change_reason",
    )
    list_filter = ("history_type",)
    search_fields = ("change_reason",)
    date_hierarchy = "history_date"
    ordering = ("-history_date",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
