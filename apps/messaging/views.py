from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import HasRole
from apps.messaging.serializers import BatchSmsSerializer, SendSmsSerializer
from apps.messaging.services import dispatch_sms

SMS_ROLES = (
    "SUPER_ADMIN_SOMA",
    "ADMIN_ETABLISSEMENT",
    "PROVISEUR",
    "CENSEUR",
    "PREFET",
    "INTENDANT",
    "CAISSIER",
    "SECRETAIRE",
)


@extend_schema(tags=["messaging"])
class SendSmsView(APIView):
    serializer_class = SendSmsSerializer
    permission_classes = [HasRole.with_roles(*SMS_ROLES)]

    def post(self, request):
        serializer = SendSmsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        dispatch_sms(
            to=serializer.validated_data["to"],
            template=serializer.validated_data["template"],
            params=serializer.validated_data["params"],
            tenant_id=str(request.user.tenant_id),
        )
        return Response(status=status.HTTP_202_ACCEPTED)


@extend_schema(tags=["messaging"])
class BatchSmsView(APIView):
    serializer_class = BatchSmsSerializer
    permission_classes = [HasRole.with_roles(*SMS_ROLES)]

    def post(self, request):
        serializer = BatchSmsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        for recipient in data["recipients"]:
            dispatch_sms(
                to=recipient,
                template=data["template"],
                params=data["params"],
                tenant_id=str(request.user.tenant_id),
            )
        return Response({"queued": len(data["recipients"])}, status=status.HTTP_202_ACCEPTED)
