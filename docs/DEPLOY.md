# Déploiement sur PythonAnywhere

## Prérequis

- Compte PythonAnywhere (gratuit ou payant)
- Repo `soma-backend` poussé sur GitHub

## Limites du plan gratuit à connaître

| Contrainte | Impact | Solution intégrée |
|---|---|---|
| MySQL uniquement (Postgres = payant) | DB | `DATABASE_URL=mysql://...` + `pymysql` géré dans `prod.py` |
| Pas de Redis / workers Celery | SMS/emails async | `CELERY_TASK_ALWAYS_EAGER=True` (déjà dans `prod.py`) → envoi en ligne |
| HTTPS fourni par PA | sécurité | `SECURE_SSL_REDIRECT` actif |
| WeasyPrint système | PDF | Linux → fonctionne ; si 503 `pdf_unavailable`, voir §7 |

## 1. Cloner le projet

```bash
# Console Bash PA
git clone https://github.com/Soma-ERP/soma-backend.git ~/soma-backend
cd ~/soma-backend
```

## 2. Virtualenv + dépendances

```bash
mkvirtualenv --python=/usr/bin/python3.12 soma
pip install -r requirements.txt
pip install pymysql          # si MySQL
```

## 3. Variables d'environnement (`~/soma-backend/.env`)

```ini
DJANGO_SETTINGS_MODULE=config.settings.prod
SECRET_KEY=<clé-longue-aléatoire>        # python -c "import secrets;print(secrets.token_urlsafe(50))"
DEBUG=False
ALLOWED_HOSTS=<vous>.pythonanywhere.com
DATABASE_URL=mysql://<user>:<pwd>@<user>.mysql.pythonanywhere-services.com/<user>$soma
CORS_ALLOWED_ORIGINS=https://votre-frontend.app
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
SMS_PROVIDER=console                      # orange/mtn quand credentials prêts
```

## 4. Base de données

```bash
# Onglet Databases → créer MySQL "soma"
python manage.py migrate
python manage.py createsuperuser --email admin@soma.education
python manage.py collectstatic
```

## 5. Configuration Web

- **Onglet Web** → Add a new web app → Manual configuration → Python 3.12
- **WSGI file** : remplacer tout le contenu par `deploy/pythonanywhere_wsgi.py`
  (adapter `HOME` et `VENV`)
- **Static files** : URL `/static/` → directory `~/soma-backend/staticfiles`
- **Virtualenv** : `/home/<vous>/.virtualenvs/soma`
- Reload → `https://<vous>.pythonanywhere.com/api/docs/`

## 6. Vérification rapide

```bash
curl https://<vous>.pythonanywhere.com/api/schema/ | head
curl -X POST https://<vous>.pythonanywhere.com/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"identifier":"admin@soma.education","password":"..."}'
```

## 7. Points de vigilance

- **Celery eager** : les SMS partent de façon synchrone (console/log) — OK en free.
  En payant : Redis externe (Upstash) + `CELERY_TASK_ALWAYS_EAGER=False` + always-on task `celery -A config worker`.
- **WeasyPrint** : `pip install weasyprint` sur PA installe les deps Python ; si
  `/students/{id}/card` renvoie 503 `pdf_unavailable`, les libs système manquent —
  le reste de l'API fonctionne.
- **Uploads `media/`** : mapper URL `/media/` → `~/soma-backend/media` dans Web.
- **Plan Postgres** (payant) : `DATABASE_URL=postgres://...` — `psycopg` déjà dans requirements.
- **Logs** : `logs/soma.log` + console d'erreurs de l'onglet Web.

## 8. Tâches planifiées (rappels abonnement + sync)

La tâche quotidienne envoie **deux** types de rappels (email + SMS,
FR/EN/bilingue) : échéance d'abonnement (J-30/14/7/3/1) **et** alertes
« poste non synchronisé » (seuils 5/10/15/20 j, quotidien en zone
critique — protection contre la perte de données locales) :

```bash
python manage.py send_subscription_reminders
```

Sur PythonAnywhere → onglet **Tasks** → « Create a new scheduled task » :

- **Time** : `08:00` UTC (chaque jour)
- **Command** :

```bash
/home/<vous>/.virtualenvs/soma/bin/python /home/<vous>/soma-backend/manage.py send_subscription_reminders
```

Environnement : la commande hérite de `.env` via `manage.py` — rien d'autre à
faire. Vérifier le résultat dans le log de la tâche (bouton « Task log »).

> Free tier PythonAnywhere : les scheduled tasks **ne sont pas disponibles**.
> Alternative : `always-on task` payante, ou déclencheur externe
> (GitHub Actions / cron-job.org) qui appelle un endpoint super-admin, ou
> lancer la commande manuellement chaque semaine depuis la console Bash.
