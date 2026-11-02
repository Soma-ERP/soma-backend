"""Jeton de licence signé — permissions hors-ligne du poste desktop.

Le jeton embarque les droits (modules, rôle, fenêtre offline) signés par le
serveur : hors-ligne, la base locale applique le même filtrage RBAC que
l'API. Renouvelé à chaque sync.
"""

import time
from datetime import timedelta

from django.conf import settings
from django.core import signing
from django.utils import timezone

LICENSE_SIGNER = "soma.license.v1"


def issue_license_token(user):
    """Permissions signées + fenêtre hors-ligne restante."""
    tenant = user.tenant
    offline_days = settings.SOMA["OFFLINE_MAX_DAYS"]

    features = {
        "role": user.role,
        "modules": list(
            tenant.tenantmodule_set.filter(is_active=True).values_list("module", flat=True)
        )
        + ["dashboard"],
        "quotaStudents": tenant.quota_students,
    }
    payload = {
        "tenantId": str(tenant.pk),
        "userId": str(user.pk),
        "subscription": tenant.subscription_status,
        "features": features,
        "offlineDaysAllowed": offline_days,
        "issuedAt": int(time.time()),
        "expiresAt": int((timezone.now() + timedelta(days=offline_days)).timestamp()),
    }
    return signing.dumps(payload, salt=LICENSE_SIGNER)


def verify_license_token(token):
    try:
        return signing.loads(token, salt=LICENSE_SIGNER, max_age=None)
    except signing.BadSignature:
        return None


def subscription_state(tenant):
    """État licence + jours hors-ligne restants pour /license/status."""
    now = timezone.now()
    if tenant.subscription_status == "trial" and tenant.trial_ends_at:
        days_left = max(0, (tenant.trial_ends_at - now).days)
    elif tenant.subscription_ends_at:
        days_left = max(0, (tenant.subscription_ends_at - now).days)
    else:
        days_left = settings.SOMA["OFFLINE_MAX_DAYS"]

    return {
        "subscription": tenant.subscription_status,
        "offlineDaysRemaining": days_left,
        "features": {
            "modules": list(
                tenant.tenantmodule_set.filter(is_active=True).values_list("module", flat=True)
            )
            + ["dashboard"],
        },
    }
