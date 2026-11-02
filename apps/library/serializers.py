from rest_framework import serializers

from apps.library.models import Book, Loan


class BookSerializer(serializers.ModelSerializer):
    available_copies = serializers.IntegerField(read_only=True)

    class Meta:
        model = Book
        fields = [
            "id",
            "title",
            "author",
            "isbn",
            "category",
            "copies",
            "available_copies",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class LoanSerializer(serializers.ModelSerializer):
    book_title = serializers.CharField(source="book.title", read_only=True)
    student_name = serializers.CharField(source="student.name", read_only=True)
    matricule = serializers.CharField(source="student.matricule", read_only=True)
    is_returned = serializers.BooleanField(read_only=True)

    class Meta:
        model = Loan
        fields = [
            "id",
            "book",
            "book_title",
            "student",
            "student_name",
            "matricule",
            "out_date",
            "due_date",
            "returned_at",
            "is_returned",
            "created_at",
        ]
        read_only_fields = ["id", "returned_at", "created_at"]
