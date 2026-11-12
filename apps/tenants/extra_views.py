from django.core import signing
from django.http import FileResponse, HttpResponse
from django.utils import timezone
from drf_spectacular.utils import OpenApiTypes, extend_schema, inline_serializer
from rest_framework import serializers as drf_serializers
from rest_framework import status
from rest_framework.response import Response

from apps.accounts.models import Device, Invite
from apps.accounts.services import send_invite
from apps.core.permissions import HasRole, IsAdminEtablissement, IsSuperAdminSoma
from apps.core.schema import SchemaAPIView
from apps.tenants.license import issue_license_token, subscription_state
from apps.tenants.models import Tenant


class IsSuperAdminOrTenantAdmin(HasRole):
    allowed_roles = ("SUPER_ADMIN_SOMA", "ADMIN_ETABLISSEMENT")

    def has_object_permission(self, request, view, obj):
        if request.user.role == "SUPER_ADMIN_SOMA":
            return True
        return obj.pk == request.user.tenant_id


@extend_schema(tags=["license"])
class LicenseStatusView(SchemaAPIView):
    """GET /license/status — état abonnement + jeton de licence signé."""

    def get(self, request):
        tenant = request.user.tenant
        data = subscription_state(tenant)
        data["licenseToken"] = issue_license_token(request.user)

        # État de sync du poste appelant (rappel « connectez-vous »).
        device_id = request.query_params.get("deviceId")
        if device_id:
            from apps.sync.alerts import device_sync_state

            device = Device.objects.filter(
                device_id=device_id, user=request.user, revoked_at__isnull=True
            ).first()
            data["sync"] = device_sync_state(device) if device else None
        return Response(data)


@extend_schema(tags=["installers"])
class InstallerLatestView(SchemaAPIView):
    """GET /installers/latest — lien signé de l'installateur (+ sha256).

    En prod l'URL est un lien signé CDN à TTL court ; ici on renvoie la conf
    servie par env vars (SOMA_INSTALLER_*).
    """

    def get(self, request):
        from django.conf import settings

        version = getattr(settings, "SOMA_INSTALLER_VERSION", "1.0.0")
        url = getattr(settings, "SOMA_INSTALLER_URL", "")
        sha256 = getattr(settings, "SOMA_INSTALLER_SHA256", "")
        return Response({"version": version, "url": url, "sha256": sha256, "signed": True})


