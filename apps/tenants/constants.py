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
    "PRINCIPAL": None,
    "DIRECTEUR_PRIMAIRE": None,
    "DIRECTEUR_ETUDES": None,
}

# Modules visibles dans la sidebar selon le rôle — navigation =
# modules_actifs ∩ ROLE_VISIBLE_MODULES[role]. None = tous les modules actifs.
# (Affichage seulement : la sécurité réelle reste dans les permissions API.)
ROLE_VISIBLE_MODULES = {
    "SUPER_ADMIN_SOMA": None,
    "ADMIN_ETABLISSEMENT": None,
    "PROVISEUR": None,
    "PRINCIPAL": None,
    "DIRECTEUR_PRIMAIRE": None,
    "DIRECTEUR_ETUDES": None,
    "SECRETAIRE": {"dashboard", "students", "attendance", "messaging", "parent_portal", "reports"},
    "CENSEUR": {"dashboard", "grades", "pedagogy", "discipline", "teachers", "attendance", "academic", "reports"},
    "PREFET": {"dashboard", "discipline", "attendance", "students"},
    "SURVEILLANT": {"dashboard", "discipline", "attendance"},
    "INTERNAT": {"dashboard", "internat", "students", "health", "attendance"},
    "ENSEIGNANT": {"dashboard", "attendance", "grades", "students", "teachers"},
    "INSTITUTEUR": {"dashboard", "attendance", "grades", "students", "teachers"},
    "CAISSIER": {"dashboard", "finance", "students"},
    "INTENDANT": {"dashboard", "finance", "reports"},
    "INFIRMIERE": {"dashboard", "health", "students"},
    "BIBLIOTHECAIRE": {"dashboard", "library", "students"},
    "CONSEILLER_ORIENTATION": {"dashboard", "pedagogy", "students", "reports"},
    "PARENT": {"dashboard", "parent_portal"},
}

# Rôles pouvant diriger un établissement (créés par SUPER_ADMIN_SOMA).
RESPONSIBLE_ROLES = {
    "ADMIN_ETABLISSEMENT",
    "PROVISEUR",
    "PRINCIPAL",
    "DIRECTEUR_PRIMAIRE",
    "DIRECTEUR_ETUDES",
}

# Rôle responsable par défaut selon le type d'établissement.
RESPONSIBLE_ROLE_BY_TYPE = {
    "primaire": "DIRECTEUR_PRIMAIRE",
    "college": "PRINCIPAL",
    "lycee": "PROVISEUR",
    "secondaire": "PROVISEUR",
    "technique": "PROVISEUR",
    "superieur": "DIRECTEUR_ETUDES",
}

# ---------------------------------------------------------------------------
# Profil par type d'établissement — un directeur de primaire ne voit JAMAIS
# les éléments du secondaire (rôles, cycles, évaluation, séries), et vice
# versa. Exposé via `typeProfile` dans le payload login/auth/me ; la liste
# `roles` est aussi appliquée côté serveur à la création d'utilisateurs.
# ---------------------------------------------------------------------------

_SECONDARY_ROLES = [
    "SECRETAIRE",
    "ENSEIGNANT",
    "CENSEUR",
    "PREFET",
    "SURVEILLANT",
    "INTERNAT",
    "INFIRMIERE",
    "BIBLIOTHECAIRE",
    "INTENDANT",
    "CAISSIER",
    "CONSEILLER_ORIENTATION",
    "PARENT",
]

TYPE_PROFILES = {
    "primaire": {
        "roles": [
            "SECRETAIRE",
            "INSTITUTEUR",
            "SURVEILLANT",
            "INFIRMIERE",
            "BIBLIOTHECAIRE",
            "INTENDANT",
            "CAISSIER",
            "PARENT",
        ],
        "cycles": ["maternelle", "elementaire"],
        "grading": "competencies",  # évaluation par compétences
        "termSystem": "trimester",
        "hasSeries": False,
        "hasExamVisa": False,
    },
    "college": {
        "roles": _SECONDARY_ROLES,
        "cycles": ["college"],
        "grading": "average20",
        "termSystem": "trimester",
        "hasSeries": False,
        "hasExamVisa": True,
    },
    "lycee": {
        "roles": _SECONDARY_ROLES,
        "cycles": ["lycee"],
        "grading": "average20",
        "termSystem": "sequence6",
        "hasSeries": True,
        "hasExamVisa": True,
    },
    "secondaire": {
        "roles": _SECONDARY_ROLES,
        "cycles": ["college", "lycee"],
        "grading": "average20",
        "termSystem": "sequence6",
        "hasSeries": True,
        "hasExamVisa": True,
    },
    "technique": {
        "roles": _SECONDARY_ROLES,
        "cycles": ["college_technique", "lycee_technique"],
        "grading": "average20",
        "termSystem": "sequence6",
        "hasSeries": True,
        "hasExamVisa": True,
    },
    "superieur": {
        "roles": [
            "SECRETAIRE",
            "ENSEIGNANT",
            "INFIRMIERE",
            "BIBLIOTHECAIRE",
            "INTENDANT",
            "CAISSIER",
            "CONSEILLER_ORIENTATION",
            "PARENT",
        ],
        "cycles": ["licence", "master", "doctorat"],
        "grading": "gpa",
        "termSystem": "semester",
        "hasSeries": False,
        "hasExamVisa": False,
    },
}

# Libellés des périodes selon le système d'évaluation et la langue.
TERM_LABELS = {
    "trimester": {
        "fr": ["Trimestre 1", "Trimestre 2", "Trimestre 3"],
        "en": ["Term 1", "Term 2", "Term 3"],
    },
    "sequence6": {
        "fr": [f"Séquence {i}" for i in range(1, 7)],
        "en": [f"Sequence {i}" for i in range(1, 7)],
    },
    "semester": {
        "fr": ["Semestre 1", "Semestre 2"],
        "en": ["Semester 1", "Semester 2"],
    },
}


def get_type_profile(tenant):
    """Profil complet d'un tenant : structure par type + périodes localisées.

    La langue suit `language_section` (`locale` arbitre pour bilingue).
    """
    profile = dict(TYPE_PROFILES.get(tenant.type, TYPE_PROFILES["secondaire"]))
    lang = "en" if tenant.language_section == "anglophone" else "fr"
    if tenant.language_section == "bilingue":
        lang = "en" if (tenant.locale or "").lower().startswith("en") else "fr"
    profile["terms"] = TERM_LABELS.get(profile["termSystem"], {}).get(lang, [])
    return profile
