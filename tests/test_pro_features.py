"""Flux « pro » : typeProfile, visibleModules, rôles par type, logout-all,
activation tenant, quota élèves, rappels d'abonnement et alertes de sync."""

from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone

from apps.accounts.models import Device, User
from apps.sync.alerts import send_stale_sync_alerts
from apps.sync.models import DeviceSyncAlert
from apps.tenants.models import SubscriptionReminder, Tenant
from apps.tenants.reminders import send_subscription_reminders
from tests.conftest import login


def _auth(client, email, password):
    return {"HTTP_AUTHORIZATION": f"Bearer {login(client, email, password).json()['token']}"}


ADMIN_PWD = "Pr0v!seur2026x"


# --- typeProfile / visibleModules -------------------------------------------

@pytest.mark.django_db
def test_visible_modules_filtered_by_role(api_client, tenant, tenant_admin):
    """La sidebar d'une secrétaire est filtrée, celle du responsable complète."""
    User.objects.create_user(
        email="sec@lycee.cm", password="Secr3taire2026x",
        role="SECRETAIRE", tenant=tenant,
    )
    sec = login(api_client, "sec@lycee.cm", "Secr3taire2026x").json()["user"]
    assert "dashboard" in sec["visibleModules"]
    assert "finance" not in sec["visibleModules"]
    assert "grades" not in sec["visibleModules"]

    adm = login(api_client, "proviseur@lycee.cm", ADMIN_PWD).json()["user"]
    assert "finance" in adm["visibleModules"]
    assert len(adm["visibleModules"]) > len(sec["visibleModules"])


@pytest.mark.django_db
def test_type_profile_secondary(api_client, tenant_admin):
    """Un tenant secondaire : notes /20, 6 séquences, séries."""
    user = login(api_client, "proviseur@lycee.cm", ADMIN_PWD).json()["user"]
    tp = user["typeProfile"]
    assert tp["grading"] == "average20"
    assert tp["hasSeries"] is True
    assert tp["terms"][0] == "Séquence 1"
    assert "CENSEUR" in tp["roles"]


@pytest.mark.django_db
def test_type_profile_primary_and_role_not_allowed(api_client, db):
    """Primaire : compétences, instituteurs — Censeur impossible (et inversement)."""
    primaire = Tenant.objects.create(name="École Primaire de Test", type="primaire")
    primaire.provision_default_modules()
    User.objects.create_user(
        email="dir@primaire.cm", password="Dir3cteur2026x",
        role="DIRECTEUR_PRIMAIRE", tenant=primaire,
    )
    headers = _auth(api_client, "dir@primaire.cm", "Dir3cteur2026x")
    user = login(api_client, "dir@primaire.cm", "Dir3cteur2026x").json()["user"]
    assert user["typeProfile"]["grading"] == "competencies"
    assert "INSTITUTEUR" in user["typeProfile"]["roles"]
    assert "CENSEUR" not in user["typeProfile"]["roles"]

    r = api_client.post(
        f"/api/v1/tenants/{primaire.pk}/users/",
        {"name": "X", "email": "c@p.cm", "role": "CENSEUR"},
        format="json", **headers,
    )
    assert r.status_code == 400 and r.json()["code"] == "role_not_allowed"

    r = api_client.post(
        f"/api/v1/tenants/{primaire.pk}/users/",
        {"name": "Maitre Y", "email": "i@p.cm", "role": "INSTITUTEUR"},
        format="json", **headers,
    )
    assert r.status_code == 201


# --- Sécurité session / devices ---------------------------------------------

@pytest.mark.django_db
def test_logout_all_revokes_devices(api_client, tenant_admin):
    headers = _auth(api_client, "proviseur@lycee.cm", ADMIN_PWD)
    api_client.post(
        "/api/v1/devices/", {"deviceName": "PC1", "platform": "windows"},
        format="json", **headers,
    )
    r = api_client.post("/api/v1/auth/logout-all", {}, format="json", **headers)
    assert r.status_code == 204
    assert Device.objects.filter(user=tenant_admin, revoked_at__isnull=False).exists()


@pytest.mark.django_db
def test_first_login_sets_tenant_activated_at(api_client, tenant, tenant_admin):
    assert tenant.activated_at is None
    login(api_client, "proviseur@lycee.cm", ADMIN_PWD)
    tenant.refresh_from_db()
    assert tenant.activated_at is not None
    tenant_admin.refresh_from_db()
    assert tenant_admin.last_login is not None


# --- Quota élèves -----------------------------------------------------------

