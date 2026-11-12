from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.models import User
from apps.accounts.serializers import AdminCreateUserSerializer, UserSerializer
from apps.accounts.services import create_invite
from apps.core.permissions import (
    RESPONSIBLE_ROLES,
    IsAdminEtablissement,
    IsSuperAdminSoma,
)
from apps.core.schema import SchemaAPIView
from apps.tenants.constants import CORE_MODULES, DEFAULT_MODULES, ROLE_REQUIRED_MODULE
from apps.tenants.models import ModuleCatalog, Tenant, TenantModule
from apps.tenants.serializers import (
    ModuleCatalogEntrySerializer,
    OnboardingProfileSerializer,
    OnboardingStatusSerializer,
    OnboardingStructureSerializer,
    TenantCreateSerializer,
    TenantModuleSerializer,
    TenantProfileSerializer,
    TenantSerializer,
)

ONBOARDING_STEPS = ["profile", "structure", "services", "users"]


class IsSuperAdminOrTenantAdmin(IsSuperAdminSoma):
    """SUPER_ADMIN_SOMA accède à tout ; tout chef d'établissement
    (proviseur, principal, directeur…) uniquement à son tenant."""

    def has_permission(self, request, view):
        return super().has_permission(request, view) or (
            request.user.is_authenticated and request.user.role in RESPONSIBLE_ROLES
        )

    def has_object_permission(self, request, view, obj):
        if request.user.role == "SUPER_ADMIN_SOMA":
            return True
        return obj.pk == request.user.tenant_id


