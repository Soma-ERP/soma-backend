from django.contrib import admin

from apps.health.models import MedicalRecord, NurseConsultation


@admin.register(MedicalRecord)
class MedicalRecordAdmin(admin.ModelAdmin):
    list_display = ("student", "blood_group", "condition", "status", "eps_status", "last_visit_date")
    list_filter = ("status", "eps_status", "blood_group")
    search_fields = ("student__name", "allergies")


@admin.register(NurseConsultation)
class NurseConsultationAdmin(admin.ModelAdmin):
    list_display = ("student", "date", "time", "decision", "nurse")
    list_filter = ("decision", "date")
    search_fields = ("student__name", "motif")
