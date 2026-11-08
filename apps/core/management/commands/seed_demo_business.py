"""seed_demo_business — peuple les données métier (absences, sanctions,
paiements, santé, évaluations, bibliothèque, notifications) pour chaque
établissement déjà créé par seed_demo / seed_demo_multi. Idempotent :
ignore un établissement qui a déjà des reçus de paiement."""

import random
from datetime import timedelta, time

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.models import User
from apps.academics.models import AcademicYear, Classroom, Subject
from apps.attendance.models import AttendanceRecord, RollCall
from apps.discipline.models import DisciplineSanction
from apps.finance.models import FeeInstallment, PaymentReceipt
from apps.grades.models import Evaluation, Grade
from apps.health.models import MedicalRecord, NurseConsultation
from apps.library.models import Book, Loan
from apps.notifications.models import Notification
from apps.students.models import Student
from apps.teachers.models import Teacher
from apps.tenants.models import Tenant

TODAY = timezone.now().date()
METHODS = ["Orange Money", "MTN MoMo", "Espèces / Caisse", "Virement / Banque"]
MOTIFS = [
    "Retard répété au cours",
    "Devoir non rendu",
    "Bavardage en classe",
    "Uniforme non conforme",
]
MOTIFS_SANTE = ["Maux de tête", "Vertiges", "Douleur abdominale", "Blessure sport"]
BOOKS = [
    ("Les Faux-monnayeurs", "André Gide", "Roman"),
    ("Mathématiques 2de", "Collection CIAM", "Manuel"),
    ("Things Fall Apart", "Chinua Achebe", "Roman"),
    ("Physique-Chimie Tle C", "Collection AREX", "Manuel"),
    ("Le Monde s'effondre", "Chinua Achebe (FR)", "Roman"),
    ("Grammaire progressive", "Maïa Grégoire", "Manuel"),
]
FIRST = ["Awa", "Junior", "Marie", "Kevin", "Sonia", "Alain", "Judith", "Nadine"]
LAST = ["Ndongo", "Mballa", "Etoua", "Kamga", "Mbappe", "Tchoupo", "Ngo Bass"]


def name(rng):
    return f"{rng.choice(FIRST)} {rng.choice(LAST)}"


