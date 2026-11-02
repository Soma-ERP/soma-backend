from django.contrib import admin

from apps.tenants.models import Tenant, TenantModule


class TenantModuleInline(admin.TabularInline):
    model = TenantModule
    extra = 0


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ("name", "type", "plan", "subscription_status", "quota_students", "is_active")
    list_filter = ("type", "plan", "subscription_status")
    search_fields = ("name", "display_name")
    inlines = [TenantModuleInline]


@admin.register(TenantModule)
class TenantModuleAdmin(admin.ModelAdmin):
    list_display = ("tenant", "module", "is_active", "activated_at")
    list_filter = ("module", "is_active")
