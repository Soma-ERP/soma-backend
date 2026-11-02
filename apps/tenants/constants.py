"""Règles métier du catalogue de modules.

navigation = modules_actifs ∩ permissions_du_rôle ∩ modules_du_plan
"""

# Modules activés automatiquement au provisioning — le reste s'active dans
# Paramètres ou pendant le wizard d'onboarding.
DEFAULT_MODULES = {
    "dashboard",
    "teachers",
    "students",
    "attendance",
    "discipline",
    "finance",
    "academic",
    "pedagogy",
    "grades",
    "reports",
}

# Modules toujours disponibles quel que soit le plan.
CORE_MODULES = {"dashboard"}

# Modules disponibles par plan — le trial donne accès à tout (essai complet).
PLAN_MODULES = {
    "trial": "*",
    "starter": DEFAULT_MODULES,
    "pro": "*",
    "enterprise": "*",
}

# Un utilisateur ne peut être créé que si le service correspondant est actif
# chez le tenant. ADMIN_ETABLISSEMENT / PROVISEUR / DIRECTEUR_PRIMAIRE voient
# tout par défaut — pas de module requis.
ROLE_REQUIRED_MODULE = {
    "ENSEIGNANT": "teachers",
    "INSTITUTEUR": "teachers",
    "CENSEUR": "pedagogy",
    "PREFET": "discipline",
    "SURVEILLANT": "discipline",
    "INTERNAT": "internat",
    "SECRETAIRE": "students",
    "BIBLIOTHECAIRE": "library",
    "INTENDANT": "finance",
    "CAISSIER": "finance",
    "INFIRMIERE": "health",
    "CONSEILLER_ORIENTATION": "pedagogy",
    "PARENT": "parent_portal",
    "SUPER_ADMIN_SOMA": None,
    "ADMIN_ETABLISSEMENT": None,
    "PROVISEUR": None,
    "DIRECTEUR_PRIMAIRE": None,
}
