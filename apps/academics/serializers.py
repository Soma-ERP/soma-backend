from rest_framework import serializers

from apps.academics.models import AcademicYear, Classroom, Cycle, Subject


class AcademicYearSerializer(serializers.ModelSerializer):
    class Meta:
        model = AcademicYear
        fields = [
            "id",
            "name",
            "start_date",
            "end_date",
            "status",
            "is_current",
            "closed_at",
            "created_at",
        ]
        read_only_fields = ["id", "status", "closed_at", "created_at"]


class AcademicYearCreateSerializer(serializers.ModelSerializer):
    """POST /academic-years — crée une année future depuis une année clôturée."""

    class Meta:
        model = AcademicYear
        fields = ["name", "start_date", "end_date", "is_current"]

    def validate(self, attrs):
        if attrs["end_date"] <= attrs["start_date"]:
            raise serializers.ValidationError({"end_date": "La fin doit être après le début."})
        return attrs


class CycleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Cycle
        fields = ["id", "name"]


class ClassroomSerializer(serializers.ModelSerializer):
    cycle_name = serializers.CharField(source="cycle.name", read_only=True)
    head_teacher_name = serializers.CharField(
        source="head_teacher.get_full_name", read_only=True, default=""
    )
    students_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Classroom
        fields = [
            "id",
            "name",
            "level",
            "cycle",
            "cycle_name",
            "academic_year",
            "capacity",
            "head_teacher",
            "head_teacher_name",
            "students_count",
            "is_active",
        ]


class SubjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subject
        fields = ["id", "name", "code", "coefficient", "is_active"]