@pytest.mark.django_db
def test_student_quota_exceeded(api_client, tenant, tenant_admin):
    tenant.quota_students = 1
    tenant.save(update_fields=["quota_students"])
    headers = _auth(api_client, "proviseur@lycee.cm", ADMIN_PWD)
    payload = {
        "name": "Élève Un", "matricule": "M-001", "gender": "M",
        "dob": "2015-01-01", "pob": "Douala", "status": "Nouveau",
        "parent_name": "Parent Un", "parent_phone": "+237600000001",
    }
    assert api_client.post("/api/v1/students/", payload, format="json", **headers).status_code == 201
    payload["matricule"] = "M-002"
    r = api_client.post("/api/v1/students/", payload, format="json", **headers)
    assert r.status_code == 400 and r.json()["code"] == "quota_exceeded"


# --- Rappels d'abonnement ---------------------------------------------------

@pytest.mark.django_db
def test_subscription_reminders_threshold_and_idempotent(tenant, tenant_admin):
    """Échéance à J-5 → rappel J-7 envoyé une seule fois, email aux responsables."""
    tenant.subscription_status = "active"
    tenant.subscription_ends_at = timezone.now() + timedelta(days=5)
    tenant.save(update_fields=["subscription_status", "subscription_ends_at"])

    sent = send_subscription_reminders()
    assert sent == 1
    keys = set(
        SubscriptionReminder.objects.filter(tenant=tenant).values_list(
            "threshold_days", flat=True
        )
    )
    # J-7 envoyé + seuils plus larges marqués comme couverts
    assert {30, 14, 7} <= keys
    assert len(mail.outbox) == 1
    assert "expiration" in mail.outbox[0].subject.lower() or "expire" in mail.outbox[0].subject.lower()

    # 2e passage : rien de nouveau
    assert send_subscription_reminders() == 0
    assert len(mail.outbox) == 1


@pytest.mark.django_db
def test_subscription_reminders_renewed_cycle(tenant, tenant_admin):
    """Après renouvellement, les rappels repartent pour la nouvelle échéance."""
    tenant.subscription_status = "active"
    tenant.subscription_ends_at = timezone.now() + timedelta(days=5)
    tenant.save(update_fields=["subscription_status", "subscription_ends_at"])
    send_subscription_reminders()

    # Renouvellement → nouvelle échéance dans 5 j, un an plus tard
    tenant.subscription_ends_at = timezone.now() + timedelta(days=365 + 5)
    tenant.save(update_fields=["subscription_ends_at"])
    tenant.subscription_ends_at = timezone.now() + timedelta(days=5)
    tenant.save(update_fields=["subscription_ends_at"])
    # Nouvelle échéance (= nouvel ends_at) → un rappel repart
    assert send_subscription_reminders() == 1
    assert len(mail.outbox) == 2


# --- Alertes « poste non synchronisé » --------------------------------------

@pytest.mark.django_db
def test_stale_sync_alert_sent_once(tenant, tenant_admin):
    """Poste inactif 12 j → alerte au propriétaire + responsables ; idempotent."""
    device = Device.objects.create(
        user=tenant_admin, device_id="pc-1", device_name="PC Secrétariat",
        platform="windows", last_seen_at=timezone.now() - timedelta(days=12),
    )
    sent = send_stale_sync_alerts()
    assert sent == 1
    assert DeviceSyncAlert.objects.filter(device=device, alert_key="10").exists()
    assert len(mail.outbox) == 1

    assert send_stale_sync_alerts() == 0
    assert len(mail.outbox) == 1


@pytest.mark.django_db
def test_license_status_includes_sync_block(api_client, tenant, tenant_admin):
    Device.objects.create(
        user=tenant_admin, device_id="pc-2", device_name="PC",
        platform="windows", last_seen_at=timezone.now() - timedelta(days=6),
    )
    headers = _auth(api_client, "proviseur@lycee.cm", ADMIN_PWD)
    r = api_client.get("/api/v1/license/status?deviceId=pc-2", **headers)
    sync = r.json()["sync"]
    assert sync["daysSinceSync"] >= 6
    assert sync["syncAlert"] == "reminder"


@pytest.mark.django_db
def test_revoked_device_gets_no_alert(tenant, tenant_admin):
    """Un poste révoqué n'alerte personne."""
    Device.objects.create(
        user=tenant_admin, device_id="pc-3", device_name="PC révoqué",
        platform="windows",
        last_seen_at=timezone.now() - timedelta(days=30),
        revoked_at=timezone.now(),
    )
    assert send_stale_sync_alerts() == 0
