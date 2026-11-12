"""Peuple la base avec un établissement de démo complet.

    python manage.py seed_demo
    python manage.py seed_demo --flush   # repart à zéro (dev uniquement)
"""
from datetime import date, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.academics.models import AcademicYear, Classroom, Cycle, Subject
from apps.accounts.models import User
from apps.attendance.models import AttendanceRecord, RollCall
from apps.core.context import set_current_tenant
from apps.discipline.models import DisciplineSanction
from apps.finance.models import PaymentReceipt
from apps.grades.models import Evaluation, Grade
from apps.health.models import MedicalRecord, NurseConsultation
from apps.library.models import Book, Loan
from apps.students.models import Student
from apps.teachers.models import Teacher, TeacherAssignment
from apps.tenants.constants import DEFAULT_MODULES
from apps.tenants.models import Tenant, TenantModule

PASSWORD = "Soma2026!Demo"


class Command(BaseCommand):
    help = "Peuple la base avec l'établissement démo « Lycée Bilingue de Yaoundé »."

    def add_arguments(self, parser):
        parser.add_argument("--flush", action="store_true",
                            help="Supprime les données existantes avant le seed")

    @transaction.atomic
    def handle(self, *args, **options):
        if options["flush"]:
            # Ordre obligatoire : les FK PROTECT (User.tenant,
            # PaymentReceipt.student) bloquent la suppression du tenant.
            User.objects.exclude(is_superuser=True).delete()
            PaymentReceipt.all_objects.all().delete()
            Tenant.objects.all().delete()  # CASCADE sur le reste

        sa, _ = User.objects.get_or_create(
            email="admin@soma.education",
            defaults={"role": "SUPER_ADMIN_SOMA", "is_staff": True, "is_superuser": True},
        )
        # Répare les droits si le compte existait déjà (créé hors seed).
        sa.role = "SUPER_ADMIN_SOMA"
        sa.is_staff = True
        sa.is_superuser = True
        sa.is_active = True
        sa.set_password(PASSWORD)
        sa.save()

        tenant, _ = Tenant.objects.get_or_create(
            name="Lycée Bilingue de Yaoundé",
            defaults={
                "type": "secondaire", "plan": "trial", "display_name": "LBY",
                "city": "Yaoundé", "language_section": "bilingue",
                "current_academic_year": "2025-2026",
                "onboarding_completed": True,
                "trial_ends_at": timezone.now() + timedelta(days=30),
            },
        )
        for code in DEFAULT_MODULES | {"health", "library", "messaging"}:
            TenantModule.objects.get_or_create(tenant=tenant, module=code)

        # Contexte tenant : toutes les créations TenantScopedModel suivantes
        # sont auto-assignées (équivalent d'une requête authentifiée).
        set_current_tenant(tenant)

        admin, _ = User.objects.get_or_create(
            email="proviseur@lby.cm",
            defaults={"role": "ADMIN_ETABLISSEMENT", "tenant": tenant,
                      "first_name": "Jean", "last_name": "Proviseur"},
        )
        admin.set_password(PASSWORD)
        admin.save()

        users = {}
        for role, email, nom in [
            ("CENSEUR", "censeur@lby.cm", "Marie Censeur"),
            ("SECRETAIRE", "secretaire@lby.cm", "Paul Secrétaire"),
            ("CAISSIER", "caissier@lby.cm", "Anne Caissier"),
            ("INFIRMIERE", "infirmiere@lby.cm", "Fatou Infirmière"),
            ("ENSEIGNANT", "prof.maths@lby.cm", "Paul Mbarga"),
            ("PREFET", "prefet@lby.cm", "Eric Préfet"),
        ]:
            u, _ = User.objects.get_or_create(
                email=email,
                defaults={"role": role, "tenant": tenant,
                          "first_name": nom.split()[0], "last_name": nom.split()[-1]},
            )
            u.set_password(PASSWORD)
            u.save()
            users[role] = u

        year, _ = AcademicYear.objects.get_or_create(
            tenant=tenant, name="2025-2026",
            defaults={"start_date": date(2025, 9, 1), "end_date": date(2026, 6, 30),
                      "status": "active", "is_current": True},
        )
        c1, _ = Cycle.objects.get_or_create(tenant=tenant, name="2nd cycle")
        tle, _ = Classroom.objects.get_or_create(
            tenant=tenant, name="Tle C", defaults={"level": "Terminale", "cycle": c1, "academic_year": year, "capacity": 60})
        seconde, _ = Classroom.objects.get_or_create(
            tenant=tenant, name="2nde A", defaults={"level": "Seconde", "cycle": c1, "academic_year": year, "capacity": 60})
        maths, _ = Subject.objects.get_or_create(tenant=tenant, name="Mathématiques", defaults={"code": "MATH", "coefficient": 7})
        fr, _ = Subject.objects.get_or_create(tenant=tenant, name="Français", defaults={"code": "FRA", "coefficient": 5})

        prof, _ = Teacher.objects.get_or_create(
            tenant=tenant, matricule="T-001",
            defaults={"name": "Paul Mbarga", "gender": "M.", "department": "math",
                      "grade": "PCEG", "quota_hours": 18, "user": users["ENSEIGNANT"],
                      "email": "prof.maths@lby.cm"},
        )
        TeacherAssignment.objects.get_or_create(
            teacher=prof, classroom=tle, subject=maths, academic_year=year,
            defaults={"hours_per_week": 6, "is_pp": True},
        )

        eleves = []
        for i, (nom, mat, genre, parent) in enumerate([
            ("Amina Fotso", "E-001", "F", "Fotso Jean"),
            ("Kevin Nkoulou", "E-002", "M", "Nkoulou Pierre"),
            ("Sarah Etoundi", "E-003", "F", "Etoundi Marc"),
            ("Junior Bekono", "E-004", "M", "Bekono Alain"),
        ], 1):
            s, _ = Student.objects.get_or_create(
                tenant=tenant, matricule=mat,
                defaults={"name": nom, "classroom": tle, "academic_year": year,
                          "gender": genre, "dob": date(2008, i, 15), "pob": "Yaoundé",
                          "parent_name": parent, "parent_phone": f"+23769900000{i}",
                          "tuition_total": 150000},
            )
            eleves.append(s)

        ev, _ = Evaluation.objects.get_or_create(
            tenant=tenant, title="Devoir T1 Maths", classroom=tle, subject=maths,
            teacher=prof, term="T1", academic_year=year,
            defaults={"date": date(2025, 10, 20), "status": "validated"},
        )
        for s, note in zip(eleves, [14.5, 9, 17, 11], strict=False):
            Grade.objects.get_or_create(
                tenant=tenant, evaluation=ev, student=s,
                defaults={"score": note, "created_by": users["ENSEIGNANT"],
                          "published_at": timezone.now()},
            )

        if not PaymentReceipt.all_objects.filter(tenant=tenant).exists():
            for s, amount in zip(eleves, [150000, 100000, 150000, 50000], strict=False):
                PaymentReceipt.objects.create(
                    tenant=tenant, student=s, amount=amount, date=date(2025, 10, 5),
                    payment_method="Orange Money", installment="Tranche 1",
                    cashier=users["CAISSIER"], academic_year=year,
                    receipt_number=PaymentReceipt.next_receipt_number(tenant),
                )

        DisciplineSanction.objects.get_or_create(
            tenant=tenant, student=eleves[1], sanction_type="Avertissement",
            motif="Bavardage", date=date(2025, 10, 12),
            defaults={"issued_by": users["PREFET"], "points_deducted": 2, "status": "Appliqué"},
        )

        if not RollCall.all_objects.filter(tenant=tenant).exists():
            rc = RollCall.objects.create(
                tenant=tenant, teacher=prof, classroom=tle, class_name="Tle C",
                subject="Mathématiques", date=date(2026, 10, 30), time_slot="07:30-09:30",
                duration_hours=2, registered_by=users["ENSEIGNANT"],
            )
            for s, st in zip(eleves, ["present", "absent", "retard", "present"], strict=False):
                AttendanceRecord.objects.create(
                    tenant=tenant, roll_call=rc, student=s, status=st,
                    hours_count=2 if st == "absent" else 0,
                    late_minutes=15 if st == "retard" else 0,
                )

        MedicalRecord.objects.get_or_create(
            tenant=tenant, student=eleves[0],
            defaults={"blood_group": "O+", "allergies": "Arachides", "status": "apte"},
        )
        NurseConsultation.objects.get_or_create(
            tenant=tenant, student=eleves[0], date=date(2026, 10, 28),
            defaults={"motif": "Maux de tête", "decision": "Retour en classe",
                      "nurse": users["INFIRMIERE"], "time": "10:30"},
        )

        livre, _ = Book.objects.get_or_create(
            tenant=tenant, title="Le Petit Prince",
            defaults={"author": "Saint-Exupéry", "category": "Roman", "copies": 3},
        )
        Loan.objects.get_or_create(
            tenant=tenant, book=livre, student=eleves[0],
            defaults={"out_date": date(2026, 10, 20), "due_date": date(2026, 11, 20)},
        )

        self.stdout.write(self.style.SUCCESS(
            f"Seed OK — tenant '{tenant.name}' | login admin@soma.education ou "
            f"proviseur@lby.cm / {PASSWORD}"
        ))
