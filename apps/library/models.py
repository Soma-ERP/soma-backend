from django.db import models

from apps.core.models import TenantScopedModel


class Book(TenantScopedModel):
    """Ouvrage du catalogue de la bibliothèque."""

    title = models.CharField(max_length=300)
    author = models.CharField(max_length=200)
    isbn = models.CharField(max_length=20, blank=True, db_index=True)
    category = models.CharField(max_length=100, blank=True)
    copies = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["title"]

    def __str__(self):
        return f"{self.title} — {self.author}"

    @property
    def available_copies(self):
        return self.copies - self.loans.filter(returned_at__isnull=True).count()


class Loan(TenantScopedModel):
    """Prêt d'ouvrage à un élève."""

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="loans")
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="loans")
    out_date = models.DateField()
    due_date = models.DateField()
    returned_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-out_date"]

    @property
    def is_returned(self):
        return self.returned_at is not None
