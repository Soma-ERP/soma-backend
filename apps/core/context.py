"""Per-request tenant context.

The tenant is resolved once per request (by ``TenantContextMiddleware`` /
``TenantJWTAuthentication``) and stored in a contextvar so that
``TenantScopedModel`` querysets filter automatically without threading
``tenant=`` through every call site.
"""

import contextvars

_tenant_ctx = contextvars.ContextVar("soma_tenant", default=None)


def get_current_tenant():
    return _tenant_ctx.get()


def set_current_tenant(tenant):
    _tenant_ctx.set(tenant)


def clear_current_tenant():
    _tenant_ctx.set(None)
