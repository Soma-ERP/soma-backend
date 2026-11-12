from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication

from apps.core.context import set_current_tenant

# Chemins toujours accessibles à un tenant suspendu : le client doit pouvoir
# lire son état d'abonnement et se déconnecter proprement.
SUSPENSION_ALLOWED_PATHS = (
    "/api/v1/license/status",
    "/api/v1/auth/me",
    "/api/v1/auth/logout",
    "/api/v1/auth/refresh",
)


class TenantJWTAuthentication(JWTAuthentication):
    """JWT auth that also binds the request to the user's tenant.

    The tenant always comes from the user record (source of truth), not from
    a client-supplied claim/header — a token can never impersonate a tenant.

    Abonnement annuel : l'échéance `subscription_ends_at` est vérifiée à la
    volée (past_due → suspended après la grâce) ; un tenant suspendu est
    bloqué partout sauf sur les chemins d'état.
    """

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is not None:
            user, _token = result
            tenant = getattr(user, "tenant", None)
            if tenant is not None:
                tenant.sync_subscription_state()
                if (
                    tenant.is_suspended
                    and request.path not in SUSPENSION_ALLOWED_PATHS
                ):
                    raise PermissionDenied(
                        detail={
                            "message": "Abonnement expiré — contactez SOMA pour le renouveler.",
                            "code": "subscription_suspended",
                            "subscriptionEndsAt": tenant.subscription_ends_at,
                        }
                    )
            set_current_tenant(tenant)
        return result
