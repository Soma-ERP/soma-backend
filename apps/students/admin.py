from django.contrib import admin, messages

from apps.students.models import AdmissionRequest, Student


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("name", "matricule", "tenant", "gender", "status", "tuition_total")
    list_filter = ("status", "gender")
    search_fields = ("name", "matricule", "parent_name")


@admin.register(AdmissionRequest)
class AdmissionRequestAdmin(admin.ModelAdmin):
    """Boîte de réception des candidatures publiques — traitement par le
    secrétariat ou le super-admin (cross-tenant)."""

    list_display = (
        "name",
        "desired_class",
        "parent_name",
        "parent_phone",
        "tenant",
        "status",
        "created_at",
    )
    list_filter = ("status", "tenant")
    search_fields = ("name", "parent_name", "parent_phone")
    date_hierarchy = "created_at"
    readonly_fields = (
        "name", "gender", "dob", "desired_class", "parent_name",
        "parent_phone", "message", "created_at", "updated_at",
    )
    actions = ("accepter", "rejeter", "remettre_en_attente")

    @admin.action(description="Marquer acceptée(s)")
    def accepter(self, request, queryset):
        n = queryset.update(status=AdmissionRequest.ACCEPTED)
        self.message_user(request, f"{n} demande(s) acceptée(s).")

    @admin.action(description="Marquer rejetée(s)")
    def rejeter(self, request, queryset):
        n = queryset.update(status=AdmissionRequest.REJECTED)
        self.message_user(request, f"{n} demande(s) rejetée(s).", messages.WARNING)

    @admin.action(description="Remettre en attente")
    def remettre_en_attente(self, request, queryset):
        queryset.update(status=AdmissionRequest.PENDING)
