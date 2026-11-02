from rest_framework import serializers

from apps.parent_portal.models import (
    ParentAppointment,
    ParentMessage,
    ParentRequest,
)
from apps.students.models import Student


class ChildSerializer(serializers.ModelSerializer):
    class_name = serializers.CharField(read_only=True)

    class Meta:
        model = Student
        fields = ["id", "name", "matricule", "class_name", "gender", "photo_url"]


class ParentRequestSerializer(serializers.ModelSerializer):
    child_name = serializers.CharField(source="child.name", read_only=True)

    class Meta:
        model = ParentRequest
        fields = [
            "id",
            "child",
            "child_name",
            "request_type",
            "details",
            "status",
            "created_at",
        ]
        read_only_fields = ["id", "status", "created_at"]


class ParentAppointmentSerializer(serializers.ModelSerializer):
    child_name = serializers.CharField(source="child.name", read_only=True)

    class Meta:
        model = ParentAppointment
        fields = [
            "id",
            "child",
            "child_name",
            "staff_member",
            "requested_at",
            "confirmed_at",
            "motif",
            "status",
            "created_at",
        ]
        read_only_fields = ["id", "status", "confirmed_at", "created_at"]


class ParentMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ParentMessage
        fields = ["id", "body", "from_parent", "read", "created_at"]
        read_only_fields = ["id", "from_parent", "read", "created_at"]
