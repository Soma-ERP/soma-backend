from rest_framework import serializers

from apps.health.models import MedicalRecord, NurseConsultation


class MedicalRecordSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.name", read_only=True)
    matricule = serializers.CharField(source="student.matricule", read_only=True)
    class_name = serializers.CharField(source="student.class_name", read_only=True)
    gender = serializers.CharField(source="student.gender", read_only=True)
    parent_phone = serializers.CharField(source="student.parent_phone", read_only=True)

    class Meta:
        model = MedicalRecord
        fields = [
            "id",
            "student",
            "student_name",
            "matricule",
            "class_name",
            "gender",
            "blood_group",
            "condition",
            "allergies",
            "status",
            "eps_status",
            "last_visit_date",
            "last_diagnosis",
            "nurse_action",
            "parent_phone",
            "vaccines_updated",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class NurseConsultationSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.name", read_only=True)
    class_name = serializers.CharField(source="student.class_name", read_only=True)

    class Meta:
        model = NurseConsultation
        fields = [
            "id",
            "student",
            "student_name",
            "class_name",
            "date",
            "time",
            "motif",
            "treatment",
            "decision",
            "nurse",
            "created_at",
        ]
        read_only_fields = ["id", "nurse", "created_at"]
