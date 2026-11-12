from datetime import timedelta

from django.contrib import admin, messages
from django.utils import timezone
from django.utils.html import format_html

from apps.accounts.models import User
from apps.tenants.models import SubscriptionReminder, Tenant, TenantModule


class TenantModuleInline(admin.TabularInline):
    model = TenantModule
    extra = 0


class TenantUserInline(admin.TabularInline):
    """Comptes de l'établissement — lecture seule (gérés via leurs accès)."""

    model = User
    extra = 0
    fields = ("email", "first_name", "last_name", "role", "status", "last_login")
    readonly_fields = fields
    can_delete = False
    ordering = ("role", "first_name")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "country",
        "type",
        "language_section",
        "filiere",
        "responsable_link",
        "sub_accounts_count",
        "plan",
        "subscription_status",
        "subscription_ends_at",
        "activated_at",
        "is_active",
        "trial_ends_at",
    )
    list_filter = (
        "country",
        "type",
        "language_section",
        "filiere",
        "plan",
        "subscription_status",
        "is_active",
    )
    search_fields = ("name", "display_name", "email", "city")
    inlines = [TenantModuleInline, TenantUserInline]
    actions = ("suspendre", "reactiver", "prolonger_essai_30j", "renouveler_1an")
    date_hierarchy = "created_at"

    @admin.display(description="Responsable", ordering="name")
    def responsable_link(self, tenant):
        admin_user = (
            User.objects.filter(tenant=tenant, role="ADMIN_ETABLISSEMENT")
            .order_by("date_joined")
            .first()
        )
        if not admin_user:
            return "—"
        return format_html(
            "{} <small>({})</small>",
            admin_user.get_full_name() or admin_user.email,
            admin_user.email,
        )

    @admin.display(description="Sous-comptes")
    def sub_accounts_count(self, tenant):
        count = User.objects.filter(tenant=tenant).exclude(role="ADMIN_ETABLISSEMENT").count()
        return count

    @admin.action(description="Suspendre les établissements sélectionnés")
    def suspendre(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f"{updated} établissement(s) suspendu(s).", messages.WARNING)

    @admin.action(description="Réactiver les établissements sélectionnés")
    def reactiver(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f"{updated} établissement(s) réactivé(s).")

    @admin.action(description="Prolonger l'essai de 30 jours")
    def prolonger_essai_30j(self, request, queryset):
        for tenant in queryset:
            base = tenant.trial_ends_at or timezone.now()
            tenant.trial_ends_at = max(base, timezone.now()) + timedelta(days=30)
            tenant.save(update_fields=["trial_ends_at"])
        self.message_user(request, f"{queryset.count()} essai(s) prolongé(s) de 30 jours.")

    @admin.action(description="Renouveler l'abonnement (+1 an)")
    def renouveler_1an(self, request, queryset):
        """Prolonge depuis la fin actuelle (ou maintenant si déjà expiré)
        — jamais de jour perdu. Remet le statut à « active »."""
        for tenant in queryset:
            base = max(tenant.subscription_ends_at or timezone.now(), timezone.now())
            tenant.subscription_ends_at = base + timedelta(days=365)
            tenant.subscription_started_at = timezone.now()
            tenant.subscription_status = "active"
            tenant.save(
                update_fields=[
                    "subscription_ends_at",
                    "subscription_started_at",
                    "subscription_status",
                ]
            )
        self.message_user(request, f"{queryset.count()} abonnement(s) renouvelé(s) 1 an.")


@admin.register(SubscriptionReminder)
class SubscriptionReminderAdmin(admin.ModelAdmin):
    """Journal d'audit des rappels envoyés — lecture seule."""

    list_display = ("tenant", "threshold_days", "ends_at", "sent_to", "created_at")
    list_filter = ("threshold_days", "tenant")
    search_fields = ("tenant__name", "sent_to")
    date_hierarchy = "created_at"
    readonly_fields = ("tenant", "threshold_days", "ends_at", "sent_to", "created_at")

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(TenantModule)
class TenantModuleAdmin(admin.ModelAdmin):
    list_display = ("tenant", "module", "is_active", "activated_at")
    list_filter = ("module", "is_active")
    actions = ("activer", "desactiver")

    @admin.action(description="Activer les modules")
    def activer(self, request, queryset):
        queryset.update(is_active=True)

    @admin.action(description="Désactiver les modules")
    def desactiver(self, request, queryset):
        queryset.update(is_active=False)
