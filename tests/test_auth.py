"""Smoke tests — auth contract + isolation tenant."""

import pytest

from tests.conftest import login

pytestmark = pytest.mark.django_db


def test_login_returns_contract_shape(api_client, tenant_admin):
    response = login(api_client, "proviseur@lycee.cm", "Pr0v!seur2026x")
    assert response.status_code == 200
    data = response.json()
    assert "token" in data and "refreshToken" in data
    assert data["user"]["role"] == "ADMIN_ETABLISSEMENT"
    assert data["user"]["tenantType"] == "secondaire"
    assert data["mustChangePassword"] is False


def test_login_rejects_wrong_password(api_client, tenant_admin):
    response = login(api_client, "proviseur@lycee.cm", "mauvais-mot-de-passe")
    assert response.status_code == 400
    assert "fieldErrors" in response.json()


def test_me_returns_profile(api_client, tenant_admin):
    token = login(api_client, "proviseur@lycee.cm", "Pr0v!seur2026x").json()["token"]
    response = api_client.get("/api/v1/auth/me", HTTP_AUTHORIZATION=f"Bearer {token}")
    assert response.status_code == 200
    assert response.json()["email"] == "proviseur@lycee.cm"


def test_tenant_list_requires_super_admin(api_client, tenant_admin, super_admin):
    token = login(api_client, "proviseur@lycee.cm", "Pr0v!seur2026x").json()["token"]
    denied = api_client.get("/api/v1/tenants/", HTTP_AUTHORIZATION=f"Bearer {token}")
    assert denied.status_code == 403

    sa_token = login(api_client, "admin@soma.education", "Sup3r$ecurePwd!").json()["token"]
    allowed = api_client.get("/api/v1/tenants/", HTTP_AUTHORIZATION=f"Bearer {sa_token}")
    assert allowed.status_code == 200
    assert "data" in allowed.json() and "meta" in allowed.json()


def test_admin_cannot_access_other_tenant(api_client, tenant_admin, other_tenant):
    token = login(api_client, "proviseur@lycee.cm", "Pr0v!seur2026x").json()["token"]
    response = api_client.get(
        f"/api/v1/tenants/{other_tenant.id}/",
        HTTP_AUTHORIZATION=f"Bearer {token}",
    )
    assert response.status_code == 403


def test_account_locks_after_max_failures(api_client, tenant_admin):
    for _ in range(5):
        login(api_client, "proviseur@lycee.cm", "mauvais-mot-de-passe")
    response = login(api_client, "proviseur@lycee.cm", "Pr0v!seur2026x")
    assert response.status_code == 400
    assert "verrouillé" in str(response.json())
