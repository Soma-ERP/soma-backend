from rest_framework import serializers


class SendSmsSerializer(serializers.Serializer):
    """POST /messaging/sms — {to, template, params}."""

    to = serializers.CharField(max_length=20)
    template = serializers.CharField(max_length=60)
    params = serializers.DictField(required=False, default=dict)


class BatchSmsSerializer(serializers.Serializer):
    """POST /messaging/sms/batch — relances ministérielles, notifications."""

    recipients = serializers.ListField(
        child=serializers.CharField(max_length=20), min_length=1, max_length=500
    )
    template = serializers.CharField(max_length=60)
    params = serializers.DictField(required=False, default=dict)
