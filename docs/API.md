# Documentation API — soma-backend v1

> **Pour l'équipe frontend** (desktop Angular + `soma-parents-mobile`).
> Base URL : `https://<host>/api/v1` — en dev : `http://localhost:8000/api/v1`.
> Doc interactive (Swagger) : `/api/docs/` · Schéma OpenAPI : `/api/schema/`.

## Démarrage rapide

```bash
# 1. Importer la collection Postman / Insomnia
#    → docs/openapi.json (102 routes, 142 opérations)

# 2. Authentification — tout commence par le login
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"identifier": "proviseur@lycee.cm", "password": "..."}'

# 3. Réponse → conserver token + refreshToken
#    { "token": "...", "refreshToken": "...", "user": {...}, "mustChangePassword": false }

# 4. Tous les appels suivants
curl http://localhost:8000/api/v1/students/ \
  -H "Authorization: Bearer <token>"

# 5. Token expiré (12h) → refresh (30j, ROTATIF : persister le nouveau)
curl -X POST http://localhost:8000/api/v1/auth/refresh \
  -H "Content-Type: application/json" \
  -d '{"refreshToken": "..."}'
```

**Compte de démo** (après le smoke test) : `proviseur@lby.cm` / `Xk9$mP2vQe7!Bz` —
établissement « Lycée Bilingue de Yaoundé » peuplé (élèves, notes, paiements).

## Sommaire

