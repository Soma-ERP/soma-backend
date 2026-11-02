from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.permissions import HasRole
from apps.library.models import Book, Loan
from apps.library.serializers import BookSerializer, LoanSerializer

LIBRARY_ROLES = (
    "SUPER_ADMIN_SOMA",
    "ADMIN_ETABLISSEMENT",
    "PROVISEUR",
    "SECRETAIRE",
    "BIBLIOTHECAIRE",
)


@extend_schema(tags=["library"])
class BookViewSet(viewsets.ModelViewSet):
    """GET/POST /library/books."""

    serializer_class = BookSerializer
    permission_classes = [HasRole.with_roles(*LIBRARY_ROLES)]
    http_method_names = ["get", "post", "patch"]

    def get_queryset(self):
        return Book.objects.all()


@extend_schema(tags=["library"])
class LoanViewSet(viewsets.ModelViewSet):
    """GET/POST /library/loans + PATCH /{id}/return."""

    serializer_class = LoanSerializer
    permission_classes = [HasRole.with_roles(*LIBRARY_ROLES)]
    http_method_names = ["get", "post", "patch"]

    def get_queryset(self):
        return Loan.objects.select_related("book", "student")

    def create(self, request, *args, **kwargs):
        book = Book.objects.filter(pk=request.data.get("book")).first()
        if book and book.available_copies <= 0:
            return Response(
                {"message": "Aucun exemplaire disponible.", "code": "no_copies"},
                status=status.HTTP_409_CONFLICT,
            )
        return super().create(request, *args, **kwargs)

    @action(detail=True, methods=["patch"], url_path="return")
    def mark_returned(self, request, pk=None):
        loan = self.get_object()
        if loan.is_returned:
            return Response(
                {"message": "Ouvrage déjà retourné.", "code": "already_returned"},
                status=status.HTTP_409_CONFLICT,
            )
        loan.returned_at = timezone.now()
        loan.save(update_fields=["returned_at"])
        return Response(LoanSerializer(loan).data)
