import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.tenants.models import Tenant


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def tenant(db):
    t = Tenant.objects.create(
        name="Lycée de Nkol-Eton",
        type="secondaire",
        plan="trial",
    )
    t.provision_default_modules()
    return t


@pytest.fixture
def other_tenant(db):
    t = Tenant.objects.create(name="Collège Bilingue", type="secondaire")
    t.provision_default_modules()
    return t


@pytest.fixture
def super_admin(db):
    return User.objects.create_user(
        email="admin@soma.education",
        password="Sup3r$ecurePwd!",
        first_name="Soma",
        last_name="Admin",
        role="SUPER_ADMIN_SOMA",
    )


@pytest.fixture
def tenant_admin(tenant):
    return User.objects.create_user(
        email="proviseur@lycee.cm",
        password="Pr0v!seur2026x",
        first_name="Jean",
        last_name="Mbarga",
        role="ADMIN_ETABLISSEMENT",
        tenant=tenant,
    )


@pytest.fixture
def teacher_user(tenant):
    return User.objects.create_user(
        email="prof.maths@lycee.cm",
        password="Ense!gnant2026",
        first_name="Marie",
        last_name="Ngo",
        role="ENSEIGNANT",
        tenant=tenant,
    )


def login(client, email, password):
    return client.post(
        "/api/v1/auth/login",
        {"identifier": email, "password": password},
        format="json",
    )
