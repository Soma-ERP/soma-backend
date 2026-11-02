from rest_framework import serializers

from apps.grades.models import BulletinConfig, Evaluation, ExamPaper, Grade


class EvaluationSerializer(serializers.ModelSerializer):
    classroom_name = serializers.CharField(source="classroom.name", read_only=True)
    subject_name = serializers.CharField(source="subject.name", read_only=True)
    teacher_name = serializers.CharField(source="teacher.name", read_only=True)

    class Meta:
        model = Evaluation
        fields = [
            "id",
            "title",
            "classroom",
            "classroom_name",
            "subject",
            "subject_name",
            "teacher",
            "teacher_name",
            "term",
            "academic_year",
            "date",
            "status",
            "grades_locked",
            "created_at",
        ]
        read_only_fields = ["id", "status", "grades_locked", "created_at"]


class GradeSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.name", read_only=True)
    matricule = serializers.CharField(source="student.matricule", read_only=True)

    class Meta:
        model = Grade
        fields = [
            "id",
            "evaluation",
            "student",
            "student_name",
            "matricule",
            "score",
            "published_at",
            "created_at",
        ]
        read_only_fields = ["id", "published_at", "created_at"]


class GradeInputSerializer(serializers.Serializer):
    """POST /teachers/me/grades — saisie d'une note."""

    student_id = serializers.UUIDField()
    evaluation_id = serializers.UUIDField()
    score = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=0, max_value=20)


class ExamPaperSerializer(serializers.ModelSerializer):
    classroom_name = serializers.CharField(source="classroom.name", read_only=True)
    teacher_name = serializers.CharField(source="teacher.name", read_only=True)

    class Meta:
        model = ExamPaper
        fields = [
            "id",
            "teacher",
            "teacher_name",
            "classroom",
            "classroom_name",
            "sequence",
            "title",
            "file_url",
            "status",
            "review_note",
            "created_at",
        ]
        read_only_fields = ["id", "status", "review_note", "created_at"]


class BulletinConfigSerializer(serializers.ModelSerializer):
    class Meta:
        model = BulletinConfig
        fields = ["template", "show_conduct", "show_absences", "show_signature"]
