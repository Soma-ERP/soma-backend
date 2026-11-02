from .base import *  # noqa: F401,F403

DEBUG = True
CORS_ALLOW_ALL_ORIGINS = True

# sqlite fallback is already the default in base.py when DATABASE_URL is unset.
# Run `docker compose up -d db redis` and set DATABASE_URL in .env to use Postgres.

# Dev : pas de broker Redis requis — les tâches Celery (SMS, emails) tournent
# en ligne. Désactiver quand `docker compose up -d redis` tourne.
CELERY_TASK_ALWAYS_EAGER = True
