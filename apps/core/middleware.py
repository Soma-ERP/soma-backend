from apps.core.context import clear_current_tenant, set_current_tenant


class TenantContextMiddleware:
    """Sets the tenant contextvar from the authenticated session user.

    Runs after AuthenticationMiddleware. JWT-authenticated requests (the
    normal API path) are covered by ``TenantJWTAuthentication``, which sets
    the same contextvar when it validates the token — this middleware mainly
    handles session auth (Django admin) and clears state between requests.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            user = getattr(request, "user", None)
            if user is not None and getattr(user, "is_authenticated", False):
                set_current_tenant(getattr(user, "tenant", None))
            return self.get_response(request)
        finally:
            clear_current_tenant()
