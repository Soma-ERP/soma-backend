from django.db import transaction
from django.db.models import F
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.attendance.models import AttendanceRecord, RecordStatus, RollCall
from apps.attendance.serializers import (
    AbsenceRecordSerializer,
    JustifySerializer,
    RollCallInputSerializer,
)
from apps.students.models import Student
from apps.teachers.models import Teacher


@extend_schema(tags=["attendance"])
class RollCallView(APIView):
    """POST /attendance/roll-calls — validation d'un appel complet."""

    serializer_class = RollCallInputSerializer

    @transaction.atomic
    def post(self, request):
        serializer = RollCallInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        teacher = Teacher.objects.filter(pk=data["teacher_id"]).first()
        if teacher is None:
            return Response(
                {"message": "Enseignant introuvable.", "code": "not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        classroom = (
            teacher.assignments.filter(classroom__name=data["class_name"])
            .values_list("classroom", flat=True)
            .first()
        )

        roll_call = RollCall.objects.create(
            teacher=teacher,
            classroom_id=classroom,
            class_name=data["class_name"],
            subject=data["subject"],
            date=data["date"],
            time_slot=data["time_slot"],
            duration_hours=data["duration_hours"],
            course_topic=data.get("course_topic", ""),
            notify_parents=data["notify_parents"],
            registered_by=request.user,
        )

        student_ids = [r["student_id"] for r in data["records"]]
        students = {s.pk: s for s in Student.objects.filter(pk__in=student_ids)}
        missing = set(student_ids) - set(students)
        if missing:
            transaction.set_rollback(True)
            return Response(
                {
                    "message": "Élèves introuvables.",
                    "code": "students_not_found",
                    "fieldErrors": {"records": [str(s) for s in missing]},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        records = []
        for item in data["records"]:
            student = students[item["student_id"]]
            is_absent = item["status"] in (
                RecordStatus.ABSENT,
                RecordStatus.RETARD,
                RecordStatus.INFIRMERIE,
            )
            hours = data["duration_hours"] if item["status"] == RecordStatus.ABSENT else 0
            records.append(
                AttendanceRecord(
                    tenant=roll_call.tenant,  # bulk_create ne passe pas par save()
                    roll_call=roll_call,
                    student=student,
                    status=item["status"],
                    motif=item.get("motif", ""),
                    late_minutes=item.get("late_minutes", 0),
                    hours_count=hours,
                    is_justified=not is_absent,
                )
            )
        AttendanceRecord.objects.bulk_create(records)

        # Mise à jour unjustified_absencesHours côté serveur (contrat)
        for record in records:
            if record.status == RecordStatus.ABSENT and not record.is_justified:
                Student.objects.filter(pk=record.student_id).update(
                    unjustified_absences_hours=F("unjustified_absences_hours") + record.hours_count
                )

        # Notifications SMS parents si demandé
        if data["notify_parents"]:
            from apps.messaging.services import dispatch_sms

            for record in records:
                if record.status in (RecordStatus.ABSENT, RecordStatus.RETARD):
                    dispatch_sms(
                        to=record.student.parent_phone,
                        template="absence_alert",
                        params={
                            "student": record.student.name,
                            "date": str(data["date"]),
                            "class_name": data["class_name"],
                        },
                        tenant_id=str(roll_call.tenant_id),
                    )

        return Response(
            {"rollCallId": str(roll_call.pk), "recordsCreated": len(records)},
            status=status.HTTP_201_CREATED,
        )


@extend_schema(tags=["attendance"])
class AbsenceViewSet(viewsets.GenericViewSet):
    """GET /attendance/absences?className=&date= + PATCH justify."""

    serializer_class = AbsenceRecordSerializer
    filter_backends = [DjangoFilterBackend]

    def get_queryset(self):
        qs = AttendanceRecord.objects.select_related("student", "roll_call").exclude(
            status=RecordStatus.PRESENT
        )
        if class_name := self.request.query_params.get("className"):
            qs = qs.filter(roll_call__class_name__icontains=class_name)
        if date := self.request.query_params.get("date"):
            qs = qs.filter(roll_call__date=date)
        return qs

    def list(self, request):
        qs = self.get_queryset()
        page = self.paginate_queryset(qs)
        if page is not None:
            return self.get_paginated_response(AbsenceRecordSerializer(page, many=True).data)
        return Response(AbsenceRecordSerializer(qs, many=True).data)

    @action(detail=True, methods=["patch"], url_path="justify")
    def justify(self, request, pk=None):
        record = self.get_object()
        serializer = JustifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        was_unjustified = not record.is_justified
        record.is_justified = serializer.validated_data["is_justified"]
        record.save(update_fields=["is_justified"])

        # Ajuste le compteur d'heures non justifiées de l'élève
        if record.hours_count:
            delta = (
                -record.hours_count
                if (was_unjustified and record.is_justified)
                else (
                    record.hours_count if (not was_unjustified and not record.is_justified) else 0
                )
            )
            if delta:
                Student.objects.filter(pk=record.student_id).update(
                    unjustified_absences_hours=F("unjustified_absences_hours") + delta
                )
        return Response(AbsenceRecordSerializer(record).data)
