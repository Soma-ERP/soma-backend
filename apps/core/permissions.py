from rest_framework.permissions import BasePermission


class IsSuperAdminSoma(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == "SUPER_ADMIN_SOMA"


class IsAdminEtablissement(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == "ADMIN_ETABLISSEMENT"


class HasRole(BasePermission):
    """Use as ``HasRole.with_roles('PROVISEUR', 'CENSEUR')`` or subclass and
    set ``allowed_roles``."""

    allowed_roles: tuple = ()

    def has_permission(self, request, view):
        roles = getattr(view, "required_roles", None) or self.allowed_roles
        return request.user.is_authenticated and request.user.role in roles

    @classmethod
    def with_roles(cls, *roles):
        return type("HasRoleBound", (cls,), {"allowed_roles": roles})
