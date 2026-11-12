# App mobile parents — Mapping maquettes v8 → API

> Analyse des maquettes `soma-maquettes-v8.html` (32 écrans, version finale) et
> `soma-maquettes-v5.html` (2 écrans uniques conservés : pays & langue, fiche établissement).
> Base URL : `https://soma2026.pythonanywhere.com/api/v1`
> Auth : `Authorization: Bearer {token}` — rôle `PARENT` requis.
>
> Légende : ✅ implémenté · ⚠️ partiel / adaptation requise · ❌ à créer

---

## 1. Flux d'entrée (écrans 1–8)

| # | Écran | Endpoint(s) | Statut |
|---|---|---|---|
| 1–4 | Splash + onboarding | aucun (local) | — |
| 5 | Connexion « téléphone ou e-mail » | `POST /auth/login` `{identifier, password}` | ⚠️ la maquette prévoit un login **par OTP sans mot de passe** — voir gap G1 |
| 6 | Code de vérification (6 chiffres) | — | ❌ pas d'endpoint OTP (`request-otp` / `verify-otp`) — gap G1 |
| 7 | Création PIN + biométrie + notifs | `POST /auth/pin` `{pin}` · biométrie = local | ⚠️ push token FCM non enregistrable — gap G2 |
| 8 | Langue de l'app | local ; `GET /auth/me` → `tenant.languageSection`, `locale` | ✅ |

### G1 — Login OTP (écrans 5, 6, 9, 10, 24)
La maquette est **passwordless** : le parent saisit son téléphone, reçoit un code SMS à 6 chiffres, le tape → session.
À créer :
- `POST /auth/parent/request-otp` `{phone}` → envoie un code (réutiliser `dispatch_sms`)
- `POST /auth/parent/verify-otp` `{phone, code}` → `{token, refreshToken, user}` (même shape que login)
- Stockage `OtpCode` (hash, expiry 5 min, max 3 essais, cooldown renvoi 30 s)

Le `POST /auth/accept-invite` existant reste utilisé pour le parcours « invitation de l'école »
(écran 10 : l'école a créé le compte parent → l'OTP confirme puis `accept-invite` fixe le PIN).

