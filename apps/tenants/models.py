from django.db import models
from django.utils import timezone

from apps.core.models import TenantScopedModel, TimeStampedModel


class TenantType(models.TextChoices):
    PRIMAIRE = "primaire", "École primaire"
    COLLEGE = "college", "Collège"
    LYCEE = "lycee", "Lycée"
    COLLEGE_LYCEE = "college_lycee", "Collège & Lycée"
    SECONDAIRE = "secondaire", "Secondaire (collège/lycée)"  # alias historique
    TECHNIQUE = "technique", "Enseignement technique"
    SUPERIEUR = "superieur", "Enseignement supérieur"


class LanguageSection(models.TextChoices):
    FRANCOPHONE = "francophone", "Francophone"
    ANGLOPHONE = "anglophone", "Anglophone"
    BILINGUE = "bilingue", "Bilingue"


class Plan(models.TextChoices):
    TRIAL = "trial", "Essai"
    STARTER = "starter", "Starter"
    PRO = "pro", "Pro"
    ENTERPRISE = "enterprise", "Enterprise"


class Filiere(models.TextChoices):
    """Filière d'enseignement — indépendante des cycles couverts (type)."""

    GENERAL = "general", "Enseignement général"
    TECHNIQUE = "technique", "Enseignement technique"
    PROFESSIONNEL = "professionnel", "Enseignement professionnel"


class SubscriptionStatus(models.TextChoices):
    TRIAL = "trial", "Essai"
    ACTIVE = "active", "Actif"
    PAST_DUE = "past_due", "Impayé (grâce)"
    SUSPENDED = "suspended", "Suspendu"


class Tenant(TimeStampedModel):
    """Un établissement — instance logique isolée (jamais une copie du code)."""

    name = models.CharField(max_length=200)
    type = models.CharField(max_length=20, choices=TenantType.choices)
    plan = models.CharField(max_length=20, choices=Plan.choices, default=Plan.TRIAL)
    subscription_status = models.CharField(
        max_length=20, choices=SubscriptionStatus.choices, default=SubscriptionStatus.TRIAL
    )
    quota_students = models.PositiveIntegerField(default=500)
    trial_ends_at = models.DateTimeField(null=True, blank=True)
    subscription_ends_at = models.DateTimeField(null=True, blank=True)

    # Profil établissement (PATCH /tenants/{id}/profile)
    display_name = models.CharField(max_length=200, blank=True)
    logo_url = models.URLField(blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    address = models.CharField(max_length=300, blank=True)
    city = models.CharField(max_length=100, blank=True)
    website = models.URLField(blank=True)
    locale = models.CharField(max_length=5, default="fr")
    language_section = models.CharField(
        max_length=15, choices=LanguageSection.choices, default=LanguageSection.FRANCOPHONE
    )
    filiere = models.CharField(
        max_length=15, choices=Filiere.choices, default=Filiere.GENERAL
    )
    country = models.CharField(max_length=2, default="CM")
    currency = models.CharField(max_length=3, default="XAF")
    timezone_name = models.CharField(max_length=50, default="Africa/Douala")
    current_academic_year = models.CharField(max_length=20, blank=True)

    # Verrouillage d'interface (poste partagé) : minutes d'inactivité avant
    # retour à l'écran PIN — paramétrable par établissement.
    idle_lock_minutes = models.PositiveSmallIntegerField(default=10)

    onboarding_completed = models.BooleanField(default=False)
    # Progression du wizard : {"profile": true, "structure": true, ...}
    onboarding_progress = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.display_name or self.name

    @property
    def is_suspended(self):
        return self.subscription_status == SubscriptionStatus.SUSPENDED

    def plan_modules(self):
        """Codes modules autorisés par le plan (« modules du plan »)."""
        from apps.tenants.constants import CORE_MODULES, DEFAULT_MODULES, PLAN_MODULES

        allowed = PLAN_MODULES.get(self.plan, DEFAULT_MODULES)
        if allowed == "*":
            return set(ModuleCatalog.values)
        return set(allowed) | CORE_MODULES

    def has_module(self, module_code):
        """Un module est actif s'il est activé OU s'il est cœur (dashboard)."""
        from apps.tenants.constants import CORE_MODULES

        if module_code in CORE_MODULES:
            return True
        return self.tenantmodule_set.filter(module=module_code, is_active=True).exists()


class ModuleCatalog(models.TextChoices):
    DASHBOARD = "dashboard", "Tableau de bord"
    TEACHERS = "teachers", "Corps enseignant"
    STUDENTS = "students", "Gestion élèves"
    ATTENDANCE = "attendance", "Appel & absences"
    DISCIPLINE = "discipline", "Discipline"
    FINANCE = "finance", "Finances & scolarité"
    ACADEMIC = "academic", "Classes & matières"
    PEDAGOGY = "pedagogy", "Pédagogie"
    GRADES = "grades", "Notes & bulletins"
    REPORTS = "reports", "Rapports"
    HEALTH = "health", "Infirmerie"
    INTERNAT = "internat", "Internat"
    TRANSPORT = "transport", "Transport scolaire"
    LIBRARY = "library", "Bibliothèque"
    MESSAGING = "messaging", "Messagerie SMS"
    PARENT_PORTAL = "parent_portal", "Espace parent"


class TenantModule(TenantScopedModel):
    """Module activé/désactivé par tenant — l'historique n'est jamais supprimé."""

    module = models.CharField(max_length=30, choices=ModuleCatalog.choices)
    is_active = models.BooleanField(default=True)
    activated_at = models.DateTimeField(default=timezone.now)
    deactivated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "module"], name="uniq_tenant_module")
        ]
