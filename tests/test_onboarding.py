"""Wizard d'onboarding + années académiques."""

import pytest

from tests.conftest import login


def auth(client, email, password):
    token = login(client, email, password).json()["token"]
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


@pytest.mark.django_db
def test_onboarding_flow(api_client, tenant_admin):
    headers = auth(api_client, "proviseur@lycee.cm", "Pr0v!seur2026x")

    status0 = api_client.get("/api/v1/onboarding/status", **headers).json()
    assert status0["currentStep"] == "profile"
    assert status0["completed"] is False

    api_client.patch(
        "/api/v1/onboarding/profile",
        {
            "display_name": "Lycée de Nkol-Eton",
            "city": "Yaoundé",
            "current_academic_year": "2025-2026",
        },
        format="json",
        **headers,
    )
    api_client.patch(
        "/api/v1/onboarding/structure",
        {
            "cycles": ["1er cycle", "2nd cycle"],
            "classes": [
                {"name": "6e A", "level": "6e", "cycle": "1er cycle", "capacity": 60},
                {"name": "Tle C", "level": "Terminale", "cycle": "2nd cycle"},
            ],
            "subjects": [
                {"name": "Mathématiques", "coefficient": 7},
                {"name": "Français", "coefficient": 5},
            ],
        },
        format="json",
        **headers,
    )

    status1 = api_client.get("/api/v1/onboarding/status", **headers).json()
    assert status1["steps"]["profile"] is True
    assert status1["steps"]["structure"] is True

    done = api_client.post("/api/v1/onboarding/complete", **headers)
    assert done.status_code == 200
    assert done.json()["completed"] is True


@pytest.mark.django_db
def test_onboarding_complete_requires_minimum(api_client, tenant_admin):
    headers = auth(api_client, "proviseur@lycee.cm", "Pr0v!seur2026x")
    response = api_client.post("/api/v1/onboarding/complete", **headers)
    assert response.status_code == 400
    assert response.json()["code"] == "onboarding_incomplete"


@pytest.mark.django_db
def test_academic_years_crud(api_client, tenant_admin):
    headers = auth(api_client, "proviseur@lycee.cm", "Pr0v!seur2026x")

    created = api_client.post(
        "/api/v1/academic-years/",
        {
            "name": "2025-2026",
            "start_date": "2025-09-01",
            "end_date": "2026-06-30",
            "is_current": True,
        },
        format="json",
        **headers,
    )
    assert created.status_code == 201
    assert created.json()["status"] == "active"

    current = api_client.get("/api/v1/academic-years/current/", **headers)
    assert current.json()["name"] == "2025-2026"

    year_id = created.json()["id"]
    closed = api_client.post(f"/api/v1/academic-years/{year_id}/close/", **headers)
    assert closed.status_code == 200
    assert closed.json()["status"] == "closed"

    again = api_client.post(f"/api/v1/academic-years/{year_id}/close/", **headers)
    assert again.status_code == 409


@pytest.mark.django_db
def test_dashboard_stats_shape(api_client, tenant_admin):
    headers = auth(api_client, "proviseur@lycee.cm", "Pr0v!seur2026x")
    response = api_client.get("/api/v1/dashboard/stats", **headers)
    assert response.status_code == 200
    data = response.json()
    assert data["teachersTotal"] == 0  # pas encore d'enseignant créé
    assert data["usersTotal"] == 1
    assert "recoveryRatePercent" in data
