import uuid

from django.db import models

from apps.core.context import get_current_tenant


class TimeStampedModel(models.Model):
    """UUID pk + created/updated timestamps — base for every SOMA model."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class TenantScopedQuerySet(models.QuerySet):
    def for_tenant(self, tenant):
        return self.filter(tenant=tenant)


class TenantScopedManager(models.Manager):
    """Auto-filters on the request tenant when one is in context.

    SUPER_ADMIN_SOMA has no tenant → no filtering (sees everything).
    """

    def get_queryset(self):
        qs = super().get_queryset()
        tenant = get_current_tenant()
        if tenant is None:
            return qs
        return qs.filter(tenant=tenant)


class TenantScopedModel(TimeStampedModel):
    """Base for tenant-owned data: auto-filtered, auto-assigned on create."""

    tenant = models.ForeignKey(
        "tenants.Tenant",
        on_delete=models.CASCADE,
        related_name="%(class)s_set",
    )

    objects = TenantScopedManager()
    all_objects = models.Manager()  # unfiltered — platform ops & tests only

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if self.tenant_id is None:
            tenant = get_current_tenant()
            if tenant is not None:
                self.tenant = tenant
        super().save(*args, **kwargs)
