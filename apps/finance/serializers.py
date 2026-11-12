from rest_framework import serializers

from apps.finance.models import PaymentReceipt


class PaymentReceiptSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.name", read_only=True)
    matricule = serializers.CharField(source="student.matricule", read_only=True)
    class_name = serializers.CharField(source="student.class_name", read_only=True)
    cashier_name = serializers.SerializerMethodField()

    class Meta:
        model = PaymentReceipt
        fields = [
            "id",
            "receipt_number",
            "student",
            "student_name",
            "matricule",
            "class_name",
            "date",
            "amount",
            "payment_method",
            "installment",
            "cashier",
            "cashier_name",
            "pending_verification",
            "created_at",
        ]
        read_only_fields = ["id", "receipt_number", "cashier", "pending_verification", "created_at"]

    def get_cashier_name(self, obj) -> str:
        return obj.cashier.get_full_name() if obj.cashier else ""


class PaymentCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentReceipt
        fields = ["student", "amount", "payment_method", "installment", "date"]

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Le montant doit être positif.")
        return value


class SmsReminderSerializer(serializers.Serializer):
    student_ids = serializers.ListField(child=serializers.UUIDField(), min_length=1)
