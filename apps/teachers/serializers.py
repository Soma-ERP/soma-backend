from rest_framework import serializers

from apps.teachers.models import (
    PedagogicalFollowUp,
    Teacher,
    TeacherAssignment,
    TimetableSlot,
)


class TeacherAssignmentSerializer(serializers.ModelSerializer):
    class_name = serializers.CharField(source="classroom.name", read_only=True)
    subject_name = serializers.CharField(source="subject.name", read_only=True)

    class Meta:
        model = TeacherAssignment
        fields = [
            "id",
            "classroom",
            "class_name",
            "subject",
            "subject_name",
            "academic_year",
            "is_pp",
            "hours_per_week",
            "note",
        ]


class TimetableSlotSerializer(serializers.ModelSerializer):
    class_name = serializers.CharField(source="classroom.name", read_only=True)
    subject_title = serializers.CharField(source="subject.name", read_only=True)

    class Meta:
        model = TimetableSlot
        fields = [
            "id",
            "classroom",
            "class_name",
            "subject",
            "subject_title",
            "role",
            "hours_per_week",
        ]


class PedagogicalFollowUpSerializer(serializers.ModelSerializer):
    class Meta:
        model = PedagogicalFollowUp
        fields = ["notes_t1_status", "textbook_status", "last_reminder_sent"]


class TeacherSerializer(serializers.ModelSerializer):
    initials = serializers.CharField(read_only=True)
    department_label = serializers.CharField(source="get_department_display", read_only=True)
    assigned_hours = serializers.IntegerField(read_only=True)
    quota_status = serializers.CharField(read_only=True)
    classes = TeacherAssignmentSerializer(source="assignments", many=True, read_only=True)

    class Meta:
        model = Teacher
        fields = [
            "id",
            "name",
            "gender",
            "matricule",
            "email",
            "phone",
            "avatar_url",
            "initials",
            "department",
            "department_label",
            "grade",
            "status",
            "is_chef_dept",
            "classes",
            "assigned_hours",
            "quota_hours",
            "quota_status",
            "seniority_years",
            "is_active",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]
