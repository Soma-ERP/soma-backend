# Fichier WSGI PythonAnywhere — à coller dans
# Web → Code → WSGI configuration file (/var/www/<user>_pythonanywhere_com_wsgi.py)
#
# Adapter : HOME = /home/<votre-user>, projet dans ~/soma-backend, venv dans ~/.venv

import os
import sys

# --- À PERSONNALISER ---
HOME = "/home/VOTRE_USER"
PROJECT = os.path.join(HOME, "soma-backend")
VENV = os.path.join(HOME, ".venv")
# ------------------------

path = PROJECT
if path not in sys.path:
    sys.path.insert(0, path)

# Active le virtualenv
activate = os.path.join(VENV, "bin", "activate_this.py")
with open(activate) as f:
    exec(f.read(), {"__file__": activate})

os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings.prod"

# MySQL via PyMySQL (si DATABASE_URL=mysql://...) — rien à compiler
try:
    import pymysql
    pymysql.install_as_MySQLdb()
except ImportError:
    pass

from django.core.wsgi import get_wsgi_application

application = get_wsgi_application()
