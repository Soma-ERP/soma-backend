"""Smoke test complet — teste chaque endpoint en conditions réelles."""
import json
import sys

import requests

BASE = "http://localhost:8000/api/v1"
PASS, FAIL = 0, 0
T = {}  # tokens + ids partagés entre les tests


def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK] {name}")
    else:
        FAIL += 1
        print(f"  [FAIL] {name} {extra}")


def req(method, path, token=None, **kw):
    headers = kw.pop("headers", {})
    if token:
        headers["Authorization"] = f"Bearer {token}"
    r = requests.request(method, f"{BASE}{path}", headers=headers, timeout=15, **kw)
    return r


print("\n=== 1. AUTH ===")
r = req("post", "/auth/login", json={"identifier": "admin@soma.education", "password": "AdminSoma2026!"})
check("login super-admin", r.status_code == 200 and "token" in r.json())
T["sa"] = r.json()["token"]
T["sa_refresh"] = r.json()["refreshToken"]

r = req("get", "/auth/me", T["sa"])
check("GET /auth/me", r.status_code == 200 and r.json()["role"] == "SUPER_ADMIN_SOMA")

r = req("post", "/auth/login", json={"identifier": "admin@soma.education", "password": "mauvais"})
check("login mauvais mdp -> 400", r.status_code == 400)

r = req("post", "/auth/refresh", json={"refreshToken": T["sa_refresh"]})
check("refresh -> nouveau token", r.status_code == 200 and "token" in r.json())
T["sa_refresh"] = r.json().get("refreshToken", T["sa_refresh"])

r = req("get", "/auth/me")
check("GET /auth/me sans token -> 401", r.status_code == 401)


print("\n=== 2. TENANT + INVITE ===")
r = req("post", "/tenants/", T["sa"], json={
    "name": "Lycée Bilingue de Yaoundé", "type": "secondaire", "plan": "trial",
    "quotaStudents": 500, "adminEmail": "proviseur@lby.cm", "country": "CM",
    "currency": "XAF", "timezoneName": "Africa/Douala", "locale": "fr",
})
check("POST /tenants -> 201", r.status_code == 201, r.text[:300])
T["tenant"] = r.json()["id"]

r = req("get", "/tenants/", T["sa"])
check("GET /tenants liste", r.status_code == 200 and len(r.json()["data"]) >= 1)

# Récupère l'invite de l'admin dans la base
import subprocess
invite_out = subprocess.run(
    [".venv/Scripts/python", "manage.py", "shell", "-c",
     "from apps.accounts.models import Invite; print(Invite.objects.order_by('-created_at').first().token)"],
    capture_output=True, text=True, cwd="C:\\Users\\DELL\\OneDrive\\Bureau\\soma-backend",
).stdout.strip().splitlines()[-1]
T["invite"] = invite_out

r = req("post", "/auth/accept-invite", json={
    "inviteToken": T["invite"], "newPassword": "Xk9$mP2vQe7!Bz",
})
check("accept-invite -> tokens", r.status_code == 200 and "token" in r.json(), r.text[:300])
T["admin"] = r.json()["token"]
T["admin_refresh"] = r.json()["refreshToken"]

r = req("get", "/auth/me", T["admin"])
check("me admin établissement", r.status_code == 200 and r.json()["role"] == "ADMIN_ETABLISSEMENT")


print("\n=== 3. MODULES ===")
r = req("get", "/modules", T["admin"])
mods = {m["module"]: m for m in r.json()}
check("GET /modules catalogue", r.status_code == 200 and "health" in mods)
check("modules par défaut actifs", mods["teachers"]["active"] is True)

r = req("get", "/tenant/modules/", T["admin"])
check("GET /tenant/modules", r.status_code == 200)

r = req("put", "/tenant/modules/health/", T["admin"])
check("PUT active module health", r.status_code == 200 and r.json()["isActive"] is True)

r = req("put", "/tenant/modules/kryptonite/", T["admin"])
check("PUT module inconnu -> 404", r.status_code == 404)


print("\n=== 4. ONBOARDING ===")
r = req("get", "/onboarding/status", T["admin"])
check("GET /onboarding/status", r.status_code == 200 and "currentStep" in r.json())

