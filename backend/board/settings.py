import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEBUG = os.getenv("JOIN_LOCAL") == "1"
SECRET_KEY = os.getenv("JOIN_SECRET_KEY") or ("development-only" if DEBUG else "")
ALLOWED_HOSTS = os.getenv("JOIN_HOSTS", "localhost,127.0.0.1").split(",")
ROOT_URLCONF = "board.urls"
INSTALLED_APPS = ["django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions", "rest_framework", "board"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
]
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3",
                         "NAME": os.getenv("JOIN_DATABASE", BASE_DIR / "join.sqlite3"),
                         "OPTIONS": {"transaction_mode": "IMMEDIATE", "timeout": 10}}}
SESSION_COOKIE_NAME = "join_session"
CSRF_COOKIE_NAME = "join_csrf"
SESSION_COOKIE_PATH = "/api/join/"
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG
TIME_ZONE = "Europe/Berlin"
USE_TZ = True
if os.getenv("JOIN_CACHE"):
    # CGI starts a new process per request. Share throttle counters across processes.
    CACHES = {"default": {
        "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
        "LOCATION": os.environ["JOIN_CACHE"],
    }}
REST_FRAMEWORK = {"DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
                  "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
                  "DEFAULT_THROTTLE_RATES": {"join_auth": "60/hour"}}


CSRF_TRUSTED_ORIGINS = [origin for origin in os.getenv("JOIN_HTTPS_ORIGINS", "").split(",") if origin]
