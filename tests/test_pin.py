"""PIN de déverrouillage — poste partagé, verrouillage idle."""

import pytest

from tests.conftest import login


def auth(client, email, password):
    data = login(client, email, password).json()
    return {"HTTP_AUTHORIZATION": f"Bearer {data['token']}"}, data["refreshToken"]


@pytest.mark.django_db
def test_set_pin_requires_password(api_client, tenant_admin):
    headers, _ = auth(api_client, "proviseur@lycee.cm", "Pr0v!seur2026x")
    denied = api_client.put(
        "/api/v1/auth/pin",
        {"pin": "1234", "current_password": "mauvais"},
        format="json",
        **headers,
    )
    assert denied.status_code == 400

    ok = api_client.put(
        "/api/v1/auth/pin",
        {"pin": "1234", "current_password": "Pr0v!seur2026x"},
        format="json",
        **headers,
    )
    assert ok.status_code == 200
    assert ok.json()["hasPin"] is True


@pytest.mark.django_db
def test_pin_unlock_returns_fresh_token(api_client, tenant_admin):
    headers, refresh = auth(api_client, "proviseur@lycee.cm", "Pr0v!seur2026x")
    api_client.put(
        "/api/v1/auth/pin",
        {"pin": "1234", "current_password": "Pr0v!seur2026x"},
        format="json",
        **headers,
    )
    unlocked = api_client.post(
        "/api/v1/auth/unlock",
        {"refreshToken": refresh, "pin": "1234"},
        format="json",
    )
    assert unlocked.status_code == 200
    assert "token" in unlocked.json()

    # Le token déverrouillé fonctionne
    me = api_client.get(
        "/api/v1/auth/me",
        HTTP_AUTHORIZATION=f"Bearer {unlocked.json()['token']}",
    )
    assert me.status_code == 200


@pytest.mark.django_db
def test_pin_unlock_wrong_pin_fails(api_client, tenant_admin):
    headers, refresh = auth(api_client, "proviseur@lycee.cm", "Pr0v!seur2026x")
    api_client.put(
        "/api/v1/auth/pin",
        {"pin": "1234", "current_password": "Pr0v!seur2026x"},
        format="json",
        **headers,
    )
    response = api_client.post(
        "/api/v1/auth/unlock",
        {"refreshToken": refresh, "pin": "9999"},
        format="json",
    )
    assert response.status_code == 400


@pytest.mark.django_db
def test_pin_unlock_requires_valid_session(api_client, tenant_admin):
    """Le PIN seul ne suffit jamais — sans refresh valide → 400."""
    response = api_client.post(
        "/api/v1/auth/unlock",
        {"refreshToken": "faux-token", "pin": "1234"},
        format="json",
    )
    assert response.status_code == 400


@pytest.mark.django_db
def test_pin_not_set(api_client, tenant_admin):
    _, refresh = auth(api_client, "proviseur@lycee.cm", "Pr0v!seur2026x")
    response = api_client.post(
        "/api/v1/auth/unlock",
        {"refreshToken": refresh, "pin": "1234"},
        format="json",
    )
    assert response.status_code == 400
    assert "Aucun PIN" in str(response.json())


@pytest.mark.django_db
def test_me_exposes_has_pin_and_idle_minutes(api_client, tenant_admin):
    headers, _ = auth(api_client, "proviseur@lycee.cm", "Pr0v!seur2026x")
    me = api_client.get("/api/v1/auth/me", **headers).json()
    assert me["hasPin"] is False
    assert me["idleLockMinutes"] == 10

    api_client.put(
        "/api/v1/auth/pin",
        {"pin": "1234", "current_password": "Pr0v!seur2026x"},
        format="json",
        **headers,
    )
    me2 = api_client.get("/api/v1/auth/me", **headers).json()
    assert me2["hasPin"] is True
