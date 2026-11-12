from rest_framework import serializers

from apps.parent_portal.models import (
    Guardian,
    ParentAppointment,
    ParentMessage,
    ParentRequest,
)
from apps.students.models import Student


class ChildSerializer(serializers.ModelSerializer):
    class_name = serializers.CharField(read_only=True)
    school_name = serializers.CharField(source="tenant.name", read_only=True)
    school_type = serializers.CharField(source="tenant.type", read_only=True)
    academic_year = serializers.CharField(
        source="tenant.current_academic_year", read_only=True
    )
    alert_level = serializers.SerializerMethodField()
    is_new = serializers.SerializerMethodField()

    class Meta:
        model = Student
        fields = [
            "id",
            "name",
            "matricule",
            "class_name",
            "gender",
            "photo_url",
            "school_name",
            "school_type",
            "academic_year",
            "alert_level",
            "is_new",
        ]

    def get_alert_level(self, child):
        """Pastille de la vue famille : rouge = absence non justifiée,
        orange = impayé, vert = RAS."""
        if child.unjustified_absences_hours:
            return "critical"
        if child.tuition_status == "insolvable":
            return "warning"
        return "none"

    def get_is_new(self, child):
        from django.utils import timezone

        return (timezone.now() - child.created_at).days < 7


class ParentChildMixin:
    """Un parent ne peut référencer que SES enfants (tous tenants confondus)."""

    def validate_child(self, child):
        user = self.context["request"].user
        if child is not None and not Student.all_objects.filter(
            pk=child.pk, parent_user=user
        ).exists():
            raise serializers.ValidationError("Enfant introuvable.")
        return child


class ParentRequestSerializer(ParentChildMixin, serializers.ModelSerializer):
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


class ParentAppointmentSerializer(ParentChildMixin, serializers.ModelSerializer):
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


class ParentMessageSerializer(ParentChildMixin, serializers.ModelSerializer):
    child_name = serializers.CharField(source="child.name", read_only=True)
    school_name = serializers.CharField(source="tenant.name", read_only=True)

    class Meta:
        model = ParentMessage
        fields = [
            "id",
            "child",
            "child_name",
            "school_name",
            "recipient",
            "motif",
            "body",
            "attachment_url",
            "status",
            "from_parent",
            "read",
            "created_at",
        ]
        read_only_fields = ["id", "status", "from_parent", "read", "created_at"]


class GuardianSerializer(serializers.ModelSerializer):
    parent_name = serializers.SerializerMethodField()
    child_name = serializers.CharField(source="child.name", read_only=True)
    effective = serializers.SerializerMethodField()

    class Meta:
        model = Guardian
        fields = [
            "id",
            "parent",
            "parent_name",
            "child",
            "child_name",
            "level",
            "permissions",
            "effective",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def get_parent_name(self, obj):
        return f"{obj.parent.first_name} {obj.parent.last_name}".strip() or obj.parent.email

    def get_effective(self, obj):
        return obj.effective_permissions()