r = req("patch", "/onboarding/profile", T["admin"], json={
    "displayName": "Lycée Bilingue de Yaoundé", "city": "Yaoundé",
    "address": "Bastos", "currentAcademicYear": "2025-2026",
})
check("PATCH onboarding/profile", r.status_code == 200, r.text[:200])

r = req("patch", "/onboarding/structure", T["admin"], json={
    "cycles": ["1er cycle", "2nd cycle"],
    "classes": [
        {"name": "6e A", "level": "6e", "cycle": "1er cycle", "capacity": 60},
        {"name": "Tle C", "level": "Terminale", "cycle": "2nd cycle"},
    ],
    "subjects": [
        {"name": "Mathématiques", "code": "MATH", "coefficient": 7},
        {"name": "Français", "code": "FRA", "coefficient": 5},
        {"name": "Anglais", "code": "ANG", "coefficient": 4},
    ],
})
check("PATCH onboarding/structure", r.status_code == 200, r.text[:200])

r = req("post", "/onboarding/complete", T["admin"])
check("POST onboarding/complete", r.status_code == 200 and r.json()["completed"] is True)


print("\n=== 5. ACADEMIC YEARS ===")
r = req("post", "/academic-years/", T["admin"], json={
    "name": "2025-2026", "startDate": "2025-09-01", "endDate": "2026-06-30", "isCurrent": True,
})
check("POST academic-year courante", r.status_code == 201, r.text[:200])
T["year"] = r.json()["id"]

r = req("get", "/academic-years/current/", T["admin"])
check("GET current year", r.status_code == 200 and r.json()["name"] == "2025-2026")

r = req("get", "/academic-years/", T["admin"])
check("GET academic-years liste", r.status_code == 200)


print("\n=== 6. USERS + RÈGLE MODULE ===")
# INFIRMIERE sans module -> refus (on a déjà activé health, donc ça passe)
r = req("post", f"/tenants/{T['tenant']}/users/", T["admin"], json={
    "name": "Fatou Binet", "email": "infirmiere@lby.cm", "role": "INFIRMIERE",
    "phone": "+237699000001",
})
check("create INFIRMIERE (health actif) -> 201", r.status_code == 201, r.text[:200])

# CAISSIER sans module finance… finance est dans DEFAULT_MODULES -> actif -> 201
r = req("post", f"/tenants/{T['tenant']}/users/", T["admin"], json={
    "name": "Jean Essono", "email": "caissier@lby.cm", "role": "CAISSIER",
})
check("create CAISSIER (finance défaut) -> 201", r.status_code == 201, r.text[:200])

# BIBLIOTHECAIRE sans module library -> doit échouer
r = req("post", f"/tenants/{T['tenant']}/users/", T["admin"], json={
    "name": "Marie Ngo", "email": "biblio@lby.cm", "role": "BIBLIOTHECAIRE",
})
check("create BIBLIOTHECAIRE (library inactif) -> 400 module_inactive",
      r.status_code == 400 and r.json().get("code") == "module_inactive", r.text[:200])

r = req("get", f"/tenants/{T['tenant']}/users/", T["admin"])
check("GET tenant users", r.status_code == 200 and r.json()["meta"]["total"] >= 3)


print("\n=== 7. TEACHERS + STUDENTS ===")
r = req("post", "/teachers/", T["admin"], json={
    "name": "Paul Mbarga", "gender": "M.", "matricule": "T-001",
    "email": "p.mbarga@lby.cm", "department": "math", "grade": "PCEG",
    "quotaHours": 18, "seniorityYears": 8,
})
check("POST /teachers -> 201", r.status_code == 201, r.text[:200])
T["teacher"] = r.json()["id"]

r = req("get", "/teachers/", T["admin"])
check("GET /teachers", r.status_code == 200 and r.json()["meta"]["total"] >= 1)

