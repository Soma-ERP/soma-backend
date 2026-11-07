from django.contrib import admin

from apps.library.models import Book, Loan


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ("title", "author", "isbn", "category", "copies")
    list_filter = ("category",)
    search_fields = ("title", "author", "isbn")


@admin.register(Loan)
class LoanAdmin(admin.ModelAdmin):
    list_display = ("book", "student", "out_date", "due_date", "returned_at")
    list_filter = ("returned_at", "due_date")
    search_fields = ("book__title", "student__name")
