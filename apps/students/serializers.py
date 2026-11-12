from rest_framework import serializers

from apps.students.models import AdmissionRequest, Student


class StudentSerializer(serializers.ModelSerializer):
    class_name = serializers.CharField(read_only=True)
    tuition_paid = serializers.IntegerField(read_only=True)
    tuition_status = serializers.CharField(read_only=True)
    sanctions_count = serializers.SerializerMethodField()

    class Meta:
        model = Student
        fields = [
            "id",
            "name",
            "matricule",
            "classroom",
            "class_name",
            "academic_year",
            "gender",
            "dob",
            "pob",
            "status",
            "parent_name",
            "parent_phone",
            "parent_email",
            "parent_user",
            "tuition_total",
            "tuition_paid",
            "tuition_status",
            "conduct_score",
            "unjustified_absences_hours",
            "sanctions_count",
            "blood_group",
            "photo_url",
            "is_archived",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "tuition_paid",
            "tuition_status",
            "conduct_score",
            "unjustified_absences_hours",
            "created_at",
        ]

    def get_sanctions_count(self, obj) -> int:
        return obj.sanctions.filter(status="Appliqué").count()


class EntryTicketSerializer(serializers.Serializer):
    """POST /students/{id}/entry-ticket — billet d'entrée après absence."""

    date = serializers.DateField(required=False)
    motif = serializers.CharField(required=False, allow_blank=True)


class PublicAdmissionSerializer(serializers.ModelSerializer):
    """Formulaire public — aucune donnée sensible en retour."""

    class Meta:
        model = AdmissionRequest
        fields = ["name", "gender", "dob", "desired_class", "parent_name", "parent_phone", "message"]
        extra_kwargs = {"parent_phone": {"required": True}}


class AdmissionRequestSerializer(serializers.ModelSerializer):
    class Meta:
        model = AdmissionRequest
        fields = "__all__"
        read_only_fields = ["id", "tenant", "created_at", "updated_at"]