@extend_schema(tags=["tenants"])
class ResendInviteView(SchemaAPIView):
    """POST /invites/{id}/resend — renvoie l'invitation (email/sms/both)."""

    permission_classes = [HasRole.with_roles("SUPER_ADMIN_SOMA", "ADMIN_ETABLISSEMENT")]

    def post(self, request, invite_id):
        invite = Invite.objects.filter(pk=invite_id, status="pending").first()
        if invite is None:
            return Response(
                {"message": "Invitation introuvable ou déjà utilisée.", "code": "not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        # Admin ne peut renvoyer que les invites de SON tenant
        if (
            request.user.role != "SUPER_ADMIN_SOMA"
            and invite.user.tenant_id != request.user.tenant_id
        ):
            return Response(status=status.HTTP_403_FORBIDDEN)

        invite.channel = request.data.get("channel", invite.channel)
        invite.expires_at = timezone.now() + timezone.timedelta(hours=72)
        invite.save(update_fields=["channel", "expires_at"])
        send_invite(invite)
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(
    tags=["tenants"],
    responses={(200, "application/zip"): OpenApiTypes.BINARY},
)
class TenantExportView(SchemaAPIView):
    """GET /tenants/{id}/export — export complet CSV (portabilité, 90 j)."""

    permission_classes = [IsSuperAdminOrTenantAdmin]

    def get(self, request, tenant_id):
        tenant = Tenant.objects.filter(pk=tenant_id).first()
        if tenant is None or (
            request.user.role != "SUPER_ADMIN_SOMA" and tenant.pk != request.user.tenant_id
        ):
            return Response(status=status.HTTP_404_NOT_FOUND)

        import csv
        import zipfile
        from io import BytesIO, StringIO

        from apps.accounts.models import User
        from apps.students.models import Student

        buffer = BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            # users.csv
            s = StringIO()
            w = csv.writer(s)
            w.writerow(["email", "nom", "rôle", "statut"])
            for u in User.objects.filter(tenant=tenant):
                w.writerow([u.email, u.get_full_name(), u.role, u.status])
            zf.writestr("users.csv", s.getvalue())

            # students.csv
            s = StringIO()
            w = csv.writer(s)
            w.writerow(["matricule", "nom", "classe", "genre", "parent", "téléphone"])
            for st in Student.objects.filter(tenant=tenant):
                w.writerow(
                    [
                        st.matricule,
                        st.name,
                        st.class_name,
                        st.gender,
                        st.parent_name,
                        st.parent_phone,
                    ]
                )
            zf.writestr("students.csv", s.getvalue())

            # payments.csv
            from apps.finance.models import PaymentReceipt

            s = StringIO()
            w = csv.writer(s)
            w.writerow(["n° reçu", "élève", "montant", "mode", "date"])
            for p in PaymentReceipt.all_objects.filter(tenant=tenant):
                w.writerow([p.receipt_number, p.student.name, p.amount, p.payment_method, p.date])
            zf.writestr("payments.csv", s.getvalue())

        buffer.seek(0)
        return FileResponse(buffer, as_attachment=True, filename=f"export-{tenant.pk}.zip")


@extend_schema(
    tags=["tenants"],
    responses={(200, "application/json"): OpenApiTypes.BINARY},
)
class TenantActivationFileView(SchemaAPIView):
    """POST /tenants/{id}/activation-file — fichier signé pour les
    établissements certifiés sans aucune connexion (clé USB)."""

    permission_classes = [IsSuperAdminSoma]

    def post(self, request, tenant_id):
        tenant = Tenant.objects.filter(pk=tenant_id).first()
        if tenant is None:
            return Response(status=status.HTTP_404_NOT_FOUND)

        payload = {
            "tenantId": str(tenant.pk),
            "name": tenant.name,
            "type": tenant.type,
            "subscription": tenant.subscription_status,
            "modules": list(
                tenant.tenantmodule_set.filter(is_active=True).values_list("module", flat=True)
            ),
            "issuedAt": timezone.now().isoformat(),
            "signature": signing.dumps({"tenantId": str(tenant.pk)}, salt="soma.activation.v1"),
        }
        import json

        response = HttpResponse(json.dumps(payload, indent=2), content_type="application/json")
        response["Content-Disposition"] = f'attachment; filename="activation-{tenant.pk}.json"'
        return response


@extend_schema(
    tags=["tenants"],
    request=inline_serializer(
        "TenantTypeIn", fields={"tenantType": drf_serializers.CharField()}
    ),
    responses=inline_serializer(
        "TenantTypeOut", fields={"tenantType": drf_serializers.CharField()}
    ),
)
class TenantTypeView(SchemaAPIView):
    """GET/PUT /tenant/type — adapte écrans/vocabulaire selon le type."""

    permission_classes = [IsAdminEtablissement]

    def get(self, request):
        return Response({"tenantType": request.user.tenant.type})

    def put(self, request):
        tenant_type = request.data.get("tenantType")
        valid = {c for c, _ in Tenant._meta.get_field("type").choices}
        if tenant_type not in valid:
            return Response(
                {
                    "message": "Type invalide.",
                    "code": "invalid_type",
                    "fieldErrors": {"tenantType": f"Valeurs : {sorted(valid)}"},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        request.user.tenant.type = tenant_type
        request.user.tenant.save(update_fields=["type"])
        return Response({"tenantType": tenant_type})


_coef_fields = {
    "subjectCoefs": drf_serializers.DictField(
        child=drf_serializers.IntegerField(min_value=1)
    )
}


@extend_schema(
    tags=["tenants"],
    request=inline_serializer("SubjectCoefsIn", fields=_coef_fields),
    responses=inline_serializer("SubjectCoefsOut", fields=_coef_fields),
)
class TenantSubjectCoefficientsView(SchemaAPIView):
    """GET/PUT /tenant/subject-coefficients — coefficients par matière
    pour le calcul pondéré des bulletins."""

    permission_classes = [IsAdminEtablissement]

    def get(self, request):
        from apps.academics.models import Subject

        coefs = dict(Subject.objects.values_list("name", "coefficient"))
        return Response({"subjectCoefs": coefs})

    def put(self, request):
        from apps.academics.models import Subject

        coefs = request.data.get("subjectCoefs", {})
        if not isinstance(coefs, dict):
            return Response(
                {"message": "Format attendu : {subject: coefficient}", "code": "invalid"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        for name, coef in coefs.items():
            Subject.objects.filter(name=name).update(coefficient=max(1, int(coef)))
        return Response({"subjectCoefs": coefs})
