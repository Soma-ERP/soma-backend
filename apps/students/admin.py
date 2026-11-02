from django.contrib import admin

from apps.students.models import Student


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("name", "matricule", "tenant", "gender", "status", "tuition_total")
    list_filter = ("status", "gender")
    search_fields = ("name", "matricule", "parent_name")
