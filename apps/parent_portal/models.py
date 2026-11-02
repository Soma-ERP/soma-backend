from django.db import models

from apps.core.models import TenantScopedModel


class ParentRequest(TenantScopedModel):
    """Demande administrative d'un parent (duplicata, attestation…)."""

    class Status(models.TextChoices):
        PENDING = "pending", "En attente"
        APPROVED = "approved", "Approuvée"
        REJECTED = "rejected", "Rejetée"
        DONE = "done", "Traitée"

    parent = models.ForeignKey(
        "accounts.User",
        on_delete=models.CASCADE,
        limit_choices_to={"role": "PARENT"},
    )
    child = models.ForeignKey("students.Student", on_delete=models.CASCADE)
    request_type = models.CharField(max_length=50)  # duplicata, attestation…
    details = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    handled_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="handled_requests",
    )


class ParentAppointment(TenantScopedModel):
    """Rendez-vous parent ↔ personnel."""

    class Status(models.TextChoices):
        REQUESTED = "requested", "Demandé"
        CONFIRMED = "confirmed", "Confirmé"
        CANCELLED = "cancelled", "Annulé"
        DONE = "done", "Effectué"

    parent = models.ForeignKey(
        "accounts.User",
        on_delete=models.CASCADE,
        limit_choices_to={"role": "PARENT"},
        related_name="appointments",
    )
    child = models.ForeignKey("students.Student", on_delete=models.CASCADE, null=True, blank=True)
    staff_member = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        related_name="appointments_with_parents",
    )
    requested_at = models.DateTimeField()
    confirmed_at = models.DateTimeField(null=True, blank=True)
    motif = models.CharField(max_length=300)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.REQUESTED)


class ParentMessage(TenantScopedModel):
    """Messagerie parent ↔ établissement."""

    parent = models.ForeignKey(
        "accounts.User",
        on_delete=models.CASCADE,
        limit_choices_to={"role": "PARENT"},
    )
    body = models.TextField()
    from_parent = models.BooleanField(default=True)
    read = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]
