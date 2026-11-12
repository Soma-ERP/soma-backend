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
    subscription_started_at = models.DateTimeField(null=True, blank=True)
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
    # Première connexion réussie d'un utilisateur du tenant — marque
    # l'activation de l'établissement (session SOMA réellement utilisée).
    activated_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.display_name or self.name

    @property
    def is_suspended(self):
        return (
            self.subscription_status == SubscriptionStatus.SUSPENDED
            or not self.is_active
        )

    def sync_subscription_state(self, now=None):
        """Cycle de vie de l'abonnement annuel (appelée paresseusement).

        ends_at passé → `past_due` (grâce PAST_DUE_GRACE_DAYS) → `suspended`.
        Un tenant suspendu n'est JAMAIS réactivé automatiquement : seul un
        renouvellement (ou une action admin) le remet en `active`.
        """
        from datetime import timedelta

        from django.conf import settings
        from django.utils import timezone

        now = now or timezone.now()
        grace = timedelta(days=settings.SOMA["PAST_DUE_GRACE_DAYS"])
        new_status = None
        if self.subscription_ends_at:
            if now > self.subscription_ends_at + grace:
                if self.subscription_status != SubscriptionStatus.SUSPENDED:
                    new_status = SubscriptionStatus.SUSPENDED
            elif now > self.subscription_ends_at:
                if self.subscription_status in (
                    SubscriptionStatus.TRIAL,
                    SubscriptionStatus.ACTIVE,
                ):
                    new_status = SubscriptionStatus.PAST_DUE
            elif self.subscription_status == SubscriptionStatus.PAST_DUE:
                new_status = SubscriptionStatus.ACTIVE
        elif (
            self.subscription_status == SubscriptionStatus.TRIAL
            and self.trial_ends_at
            and now > self.trial_ends_at
        ):
            new_status = SubscriptionStatus.PAST_DUE
        if new_status:
            self.subscription_status = new_status
            self.save(update_fields=["subscription_status"])
        return self.subscription_status

    def plan_modules(self):
        """Codes modules autorisés par le plan (« modules du plan »)."""
        from apps.tenants.constants import CORE_MODULES, DEFAULT_MODULES, PLAN_MODULES

        allowed = PLAN_MODULES.get(self.plan, DEFAULT_MODULES)
        if allowed == "*":
            return set(ModuleCatalog.values)
        return set(allowed) | CORE_MODULES

    def provision_default_modules(self):
        """Active les modules par défaut (idempotent) — provisioning,
        seeds et fixtures de test partagent cette source unique."""
        from apps.tenants.constants import DEFAULT_MODULES

        for code in DEFAULT_MODULES:
            TenantModule.objects.get_or_create(tenant=self, module=code)

    def has_module(self, module_code):
        """Un module est actif s'il est activé OU s'il est cœur (dashboard)."""
        from apps.tenants.constants import CORE_MODULES

        if module_code in CORE_MODULES:
            return True
        return self.tenantmodule_set.filter(module=module_code, is_active=True).exists()


class SubscriptionReminder(TenantScopedModel):
    """Trace des rappels d'échéance envoyés — idempotent.

    La clé (tenant, threshold_days, ends_at) garantit qu'un seuil n'est
    rappelé qu'une fois par période d'abonnement ; un renouvellement
    (nouvel ends_at) réarme automatiquement tous les seuils.
    """

    threshold_days = models.PositiveSmallIntegerField()  # 30, 14, 7, 3, 1
    ends_at = models.DateTimeField()  # échéance visée (snapshot)
    sent_to = models.CharField(max_length=200)  # destinataires notifiés

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "threshold_days", "ends_at"],
                name="uniq_reminder_tenant_threshold_ends",
            )
        ]
        ordering = ["-created_at"]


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
