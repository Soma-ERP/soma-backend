from django.contrib import admin

from apps.discipline.models import DisciplineSanction


@admin.register(DisciplineSanction)
class DisciplineSanctionAdmin(admin.ModelAdmin):
    list_display = ("student", "sanction_type", "date", "status", "points_deducted")
    list_filter = ("sanction_type", "status", "date")
    search_fields = ("student__name", "motif")