# Récupère la classe Tle C + matière Maths créées à l'onboarding
import subprocess as sp
ids = sp.run(
    [".venv/Scripts/python", "manage.py", "shell", "-c",
     "from apps.academics.models import Classroom, Subject; print(Classroom.objects.filter(name='Tle C').first().pk); print(Subject.objects.filter(name='Mathématiques').first().pk)"],
    capture_output=True, text=True, cwd="C:\\Users\\DELL\\OneDrive\\Bureau\\soma-backend",
).stdout.strip().splitlines()
T["classroom"] = ids[-2].strip()
T["subject"] = ids[-1].strip()

r = req("put", f"/teachers/{T['teacher']}/assignments/", T["admin"], json={
    "classroom": T["classroom"], "subject": T["subject"], "hoursPerWeek": 6, "isPP": True,
})
check("PUT teacher assignment", r.status_code in (200, 201), r.text[:200])

r = req("post", "/students/", T["admin"], json={
    "name": "Amina Fotso", "matricule": "E-001", "classroom": T["classroom"],
    "gender": "F", "dob": "2008-03-15", "pob": "Yaoundé", "status": "Nouveau",
    "parentName": "Fotso Jean", "parentPhone": "+237699111111",
    "tuitionTotal": 150000, "academicYear": T["year"],
})
check("POST /students -> 201", r.status_code == 201, r.text[:300])
T["student"] = r.json()["id"]

r = req("post", "/students/", T["admin"], json={
    "name": "Kevin Nkoulou", "matricule": "E-002", "classroom": T["classroom"],
    "gender": "M", "dob": "2007-07-20", "pob": "Douala", "status": "Ancien",
    "parentName": "Nkoulou Pierre", "parentPhone": "+237699222222",
    "tuitionTotal": 150000, "academicYear": T["year"],
})
check("POST /students 2 -> 201", r.status_code == 201)
T["student2"] = r.json()["id"]

r = req("get", "/students/?q=Amina", T["admin"])
check("GET /students?q= recherche", r.status_code == 200 and r.json()["meta"]["total"] == 1)

r = req("get", f"/students/{T['student']}/", T["admin"])
check("GET student fiche", r.status_code == 200 and r.json()["name"] == "Amina Fotso")

r = req("get", f"/students/{T['student']}/card/", T["admin"])
check("GET student card (PDF ou 503)", r.status_code in (200, 503), f"-> {r.status_code}")

r = req("post", f"/students/{T['student']}/entry-ticket/", T["admin"], json={})
check("POST entry-ticket (PDF ou 503)", r.status_code in (200, 503), f"-> {r.status_code}")


print("\n=== 8. ATTENDANCE ===")
r = req("post", "/attendance/roll-calls", T["admin"], json={
    "teacherId": T["teacher"], "className": "Tle C", "subject": "Mathématiques",
    "date": "2026-11-01", "timeSlot": "07:30-09:30", "durationHours": 2,
    "courseTopic": "Suites", "notifyParents": False,
    "records": [
        {"studentId": T["student"], "status": "absent"},
        {"studentId": T["student2"], "status": "present"},
    ],
})
check("POST roll-call -> 201", r.status_code == 201, r.text[:200])

r = req("get", "/attendance/absences/", T["admin"])
check("GET absences", r.status_code == 200 and r.json()["meta"]["total"] >= 1, r.text[:200])
T["absence"] = r.json()["data"][0]["id"] if r.json()["data"] else None

r = req("patch", f"/attendance/absences/{T['absence']}/justify/", T["admin"], json={"isJustified": True})
check("PATCH justify absence", r.status_code == 200 and r.json()["isJustified"] is True)


print("\n=== 9. DISCIPLINE ===")
r = req("post", "/discipline/sanctions/", T["admin"], json={
    "student": T["student2"], "sanctionType": "Avertissement",
    "motif": "Bavardage", "pointsDeducted": 2, "date": "2026-11-01",
})
check("POST sanction -> 201", r.status_code == 201, r.text[:200])
T["sanction"] = r.json()["id"]

r = req("patch", f"/discipline/sanctions/{T['sanction']}/", T["admin"], json={"status": "Appliqué"})
check("PATCH sanction appliquée", r.status_code == 200 and r.json()["status"] == "Appliqué")


