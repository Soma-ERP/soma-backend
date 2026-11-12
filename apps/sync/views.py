from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Device
from apps.core.schema import SchemaAPIView
from apps.sync.handlers import HANDLERS
from apps.sync.models import DeviceSyncState, NumberRange, PushReceipt, SyncChangeLog
from apps.sync.serializers import (
    NumberRangeRequestSerializer,
    SyncPushSerializer,
)


def _device(request, device_id):
    return Device.objects.filter(
        device_id=device_id, user=request.user, revoked_at__isnull=True
    ).first()


@extend_schema(tags=["sync"])
class SyncPushView(APIView):
    serializer_class = SyncPushSerializer
    """POST /sync/push — écritures hors-ligne, idempotentes par (device, seq)."""

    @transaction.atomic
    def post(self, request):
        serializer = SyncPushSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        device = _device(request, data["device_id"])
        if device is None:
            return Response(
                {"message": "Poste inconnu ou révoqué.", "code": "device_revoked"},
                status=status.HTTP_403_FORBIDDEN,
            )

        tenant = request.user.tenant
        accepted, conflicts = [], []

        for change in sorted(data["changes"], key=lambda c: c["seq"]):
            # Idempotence : même (device, seq) déjà poussé → rejouer l'accusé
            existing = PushReceipt.objects.filter(device=device, device_seq=change["seq"]).first()
            if existing:
                (accepted if existing.status == "accepted" else conflicts).append(
                    {
                        "idempotencyKey": change["idempotency_key"],
                        "seq": change["seq"],
                        "status": existing.status,
                        "entityId": existing.result_entity_id,
                        "conflictReason": existing.conflict_reason or None,
                        "duplicate": True,
                    }
                )
                continue

            # Décalage d'horloge > 5 min → alerte serveur (contrat)
            skew = abs((timezone.now() - change["client_timestamp"]).total_seconds())
            handler = HANDLERS.get((change["entity"], change["action"]))
            if handler is None:
                PushReceipt.objects.create(
                    tenant=tenant,
                    device=device,
                    device_seq=change["seq"],
                    idempotency_key=change["idempotency_key"],
                    entity=change["entity"],
                    action=change["action"],
                    status="conflict",
                    conflict_reason="Entité/action non supportée",
                )
                conflicts.append(
                    {
                        "idempotencyKey": change["idempotency_key"],
                        "seq": change["seq"],
                        "status": "conflict",
                        "conflictReason": "Entité/action non supportée",
                    }
                )
                continue

            entity_id, error = handler(tenant, request.user, change["payload"])
            if error:
                PushReceipt.objects.create(
                    tenant=tenant,
                    device=device,
                    device_seq=change["seq"],
                    idempotency_key=change["idempotency_key"],
                    entity=change["entity"],
                    action=change["action"],
                    status="conflict",
                    conflict_reason=error,
                )
                conflicts.append(
                    {
                        "idempotencyKey": change["idempotency_key"],
                        "seq": change["seq"],
                        "status": "conflict",
                        "conflictReason": error,
                    }
                )
            else:
                PushReceipt.objects.create(
                    tenant=tenant,
                    device=device,
                    device_seq=change["seq"],
                    idempotency_key=change["idempotency_key"],
                    entity=change["entity"],
                    action=change["action"],
                    status="accepted",
                    result_entity_id=entity_id,
                )
                # Journal pour les autres postes (pull delta)
                SyncChangeLog.record(
                    tenant,
                    change["entity"],
                    entity_id,
                    change["action"],
                    change["payload"],
                    origin_device=device.device_id,
                )
                entry = {
                    "idempotencyKey": change["idempotency_key"],
                    "seq": change["seq"],
                    "status": "accepted",
                    "entityId": entity_id,
                }
                if skew > 300:
                    entry["clockSkewWarning"] = True
                accepted.append(entry)

        state, _ = DeviceSyncState.objects.get_or_create(tenant=tenant, device=device)
        state.last_push_at = timezone.now()
        state.save(update_fields=["last_push_at"])
        device.last_seen_at = timezone.now()
        device.save(update_fields=["last_seen_at"])

        return Response({"accepted": accepted, "conflicts": conflicts})


@extend_schema(tags=["sync"])
class SyncPullView(SchemaAPIView):
    """GET /sync/pull?since={watermark} — delta incrémental paginé."""

    def get(self, request):
        since = int(request.query_params.get("since", 0))
        device_id = request.query_params.get("deviceId", "")
        tenant = request.user.tenant

        device = _device(request, device_id) if device_id else None
        if device_id and device is None:
            return Response(
                {"message": "Poste inconnu ou révoqué.", "code": "device_revoked"},
                status=status.HTTP_403_FORBIDDEN,
            )

        qs = SyncChangeLog.objects.filter(seq__gt=since)
        if device:
            qs = qs.exclude(origin_device=device.device_id)
        qs = qs.order_by("seq")[:500]  # page de 500 — reprise sur coupure

        changes = [
            {
                "seq": c.seq,
                "entity": c.entity,
                "entityId": c.entity_id,
                "action": c.action,
                "payload": c.payload,
                "serverTimestamp": c.server_timestamp.isoformat(),
            }
            for c in qs
        ]
        watermark = changes[-1]["seq"] if changes else since

        if device:
            state, _ = DeviceSyncState.objects.get_or_create(tenant=tenant, device=device)
            state.watermark = watermark
            state.last_pull_at = timezone.now()
            state.save(update_fields=["watermark", "last_pull_at"])
            # Heartbeat : tout contact compte comme « poste vu »
            device.last_seen_at = timezone.now()
            device.save(update_fields=["last_seen_at"])

        return Response({"changes": changes, "watermark": watermark})


@extend_schema(tags=["sync"])
class NumberRangesView(APIView):
    serializer_class = NumberRangeRequestSerializer
    """GET /sync/number-ranges?deviceId=&documentType=&size=

    Alloue une plage de numéros officiels par poste — deux postes hors-ligne
    ne peuvent jamais émettre le même N° de reçu/certificat.
    """

    def get(self, request):
        serializer = NumberRangeRequestSerializer(
            data={
                "device_id": request.query_params.get("deviceId", ""),
                "document_type": request.query_params.get("documentType", "receipt"),
                "size": request.query_params.get("size", 100),
            }
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        device = _device(request, data["device_id"])
        if device is None:
            return Response(
                {"message": "Poste inconnu ou révoqué.", "code": "device_revoked"},
                status=status.HTTP_403_FORBIDDEN,
            )

        tenant = request.user.tenant
        with transaction.atomic():
            last = (
                NumberRange.objects.select_for_update()
                .filter(document_type=data["document_type"])
                .order_by("-range_end")
                .first()
            )
            start = (last.range_end + 1) if last else 1
            end = start + data["size"] - 1
            NumberRange.objects.update_or_create(
                tenant=tenant,
                device=device,
                document_type=data["document_type"],
                defaults={"range_start": start, "range_end": end, "next_available": start},
            )
        return Response(
            {
                "deviceId": device.device_id,
                "documentType": data["document_type"],
                "rangeStart": start,
                "rangeEnd": end,
            }
        )
