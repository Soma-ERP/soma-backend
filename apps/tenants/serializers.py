from rest_framework import serializers

from apps.tenants.models import Tenant, TenantModule


class TenantSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tenant
        fields = [
            "id",
            "name",
            "type",
            "language_section",
            "filiere",
            "plan",
            "subscription_status",
            "quota_students",
            "trial_ends_at",
            "subscription_started_at",
            "subscription_ends_at",
            "display_name",
            "logo_url",
            "locale",
            "country",
            "currency",
            "timezone_name",
            "current_academic_year",
            "onboarding_completed",
            "idle_lock_minutes",
            "activated_at",
            "is_active",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class TenantCreateSerializer(serializers.ModelSerializer):
    """POST /tenants — provisioning par SUPER_ADMIN_SOMA.

    L'établissement loue la solution à l'année : `subscriptionYears`
    (défaut 1, max 10) fixe `subscription_ends_at` ; une date explicite
    `subscriptionEndsAt` prime si fournie.
    """

    admin_email = serializers.EmailField(write_only=True)
    admin_role = serializers.ChoiceField(
        choices=[
            "PROVISEUR",
            "PRINCIPAL",
            "DIRECTEUR_PRIMAIRE",
            "DIRECTEUR_ETUDES",
            "ADMIN_ETABLISSEMENT",
        ],
        required=False,
        help_text="Déduit du type si absent : primaire→DIRECTEUR_PRIMAIRE, "
        "college→PRINCIPAL, lycee/secondaire/technique→PROVISEUR, superieur→DIRECTEUR_ETUDES",
    )
    subscription_years = serializers.IntegerField(
        min_value=1, max_value=10, required=False, default=1, write_only=True
    )
    subscription_ends_at = serializers.DateTimeField(
        required=False, allow_null=True, write_only=True
    )

    class Meta:
        model = Tenant
        fields = [
            "id",
            "name",
            "type",
            "language_section",
            "plan",
            "quota_students",
            "country",
            "currency",
            "timezone_name",
            "locale",
            "admin_email",
            "admin_role",
            "subscription_years",
            "subscription_ends_at",
        ]
        read_only_fields = ["id"]

    def validate_admin_email(self, value):
        from apps.accounts.models import User

        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(
                "Un compte existe déjà avec cet email."
            )
        return value.lower()


class TenantProfileSerializer(serializers.ModelSerializer):
    """PATCH /tenants/{id}/profile — personnalisation par l'admin."""

    class Meta:
        model = Tenant
        fields = ["display_name", "logo_url", "locale", "current_academic_year"]


class TenantModuleSerializer(serializers.ModelSerializer):
    module_label = serializers.CharField(source="get_module_display", read_only=True)

    class Meta:
        model = TenantModule
        fields = ["id", "module", "module_label", "is_active", "activated_at", "deactivated_at"]
        read_only_fields = ["id", "module", "activated_at", "deactivated_at"]


class ModuleCatalogEntrySerializer(serializers.Serializer):
    """GET /modules — catalogue filtré par type d'établissement et plan."""

    module = serializers.CharField()
    label = serializers.CharField()
    available = serializers.BooleanField(help_text="Autorisé par le plan")
    active = serializers.BooleanField(help_text="Activé sur l'instance")
    is_default = serializers.BooleanField()


class OnboardingProfileSerializer(serializers.ModelSerializer):
    """PATCH /onboarding/profile — identité + environnement."""

    class Meta:
        model = Tenant
        fields = [
            "name",
            "display_name",
            "type",
            "language_section",
            "filiere",
            "logo_url",
            "address",
            "city",
            "country",
            "phone",
            "email",
            "website",
            "locale",
            "currency",
            "timezone_name",
            "current_academic_year",
        ]


class StructureClassSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    level = serializers.CharField(max_length=100, required=False, allow_blank=True)
    cycle = serializers.CharField(max_length=100, required=False, allow_blank=True)
    capacity = serializers.IntegerField(required=False, min_value=0)


class StructureSubjectSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    code = serializers.CharField(max_length=20, required=False, allow_blank=True)
    coefficient = serializers.IntegerField(required=False, min_value=1, default=1)


class OnboardingStructureSerializer(serializers.Serializer):
    """PATCH /onboarding/structure — classes, matières, cycles, niveaux, filières."""

    cycles = serializers.ListField(child=serializers.CharField(max_length=100), required=False)
    levels = serializers.ListField(child=serializers.CharField(max_length=100), required=False)
    classes = StructureClassSerializer(many=True, required=False)
    subjects = StructureSubjectSerializer(many=True, required=False)
    # Supérieur / technique
    faculties = serializers.ListField(child=serializers.CharField(max_length=100), required=False)
    filieres = serializers.ListField(child=serializers.CharField(max_length=100), required=False)


class OnboardingStatusSerializer(serializers.Serializer):
    current_step = serializers.CharField()
    steps = serializers.DictField(child=serializers.BooleanField())
    completed = serializers.BooleanField()