### G2 — Notifications push (écran 7)
- `POST /devices/push-token` `{fcmToken, platform}` côté parent — à créer
  (l'actuel `/devices/` gère les **postes desktop licenciés**, pas les téléphones parents).

---

## 2. Famille multi-écoles (écrans 9–13, 24–25)

| # | Écran | Endpoint(s) | Statut |
|---|---|---|---|
| 9–10 | SMS d'invitation + vérification 1ère connexion | `POST /auth/accept-invite` + G1 | ⚠️ |
| 11–12 | Ajout **automatique** d'un enfant (contact déjà vérifié) | `GET /parent/children` | ⚠️ nécessite le fix multi-tenant — gap G3 |
| 13 / 25 | Vue famille « 3 enfants · 3 écoles » + pastille d'état | `GET /parent/children` | ⚠️ enrichir la réponse — gap G4 |
| 24 | « Ajouter un enfant » — tél. OTP ou **matricule + code école** | — | ❌ `POST /parent/children/link` — gap G5 |

### G3 — ⚠️ BUG STRUCTUREL : filtrage tenant casse la vue famille
`Student` hérite de `TenantScopedModel` → `request.user.children` passe par
`TenantScopedManager` qui filtre sur `get_current_tenant()` (le tenant **du parent**).
Un parent dont l'enfant est dans une **autre** école ne le verra jamais.

**Correctif requis** : dans toutes les vues `parent_portal`, requêter via
`Student.all_objects.filter(parent_user=request.user)` (la sécurité reste garantie :
on ne retourne que **ses** enfants, quel que soit le tenant).
Même correctif sur `ChildScopedView._child()`.

### G4 — Enrichir `GET /parent/children`
La vue famille affiche : prénom, classe, **école (pill colorée)**, pastille d'état
(verte = RAS, orange = alerte, rouge = absence/impayé), badge « Ajoutée ».
Réponse actuelle : `{id, name, matricule, className, gender, photoUrl}`.
À ajouter par enfant :
```json
{ "schoolName": "Collège Libermann", "schoolType": "college",
  "alertLevel": "none|warning|critical",   // absence non justifiée / impayé
  "isNew": true,                            // lié depuis < 7 j → badge "Ajoutée"
  "academicYear": "2025-2026" }
```

### G5 — `POST /parent/children/link`
```json
// par téléphone (OTP déjà vérifié via G1)  OU  matricule + code école
{ "phone": "+237655000000" }                    // ou
{ "matricule": "E-001", "schoolCode": "LBX-42" } // schoolCode = tenant.displayName ou code dédié
// → 200 { child: {...} } · 404 child_not_found · 409 already_linked
```

---

## 3. Suivi scolaire (écrans 14–18, 27–29)

| # | Écran | Endpoint(s) | Statut |
|---|---|---|---|
| 14 | Détail **primaire** : compétences ★, appréciation maîtresse | `GET /parent/children/{id}/grades` | ⚠️ pas de modèle `Competency` (étoiles) — gap G6 |
| 15 | Détail **secondaire** : courbe moyenne, notes/matière, rang | `GET /parent/children/{id}/grades` + `/dashboard` | ⚠️ ajouter `termAverages[]` pour la courbe — gap G7 |
| 16 | Détail **université** : UE, crédits LMD | — | ❌ hors périmètre actuel (modèle UE/crédits inexistant) — phase 2 |
| 17 | Bulletins tous enfants + PDF | `GET /parent/children/{id}/bulletins` (boucle par enfant) | ✅ — PDF via URL retournée |
| 18 | Agenda / emploi du temps + réunions | — | ❌ `GET /parent/children/{id}/timetable` — gap G8 |
| 27–29 | Fin d'année, nouvelle classe, **historique complet** | — | ❌ `GET /parent/children/{id}/history` — gap G9 |

### G6 — Compétences primaire
Option légère (recommandée) : champs JSON `competencies` sur le bulletin primaire
`[{label: "Lecture", stars: 5}]` + `teacherComment`. Sinon modèle dédié — à décider
avec l'équipe pédagogique.

### G7 — Courbe de moyennes
Ajouter à `/parent/children/{id}/dashboard` ou `/grades` :
```json
{ "termAverages": [{"term": "T1", "average": 10.5, "rank": 12, "classSize": 48},
                   {"term": "T2", "average": 14.2, "rank": 5,  "classSize": 48}] }
```
Les données existent (bulletins calculés) — c'est une agrégation à exposer.

### G8 — `GET /parent/children/{id}/timetable`
`TimetableSlot` existe côté enseignant → exposer en lecture seule scopé enfant :
```json
// [{day: "monday", startTime: "08:00", endTime: "10:00",
//   subject: "Maths", room: "Salle 4", teacherName: "M. Nkeng"}]
```

### G9 — `GET /parent/children/{id}/history`
```json
// [{academicYear: "2025-2026", className: "4ème A", schoolName: "Libermann",
//   average: 13.8, decision: "promoted", status: "closed" },
//  {academicYear: "2023-2024", schoolName: "Collège Joss", status: "former_school", readOnly: true}]
```
Source : `PromotionDecision` + archives — lecture seule même après changement d'école
(le `schoolName` vient du tenant **de l'époque**, pas du tenant courant).

---

## 4. Communication (écrans 19–21)

| # | Écran | Endpoint(s) | Statut |
|---|---|---|---|
| 19 | Messages — **un fil par école/service** | `GET /parent/messages/` | ⚠️ modèle trop simple — gap G10 |
| 20 | Nouveau message : enfant + motif + pièce jointe | `POST /parent/messages/` | ⚠️ champs manquants |
| 21 | Conversation + statut « Traité » | `GET /parent/messages/{id}` | ⚠️ |

### G10 — Enrichir `ParentMessage`
Actuel : `{parent, body, from_parent, read}` — pas de fil, pas d'enfant, pas de motif.
Champs à ajouter :
```python
child        = FK Student (null)           # "Enfant concerné"
motif        = CharField                   # sick | late | absence | payment | other
recipient    = CharField / FK User         # vie_scolaire | censeur | directeur…
attachment   = FileField / fileUrl         # certificat médical
status       = open | treated              # badge "Traité" de l'écran 21
```
Le regroupement « un fil par école » se fait côté client sur `(child.school, recipient)`.

---

## 5. Alertes & paiements (écrans 22–23)

| # | Écran | Endpoint(s) | Statut |
|---|---|---|---|
| 22 | Alertes (absences, échéances, paiements reçus) | `GET /parent/notifications` | ✅ |
| 23 | **Payer la scolarité** MoMo / Orange / carte | `GET /parent/children/{id}/payments` (solde, reçus) | ⚠️ lecture seule — gap G11 |

### G11 — Paiement en ligne
```json
POST /parent/children/{id}/payments/initiate
{ "amount": 120000, "method": "momo|orange|card", "phone": "+2376XX" }
// → 202 { paymentId, status: "pending", providerRef }
GET  /parent/payments/{id}/status   // pending | confirmed | failed — reçu auto à confirmation
```
À brancher sur un agrégateur (ex. CinetPay/NotchPay pour CM). Jusqu'au branchement,
l'écran peut masquer le bouton « Payer » et afficher « Payez à la caisse ».

---

## 6. Compte & sécurité (écrans 26, 30–32)

| # | Écran | Endpoint(s) | Statut |
|---|---|---|---|
| 26 | Co-parents & tuteurs (Admin / Limité / Lecture) | `GET /parent/children/{id}` → `permissions` | ⚠️ lecture OK, gestion à créer — gap G12 |
| 30 | Sécurité : appareils, tout déconnecter, journal | `GET/DELETE /devices/` · `POST /auth/logout` | ⚠️ `/devices/` = desktop licences ; journal d'activité absent — gap G13 |
| 31 | Profil, langue, préférences alertes, déconnexion | `GET/PATCH /auth/me` · `POST /auth/logout` | ⚠️ préférences de notification non persistées |
| 32 | États hors-ligne / vide / erreur | client | — |

### G12 — Délégation co-parents
Modèle `Guardian` à créer :
```python
parent     = FK User(role=PARENT)
child      = FK Student
level      = admin | limited | readonly
permissions = JSONField  # {viewGrades, viewAttendance, viewDiscipline,
                         #  viewHealth, payFees, bookAppointments, messageStaff, adminRequests}
```
Endpoints : `GET/POST /parent/children/{id}/guardians`, `PATCH/DELETE /parent/guardians/{id}`,
`POST /parent/guardians/invite` (OTP téléphone → G1).
**L'objet `permissions` est déjà renvoyé** par `GET /parent/children/{id}` (valeurs par
défaut full-access pour le parent principal) — l'app peut déjà masquer les sections
non autorisées.

### G13 — Sessions parents
- `POST /auth/logout-all` → révoque tous les refresh tokens (« Tout déconnecter »)
- Journal d'activité : léger, `lastLogin`/`lastActivity` sur User suffit en v1

---

## Récapitulatif priorisé

| Priorité | Travail | État |
|---|---|---|
| 🔴 P0 | **G3** — vues parent sur `all_objects` (multi-écoles) | ✅ **fait** |
| 🔴 P0 | **G1** — OTP login/verify | ✅ **fait** |
| 🟠 P1 | **G4** — `/parent/children` enrichi (schoolName, alertLevel, isNew) | ✅ **fait** |
| 🟠 P1 | **G5** — `POST /parent/children/link` (OTP ou matricule+code école) | ✅ **fait** |
| 🟠 P1 | **G10** — `ParentMessage` : child, motif, recipient, attachment, status | ✅ **fait** |
| 🟠 P1 | **G8** — `/timetable` (+ champs day/startTime/endTime/room sur TimetableSlot) | ✅ **fait** |
| 🟡 P2 | **G7** — `termAverages` sur dashboard · **G9** — `/history` | ✅ **fait** |
| 🟡 P2 | **G11** — paiement mobile money (stub `pending`, agrégateur à brancher) | ✅ **fait** |
| 🟡 P2 | **G12** — `Guardian` + `GET/POST /children/{id}/guardians` · **G2** — `POST/DELETE /parent/push-token` | ✅ **fait** |
| 🔵 P3 | **G6** — compétences primaire · **G13** — logout-all/journal · université LMD | ⏳ reste à faire |

### Endpoints ajoutés (v1 mobile)

```
POST /auth/parent/request-otp     {phone, purpose:"login"|"link"} → {message, resendAfter, devCode?}
POST /auth/parent/verify-otp      {phone, code, purpose}          → login: {token, refreshToken, user}
                                                                  link : {verified: true}
POST /parent/children/link        {phone} (OTP link consommé) ou {matricule, schoolCode}
GET  /parent/children/{id}/timetable     → [{day, startTime, endTime, subject, room, teacherName}]
GET  /parent/children/{id}/history       → [{academicYear, className, schoolName, decision, status}]
GET  /parent/children/{id}/guardians     + POST (phone, level, permissions?)
POST /parent/children/{id}/payments/initiate {amount, method, phone} → 202 {paymentId, status}
GET  /parent/payments/{id}/status
POST/DELETE /parent/push-token    {token, platform}
```

Et enrichissements : `GET /parent/children` → `schoolName`, `schoolType`,
`academicYear`, `alertLevel`, `isNew` · `GET /parent/children/{id}` → `permissions`
**effectives** (Guardian) + bloc `school` (devise, timezone, langue de l'école) ·
`ParentMessage` → `child`, `recipient`, `motif`, `attachmentUrl`, `status` ·
dashboard → `termAverages` (moyenne + rang + effectif par période).

## Notes techniques transverses

- **Isolation** : les endpoints parent ne filtrent **pas** par tenant — le périmètre de
  sécurité est `parent_user == request.user` (un parent voit ses enfants même dans
  d'autres écoles). Utiliser `all_objects` + filtre explicite.
- **Multi-devises/timezone** : ne jamais convertir — renvoyer `schoolName` + les montants
  dans la devise du tenant de l'enfant (`GET /auth/me` + fiche enfant → `tenant.currency`).
- **Écran « Fiche établissement » (v5-13)** : exposer dans `GET /parent/children/{id}`
  → `school: {name, country, currency, timezoneName, locale, languageSection,
  gradeScale: "/20"|"A-F", periodSystem: "trimestres|semestres|terms"}`.
- **Bulletins PDF** : les URLs renvoyées exigent le header Authorization — utiliser un
  viewer in-app ou des URLs signées courtes si besoin hors app.
