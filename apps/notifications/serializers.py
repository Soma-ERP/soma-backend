from rest_framework import serializers

from apps.notifications.models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    desc = serializers.CharField(source="description", read_only=True)
    time = serializers.DateTimeField(source="created_at", read_only=True)

    class Meta:
        model = Notification
        fields = [
            "id",
            "type",
            "title",
            "desc",
            "time",
            "read",
            "action_text",
            "action",
        ]