| # | Section | Endpoints |
|---|---|---|
| 1 | [Auth & session](#1-auth--session) | login, refresh, logout, me, change-password, accept-invite, password-reset, **PIN** |
| 2 | [SaaS — tenants & licence](#2-saas--tenants-utilisateurs-devices-licence) | tenants, users, invites, devices, license, installers |
| 3 | [Modules & onboarding](#3-modules--onboarding) | modules, tenant/modules, wizard |
| 4 | [Années & dashboard](#4-années-académiques--dashboard) | academic-years, dashboard/stats |
| 5 | [Enseignants](#5-enseignants-teachers) | CRUD, affectations, exports, espace `/teachers/me` |
| 6 | [Élèves](#6-élèves-students) | CRUD + documents PDF |
| 7 | [Présences](#7-appel--absences-attendance) | roll-calls, absences, justify |
| 8 | [Discipline](#8-discipline-discipline) | sanctions, conduite |
| 9 | [Finances](#9-finances-finance--rôles-super_admin_somaadmin_etablissementproviseurintendantcaissiersecretaire) | paiements, reçus, impayés, relances |
| 10 | [Bulletins](#10-bulletins--évaluations) | config, données, PDF, période |
| 11 | [Infirmerie](#11-infirmerie-health--rôles-super_admin_somaadmin_etablissementproviseurcenseurinfirmiere) | dossiers, consultations |
| 12 | [Bibliothèque](#12-bibliothèque-library--rôles--bibliothecaire) | livres, prêts |
| 13 | [Notifications](#13-notifications-notifications) | list, read, read-all |
| 14 | [SMS](#14-messagerie-sms-messaging--rôles-gestion) | sms, batch |
| 15 | [Sync offline](#15-sync-offline-first-sync--postes-desktop-enregistrés) | push, pull, number-ranges |
| 16 | [Parents](#16-espace-parent-parent--rôle-parent-app-mobile-soma-parents-mobile) | children + endpoints scopés |
| 17 | [Config établissement](#17-configuration-établissement) | tenant/type, coefficients |

## Conventions générales

| Sujet | Règle |
|---|---|
| **Auth** | `Authorization: Bearer <accessToken>` sur tous les endpoints sauf login / accept-invite / password-reset / unlock |
| **Noms de champs** | **camelCase** partout (requêtes ET réponses) : `refreshToken`, `pageSize`, `fieldErrors`, `mustChangePassword` |
| **Trailing slash** | les endpoints du router DRF exigent le `/` final (`/students/`, `/teachers/{id}/assignments/`) ; les chemins custom n'en ont pas (`/auth/login`, `/sync/push`) |
| **Pagination** | `?page=1&pageSize=25` → `{ data: T[], meta: { total, page, pageSize } }` |
| **Erreurs** | `{ message: string, code?: string, fieldErrors?: Record<string,string> }` |
| **Dates** | ISO 8601 — `2026-10-16`, `2026-10-16T08:30:00+01:00` |
| **Montants** | entiers en FCFA (jamais de flottants) |
| **i18n** | `Accept-Language: fr\|en` |
| **PDF** | `application/pdf` — documents officiels (reçus, cartes, bulletins) |
| **Tenant** | implicite — déduit du JWT, jamais passé par le client |
| **IDs** | UUID v4 |

### Rôles (17)

`SUPER_ADMIN_SOMA` · `ADMIN_ETABLISSEMENT` · `PROVISEUR` · `DIRECTEUR_PRIMAIRE` · `CENSEUR` · `PREFET` · `SURVEILLANT` · `INTERNAT` · `SECRETAIRE` · `BIBLIOTHECAIRE` · `INTENDANT` · `CAISSIER` · `INFIRMIERE` · `ENSEIGNANT` · `INSTITUTEUR` · `CONSEILLER_ORIENTATION` · `PARENT`

> Le responsable d'établissement (proviseur lycée / directeur primaire) a le rôle technique **`ADMIN_ETABLISSEMENT`** — il voit tout.

### Codes d'erreur métier

| Code | Signification |
|---|---|
| `module_inactive` | Le service n'est pas activé → activer le module d'abord |
| `module_not_in_plan` | Module non inclus dans le plan du tenant |
| `unknown_module` | Code module inexistant |
| `device_limit` | 3 postes max par utilisateur |
| `device_revoked` | Poste révoqué → sync refusée |
| `grades_locked` | Saisie verrouillée par le censeur / note publiée |
| `pin_not_set` | Aucun PIN défini → utiliser le mot de passe |
| `no_teacher` | Compte sans profil enseignant lié |
| `no_current_year` | Aucune année académique courante |
| `current_year_open` | Clôturer l'année en cours avant d'en ouvrir une nouvelle |
| `already_closed` / `already_returned` | Opération déjà effectuée |
| `onboarding_incomplete` | Étapes obligatoires du wizard non validées |
| `invalid_token` | Token de reset expiré ou invalide |
| `pdf_unavailable` | Génération PDF indisponible sur le serveur (503) |
| `no_copies` | Bibliothèque : aucun exemplaire disponible |

---

## 1. Auth & session

### `POST /auth/login`

```json
// Request
{ "identifier": "proviseur@lycee.cm", "password": "..." }

// 200
{
  "token": "<jwt access>",
  "refreshToken": "<jwt refresh>",
  "user": { "id": "uuid", "email": "...", "name": "...", "role": "ADMIN_ETABLISSEMENT",
            "status": "active", "tenant": "uuid", "tenantName": "...", "tenantType": "secondaire",
            "mustChangePassword": false, "hasPin": false, "idleLockMinutes": 10 },
  "mustChangePassword": false
}
```

Erreurs : `400` identifiants invalides · compte verrouillé (5 échecs → 15 min) · compte non actif · établissement suspendu.

### `POST /auth/refresh` → `{ token, refreshToken }`

```json
{ "refreshToken": "<jwt>" }
```

Le refresh est **rotatif** : un nouveau `refreshToken` est renvoyé à chaque appel — toujours persister le dernier.

### `POST /auth/logout` → `204`

```json
{ "refreshToken": "<jwt>" }
```

### `GET /auth/me` → `User` (cf. shape login, avec `hasPin`, `idleLockMinutes`)

### `POST /auth/change-password` → `204`

```json
{ "currentPassword": "...", "newPassword": "..." }   // 12+ caractères
```

### `POST /auth/accept-invite` — public

```json
{ "inviteToken": "...", "newPassword": "..." }
// 200 → même shape que /auth/login (tokens inclus)
```

### `POST /auth/password-reset` → `204` (public, anti-énumération)

```json
{ "identifier": "email@...", "channel": "email" }   // ou "sms" → OTP 6 chiffres
```

### `POST /auth/password-reset/confirm` → `204` (public)

```json
{ "token": "<lien 15 min>", "newPassword": "..." }
// ou { "otp": "123456", "newPassword": "..." }
```

### PIN de déverrouillage (poste partagé)

| Endpoint | Description |
|---|---|
| `PUT /auth/pin` | `{ pin: "1234", currentPassword: "..." }` → `{ hasPin: true }`. Exige le mot de passe. PIN 4-8 chiffres |
| `POST /auth/unlock` | `{ refreshToken, pin }` → `{ token, refreshToken }`. Le PIN **seul ne crée jamais de session** — le refresh du poste est requis |

- Verrouillage interface après `idleLockMinutes` d'inactivité (paramétrable par tenant, défaut 10).
- 5 échecs PIN → verrou 15 min.

---

## 2. SaaS — tenants, utilisateurs, devices, licence

### `POST /tenants` — `SUPER_ADMIN_SOMA`

```json
{ "name": "Lycée de Nkol-Eton", "type": "secondaire", "plan": "trial",
  "quotaStudents": 500, "adminEmail": "proviseur@lycee.cm",
  "country": "CM", "currency": "XAF", "timezoneName": "Africa/Douala", "locale": "fr" }
// → 201 Tenant + invite email/SMS envoyée au responsable + modules par défaut activés
```

Types : `primaire` | `secondaire` | `technique` | `superieur` — Plans : `trial` | `starter` | `pro` | `enterprise`

### `GET /tenants` — liste (super-admin, paginée) · `GET/PATCH /tenants/{id}` — profil

### `PATCH /tenants/{id}/profile` — `ADMIN_ETABLISSEMENT`

```json
{ "displayName": "...", "logoUrl": "...", "locale": "fr", "currentAcademicYear": "2025-2026" }
```

### `GET/POST /tenants/{id}/users` — `ADMIN_ETABLISSEMENT`

```json
// POST — crée un compte invité + invite email/SMS 72h
{ "name": "Fatou Binet", "email": "infirmiere@lycee.cm", "role": "INFIRMIERE", "phone": "+237..." }
// 201 → User { status: "invited", mustChangePassword: true }

// ⚠️ 400 module_inactive si le service du rôle n'est pas activé
// (ex. rôle INFIRMIERE sans module "health" actif)
```

### `POST /invites/{id}/resend` → `204`

```json
{ "channel": "email" }   // email | sms | both
```

### `GET /tenants/{id}/export` → `application/zip` (CSV : users, students, payments)

### `POST /tenants/{id}/activation-file` — `SUPER_ADMIN_SOMA` → fichier JSON signé

### Devices (postes desktop)

| Endpoint | Description |
|---|---|
| `POST /devices` | `{ deviceName, platform }` → `{ deviceId }` — max 3/utilisateur → `409 device_limit` |
| `DELETE /devices/{id}` | révoque le poste → `204` |

### `GET /license/status`

```json
{ "subscription": "trial|active|past_due|suspended",
  "offlineDaysRemaining": 30,
  "features": { "modules": ["dashboard","teachers",...] },
  "licenseToken": "<jeton signé>" }
```

### `GET /installers/latest` → `{ version, url, sha256, signed }`

---

## 3. Modules & onboarding

### `GET /modules` — catalogue (filtré par type + plan du tenant)

```json
[{ "module": "health", "label": "Infirmerie", "available": true, "active": false, "isDefault": false }]
```

### `GET /tenant/modules` — modules de l'instance (états actif/inactif)

### `PUT /tenant/modules/{module}` — active · `DELETE /tenant/modules/{module}` — désactive

`{module}` = code (`health`, `library`, `internat`, `transport`, `messaging`, `parent_portal`…). **Jamais de suppression de données** — le toggle préserve l'historique.

### Wizard d'onboarding (`ADMIN_ETABLISSEMENT`)

| Endpoint | Description |
|---|---|
| `GET /onboarding/status` | `{ currentStep, steps: {profile, structure, services, users}, completed }` |
| `PATCH /onboarding/profile` | identité, logo, contacts, locale, devise, fuseau, `currentAcademicYear` |
| `PATCH /onboarding/structure` | `{ cycles:[], classes:[{name,level,cycle,capacity}], subjects:[{name,code,coefficient}], filieres:[], faculties:[] }` |
| `POST /onboarding/complete` | valide → `onboarding_completed = true` · `400 onboarding_incomplete` si profile/structure manquants |

---

## 4. Années académiques & dashboard

| Endpoint | Description |
|---|---|
| `GET /academic-years` | liste paginée (tous rôles, scopée tenant) |
| `GET /academic-years/current` | année courante → `404 no_current_year` |
| `POST /academic-years` | `ADMIN_ETABLISSEMENT` — `{ name: "2025-2026", startDate, endDate, isCurrent }` |
| `POST /academic-years/{id}/close` | clôture → `409 already_closed` · `409 current_year_open` si on crée une année courante sans clôturer |

### `GET /dashboard/stats?academicYear=`

```json
{ "academicYear": "2025-2026", "studentsTotal": 0, "teachersTotal": 12, "usersTotal": 15,
  "recoveryRatePercent": 0, "absencesToday": 0, "lateEvaluations": 0,
  "disciplineAlerts": 0, "serverDate": "2026-11-01" }
```

---

## 5. Enseignants (`/teachers`)

| Endpoint | Rôle | Description |
|---|---|---|
| `GET /teachers?q=&departmentId=&status=` | tous | liste paginée + recherche |
| `POST /teachers` | `PROVISEUR,CENSEUR,SECRETAIRE,ADMIN_ETABLISSEMENT` | création |
| `GET /teachers/{id}` | tous | fiche complète (classes, quota) |
| `PUT /teachers/{id}` | mêmes rôles écriture | mise à jour |
| `GET /teachers/{id}/assignments` | tous | affectations `{className, subjectName, isPP, hoursPerWeek}` |
| `PUT /teachers/{id}/assignments` | écriture | `{classroom, subject, hoursPerWeek, isPP}` ou tableau |
| `GET /teachers/{id}/timetable` | tous | `TimetableSlot[]` |
| `GET /teachers/{id}/evaluations` | tous | journal d'évaluations |
| `GET /teachers/{id}/pedagogical-follow-up` | tous | suivi APC `{notesT1Status, textbookStatus, lastReminderSent}` |
| `GET /teachers/quota-audit` | tous | `{data: [{teacherId, assignedHours, quotaHours, delta, quotaStatus}]}` |
| `GET /teachers/export?format=csv\|pdf` | tous | export du corps enseignant |
| `GET /teachers/emargement` | tous | fiches d'émargement mensuelles (PDF) |
| `GET /teachers/inspection-dossier` | tous | dossier d'inspection MINESEC (PDF) |

**Shape `Teacher`** : `{ id, name, gender: "M."|"Mme"|"Dr.", matricule, email, phone, initials, department: "info"|"math"|"phys"|"svt"|"lettres"|"philo"|"histoire"|"anglais", departmentLabel, grade, status: "pleg"|"vac"|"pp"|"chef", isChefDept, classes, assignedHours, quotaHours, quotaStatus: "normal"|"overtime"|"under", seniorityYears, isActive }`

### Espace enseignant — `/teachers/me` (rôle `ENSEIGNANT`/`INSTITUTEUR`)

| Endpoint | Description |
|---|---|
| `GET /teachers/me` | profil + classes + charge du prof connecté → `404 no_teacher` |
| `POST /teachers/me/exam-papers` | `{ classroom, sequence: "T1"\|"T2"\|"T3", title, fileUrl }` → `visa_pending` |
| `POST /teachers/me/grades` | `{ studentId, evaluationId, score }` → note /20 → `423 grades_locked` |
| `PUT /teachers/me/grades/{id}` | correction avant publication → `423` si publiée |
| `POST /teachers/me/grades/publish` | `{ evaluationId }` → publie + verrouille l'éval |

---

## 6. Élèves (`/students`)

| Endpoint | Rôle | Description |
|---|---|---|
| `GET /students?q=&className=&tuitionStatus=` | tous | liste paginée (`tuitionStatus`: `soldé`\|`partiel`\|`insolvable`) |
| `POST /students` | tous | inscription au répertoire |
| `GET /students/{id}` | tous | fiche élève |
| `PUT /students/{id}` | tous | mise à jour |
| `GET /students/{id}/card` | `SUPER_ADMIN_SOMA,ADMIN_ETABLISSEMENT,PROVISEUR,CENSEUR,SECRETAIRE` | carte d'élève (PDF) |
| `GET /students/{id}/certificate` | idem | certificat de scolarité (PDF) |
| `POST /students/{id}/entry-ticket` | idem | `{date?, motif?}` → billet d'entrée (PDF) |

**Shape `Student`** : `{ id, name, matricule, classroom, className, academicYear, gender: "M"|"F", dob, pob, status: "Nouveau"|"Ancien"|"Redoublant", parentName, parentPhone, parentUser, tuitionTotal, tuitionPaid, tuitionStatus, conductScore, unjustifiedAbsencesHours, sanctionsCount, bloodGroup, photoUrl, isArchived }`

---

## 7. Appel & absences (`/attendance`)

### `POST /attendance/roll-calls` — validation d'un appel complet

```json
{
  "teacherId": "uuid", "className": "Terminale C", "subject": "Mathématiques",
  "date": "2026-10-16", "timeSlot": "07:30-09:30", "durationHours": 2,
  "courseTopic": "Suites arithmétiques", "notifyParents": true,
  "records": [
    { "studentId": "s-1", "status": "present" },
    { "studentId": "s-2", "status": "absent", "motif": "" },
    { "studentId": "s-3", "status": "retard", "lateMinutes": 15 },
    { "studentId": "s-4", "status": "infirmerie" }
  ]
}
// 201 → { "rollCallId": "uuid", "recordsCreated": 40 }
```

Effets de bord : `unjustifiedAbsencesHours` mis à jour · SMS parents si `notifyParents`.

### `GET /attendance/absences?className=&date=` — journal paginé

`AbsenceRecord` : `{ id, studentName, matricule, className, date, hoursCount, motif, status, isJustified, ticketIssued, registeredBy }`

### `PATCH /attendance/absences/{id}/justify` — `{ isJustified: boolean }`

Ajuste le compteur d'heures non justifiées de l'élève.

---

## 8. Discipline (`/discipline`)

| Endpoint | Rôle | Description |
|---|---|---|
| `GET /discipline/sanctions?className=&status=` | tous | liste |
| `POST /discipline/sanctions` | `PROVISEUR,CENSEUR,PREFET,SURVEILLANT,SECRETAIRE,ADMIN_ETABLISSEMENT` | `{ student, sanctionType, motif, pointsDeducted, date }` |
| `PATCH /discipline/sanctions/{id}` | idem | change le statut |

Types : `Avertissement` · `Blâme` · `Retenue 2h` · `Exclusion 3 jours` · `Conseil de discipline` — Statuts : `Appliqué` · `En attente` · `Levé`

> Passage à `Appliqué` → `conductScore` de l'élève déduit de `pointsDeducted`.

---

## 9. Finances (`/finance`) — rôles `SUPER_ADMIN_SOMA,ADMIN_ETABLISSEMENT,PROVISEUR,INTENDANT,CAISSIER,SECRETAIRE`

| Endpoint | Description |
|---|---|
| `GET /finance/payments?className=&installment=` | journal paginé |
| `POST /finance/payments` | `{ student, amount, paymentMethod, installment, date? }` → reçu `REC-YYYY-NNNNNN` |
| `GET /finance/payments/{id}/receipt` | reçu PDF |
| `PATCH /finance/payments/{id}/verify` | valide un reçu hors-ligne (`pendingVerification`) |
| `GET /finance/arrears` | `{ data: [{studentId, name, className, tuitionTotal, tuitionPaid, balance, tuitionStatus, parentPhone}] }` |
| `POST /finance/sms-reminders` | `{ studentIds: [] }` → `202 { queued: N }` |

Méthodes : `Orange Money` · `MTN MoMo` · `Espèces / Caisse` · `Virement / Banque` — Tranches : `Tranche 1` · `Tranche 2` · `Solde Complet`

`PaymentReceipt` : `{ id, receiptNumber, student, studentName, matricule, className, date, amount, paymentMethod, installment, cashier, cashierName, pendingVerification }`

---

## 10. Bulletins & évaluations

| Endpoint | Rôle | Description |
|---|---|---|
| `GET /bulletins/config` | tous | `{ template: "official"\|"synthetic"\|"detailed", showConduct, showAbsences, showSignature }` |
| `PUT /bulletins/config` | `ADMIN_ETABLISSEMENT,CENSEUR,PROVISEUR` | choix du modèle |
| `GET /bulletins/{studentId}?term=T1\|T2\|T3` | tous | données du bulletin (notes/matière, coefs, moyenne, appréciation) |
| `POST /bulletins/{studentId}/generate` | `SECRETAIRE,CENSEUR,PROVISEUR,ADMIN_ETABLISSEMENT` | `{ term }` → PDF officiel |
| `GET /bulletins/period/{termId}` | tous | `[{studentId, name, className, hasGrades, published, status}]` |
| `GET/POST /evaluations` | tous | journal d'évaluations |
| `POST /evaluations/{id}/validate` | `CENSEUR,PROVISEUR,ADMIN_ETABLISSEMENT` | valide + verrouille la saisie |

**Bulletin data** : `{ studentId, studentName, matricule, className, term, subjects: [{subject, coefficient, average}], overallAverage, conductScore, unjustifiedAbsencesHours, appreciation }`

---

## 11. Infirmerie (`/health`) — rôles `SUPER_ADMIN_SOMA,ADMIN_ETABLISSEMENT,PROVISEUR,CENSEUR,INFIRMIERE`

| Endpoint | Description |
|---|---|
| `GET/POST /health/medical-records` | dossiers médicaux élèves |
| `GET/PUT /health/medical-records/{id}` | détail / mise à jour |
| `GET/POST /health/consultations` | journal des consultations |

`NurseConsultation` : `{ id, student, studentName, className, date, time, motif, treatment, decision: "Retour en classe"|"Repos infirmerie"|"Évacuation hôpital"|"Appel parents", nurse }`

---

## 12. Bibliothèque (`/library`) — rôles `+ BIBLIOTHECAIRE`

| Endpoint | Description |
|---|---|
| `GET/POST /library/books` | `{ title, author, isbn, category, copies }` → + `availableCopies` |
| `GET/POST /library/loans` | `{ book, student, outDate, dueDate }` → `409 no_copies` |
| `PATCH /library/loans/{id}/return` | retour d'ouvrage |

---

## 13. Notifications (`/notifications`)

| Endpoint | Description |
|---|---|
| `GET /notifications?unread=` | alertes de l'utilisateur connecté |
| `PATCH /notifications/{id}/read` | marquer lue |
| `POST /notifications/read-all` | `{ marked: N }` |

`NotificationItem` : `{ id, type: "urgent"|"warning"|"info", title, desc, time, read, actionText, action }` — `action` = objet typé pour router vers l'écran (ex. `{screen:"teachers",filter:"late_evaluations"}`).

---

## 14. Messagerie SMS (`/messaging`) — rôles gestion

| Endpoint | Description |
|---|---|
| `POST /messaging/sms` | `{ to, template, params }` → `202` |
| `POST /messaging/sms/batch` | `{ recipients: [], template, params }` → `202 { queued: N }` |

Templates serveur : `invite`, `password_reset_otp`, `absence_alert`, `payment_reminder`.

---

## 15. Sync offline-first (`/sync`) — postes desktop enregistrés

### `POST /sync/push`

```json
{ "deviceId": "...",
  "changes": [
    { "idempotencyKey": "k-1", "entity": "payment", "action": "create",
      "payload": { "studentId": "...", "amount": 50000, "paymentMethod": "Orange Money",
                   "installment": "Tranche 1", "date": "2026-10-16" },
      "seq": 1, "clientTimestamp": "2026-10-16T08:30:00+01:00" }
  ]
}
// 200 → { accepted: [{idempotencyKey, seq, status:"accepted", entityId, clockSkewWarning?}],
//         conflicts: [{idempotencyKey, seq, status:"conflict", conflictReason}] }
```

- **Idempotent** : rejouer le même `(deviceId, seq)` renvoie le même accusé (`duplicate: true`) — jamais de doublon.
- Paiements hors-ligne → `pendingVerification: true` (revue admin < 72 h via `PATCH /finance/payments/{id}/verify`).
- Décalage d'horloge > 5 min → `clockSkewWarning: true`.
- Entités supportées : `payment`, `student`, `grade`, `sanction` (action `create`).

### `GET /sync/pull?since={watermark}&deviceId=`

```json
{ "changes": [{ "seq": 12, "entity": "payment", "entityId": "...",
                "action": "create", "payload": {...}, "serverTimestamp": "..." }],
  "watermark": 12 }
```

Delta incrémental, page de 500. Le poste ne reçoit pas ses propres changements.

### `GET /sync/number-ranges?deviceId=&documentType=&size=`

```json
{ "deviceId": "...", "documentType": "receipt", "rangeStart": 1001, "rangeEnd": 1100 }
```

Plages de numérotation officielle allouées par poste — deux postes hors-ligne ne peuvent pas émettre le même N° de reçu.

> **`device_revoked` (403)** : tout appel sync avec un `deviceId` révoqué est refusé.

---

## 16. Espace parent (`/parent/*`) — rôle `PARENT`, app mobile `soma-parents-mobile`

**Isolation stricte** : toutes les ressources sont scopées `childId` ∩ `parent` — un parent ne voit que ses enfants.

| Endpoint | Description |
|---|---|
| `GET /parent/children` | `[{id, name, matricule, className, gender, photoUrl}]` |
| `GET /parent/children/{id}/dashboard` | synthèse : absences, dernières notes, solde |
| `GET /parent/children/{id}/attendance` | absences & retards |
| `GET /parent/children/{id}/grades` | notes **publiées** uniquement |
| `GET /parent/children/{id}/bulletins` | `[{term, url}]` — PDF par trimestre |
| `GET /parent/children/{id}/payments` | `{ balance, tuitionStatus, receipts[] }` |
| `GET /parent/children/{id}/documents` | `[{type: "card"|"certificate", url}]` |
| `GET/POST /parent/requests` | demandes admin `{child, requestType, details}` |
| `GET/POST /parent/appointments` | RDV `{child?, staffMember?, requestedAt, motif}` |
| `GET/POST /parent/messages` | messagerie établissement |
| `GET /parent/notifications` | notifications push |

---

## 17. Configuration établissement

| Endpoint | Rôle | Description |
|---|---|---|
| `GET/PUT /tenant/type` | `ADMIN_ETABLISSEMENT` | `{ tenantType }` |
| `GET/PUT /tenant/subject-coefficients` | `ADMIN_ETABLISSEMENT` | `{ subjectCoefs: { "Mathématiques": 7, ... } }` |

---

## Notes d'implémentation frontend

1. **Tokens** : access 12 h, refresh 30 j **rotatif** — persister le nouveau `refreshToken` à chaque `/auth/refresh` et `/auth/unlock`.
2. **PIN** : l'écran de verrouillage appelle `POST /auth/unlock` avec le `refreshToken` du coffre + le PIN saisi — jamais le PIN seul.
3. **Idempotence sync** : la file locale garde `idempotencyKey` + `seq` par device — un `accepted` permet de purger l'entrée ; un `conflict` exige une action admin.
4. **Règle module→rôle** : créer un compte dont le service est inactif → `400 module_inactive` — afficher le lien « activer dans Paramètres ».
5. **camelCase** : le serveur convertit tout — envoyer `pageSize`, `studentId`, `refreshToken`, pas de snake_case.
6. **Erreurs** : toujours afficher `message` ; mapper `fieldErrors` sur les champs du formulaire ; switcher sur `code`.
7. **Pagination** : `meta.total` pour le compteur ; `pageSize` max 200.
8. **Super-admin** : `SUPER_ADMIN_SOMA` n'a pas de tenant → `/license/status`, `/tenant/*`, `/parent/*` ne s'appliquent pas à lui.