class Command(BaseCommand):
    help = "Peuple les données métier de démonstration pour chaque établissement."

    def handle(self, *args, **opts):
        for tenant in Tenant.objects.all():
            if PaymentReceipt.objects.filter(tenant=tenant).exists():
                self.stdout.write(f"  {tenant} : données déjà présentes, ignoré.")
                continue
            self.stdout.write(f"  {tenant} : peuplement…")
            self.seed_tenant(tenant)
        self.stdout.write(self.style.SUCCESS("Seed métier terminé."))

    def seed_tenant(self, tenant):
        rng = random.Random(str(tenant.pk))
        students = list(Student.objects.filter(tenant=tenant)[:14])
        teachers = list(Teacher.objects.filter(tenant=tenant))
        classrooms = list(Classroom.objects.filter(tenant=tenant))
        subjects = list(Subject.objects.filter(tenant=tenant))
        year = AcademicYear.objects.filter(tenant=tenant, is_current=True).first()
        teacher = teachers[0] if teachers else None
        caissier = User.objects.filter(tenant=tenant, role="CAISSIER").first()
        admin = User.objects.filter(tenant=tenant, role="ADMIN_ETABLISSEMENT").first()
        if not students or not year or not teacher:
            self.stdout.write(f"    données de base insuffisantes, ignoré.")
            return

        # --- Présences : appel du jour + appels passés ---
        for day in range(4):
            date = TODAY - timedelta(days=day)
            classroom = rng.choice(classrooms)
            rc = RollCall.objects.create(
                tenant=tenant, teacher=teacher, class_name=classroom.name,
                subject=rng.choice(subjects).name, date=date,
                time_slot=time(8 + day, 0), duration_hours=2,
                course_topic=f"Séquence du {date:%d/%m}", notify_parents=False,
            )
            members = [s for s in students if s.classroom_id == classroom.pk] or students[:8]
            for s in members[:10]:
                r = rng.random()
                AttendanceRecord.objects.create(
                    tenant=tenant, roll_call=rc, student=s,
                    status="present" if r < 0.8 else ("absent" if r < 0.92 else "retard"),
                    motif="", late_minutes=rng.randint(5, 25) if r >= 0.92 else 0,
                    hours_count=2, is_justified=False, ticket_issued=False,
                )

        # --- Discipline ---
        for s in rng.sample(students, min(4, len(students))):
            DisciplineSanction.objects.create(
                tenant=tenant, student=s, date=TODAY - timedelta(days=rng.randint(0, 15)),
                motif=rng.choice(MOTIFS),
                sanction_type=rng.choice(["Avertissement", "Blâme", "Retenue 2h"]),
                status="Appliqué", issued_by=admin, points_deducted=rng.randint(1, 5),
            )

        # --- Finances : échéances + reçus sur 4 mois ---
        inst = FeeInstallment.objects.create(tenant=tenant, name="Tranche 1", amount=75_000)
        seq = 0
        for month in range(4):
            date = TODAY - timedelta(days=month * 28)
            for s in rng.sample(students, min(6, len(students))):
                seq += 1
                PaymentReceipt.objects.create(
                    tenant=tenant, receipt_number=f"RE-2026-{seq:04d}",
                    student=s, academic_year=year, date=date,
                    amount=rng.choice([25_000, 50_000, 75_000]),
                    payment_method=METHODS[seq % len(METHODS)], installment=inst,
                    cashier=caissier, pending_verification=seq % 3 == 0,
                    verified_by=None, created_offline=False, device_id="",
                )

        # --- Santé ---
        for s in rng.sample(students, min(4, len(students))):
            MedicalRecord.objects.create(
                tenant=tenant, student=s,
                blood_group=rng.choice(["O+", "A+", "B+", "AB+"]),
                condition=rng.choice(["Asthme", "", "Diabète type 1", ""]),
                allergies=rng.choice(["Pénicilline", "Arachide", "", ""]),
                status="active", eps_status="Apte",
                last_visit_date=TODAY - timedelta(days=rng.randint(1, 20)),
                last_diagnosis="RAS", nurse_action="",
                vaccines_updated=rng.random() > 0.3,
            )
            NurseConsultation.objects.create(
                tenant=tenant, student=s,
                date=TODAY - timedelta(days=rng.randint(0, 10)), time=time(10, 30),
                motif=rng.choice(MOTIFS_SANTE), treatment="Repos + observation",
                decision="Retour en classe",
            )

        # --- Évaluations + notes ---
        for term, day in [("T1", 40), ("T2", 10)]:
            ev = Evaluation.objects.create(
                tenant=tenant, title=f"Composition {term}",
                classroom=rng.choice(classrooms), subject=rng.choice(subjects),
                teacher=teacher, term=term, academic_year=year,
                date=TODAY - timedelta(days=day),
                status="validated" if term == "T1" else "pending",
                grades_locked=term == "T1",
            )
            for s in students[:8]:
                Grade.objects.create(
                    tenant=tenant, evaluation=ev, student=s,
                    score=round(rng.uniform(6, 19), 2), created_by=admin,
                )

        # --- Bibliothèque ---
        for i, (title, author, cat) in enumerate(BOOKS):
            book = Book.objects.create(
                tenant=tenant, title=title, author=author,
                isbn=f"978-2-0{tenant.pk.int % 100000:05d}-{i:02d}",
                category=cat, copies=rng.randint(2, 8),
            )
            if i % 2 == 0 and students:
                Loan.objects.create(
                    tenant=tenant, book=book, student=rng.choice(students),
                    out_date=TODAY - timedelta(days=rng.randint(2, 20)),
                    due_date=TODAY + timedelta(days=rng.randint(-5, 10)),
                )

        # --- Notifications pour le responsable ---
        if admin:
            for ntype, title, desc in [
                ("urgent", "Absences à justifier", "Plusieurs absences attendent un motif."),
                ("warning", "Reçus à vérifier", "Des paiements attendent votre validation."),
                ("info", "Rapport de présence", "Le taux de présence du jour est disponible."),
            ]:
                Notification.objects.create(
                    tenant=tenant, user=admin, type=ntype, title=title,
                    description=desc, read=False, action_text="Voir", action="/dashboard",
                )