print("\n=== 10. FINANCE ===")
r = req("post", "/finance/payments/", T["admin"], json={
    "student": T["student"], "amount": 100000, "paymentMethod": "Orange Money",
    "installment": "Tranche 1", "date": "2026-11-01",
})
check("POST payment -> 201 + reçu", r.status_code == 201 and "REC-" in r.json()["receiptNumber"], r.text[:200])
T["payment"] = r.json()["id"]

r = req("get", "/finance/payments/", T["admin"])
check("GET payments", r.status_code == 200 and r.json()["meta"]["total"] >= 1)

r = req("get", f"/finance/payments/{T['payment']}/receipt/", T["admin"])
check("GET reçu PDF (ou 503)", r.status_code in (200, 503), f"-> {r.status_code}")

r = req("get", "/finance/arrears", T["admin"])
check("GET arrears (insolvables)", r.status_code == 200 and r.json()["meta"]["total"] >= 1)

r = req("post", "/finance/sms-reminders", T["admin"], json={"studentIds": [T["student2"]]})
check("POST sms-reminders -> 202", r.status_code == 202)


print("\n=== 11. EVALUATIONS + BULLETINS ===")
r = req("post", "/evaluations/", T["admin"], json={
    "title": "Devoir T1", "classroom": T["classroom"], "subject": T["subject"],
    "teacher": T["teacher"], "term": "T1", "academicYear": T["year"],
    "date": "2026-10-20",
})
check("POST evaluation -> 201", r.status_code == 201, r.text[:200])
T["eval"] = r.json()["id"]

r = req("get", "/bulletins/config", T["admin"])
check("GET bulletins config", r.status_code == 200 and "template" in r.json())


print("\n=== 12. HEALTH ===")
r = req("post", "/health/medical-records/", T["admin"], json={
    "student": T["student"], "bloodGroup": "O+", "allergies": "Arachides",
    "status": "apte", "epsStatus": "Apte",
})
check("POST medical-record -> 201", r.status_code == 201, r.text[:200])

r = req("post", "/health/consultations/", T["admin"], json={
    "student": T["student"], "date": "2026-11-01", "time": "10:30",
    "motif": "Maux de tête", "treatment": "Paracétamol", "decision": "Retour en classe",
})
check("POST consultation -> 201", r.status_code == 201, r.text[:200])


print("\n=== 13. LIBRARY ===")
r = req("put", "/tenant/modules/library/", T["admin"])
check("active module library", r.status_code == 200)

r = req("post", "/library/books/", T["admin"], json={
    "title": "Le Petit Prince", "author": "Saint-Exupéry",
    "isbn": "978-2-07-040850-4", "category": "Roman", "copies": 3,
})
check("POST book -> 201", r.status_code == 201)
T["book"] = r.json()["id"]

r = req("post", "/library/loans/", T["admin"], json={
    "book": T["book"], "student": T["student"], "outDate": "2026-11-01", "dueDate": "2026-11-15",
})
check("POST loan -> 201", r.status_code == 201)
T["loan"] = r.json()["id"]

r = req("patch", f"/library/loans/{T['loan']}/return/", T["admin"])
check("PATCH return loan", r.status_code == 200 and r.json()["isReturned"] is True)


print("\n=== 14. NOTIFICATIONS ===")
r = req("post", "/notifications/read-all/", T["admin"])
check("POST read-all", r.status_code == 200)


print("\n=== 15. MESSAGING ===")
r = req("post", "/messaging/sms", T["admin"], json={
    "to": "+237699000000", "template": "absence_alert",
    "params": {"student": "Test", "date": "2026-11-01", "class_name": "Tle C"},
})
check("POST messaging sms -> 202", r.status_code == 202)


print("\n=== 16. SYNC ===")
r = req("post", "/devices/", T["admin"], json={"deviceName": "PC Censeur", "platform": "windows"})
check("POST device -> 201", r.status_code == 201, r.text[:200])
T["device"] = r.json()["deviceId"]

r = req("post", "/sync/push", T["admin"], json={
    "deviceId": T["device"],
    "changes": [{
        "idempotencyKey": "key-001", "entity": "payment", "action": "create",
        "payload": {"studentId": T["student"], "amount": 50000, "paymentMethod": "MTN MoMo",
                    "installment": "Tranche 2", "date": "2026-11-01"},
        "seq": 1, "clientTimestamp": "2026-11-01T10:00:00+01:00",
    }],
})
check("POST sync push -> accepted", r.status_code == 200 and len(r.json()["accepted"]) == 1, r.text[:300])

