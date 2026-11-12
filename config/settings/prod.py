from .base import *  # noqa: F401,F403
from .base import env  # noqa: E402 — explicite pour le linter

# MySQL via PyMySQL quand DATABASE_URL=mysql:// (PythonAnywhere offre MySQL)
if env("DATABASE_URL", default="").startswith("mysql"):
    import pymysql

    pymysql.install_as_MySQLdb()

DEBUG = False

# Garde-fou : refuser de démarrer en prod avec la clé de développement.
if SECRET_KEY == "django-insecure-dev-only-change-me":  # noqa: F405
    from django.core.exceptions import ImproperlyConfigured

    raise ImproperlyConfigured(
        "SECRET_KEY de développement en production — définir une vraie clé dans .env."
    )

# PythonAnywhere : pas de worker Celery possible en compte gratuit —
# les tâches (SMS, emails) tournent en ligne. Mettre False + broker externe
# (Upstash/Redis Cloud) sur un plan payant avec always-on task.
CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_TASK_ALWAYS_EAGER", default=True)

SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
