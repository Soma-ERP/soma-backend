from django.contrib import admin

from apps.finance.models import FeeInstallment, PaymentReceipt


@admin.register(PaymentReceipt)
class PaymentReceiptAdmin(admin.ModelAdmin):
    list_display = (
        "receipt_number", "student", "amount", "payment_method",
        "date", "academic_year", "pending_verification", "cashier",
    )
    list_filter = ("payment_method", "academic_year", "pending_verification", "date")
    search_fields = ("receipt_number", "student__name")
    readonly_fields = ("device_id", "created_offline")
    actions = ("marquer_verifie",)

    @admin.action(description="Marquer comme vérifiés")
    def marquer_verifie(self, request, queryset):
        updated = queryset.update(pending_verification=False, verified_by=request.user)
        self.message_user(request, f"{updated} reçu(s) vérifié(s).")


@admin.register(FeeInstallment)
class FeeInstallmentAdmin(admin.ModelAdmin):
    list_display = ("name", "amount", "due_date", "tenant")
    list_filter = ("due_date",)