@extend_schema(tags=["tenants"])
class TenantViewSet(viewsets.ModelViewSet):
    queryset = Tenant.objects.all()
    serializer_class = TenantSerializer
    http_method_names = ["get", "post", "patch"]

    def get_permissions(self):
        if self.action in ("create", "list", "clients"):
            return [IsSuperAdminSoma()]
        return [IsSuperAdminOrTenantAdmin()]

    def get_serializer_class(self):
        if self.action == "create":
            return TenantCreateSerializer
        return TenantSerializer

    def create(self, request, *args, **kwargs):
        """POST /tenants — provisioning + invite complète du responsable.

        Le responsable reçoit un email avec : identifiants temporaires,
        lien .exe de l'installateur, durée de l'abonnement et étapes
        d'installation — puis change son mot de passe à la 1re connexion.
        """
        import secrets

        from apps.tenants.constants import RESPONSIBLE_ROLE_BY_TYPE

        serializer = TenantCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        admin_email = serializer.validated_data.pop("admin_email")
        admin_role = serializer.validated_data.pop("admin_role", None)
        years = serializer.validated_data.pop(
            "subscription_years", settings.SOMA["DEFAULT_SUBSCRIPTION_YEARS"]
        )
        ends_at = serializer.validated_data.pop("subscription_ends_at", None)
        now = timezone.now()
        tenant = Tenant.objects.create(
            trial_ends_at=now + timedelta(days=settings.SOMA["TRIAL_DAYS"]),
            subscription_started_at=now,
            subscription_ends_at=ends_at or now + timedelta(days=365 * years),
            **serializer.validated_data,
        )
        # Modules par défaut activés au provisioning
        tenant.provision_default_modules()
        temp_password = secrets.token_urlsafe(9)
        admin = User.objects.create_user(
            email=admin_email.lower(),
            password=temp_password,
            role=admin_role or RESPONSIBLE_ROLE_BY_TYPE.get(tenant.type, "ADMIN_ETABLISSEMENT"),
            tenant=tenant,
            status="invited",
            must_change_password=True,
        )
        create_invite(admin, invited_by=request.user, temp_password=temp_password)
        return Response(TenantSerializer(tenant).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="renew-subscription")
    def renew_subscription(self, request, pk=None):
        """POST /tenants/{id}/renew-subscription — renouvellement annuel.

        {subscriptionYears: 2}  → prolonge ends_at de N années depuis
        max(now, ends_at) — jamais de perte de jours restants.
        Remet le statut à `active` (le paiement est acté côté SOMA).
        """
        if request.user.role != "SUPER_ADMIN_SOMA":
            return Response(status=status.HTTP_403_FORBIDDEN)
        tenant = self.get_object()
        try:
            years = int(request.data.get("subscription_years", 1))
        except (TypeError, ValueError):
            return Response(
                {"message": "subscriptionYears invalide.", "code": "validation_error"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not 1 <= years <= 10:
            return Response(
                {"message": "subscriptionYears : 1 à 10.", "code": "validation_error"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        now = timezone.now()
        ends_at = request.data.get("subscription_ends_at")
        if ends_at:
            from django.utils.dateparse import parse_datetime

            parsed = parse_datetime(ends_at)
            if parsed is None:
                return Response(
                    {"message": "subscriptionEndsAt invalide.", "code": "validation_error"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            tenant.subscription_ends_at = parsed
        else:
            base = max(now, tenant.subscription_ends_at or now)
            tenant.subscription_ends_at = base + timedelta(days=365 * years)
        if not tenant.subscription_started_at:
            tenant.subscription_started_at = now
        tenant.subscription_status = "active"
        tenant.is_active = True
        tenant.save(
            update_fields=[
                "subscription_ends_at",
                "subscription_started_at",
                "subscription_status",
                "is_active",
            ]
        )
        return Response(TenantSerializer(tenant).data)

    @action(detail=True, methods=["get", "post"], url_path="users")
    def users(self, request, pk=None):
        """GET/POST /tenants/{id}/users — comptes par l'admin d'établissement."""
        tenant = self.get_object()
        if request.method == "GET":
            qs = User.objects.filter(tenant=tenant).order_by("first_name")
            page = self.paginate_queryset(qs)
            if page is not None:
                return self.get_paginated_response(UserSerializer(page, many=True).data)
            return Response(UserSerializer(qs, many=True).data)

        # Gouvernance : SOMA ne crée que les responsables (via POST /tenants).
        # Les sous-comptes appartiennent au responsable de l'établissement.
        if request.user.role == "SUPER_ADMIN_SOMA":
            return Response(
                {
                    "message": "Les sous-comptes sont créés par le responsable de l'établissement.",
                    "code": "sub_accounts_not_managed",
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = AdminCreateUserSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # Règle : le rôle doit exister dans ce type d'établissement
        # (pas de Censeur en primaire, pas d'Instituteur au lycée).
        role = serializer.validated_data["role"]
        from apps.tenants.constants import TYPE_PROFILES

        allowed = TYPE_PROFILES.get(tenant.type, {}).get("roles", [])
        if allowed and role not in allowed:
            return Response(
                {
                    "message": f"Le rôle {role} n'existe pas dans un établissement de type {tenant.type}.",
                    "code": "role_not_allowed",
                    "fieldErrors": {"role": "Rôle incompatible avec le type d'établissement."},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Règle : le service doit être actif avant de créer l'accès du rôle.
        required_module = ROLE_REQUIRED_MODULE.get(role)
        if required_module and not tenant.has_module(required_module):
            module_label = ModuleCatalog(required_module).label
            return Response(
                {
                    "message": f"Activez d'abord le module « {module_label} » avant de créer ce compte.",
                    "code": "module_inactive",
                    "fieldErrors": {"role": f"Module {required_module} inactif."},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = serializer.create_user_for_tenant(tenant, invited_by=request.user)
        create_invite(user, invited_by=request.user)
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["get"], url_path="clients")
    def clients(self, request):
        """GET /tenants/clients — vue propriétaire : responsables d'établissement en premier,
        leurs sous-comptes rattachés (secrétaire, intendant, surveillant…)."""
        members_by_tenant: dict = {}
        for member in User.objects.select_related("tenant").order_by("first_name"):
            members_by_tenant.setdefault(member.tenant_id, []).append(member)

        def member_payload(user: User) -> dict:
            return {
                "id": str(user.id),
                "email": user.email,
                "full_name": f"{user.first_name} {user.last_name}".strip() or user.email,
                "role": user.role,
                "status": user.status,
                "last_login": user.last_login,
                "date_joined": user.date_joined,
            }

        clients = []
        for tenant in Tenant.objects.all().order_by("name"):
            members = members_by_tenant.get(tenant.pk, [])
            responsable = next(
                (m for m in members if m.role == "ADMIN_ETABLISSEMENT"), None
            )
            sub_accounts = [member_payload(m) for m in members if m is not responsable]
            clients.append(
                {
                    "id": str(tenant.pk),
                    "name": tenant.name,
                    "display_name": tenant.display_name,
                    "type": tenant.type,
                    "language_section": tenant.language_section,
                    "country": tenant.country,
                    "is_active": tenant.is_active,
                    "trial_ends_at": tenant.trial_ends_at,
                    "created_at": tenant.created_at,
                    "responsable": member_payload(responsable) if responsable else None,
                    "sub_accounts": sub_accounts,
                    "sub_accounts_count": len(sub_accounts),
                }
            )
        return Response({"data": clients, "meta": {"count": len(clients)}})

    @action(detail=True, methods=["patch"], url_path="profile")
    def profile(self, request, pk=None):
        tenant = self.get_object()
        serializer = TenantProfileSerializer(tenant, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


@extend_schema(tags=["modules"])
class ModuleCatalogView(SchemaAPIView):
    """GET /modules — catalogue disponible pour le type + plan du tenant."""

    def get(self, request):
        tenant = getattr(request.user, "tenant", None)
        allowed = tenant.plan_modules() if tenant else set(ModuleCatalog.values)
        active_codes = (
            set(tenant.tenantmodule_set.filter(is_active=True).values_list("module", flat=True))
            if tenant
            else set()
        )
        data = [
            {
                "module": code,
                "label": label,
                "available": code in allowed,
                "active": code in active_codes or code in CORE_MODULES,
                "is_default": code in DEFAULT_MODULES,
            }
            for code, label in ModuleCatalog.choices
        ]
        return Response(ModuleCatalogEntrySerializer(data, many=True).data)


@extend_schema(tags=["modules"])
class TenantModuleViewSet(viewsets.GenericViewSet, mixins.ListModelMixin):
    """GET /tenant/modules · PUT /tenant/modules/{module} · DELETE idem."""

    serializer_class = TenantModuleSerializer
    permission_classes = [IsAdminEtablissement]
    lookup_field = "module"
    lookup_url_kwarg = "module"

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return TenantModule.objects.none()
        return TenantModule.objects.filter(tenant=self.request.user.tenant)

    def update(self, request, *args, **kwargs):
        """Active un module autorisé sans supprimer son historique."""
        code = kwargs[self.lookup_url_kwarg]
        if code not in ModuleCatalog.values:
            return Response(
                {"message": "Module inconnu.", "code": "unknown_module"},
                status=status.HTTP_404_NOT_FOUND,
            )
        tenant = request.user.tenant
        if code not in tenant.plan_modules():
            return Response(
                {
                    "message": "Module non inclus dans votre plan.",
                    "code": "module_not_in_plan",
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        module_state, _ = TenantModule.all_objects.get_or_create(tenant=tenant, module=code)
        module_state.is_active = True
        module_state.activated_at = timezone.now()
        module_state.deactivated_at = None
        module_state.save(update_fields=["is_active", "activated_at", "deactivated_at"])

        # Étape "services" du wizard validée dès qu'un module optionnel est activé
        progress = tenant.onboarding_progress
        progress["services"] = True
        tenant.onboarding_progress = progress
        tenant.save(update_fields=["onboarding_progress"])

        return Response(TenantModuleSerializer(module_state).data)

    def destroy(self, request, *args, **kwargs):
        """Désactive sans supprimer les données du module."""
        module_state = self.get_object()
        module_state.is_active = False
        module_state.deactivated_at = timezone.now()
        module_state.save(update_fields=["is_active", "deactivated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=["onboarding"])
class OnboardingView(SchemaAPIView):
    """Wizard d'installation — GET status / PATCH profile|structure / POST complete."""

    permission_classes = [IsAdminEtablissement]

    def get(self, request):
        progress = request.user.tenant.onboarding_progress
        steps = {step: bool(progress.get(step)) for step in ONBOARDING_STEPS}
        current = next((step for step in ONBOARDING_STEPS if not steps[step]), "done")
        return Response(
            OnboardingStatusSerializer(
                {
                    "current_step": current,
                    "steps": steps,
                    "completed": request.user.tenant.onboarding_completed,
                }
            ).data
        )

    def patch(self, request):
        # L'étape vient du chemin (url_name), pas d'un query param.
        url_name = request.resolver_match.url_name or ""
        step = url_name.removeprefix("onboarding-") or "profile"
        tenant = request.user.tenant

        if step == "profile":
            serializer = OnboardingProfileSerializer(tenant, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()
        elif step == "structure":
            serializer = OnboardingStructureSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            self._apply_structure(tenant, serializer.validated_data)
        else:
            return Response(
                {"message": "Étape inconnue.", "code": "unknown_step"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        progress = tenant.onboarding_progress
        progress[step] = True
        tenant.onboarding_progress = progress
        tenant.save(update_fields=["onboarding_progress"])
        return self.get(request)

    def post(self, request):
        """POST /onboarding/complete — valide le minimum et ouvre le dashboard."""
        tenant = request.user.tenant
        missing = [
            step for step in ("profile", "structure") if not tenant.onboarding_progress.get(step)
        ]
        if missing:
            return Response(
                {
                    "message": "Étapes obligatoires non validées.",
                    "code": "onboarding_incomplete",
                    "fieldErrors": {step: "Requis." for step in missing},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        tenant.onboarding_completed = True
        tenant.save(update_fields=["onboarding_completed"])
        return self.get(request)

    def _apply_structure(self, tenant, data):
        """Crée classes/matières dans academics (app créée dans le même commit)."""
        from apps.academics.models import Classroom, Cycle, Subject

        for name in data.get("cycles", []):
            Cycle.all_objects.get_or_create(tenant=tenant, name=name)
        for name in data.get("filieres", []) + data.get("faculties", []):
            Cycle.all_objects.get_or_create(tenant=tenant, name=name)
        for item in data.get("classes", []):
            cycle = None
            if item.get("cycle"):
                cycle, _ = Cycle.all_objects.get_or_create(tenant=tenant, name=item["cycle"])
            Classroom.all_objects.update_or_create(
                tenant=tenant,
                name=item["name"],
                defaults={
                    "level": item.get("level", ""),
                    "cycle": cycle,
                    "capacity": item.get("capacity", 0),
                },
            )
        for item in data.get("subjects", []):
            Subject.all_objects.update_or_create(
                tenant=tenant,
                name=item["name"],
                defaults={
                    "code": item.get("code", ""),
                    "coefficient": item.get("coefficient", 1),
                },
            )
