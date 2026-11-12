from rest_framework.permissions import BasePermission

# Chefs d'établissement : quel que soit le type d'école, le responsable a les
# mêmes accès fonctionnels qu'un PROVISEUR (visa, gouvernance, exports…).
# Une vue qui autorise PROVISEUR accepte donc PRINCIPAL / DIRECTEUR_PRIMAIRE /
# DIRECTEUR_ETUDES — sans dupliquer les listes de rôles.
ROLE_ALIASES = {
    "PRINCIPAL": {"PROVISEUR", "DIRECTEUR_PRIMAIRE", "ADMIN_ETABLISSEMENT"},
    "DIRECTEUR_PRIMAIRE": {"PROVISEUR", "ADMIN_ETABLISSEMENT"},
    "DIRECTEUR_ETUDES": {"PROVISEUR", "ADMIN_ETABLISSEMENT"},
    "PROVISEUR": {"ADMIN_ETABLISSEMENT"},
}

# Rôles responsables créés par SUPER_ADMIN_SOMA au provisioning.
RESPONSIBLE_ROLES = {
    "ADMIN_ETABLISSEMENT",
    "PROVISEUR",
    "PRINCIPAL",
    "DIRECTEUR_PRIMAIRE",
    "DIRECTEUR_ETUDES",
}


class IsSuperAdminSoma(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == "SUPER_ADMIN_SOMA"


class IsAdminEtablissement(BasePermission):
    """ADMIN_ETABLISSEMENT ou chef d'établissement (proviseur, principal,
    directeur…) — tous deux administrent leur école."""

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role in RESPONSIBLE_ROLES


class HasRole(BasePermission):
    """Use as ``HasRole.with_roles('PROVISEUR', 'CENSEUR')`` or subclass and
    set ``allowed_roles``."""

    allowed_roles: tuple = ()

    def has_permission(self, request, view):
        roles = getattr(view, "required_roles", None) or self.allowed_roles
        if not request.user.is_authenticated:
            return False
        user_role = request.user.role
        if user_role in roles:
            return True
        return bool(ROLE_ALIASES.get(user_role, set()) & set(roles))

    @classmethod
    def with_roles(cls, *roles):
        return type("HasRoleBound", (cls,), {"allowed_roles": roles})
