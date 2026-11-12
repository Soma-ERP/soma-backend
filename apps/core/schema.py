"""Support drf-spectacular : exposer `get_serializer` sur les APIViews simples
afin que le schéma OpenAPI dérive request/response au lieu d'ignorer la vue,
et déclarer l'authentification JWT multi-tenant comme security scheme."""

from drf_spectacular.extensions import OpenApiAuthenticationExtension
from rest_framework import serializers
from rest_framework.views import APIView


class EmptySerializer(serializers.Serializer):
    """Placeholder schéma pour les vues sans corps de requête/réponse typé."""


class SchemaAPIView(APIView):
    """APIView avec `serializer_class` visible par drf-spectacular.

    Surcharger `serializer_class` avec le vrai serializer quand la vue en
    utilise un ; sinon le serializer vide produit `{}` — la route reste
    documentée au lieu d'être ignorée.
    """

    serializer_class = EmptySerializer

    def get_serializer(self, *args, **kwargs):
        return self.serializer_class(*args, **kwargs)


class TenantJWTAuthenticationExtension(OpenApiAuthenticationExtension):
    """Enregistre TenantJWTAuthentication comme schéma HTTP Bearer JWT."""

    target_class = "apps.core.authentication.TenantJWTAuthentication"
    name = "jwtAuth"

    def get_security_definition(self, auto_schema):
        return {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}
