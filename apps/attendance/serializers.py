from rest_framework import serializers

from apps.attendance.models import AttendanceRecord


class RollCallRecordInput(serializers.Serializer):
    student_id = serializers.UUIDField()
    status = serializers.ChoiceField(choices=["present", "absent", "retard", "infirmerie"])
    motif = serializers.CharField(required=False, allow_blank=True)
    late_minutes = serializers.IntegerField(required=False, min_value=0)


class RollCallInputSerializer(serializers.Serializer):
    """POST /attendance/roll-calls — payload du contrat."""

    teacher_id = serializers.UUIDField()
    class_name = serializers.CharField(max_length=100)
    subject = serializers.CharField(max_length=120)
    date = serializers.DateField()
    time_slot = serializers.CharField(max_length=20)
    duration_hours = serializers.IntegerField(min_value=1, max_value=12)
    course_topic = serializers.CharField(required=False, allow_blank=True)
    notify_parents = serializers.BooleanField(default=False)
    records = RollCallRecordInput(many=True, min_length=1)


class AbsenceRecordSerializer(serializers.ModelSerializer):
    """Shape `AbsenceRecord` du frontend."""

    student_name = serializers.CharField(source="student.name", read_only=True)
    matricule = serializers.CharField(source="student.matricule", read_only=True)
    class_name = serializers.CharField(source="roll_call.class_name", read_only=True)
    date = serializers.DateField(source="roll_call.date", read_only=True)
    registered_by = serializers.SerializerMethodField()

    class Meta:
        model = AttendanceRecord
        fields = [
            "id",
            "student_name",
            "matricule",
            "class_name",
            "date",
            "hours_count",
            "motif",
            "status",
            "is_justified",
            "ticket_issued",
            "registered_by",
        ]

    def get_registered_by(self, obj) -> str:
        user = obj.roll_call.registered_by
        return user.get_full_name() if user else ""


class JustifySerializer(serializers.Serializer):
    is_justified = serializers.BooleanField()
