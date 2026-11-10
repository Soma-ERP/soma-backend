from datetime import timedelta

from django.contrib import admin, messages
from django.utils import timezone
from django.utils.html import format_html

from apps.accounts.models import User
from apps.tenants.models import Tenant, TenantModule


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
    actions = ("suspendre", "reactiver", "prolonger_essai_30j")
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
