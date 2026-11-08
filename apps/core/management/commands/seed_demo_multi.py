"""Peuple la base avec plusieurs établissements démo couvrant les cas clients :

    - école primaire francophone
    - école primaire anglophone
    - secondaire anglophone (collège + lycée)
    - secondaire bilingue (sections francophone + anglophone)

Le lycée francophone « Lycée Bilingue de Yaoundé » est créé par `seed_demo`.

    python manage.py seed_demo_multi
    python manage.py seed_demo_multi --flush   # repart à zéro (dev uniquement)
"""
from datetime import date, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.academics.models import AcademicYear, Classroom, Cycle, Subject
from apps.accounts.models import User
from apps.core.context import set_current_tenant
from apps.students.models import Student
from apps.teachers.models import Teacher, TeacherAssignment
from apps.tenants.constants import DEFAULT_MODULES
from apps.tenants.models import Tenant, TenantModule

PASSWORD = "Soma2026!Demo"

EXTRA_MODULES = {"health", "library", "messaging", "parent_portal"}

# Chaque entrée : un établissement complet (admin, staff, année, cycles,
# classes, matières, enseignant affecté, élèves).
TENANTS = [
    {
        "name": "École Primaire Publique de Mvog-Ada",
        "display_name": "EPP Mvog-Ada",
        "type": "primaire",
        "locale": "fr",
        "section": "francophone",
        "city": "Yaoundé",
        "domain": "mvog-ada.cm",
        "staff": [
            ("ADMIN_ETABLISSEMENT", "directeur", "Marthe", "Nkoulou"),
            ("INSTITUTEUR", "instituteur", "Jean", "Essomba"),
            ("SECRETAIRE", "secretaire", "Claire", "Atangana"),
        ],
        "cycles": {
            "Primaire": ["SIL", "CP", "CE1", "CE2", "CM1", "CM2"],
        },
        "subjects": [
            ("Français", "FRA", 4),
            ("Mathématiques", "MATH", 4),
            ("Anglais", "ANG", 2),
            ("Éveil / Sciences", "SCI", 2),
        ],
        "teacher": ("Mme", "Jean Essomba", "primaire", "Instituteur",
                    "instituteur", "CM2"),
        "students": [
            ("Awa Ndoumbe", "F", "Ndoumbe Serge"),
            ("Brice Eyenga", "M", "Eyenga Paul"),
            ("Chantal Mekongo", "F", "Mekongo André"),
            ("David Onana", "M", "Onana François"),
        ],
        "tuition": 50000,
    },
    {
        "name": "Government Primary School Molyko",
        "display_name": "GPS Molyko",
        "type": "primaire",
        "locale": "en",
        "section": "anglophone",
        "city": "Buea",
        "domain": "gpsmolyko.cm",
        "staff": [
            ("ADMIN_ETABLISSEMENT", "headteacher", "Grace", "Ekane"),
            ("INSTITUTEUR", "teacher", "John", "Mokake"),
            ("SECRETAIRE", "secretary", "Mary", "Ndip"),
        ],
        "cycles": {
            "Primary": ["Class 1", "Class 2", "Class 3", "Class 4",
                        "Class 5", "Class 6"],
        },
        "subjects": [
            ("English", "ENG", 4),
            ("Mathematics", "MATH", 4),
            ("French", "FRE", 2),
            ("Science", "SCI", 2),
        ],
        "teacher": ("M.", "John Mokake", "primary", "Class Teacher",
                    "teacher", "Class 6"),
        "students": [
            ("Ngum Comfort", "F", "Ngum Peter"),
            ("Takem Collins", "M", "Takem Samuel"),
            ("Manka'a Blessing", "F", "Manka'a Joseph"),
            ("Ebai Terence", "M", "Ebai Martin"),
        ],
        "tuition": 50000,
    },
    {
        "name": "Government High School Bamenda",
        "display_name": "GHS Bamenda",
        "type": "secondaire",
        "locale": "en",
        "section": "anglophone",
        "city": "Bamenda",
        "domain": "ghsbamenda.cm",
        "staff": [
            ("ADMIN_ETABLISSEMENT", "principal", "Peter", "Wirba"),
            ("CENSEUR", "vprincipal", "Susan", "Fru"),
            ("ENSEIGNANT", "teacher", "Emmanuel", "Nji"),
            ("CAISSIER", "bursar", "Helen", "Acha"),
        ],
        "cycles": {
            "First Cycle": ["Form 1", "Form 2", "Form 3", "Form 4", "Form 5"],
            "Second Cycle": ["Lower Sixth", "Upper Sixth"],
        },
        "subjects": [
            ("English", "ENG", 5),
            ("Mathematics", "MATH", 6),
            ("Physics", "PHY", 4),
            ("Biology", "BIO", 4),
            ("French", "FRE", 3),
        ],
        "teacher": ("M.", "Emmanuel Nji", "math", "PGT", "teacher",
                    "Form 5"),
        "students": [
            ("Akum Divine", "M", "Akum Nicholas"),
            ("Bih Laurine", "F", "Bih Andrew"),
            ("Che Brandon", "M", "Che Ferdinand"),
            ("Fru Nadine", "F", "Fru Joseph"),
        ],
        "tuition": 75000,
    },
    {
        "name": "Collège-Lycée Bilingue de Douala",
        "display_name": "CLB Douala",
        "type": "secondaire",
        "locale": "fr",
        "section": "bilingue",
        "city": "Douala",
        "domain": "clb-douala.cm",
        "staff": [
            ("ADMIN_ETABLISSEMENT", "proviseur", "Alain", "Tchoupo"),
            ("CENSEUR", "censeur", "Nadine", "Kamga"),
            ("ENSEIGNANT", "prof.fr", "Éric", "Biloa"),
            ("ENSEIGNANT", "prof.en", "Judith", "Mfonyam"),
            ("SECRETAIRE", "secretaire", "Sonia", "Mbappe"),
        ],
        "cycles": {
            "Premier cycle (section francophone)": ["6e", "5e", "4e", "3e"],
            "Second cycle (section francophone)": ["2nde", "1ère", "Tle"],
            "First Cycle (Anglophone section)": ["Form 1", "Form 2",
                                                 "Form 3", "Form 4",
                                                 "Form 5"],
            "Second Cycle (Anglophone section)": ["Lower Sixth",
                                                  "Upper Sixth"],
        },
        "subjects": [
            ("Mathématiques", "MATH", 6),
            ("Français", "FRA", 5),
            ("English", "ENG", 5),
            ("Mathematics", "MATH-EN", 6),
            ("Sciences / SVT", "SVT", 4),
        ],
        "teacher": ("M.", "Éric Biloa", "lettres", "PCEG", "prof.fr",
                    "Tle"),
        "students": [
            ("Larissa Fotie", "F", "Fotie Bernard"),
            ("Marvin Etame", "M", "Etame Claude"),
            ("Nadia Kamdem", "F", "Kamdem Jules"),
            ("Steve Wanko", "M", "Wanko Dieudonné"),
        ],
        "tuition": 150000,
    },
    {
        "name": "Lycée Général Leclerc",
        "display_name": "LGL Yaoundé",
        "type": "lycee",
        "filiere": "general",
        "locale": "fr",
        "section": "francophone",
        "city": "Yaoundé",
        "domain": "lgl-yaounde.cm",
        "staff": [
            ("ADMIN_ETABLISSEMENT", "proviseur", "Bernard", "Onana"),
            ("CENSEUR", "censeur", "Rose", "Etoundi"),
            ("PREFET", "prefet", "Luc", "Mendo"),
            ("SECRETAIRE", "secretaire", "Lydie", "Ngo"),
        ],
        "cycles": {
            "Second cycle (section francophone)": ["2nde A4", "2nde C", "1ère D", "1ère C", "Tle C", "Tle D"],
        },
        "subjects": [
            ("Mathématiques", "MATH", 7),
            ("Physique-Chimie", "PCT", 6),
            ("SVT", "SVT", 5),
            ("Français", "FRA", 4),
            ("Philosophie", "PHILO", 4),
            ("Anglais", "ANG", 3),
        ],
        "teacher": ("Mme", "Rose Etoundi", "phys", "PLEG", "censeur", "Tle C"),
        "students": [
            ("Vanessa Ngo Bassa", "F", "Ngo Bassa Martin"),
            ("Rodrigue Ewusi", "M", "Ewusi Peter"),
            ("Stéphanie Abena", "F", "Abena Joseph"),
            ("Ulrich Mbappe", "M", "Mbappe André"),
        ],
        "tuition": 120000,
    },
    {
        "name": "Collège d'Enseignement Technique Industriel et Commercial",
        "display_name": "CETIC Yaoundé",
        "type": "college",
        "filiere": "technique",
        "locale": "fr",
        "section": "francophone",
        "city": "Yaoundé",
        "domain": "cetic-yaounde.cm",
        "staff": [
            ("ADMIN_ETABLISSEMENT", "directeur", "Joseph", "Etame"),
            ("ENSEIGNANT", "prof.tech", "Alain", "Wamba"),
            ("SECRETAIRE", "secretaire", "Brigitte", "Fouda"),
        ],
        "cycles": {
            "Premier cycle (technique)": ["6e", "5e", "4e", "3e"],
            "Second cycle (technique)": [
                "2nde F3", "1ère F3", "Tle F3",
                "2nde G2", "1ère G2", "Tle G2",
            ],
        },
        "subjects": [
            ("Électrotechnique", "ELEC", 7),
            ("Génie civil / Construction", "GC", 7),
            ("Comptabilité", "CPT", 6),
            ("Mathématiques appliquées", "MATH-T", 5),
            ("Dessin technique", "DT", 4),
            ("Français", "FRA", 3),
        ],
        "teacher": ("M.", "Alain Wamba", "info", "Prof. Technique",
                    "prof.tech", "Tle F3"),
        "students": [
            ("Kevin Fankam", "M", "Fankam Emmanuel"),
            ("Larissa Tchinda", "F", "Tchinda Paul"),
            ("Marley Nsangou", "M", "Nsangou Didier"),
            ("Ornella Simo", "F", "Simo Thierry"),
        ],
        "tuition": 175000,
    },
    {
        "name": "Bilingual Nursery & Primary School Bonabéri",
        "display_name": "BNPS Bonabéri",
        "type": "primaire",
        "filiere": "general",
        "locale": "fr",
        "section": "bilingue",
        "city": "Douala",
        "domain": "bnps-bonaberi.cm",
        "staff": [
            ("ADMIN_ETABLISSEMENT", "directrice", "Esther", "Manga"),
            ("INSTITUTEUR", "instituteur", "André", "Ekambi"),
            ("SECRETAIRE", "secretaire", "Nancy", "Epse"),
        ],
        "cycles": {
            "Primaire (section francophone)": [
                "SIL", "CP", "CE1", "CE2", "CM1", "CM2",
            ],
            "Primary (Anglophone section)": [
                "Nursery 1", "Class 1", "Class 2", "Class 3",
                "Class 4", "Class 5", "Class 6",
            ],
        },
        "subjects": [
            ("Français / French", "FRA", 4),
            ("English / Anglais", "ENG", 4),
            ("Mathématiques / Mathematics", "MATH", 4),
            ("Éveil / Science", "SCI", 2),
        ],
        "teacher": ("M.", "André Ekambi", "primaire", "Instituteur bilingue",
                    "instituteur", "CM2"),
        "students": [
            ("Michelle Dikoume", "F", "Dikoume Robert"),
            ("Jason Ekane", "M", "Ekane William"),
            ("Prisca Nkeng", "F", "Nkeng Thomas"),
            ("Bryan Fossi", "M", "Fossi Emmanuel"),
        ],
        "tuition": 95000,
    },
]


