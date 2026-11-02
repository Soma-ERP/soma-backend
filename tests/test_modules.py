"""Modules catalogue + règle « service actif avant création de compte »."""

import pytest

from tests.conftest import login


def auth(client, email, password):
    token = login(client, email, password).json()["token"]
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


@pytest.mark.django_db
def test_modules_catalog(api_client, tenant_admin):
    """GET /modules — les modules par défaut sont actifs, les autres activables."""
    response = api_client.get(
        "/api/v1/modules", **auth(api_client, "proviseur@lycee.cm", "Pr0v!seur2026x")
    )
    assert response.status_code == 200
    catalog = {m["module"]: m for m in response.json()}
    assert catalog["dashboard"]["active"] is True
    assert catalog["health"]["available"] is True
    assert catalog["health"]["active"] is False


@pytest.mark.django_db
def test_activate_and_deactivate_module(api_client, tenant_admin):
    headers = auth(api_client, "proviseur@lycee.cm", "Pr0v!seur2026x")

    on = api_client.put("/api/v1/tenant/modules/health/", **headers)
    assert on.status_code == 200
    assert on.json()["isActive"] is True

    # Réactivation idempotente — l'historique est préservé
    off = api_client.delete("/api/v1/tenant/modules/health/", **headers)
    assert off.status_code == 204
    on_again = api_client.put("/api/v1/tenant/modules/health/", **headers)
    assert on_again.json()["isActive"] is True


@pytest.mark.django_db
def test_unknown_module_rejected(api_client, tenant_admin):
    headers = auth(api_client, "proviseur@lycee.cm", "Pr0v!seur2026x")
    response = api_client.put("/api/v1/tenant/modules/kryptonite/", **headers)
    assert response.status_code == 404
    assert response.json()["code"] == "unknown_module"


@pytest.mark.django_db
def test_cannot_create_user_for_inactive_module(api_client, tenant_admin, tenant):
    """La règle : pas d'accès INFIRMIERE tant que le module health est inactif."""
    headers = auth(api_client, "proviseur@lycee.cm", "Pr0v!seur2026x")
    tenant_id = str(tenant_admin.tenant_id)

    denied = api_client.post(
        f"/api/v1/tenants/{tenant_id}/users/",
        {"name": "Fatou Binet", "email": "infirmiere@lycee.cm", "role": "INFIRMIERE"},
        format="json",
        **headers,
    )
    assert denied.status_code == 400
    assert denied.json()["code"] == "module_inactive"

    api_client.put("/api/v1/tenant/modules/health/", **headers)
    allowed = api_client.post(
        f"/api/v1/tenants/{tenant_id}/users/",
        {"name": "Fatou Binet", "email": "infirmiere@lycee.cm", "role": "INFIRMIERE"},
        format="json",
        **headers,
    )
    assert allowed.status_code == 201
    assert allowed.json()["status"] == "invited"


@pytest.mark.django_db
def test_non_admin_cannot_list_modules_state(api_client, teacher_user):
    headers = auth(api_client, "prof.maths@lycee.cm", "Ense!gnant2026")
    response = api_client.get("/api/v1/tenant/modules/", **headers)
    assert response.status_code == 403