# Rejoue le même push -> idempotent
r2 = req("post", "/sync/push", T["admin"], json={
    "deviceId": T["device"],
    "changes": [{
        "idempotencyKey": "key-001", "entity": "payment", "action": "create",
        "payload": {"studentId": T["student"], "amount": 50000, "paymentMethod": "MTN MoMo",
                    "installment": "Tranche 2", "date": "2026-11-01"},
        "seq": 1, "clientTimestamp": "2026-11-01T10:00:00+01:00",
    }],
})
check("sync push idempotent (duplicate)", r2.status_code == 200 and r2.json()["accepted"][0].get("duplicate") is True, r2.text[:300])

r = req("get", f"/sync/pull?since=0&deviceId={T['device']}", T["admin"])
check("GET sync pull", r.status_code == 200 and "watermark" in r.json())

r = req("get", f"/sync/number-ranges?deviceId={T['device']}&documentType=receipt&size=50", T["admin"])
check("GET number-ranges", r.status_code == 200 and r.json()["rangeEnd"] - r.json()["rangeStart"] == 49)


print("\n=== 17. LICENSE + INSTALLERS ===")
r = req("get", "/license/status", T["admin"])
check("GET license/status", r.status_code == 200 and "licenseToken" in r.json() and "subscription" in r.json())

r = req("get", "/installers/latest", T["admin"])
check("GET installers/latest", r.status_code == 200 and "version" in r.json())


print("\n=== 18. PIN ===")
r = req("put", "/auth/pin", T["admin"], json={"pin": "1234", "currentPassword": "Proviseur2026!X"})
check("PUT set pin", r.status_code == 200 and r.json()["hasPin"] is True, r.text[:200])

r = req("post", "/auth/unlock", json={"refreshToken": T["admin_refresh"], "pin": "1234"})
check("POST unlock -> nouveau token", r.status_code == 200 and "token" in r.json(), r.text[:200])

r = req("post", "/auth/unlock", json={"refreshToken": T["admin_refresh"], "pin": "9999"})
check("unlock mauvais pin -> 400", r.status_code == 400)


print("\n=== 19. CONFIG TENANT ===")
r = req("get", "/tenant/type", T["admin"])
check("GET tenant/type", r.status_code == 200 and r.json()["tenantType"] == "secondaire")

r = req("put", "/tenant/subject-coefficients", T["admin"], json={"subjectCoefs": {"Mathématiques": 8}})
check("PUT subject-coefficients", r.status_code == 200)


print("\n=== 20. PARENT (scoping) ===")
# Crée un parent + lie l'élève via shell
sp.run(
    [".venv/Scripts/python", "manage.py", "shell", "-c",
     f"""from apps.accounts.models import User; from apps.students.models import Student;
p, _ = User.objects.get_or_create(email='parent@lby.cm', defaults={{'role': 'PARENT', 'first_name': 'Fotso', 'last_name': 'Jean'}});
p.set_password('Parent2026!'); p.save();
s = Student.objects.get(matricule='E-001'); s.parent_user = p; s.save();
print('OK')"""],
    capture_output=True, text=True, cwd="C:\\Users\\DELL\\OneDrive\\Bureau\\soma-backend",
)
r = req("post", "/auth/login", json={"identifier": "parent@lby.cm", "password": "Parent2026!"})
check("login parent", r.status_code == 200, r.text[:200])
if r.status_code == 200:
    T["parent"] = r.json()["token"]
    r = req("get", "/parent/children", T["parent"])
    check("GET parent children", r.status_code == 200 and len(r.json()) == 1)
    if r.json():
        r = req("get", f"/parent/children/{T['student']}/dashboard", T["parent"])
        check("GET child dashboard", r.status_code == 200 and "absencesCount" in r.json())


print("\n" + "=" * 50)
print(f"RÉSULTAT : {PASS} passés · {FAIL} échoués")
sys.exit(1 if FAIL else 0)
