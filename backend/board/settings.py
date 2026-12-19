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
                  "DEFAULT_THROTTLE_RATES": {"join_auth": "60/hour", "join_invite": "20/hour"}}


CSRF_TRUSTED_ORIGINS = [origin for origin in os.getenv("JOIN_HTTPS_ORIGINS", "").split(",") if origin]

PASSWORD_RESET_TIMEOUT = 3600
JOIN_PUBLIC_URL = os.getenv("JOIN_PUBLIC_URL", "http://localhost:4200/join" if DEBUG else "https://leonlammerich.com/join").rstrip("/")
DEFAULT_FROM_EMAIL = os.getenv("JOIN_FROM_EMAIL", "noreply@leonlammerich.com")
JOIN_REPLY_TO = os.getenv("JOIN_REPLY_TO", "kontakt@leonlammerich.com")
JOIN_CONTROLLER = "Leon Lammerich"
JOIN_PRIVACY_URL = "https://leonlammerich.com/datenschutz"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend" if DEBUG else "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = os.getenv("JOIN_SMTP_HOST", "localhost")
EMAIL_PORT = int(os.getenv("JOIN_SMTP_PORT", "587"))
EMAIL_USE_TLS = True
EMAIL_HOST_USER = os.getenv("JOIN_SMTP_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("JOIN_SMTP_PASSWORD", "")
EMAIL_TIMEOUT = 10