class Command(BaseCommand):
    help = ("Peuple la base avec des établissements démo de tous les types "
            "(primaire/secondaire × francophone/anglophone/bilingue).")

    def add_arguments(self, parser):
        parser.add_argument("--flush", action="store_true",
                            help="Supprime les données existantes avant le seed")

    @transaction.atomic
    def handle(self, *args, **options):
        if options["flush"]:
            from apps.finance.models import PaymentReceipt

            User.objects.exclude(is_superuser=True).delete()
            PaymentReceipt.all_objects.all().delete()
            Tenant.objects.all().delete()

        for spec in TENANTS:
            self._seed_tenant(spec)

        self.stdout.write(self.style.SUCCESS(
            f"Seed OK — {len(TENANTS)} établissements | mot de passe partout : "
            f"{PASSWORD} | connexion API : champ 'identifier'"
        ))

    def _seed_tenant(self, spec):
        tenant, created = Tenant.objects.get_or_create(
            name=spec["name"],
            defaults={
                "type": spec["type"], "plan": "trial",
                "display_name": spec["display_name"],
                "city": spec["city"], "locale": spec["locale"],
                "language_section": spec["section"],
                "filiere": spec.get("filiere", "general"),
                "current_academic_year": "2025-2026",
                "onboarding_completed": True,
                "trial_ends_at": timezone.now() + timedelta(days=30),
            },
        )
        if not created:
            self.stdout.write(f"  {tenant.name} : déjà présent, ignoré")
            return

        for code in DEFAULT_MODULES | EXTRA_MODULES:
            TenantModule.objects.get_or_create(tenant=tenant, module=code)

        set_current_tenant(tenant)

        users = {}
        for role, prefix, prenom, nom in spec["staff"]:
            u = User.objects.create(
                email=f"{prefix}@{spec['domain']}", role=role, tenant=tenant,
                first_name=prenom, last_name=nom,
            )
            u.set_password(PASSWORD)
            u.save()
            users[prefix] = u

        year = AcademicYear.objects.create(
            tenant=tenant, name="2025-2026",
            start_date=date(2025, 9, 1), end_date=date(2026, 6, 30),
            status="active", is_current=True,
        )

        classrooms = {}
        for cycle_name, levels in spec["cycles"].items():
            cycle = Cycle.objects.create(tenant=tenant, name=cycle_name)
            for level in levels:
                classrooms[level] = Classroom.objects.create(
                    tenant=tenant, name=level, level=level, cycle=cycle,
                    academic_year=year, capacity=60,
                )

        subjects = {}
        for name, code, coef in spec["subjects"]:
            subjects[name] = Subject.objects.create(
                tenant=tenant, name=name, code=code, coefficient=coef,
            )

        gender, tname, dept, grade, prefix, room = spec["teacher"]
        prof = Teacher.objects.create(
            tenant=tenant, matricule="T-001", name=tname, gender=gender,
            department=dept, grade=grade, quota_hours=18,
            user=users[prefix], email=users[prefix].email,
        )
        first_room = classrooms[room]
        TeacherAssignment.objects.create(
            teacher=prof, classroom=first_room,
            subject=next(iter(subjects.values())), academic_year=year,
            hours_per_week=6, is_pp=True,
        )

        for i, (nom, genre, parent) in enumerate(spec["students"], 1):
            Student.objects.create(
                tenant=tenant, matricule=f"E-{i:03d}", name=nom,
                classroom=first_room, academic_year=year, gender=genre,
                dob=date(2010 + i, i, 15), pob=spec["city"],
                parent_name=parent, parent_phone=f"+2376900000{i:02d}",
                tuition_total=spec["tuition"],
            )

        self.stdout.write(
            f"  {tenant.name} ({spec['type']}, {spec['locale']}) : "
            f"{len(classrooms)} classes, {len(spec['students'])} élèves, "
            f"admin {spec['staff'][0][1]}@{spec['domain']}"
        )
