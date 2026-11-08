#!/usr/bin/env bash
# Entrypoint Dokploy/Docker — exécuté automatiquement à chaque démarrage :
#   1. attend la base de données
#   2. applique les migrations
#   3. collecte les fichiers statiques
#   4. crée/met à jour le super administrateur
#   5. peuple la base avec les données de démo (SEED_DEMO=true)
#   6. lance gunicorn
set -euo pipefail

echo "[entrypoint] attente de la base de données…"
until python -c "
import django, os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.prod')
django.setup()
try:
    from django.db import connection
    connection.ensure_connection()
except Exception as exc:
    print(f'[entrypoint] DB indisponible : {exc!r}')
    raise
"; do
  sleep 5
done
echo "[entrypoint] base de données joignable."

echo "[entrypoint] migrations…"
python manage.py migrate --noinput

echo "[entrypoint] collectstatic…"
python manage.py collectstatic --noinput

echo "[entrypoint] super administrateur…"
python manage.py shell <<'PY'
import os
from apps.accounts.models import User

email = os.environ.get("DJANGO_SUPERUSER_EMAIL", "admin@soma.com")
password = os.environ.get("DJANGO_SUPERUSER_PASSWORD", "admin")
user, created = User.objects.get_or_create(
    email=email,
    defaults={"role": "SUPER_ADMIN_SOMA", "first_name": "Super", "last_name": "Admin"},
)
user.is_staff = True
user.is_superuser = True
user.role = "SUPER_ADMIN_SOMA"
user.set_password(password)
user.save()
print(f"[entrypoint] superuser {email} {'créé' if created else 'mis à jour'}.")
PY

if [ "${SEED_DEMO:-true}" = "true" ]; then
  echo "[entrypoint] peuplement des données de démo…"
  python manage.py seed_demo || echo "[entrypoint] seed_demo ignoré (erreur non bloquante)"
  python manage.py seed_demo_multi || echo "[entrypoint] seed_demo_multi ignoré (erreur non bloquante)"
  python manage.py seed_demo_business || echo "[entrypoint] seed_demo_business ignoré (erreur non bloquante)"
fi

echo "[entrypoint] démarrage gunicorn sur :${PORT:-8000}…"
exec gunicorn config.wsgi:application \
  --bind "0.0.0.0:${PORT:-8000}" \
  --workers "${WEB_CONCURRENCY:-3}" \
  --timeout 120 \
  --access-logfile - --error-logfile -
