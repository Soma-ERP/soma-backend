from rest_framework import serializers

from apps.discipline.models import DisciplineSanction


class DisciplineSanctionSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.name", read_only=True)
    matricule = serializers.CharField(source="student.matricule", read_only=True)
    class_name = serializers.CharField(source="student.class_name", read_only=True)
    issued_by_name = serializers.SerializerMethodField()

    class Meta:
        model = DisciplineSanction
        fields = [
            "id",
            "student",
            "student_name",
            "matricule",
            "class_name",
            "date",
            "motif",
            "sanction_type",
            "status",
            "issued_by",
            "issued_by_name",
            "points_deducted",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def get_issued_by_name(self, obj) -> str:
        return obj.issued_by.get_full_name() if obj.issued_by else ""


class SanctionCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = DisciplineSanction
        fields = ["student", "sanction_type", "motif", "points_deducted", "date"]
