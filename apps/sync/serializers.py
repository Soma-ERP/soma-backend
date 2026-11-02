from rest_framework import serializers


class SyncPushChangeSerializer(serializers.Serializer):
    idempotency_key = serializers.CharField(max_length=64)
    entity = serializers.CharField(max_length=50)
    action = serializers.ChoiceField(choices=["create", "update", "delete"])
    payload = serializers.DictField()
    seq = serializers.IntegerField(min_value=1)
    client_timestamp = serializers.DateTimeField()


class SyncPushSerializer(serializers.Serializer):
    device_id = serializers.CharField(max_length=64)
    changes = SyncPushChangeSerializer(many=True, min_length=1)


class NumberRangeRequestSerializer(serializers.Serializer):
    device_id = serializers.CharField(max_length=64)
    document_type = serializers.CharField(max_length=30)
    size = serializers.IntegerField(min_value=1, max_value=1000, default=100)
