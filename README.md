# SOMA — Backend

> API REST + base de données de l'ERP scolaire SOMA (Django + DRF).

Serveur unique consommé par l'app desktop `soma-education` (Angular) et
l'application mobile `soma-parents-mobile`.

**Contrat API** : [`soma-education/docs/API-ENDPOINTS.md`](https://github.com/Soma-ERP/soma-education/blob/main/docs/API-ENDPOINTS.md)

## Stack

| Brique | Outil |
|---|---|
| API | Django 5.x + Django REST Framework |
| Auth | JWT (`djangorestframework-simplejwt`) + refresh + blacklist |
| DB | PostgreSQL (sqlite possible en dev) |
| Tâches async | Celery + Redis (SMS, emails, PDF) |
| PDF | WeasyPrint |
| Doc API | drf-spectacular → Swagger UI sur `/api/docs/` |
| Tests | pytest + pytest-django + factory-boy |
| Lint | ruff |

## Architecture

```
config/          # settings split (base/dev/prod/test), urls, celery, wsgi/asgi
apps/
├── core/        # tenant scoping (contextvar + manager auto-filtrant),
│                # pagination {data,meta}, erreurs {message,code,fieldErrors},
│                # permissions RBAC par rôle, dashboard stats
├── accounts/    # User (17 rôles), Invite, Device, PasswordResetToken
├── tenants/     # Tenant, TenantModule, abonnements, onboarding, catalogue modules
├── academics/   # AcademicYear, Cycle, Classroom, Subject
└── messaging/   # passerelle SMS abstraite + journal SmsMessage
tests/           # pytest — contrat API + isolation tenant + règles métier
```

**Multi-tenancy** : schéma partagé. Tout modèle métier hérite de
`TenantScopedModel` (FK `tenant` + manager qui filtre automatiquement sur le
tenant du JWT via un contextvar). `SUPER_ADMIN_SOMA` (sans tenant) voit tout.
Règle : ne jamais utiliser `all_objects` dans du code métier — réservé aux ops
plateforme et aux tests.

## Démarrage

```bash
# 1. Environnement
python -m venv .venv
.venv\Scripts\activate            # Windows
pip install -r requirements-dev.txt
copy .env.example .env            # éditer SECRET_KEY

# 2. Base de données — option A : sqlite (défaut, rien à faire)
#    option B : Postgres via Docker
docker compose up -d db redis     # puis décommenter DATABASE_URL dans .env

# 3. Migrations + superuser
python manage.py migrate
python manage.py createsuperuser --email admin@soma.education

# 4. Serveur
python manage.py runserver        # API : http://localhost:8000/api/v1/
```

Doc interactive : `http://localhost:8000/api/docs/` (Swagger UI).
**Doc complète pour l'équipe frontend : [`docs/API.md`](docs/API.md)** —
tous les endpoints, payloads, rôles, codes d'erreur, shapes camelCase.
Logs : `logs/soma.log` + `logs/errors.log` (rotatifs, 10 Mo × 5).

## Endpoints implémentés

| Endpoint | Description |
|---|---|
| `POST /api/v1/auth/login` | `{identifier, password}` → `{token, refreshToken, user, mustChangePassword}` |
| `POST /api/v1/auth/refresh` | `{refreshToken}` → `{token, refreshToken}` |
| `POST /api/v1/auth/logout` | Blackliste le refresh token |
| `GET /api/v1/auth/me` | Profil + rôle + tenant |
| `POST /api/v1/auth/change-password` | Changement (obligatoire au 1er login) |
| `POST /api/v1/auth/accept-invite` | `{inviteToken, newPassword}` |
| `POST /api/v1/auth/password-reset` | `{identifier, channel: email\|sms}` |
| `POST /api/v1/auth/password-reset/confirm` | `{token\|otp, newPassword}` |
| `PUT /api/v1/auth/pin` | `{pin, currentPassword}` — définit le PIN de déverrouillage |
| `POST /api/v1/auth/unlock` | `{refreshToken, pin}` → `{token, refreshToken}` |
| `POST/GET /api/v1/tenants` | Provisioning (SUPER_ADMIN_SOMA) |
| `GET/PATCH /api/v1/tenants/{id}` | Profil établissement |
| `PATCH /api/v1/tenants/{id}/profile` | Personnalisation (ADMIN_ETABLISSEMENT) |
| `GET/POST /api/v1/tenants/{id}/users` | Comptes de l'établissement → invite |
| `GET/PUT/DELETE /api/v1/tenant/modules` | Modules actifs (activation sans perte d'historique) |
| `GET /api/v1/modules` | Catalogue modules par type d'établissement + plan |
| `GET /api/v1/onboarding/status` | Étapes validées + étape courante du wizard |
| `PATCH /api/v1/onboarding/profile` | Identité, logo, contacts, locale, devise, fuseau |
| `PATCH /api/v1/onboarding/structure` | Cycles, classes, matières, filières selon le type |
| `POST /api/v1/onboarding/complete` | Valide l'onboarding → dashboard opérationnel |
| `GET/POST /api/v1/academic-years` | Années académiques |
| `GET /api/v1/academic-years/current` | Année courante |
| `POST /api/v1/academic-years/{id}/close` | Clôture (verrouille notes/décisions) |
| `GET /api/v1/dashboard/stats` | Agrégats du tableau de bord |
| `POST/DELETE /api/v1/devices` | Postes desktop (max 3/utilisateur) |

**Règle métier clé** : `POST /tenants/{id}/users` refuse un rôle si son module
n'est pas actif (`module_inactive`) — il faut d'abord activer le service dans
`PUT /tenant/modules/{module}` (ex. module `health` → rôle `INFIRMIERE`).

**PIN de déverrouillage** : les postes partagés se verrouillent après N minutes
d'inactivité (`tenant.idle_lock_minutes`, défaut 10). `PUT /auth/pin` exige le
mot de passe (une session déverrouillée seule ne suffit pas à créer le PIN) ;
`POST /auth/unlock` exige le refresh du poste **et** le PIN — le PIN seul ne
crée jamais de session. 5 échecs → verrouillage 15 min.

## Tests & qualité

```bash
pytest                    # tests (contrat + isolation tenant)
ruff check .              # lint
ruff format .             # format
python manage.py check    # checks Django
```

## Roadmap (suivant la checklist du contrat)

- [x] Projet API + auth JWT + rôles + PIN de déverrouillage
- [x] SaaS : `/tenants` + invites email/SMS + `change-password` + `password-reset`
- [x] `/modules` + `/tenant/modules` + règle module-actif→rôle-créable
- [x] `/onboarding/*` (status, profile, structure, complete)
- [x] `/academic-years` (list, current, create, close) + `/dashboard/stats`
- [x] `/devices` + révocation, `/installers/latest`, `/license/status` (jeton signé)
- [x] CRUD `/teachers` + `/students` + documents PDF
- [x] `/attendance/roll-calls` + justification absences
- [x] `/discipline/sanctions` + `/finance/payments` + reçus + impayés + relances
- [x] `/health/*`, `/notifications/*`, `/library/*`
- [x] `/bulletins/*` + `/evaluations` (validation censeur)
- [x] `/teachers/me/*` (espace enseignant : épreuves, notes, publication)
- [x] `/parent/*` (endpoints scopés childId)
- [x] `/messaging/sms` + batch (passerelle abstraite console/Orange/MTN)
- [x] `/sync/push` (idempotent) + `/sync/pull` (delta) + `/sync/number-ranges`
- [x] `/tenants/{id}/export` + `/activation-file` + `/tenant/type` + `/subject-coefficients`
- [ ] `/academic-years/{id}/promote` (règles de passage validées par l'admin)
- [ ] Passerelles SMS réelles Orange/MTN (implémentations à brancher)
- [ ] Webhooks de livraison SMS → statut `delivered`
- [ ] Sentry + observabilité avancée

## Licence

Propriétaire — © SOMA ERP.
