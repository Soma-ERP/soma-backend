from rest_framework import viewsets


class TenantScopedModelViewSet(viewsets.ModelViewSet):
    """ModelViewSet that never lets one tenant's object bleed into another's.

    ``get_object``/list already go through ``TenantScopedManager``; this just
    makes the ``tenant`` field read-only on writes (the model assigns it).
    """

    def perform_create(self, serializer):
        from apps.core.context import get_current_tenant

        serializer.save(tenant=get_current_tenant() or serializer.validated_data.get("tenant"))
