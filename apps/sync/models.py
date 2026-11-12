from django.db import models

from apps.core.models import TenantScopedModel


class SyncChangeLog(TenantScopedModel):
    """Journal serveur des mutations — source du delta pour /sync/pull.

    Chaque écriture métier appelle ``record_change`` : entity, action, payload,
    seq monotone par tenant → le client tire ``pull?since=<watermark>``.
    """

    entity = models.CharField(max_length=50, db_index=True)
    entity_id = models.CharField(max_length=64)
    action = models.CharField(
        max_length=10,
        choices=[
            ("create", "Création"),
            ("update", "Màj"),
            ("delete", "Suppression"),
        ],
    )
    payload = models.JSONField(default=dict)
    seq = models.PositiveBigIntegerField(db_index=True)
    origin_device = models.CharField(
        max_length=64,
        blank=True,
        help_text="deviceId source — évité dans le pull de ce même poste",
    )
    server_timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["seq"]
        constraints = [models.UniqueConstraint(fields=["tenant", "seq"], name="uniq_tenant_seq")]

    @classmethod
    def record(cls, tenant, entity, entity_id, action, payload, origin_device=""):
        from django.db import transaction

        with transaction.atomic():
            last = (
                cls.all_objects.select_for_update()
                .filter(tenant=tenant)
                .order_by("-seq")
                .values_list("seq", flat=True)
                .first()
            )
            return cls.objects.create(
                tenant=tenant,
                entity=entity,
                entity_id=str(entity_id),
                action=action,
                payload=payload,
                seq=(last or 0) + 1,
                origin_device=origin_device,
            )


class DeviceSyncState(TenantScopedModel):
    """Watermark par poste — avancement du pull pour ce device."""

    device = models.ForeignKey("accounts.Device", on_delete=models.CASCADE)
    watermark = models.PositiveBigIntegerField(default=0)
    last_pull_at = models.DateTimeField(null=True, blank=True)
    last_push_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["device"], name="uniq_device_state")]


class DeviceSyncAlert(TenantScopedModel):
    """Trace des alertes « poste non synchronisé » — idempotence par
    (device, alert_key, dernier contact). Si le poste re-synchronise puis
    redevient inactif, les alertes repartent (nouveau last_seen_ref).

    alert_key : "5", "10", "15", "20" (seuils) ou "critical-YYYY-MM-DD"
    (zone critique = fenêtre hors-ligne presque épuisée, 1/jour).
    """

    device = models.ForeignKey("accounts.Device", on_delete=models.CASCADE)
    alert_key = models.CharField(max_length=20)
    last_seen_ref = models.DateTimeField()
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["device", "alert_key", "last_seen_ref"],
                name="uniq_sync_alert_streak",
            )
        ]


class PushReceipt(TenantScopedModel):
    """Accusé d'une écriture poussée — idempotence par (device, seq).

    Un client qui rejoue sa file (offline → reconnexion) reçoit le même accusé
    sans créer de doublon (ex. un reçu de paiement n'est jamais créé 2×).
    """

    device = models.ForeignKey("accounts.Device", on_delete=models.CASCADE)
    device_seq = models.PositiveBigIntegerField()
    idempotency_key = models.CharField(max_length=64, db_index=True)
    entity = models.CharField(max_length=50)
    action = models.CharField(max_length=10)
    result_entity_id = models.CharField(max_length=64, blank=True)
    status = models.CharField(
        max_length=10,
        choices=[("accepted", "Accepté"), ("conflict", "Conflit"), ("rejected", "Rejeté")],
    )
    conflict_reason = models.CharField(max_length=300, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["device", "device_seq"], name="uniq_device_seq_receipt")
        ]


class NumberRange(TenantScopedModel):
    """Plage de numéros allouée à un poste (reçus, certificats) —

    évitant que deux postes hors-ligne émettent le même N° officiel.
    """

    device = models.ForeignKey("accounts.Device", on_delete=models.CASCADE)
    document_type = models.CharField(max_length=30)  # receipt, certificate…
    range_start = models.PositiveBigIntegerField()
    range_end = models.PositiveBigIntegerField()
    next_available = models.PositiveBigIntegerField()
    allocated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["device", "document_type"], name="uniq_device_doctype_range"
            )
        ]
