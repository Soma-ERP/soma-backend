from rest_framework_simplejwt.authentication import JWTAuthentication

from apps.core.context import set_current_tenant


class TenantJWTAuthentication(JWTAuthentication):
    """JWT auth that also binds the request to the user's tenant.

    The tenant always comes from the user record (source of truth), not from
    a client-supplied claim/header — a token can never impersonate a tenant.
    """

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is not None:
            user, _token = result
            set_current_tenant(getattr(user, "tenant", None))
        return result
