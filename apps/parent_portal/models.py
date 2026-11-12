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
    """Messagerie parent ↔ établissement — un fil par (enfant, destinataire).

    Le tenant porte l'école de l'enfant : le staff concerné voit le fil
    dans sa boîte scopée tenant.
    """

    class Motif(models.TextChoices):
        SICK = "sick", "Enfant malade"
        LATE = "late", "Retard"
        ABSENCE = "absence", "Absence"
        PAYMENT = "payment", "Paiement"
        OTHER = "other", "Autre"

    class Status(models.TextChoices):
        OPEN = "open", "Ouvert"
        TREATED = "treated", "Traité"

    parent = models.ForeignKey(
        "accounts.User",
        on_delete=models.CASCADE,
        limit_choices_to={"role": "PARENT"},
    )
    child = models.ForeignKey(
        "students.Student", on_delete=models.CASCADE, null=True, blank=True
    )
    recipient = models.CharField(max_length=30, default="vie_scolaire")
    motif = models.CharField(max_length=10, choices=Motif.choices, default=Motif.OTHER)
    body = models.TextField()
    attachment_url = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    from_parent = models.BooleanField(default=True)
    read = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]


class ParentPayment(TenantScopedModel):
    """Paiement mobile initié depuis l'app parent (MoMo / Orange / carte).

    Le reçu officiel (PaymentReceipt) n'est émis qu'après confirmation
    du prestataire — ce modèle trace la transaction en amont.
    """

    class Method(models.TextChoices):
        MOMO = "momo", "MTN Mobile Money"
        ORANGE = "orange", "Orange Money"
        CARD = "card", "Carte bancaire"

    class Status(models.TextChoices):
        PENDING = "pending", "En attente"
        CONFIRMED = "confirmed", "Confirmé"
        FAILED = "failed", "Échoué"

    parent = models.ForeignKey(
        "accounts.User",
        on_delete=models.CASCADE,
        limit_choices_to={"role": "PARENT"},
        related_name="payments",
    )
    child = models.ForeignKey("students.Student", on_delete=models.CASCADE)
    amount = models.PositiveIntegerField()
    method = models.CharField(max_length=10, choices=Method.choices)
    phone = models.CharField(max_length=20)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING
    )
    provider_ref = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ["-created_at"]


class Guardian(TenantScopedModel):
    """Co-parent / tuteur délégué — droits par enfant (écran « Famille & accès »)."""

    class Level(models.TextChoices):
        ADMIN = "admin", "Tous les droits"
        LIMITED = "limited", "Limité"
        READONLY = "readonly", "Lecture seule"

    DEFAULT_PERMISSIONS = {
        "admin": {
            "viewGrades": True, "viewAttendance": True, "viewDiscipline": True,
            "viewHealth": True, "payFees": True, "bookAppointments": True,
            "messageStaff": True, "adminRequests": True,
        },
        "limited": {
            "viewGrades": True, "viewAttendance": True, "viewDiscipline": True,
            "viewHealth": False, "payFees": False, "bookAppointments": True,
            "messageStaff": True, "adminRequests": False,
        },
        "readonly": {
            "viewGrades": True, "viewAttendance": True, "viewDiscipline": False,
            "viewHealth": False, "payFees": False, "bookAppointments": False,
            "messageStaff": False, "adminRequests": False,
        },
    }

    parent = models.ForeignKey(
        "accounts.User",
        on_delete=models.CASCADE,
        limit_choices_to={"role": "PARENT"},
        related_name="guardian_links",
    )
    child = models.ForeignKey(
        "students.Student", on_delete=models.CASCADE, related_name="guardians"
    )
    level = models.CharField(
        max_length=10, choices=Level.choices, default=Level.READONLY
    )
    permissions = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["parent", "child"], name="uniq_guardian_parent_child"
            )
        ]

    def effective_permissions(self):
        base = dict(self.DEFAULT_PERMISSIONS.get(self.level, {}))
        base.update(self.permissions or {})
        return base


class ParentPushToken(TenantScopedModel):
    """Token FCM/APNs de l'appareil du parent — notifications push."""

    parent = models.ForeignKey(
        "accounts.User",
        on_delete=models.CASCADE,
        limit_choices_to={"role": "PARENT"},
        related_name="push_tokens",
    )
    token = models.CharField(max_length=255, unique=True)
    platform = models.CharField(
        max_length=10, choices=[("android", "Android"), ("ios", "iOS")],
        default="android",
    )

    class Meta:
        ordering = ["-created_at"]
