from django.db import models, transaction

from apps.core.models import TenantScopedModel


class PaymentMethod(models.TextChoices):
    ORANGE = "Orange Money"
    MTN = "MTN MoMo"
    CASH = "Espèces / Caisse"
    BANK = "Virement / Banque"


class Installment(models.TextChoices):
    T1 = "Tranche 1"
    T2 = "Tranche 2"
    FULL = "Solde Complet"


class PaymentReceipt(TenantScopedModel):
    """Versement de scolarité — append-only, jamais écrasé silencieusement.

    Les reçus émis hors-ligne arrivent via /sync/push avec
    ``pending_verification=True`` (revue admin sous 72 h).
    """

    receipt_number = models.CharField(max_length=30, db_index=True)
    student = models.ForeignKey(
        "students.Student", on_delete=models.PROTECT, related_name="payments"
    )
    academic_year = models.ForeignKey(
        "academics.AcademicYear", on_delete=models.SET_NULL, null=True, blank=True
    )
    date = models.DateField()
    amount = models.PositiveIntegerField(help_text="Montant en FCFA (entier)")
    payment_method = models.CharField(max_length=20, choices=PaymentMethod.choices)
    installment = models.CharField(max_length=20, choices=Installment.choices)
    cashier = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True)
    pending_verification = models.BooleanField(default=False)
    verified_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="verified_receipts",
    )
    created_offline = models.BooleanField(default=False)
    device_id = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ["-date", "-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["tenant", "receipt_number"], name="uniq_tenant_receipt")
        ]

    @classmethod
    def next_receipt_number(cls, tenant):
        """Numérotation atomique par tenant : REC-2026-000123."""
        from django.utils import timezone

        year = timezone.now().year
        prefix = f"REC-{year}-"
        with transaction.atomic():
            last = (
                cls.all_objects.select_for_update()
                .filter(tenant=tenant, receipt_number__startswith=prefix)
                .order_by("-receipt_number")
                .values_list("receipt_number", flat=True)
                .first()
            )
            seq = int(last.split("-")[-1]) + 1 if last else 1
            return f"{prefix}{seq:06d}"


class FeeInstallment(TenantScopedModel):
    """Tranches de scolarité définies par l'établissement."""

    name = models.CharField(max_length=30)
    amount = models.PositiveIntegerField()
    due_date = models.DateField(null=True, blank=True)
