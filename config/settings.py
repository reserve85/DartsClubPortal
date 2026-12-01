"""
Django settings for the DartsClubPortal (club portal; grown out of DartsPenaltySystem).

Environment-driven configuration via a small, dependency-free helper (H2).
"""

import logging
import os
import sys
from pathlib import Path

from django.core.serializers.json import DjangoJSONEncoder

BASE_DIR = Path(__file__).resolve().parent.parent


def env(key: str, default: str | None = None) -> str | None:
    """Read an environment variable with an optional default."""
    return os.environ.get(key, default)


# Names of the old EloRankingSystem container keep working, so its
# environment can be copied over 1:1. The portal name always wins.
LEGACY_ELO_ENV = {
    "ELO_DEFAULT_ELO": "DEFAULT_ELO",
    "ELO_K_FACTOR": "K_FACTOR",
    "ELO_INACTIVITY_MONTHS": "INACTIVITY_MONTHS",
    "ELO_HIGH_FINISH_MIN": "HIGH_FINISH_MIN",
    "ELO_HIGH_FINISH_MAX": "HIGH_FINISH_MAX",
    "ELO_LOW_DARTS_MIN": "LOW_DARTS_MIN",
    "ELO_LOW_DARTS_MAX": "LOW_DARTS_MAX",
    "ELO_BEST_OF_LEGS": "BEST_OF_LEGS",
    "ELO_LEGACY_JWT_SECRET": "JWT_SECRET",
    "ELO_LEGACY_QR_LOGIN": "LEGACY_QR_LOGIN_ENABLED",
    "PUBLIC_SITE_URL": "APP_BASE_URL",
    "SITE_NAME": "CLUB_NAME",
    "DJANGO_TIME_ZONE": "TIMEZONE",
    "DJANGO_LOG_LEVEL": "LOG_LEVEL",
    "DJANGO_DEBUG": "APP_DEBUG",
    "DJANGO_SESSION_COOKIE_SECURE": "COOKIE_SECURE",
}
for _new, _old in LEGACY_ELO_ENV.items():
    if not os.environ.get(_new) and os.environ.get(_old):
        _value = os.environ[_old]
        os.environ[_new] = _value.upper() if _new == "DJANGO_LOG_LEVEL" else _value


def env_list(key: str, default: str = "") -> list[str]:
    """Read a comma-separated environment variable into a list."""
    raw = env(key, default) or ""
    return [item.strip() for item in raw.split(",") if item.strip()]


# ---------------------------------------------------------------------------
# Security
# ---------------------------------------------------------------------------
DEBUG = (env("DJANGO_DEBUG", "False") or "False").lower() in ("1", "true", "yes")

SECRET_KEY = env("DJANGO_SECRET_KEY") or ("django-insecure-dev-only-key-do-not-use-in-production")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

CSRF_TRUSTED_ORIGINS = [
    origin.rstrip("/")
    for origin in env_list("DJANGO_CSRF_TRUSTED_ORIGINS")
    if origin.startswith(("http://", "https://"))
]


def env_bool(key: str, default: str = "False") -> bool:
    """Read a boolean environment variable."""
    return (env(key, default) or "False").lower() in ("1", "true", "yes")


def env_int(key: str, default: int = 0) -> int:
    """Read an integer environment variable (falls back to ``default``)."""
    try:
        return int(env(key, str(default)) or default)
    except ValueError:
        return default


# ---------------------------------------------------------------------------
# E-mail (SMTP completely env-driven — never commit credentials)
# ---------------------------------------------------------------------------
# Tests use the in-memory backend so ``django.core.mail.outbox`` can assert
# on outgoing messages without a real SMTP connection.
TESTING = (
    "test" in sys.argv or "pytest" in sys.modules or Path(sys.argv[0]).name.startswith("pytest")
)

EMAIL_BACKEND = env("EMAIL_BACKEND") or (
    "django.core.mail.backends.locmem.EmailBackend"
    if TESTING
    else "django.core.mail.backends.smtp.EmailBackend"
)
EMAIL_HOST = env("EMAIL_HOST", "")
EMAIL_PORT = env_int("EMAIL_PORT", 587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", "True")
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", "False")
EMAIL_TIMEOUT = env_int("EMAIL_TIMEOUT", 10)

# Sender of all system e-mails; SUPPORT_EMAIL receives support/admin requests.
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL") or "webmaster@localhost"
SUPPORT_EMAIL = env("SUPPORT_EMAIL") or DEFAULT_FROM_EMAIL
SERVER_EMAIL = env("SERVER_EMAIL") or SUPPORT_EMAIL

# Public base URL for absolute links inside e-mails (no request available in
# background code paths); empty -> relative links (logged by NotificationService).
PUBLIC_SITE_URL = (env("PUBLIC_SITE_URL") or "").rstrip("/")

# The image build (Dockerfile: collectstatic + compilemessages) runs WITHOUT the
# runtime environment — .env / compose `environment:` only exists at container
# start. Never warn there (no mail is sent during a build); every real command
# (migrate, bootstrap, check, gunicorn) still reports a missing SMTP host.
_BUILD_ONLY_COMMANDS = {"collectstatic", "compilemessages", "makemessages"}
if (
    "smtp" in EMAIL_BACKEND.lower()
    and not EMAIL_HOST
    and not TESTING
    and not _BUILD_ONLY_COMMANDS.intersection(sys.argv)
):
    logging.getLogger(__name__).warning(
        "EMAIL_BACKEND is SMTP but EMAIL_HOST is not configured — "
        "outgoing e-mails will fail. Set EMAIL_HOST (see .env.example)."
    )

# ---------------------------------------------------------------------------
# Notifications (central NotificationService)
# ---------------------------------------------------------------------------
# Deliver e-mails in a background thread so SMTP latency (connect + send per
# recipient, EMAIL_TIMEOUT each) never blocks the web worker — the container
# runs exactly ONE gunicorn worker (entrypoint.sh), so a group penalty with
# N recipients would otherwise freeze the whole site. Tests force synchronous
# sending so ``django.core.mail.outbox`` assertions stay reliable.
ASYNC_NOTIFICATIONS = (not TESTING) and env_bool("NOTIFICATIONS_ASYNC", "True")
# django-notifications: extra keyword arguments (e.g. the link of a message)
# are stored in Notification.data.
DJANGO_NOTIFICATIONS_CONFIG = {"USE_JSONFIELD": True}

# ---------------------------------------------------------------------------
# Outbox + digest (penalties are collected, never mailed one row at a time)
# ---------------------------------------------------------------------------
# NEW penalties are queued in NotificationOutbox and mailed as ONE message per
# player. "Quick" mode waits this many seconds first, so five entries made in
# a row arrive as a single e-mail. Tests use 0 so the historic contract
# ("assign a penalty -> one e-mail") stays synchronously assertable.
NOTIFICATION_COALESCE_SECONDS = 0 if TESTING else env_int("NOTIFICATION_COALESCE_SECONDS", 90)

# In-process flusher thread (30 s tick) that delivers due outbox rows — the
# container therefore works WITHOUT any cron. Set to False when an external
# scheduler runs ``manage.py flush_notification_outbox`` instead.
NOTIFICATION_SCHEDULER = (not TESTING) and env_bool("NOTIFICATIONS_SCHEDULER", "True")
NOTIFICATION_SCHEDULER_INTERVAL = env_int("NOTIFICATIONS_SCHEDULER_INTERVAL", 30)

# nuLiga import of the matchdays (see app.matchdays.nuliga).
NULIGA_SYNC = env_bool("NULIGA_SYNC", "True")  # daily import on/off ("sync now" always works)
NULIGA_SYNC_TIME = env("NULIGA_SYNC_TIME", "06:00")  # daily from this time (HH:MM)
NULIGA_RETRY_MINUTES = env_int("NULIGA_RETRY_MINUTES", 60)  # after a failure: try again in ...
NULIGA_MAX_RETRIES = env_int("NULIGA_MAX_RETRIES", 24)  # ... this often, then tell the admin
# Darthelfer (live scoring, see app.matchdays.darthelfer): link the matchdays
# daily (with the nuLiga import) and follow running ones every N minutes.
DARTHELFER_SYNC = env_bool("DARTHELFER_SYNC", "True")
DARTHELFER_LIVE_MINUTES = env_int("DARTHELFER_LIVE_MINUTES", 2)
# Live ticker: the browser follows the boards on Darthelfer's websocket (False = polling only).
DARTHELFER_SOCKET = env_bool("DARTHELFER_SOCKET", "True")
# Calendar subscription: reminders before the start in minutes ("" = none).
CALENDAR_REMINDERS = env("CALENDAR_REMINDERS", "240,90")

# Optional quiet window "22:00-07:00" (local time, may wrap midnight). A QUICK
# mode message that becomes due inside it is delayed until the window ends;
# the daily digest is unaffected (its time is chosen by the user anyway).
NOTIFICATION_QUIET_HOURS = env("NOTIFICATION_QUIET_HOURS", "")
# Daily summaries (penalties, Elo matches) go out at this time - for everybody.
NOTIFICATION_DIGEST_TIME = env("NOTIFICATION_DIGEST_TIME", "08:00")

# ---------------------------------------------------------------------------
# Invitations (admin-sent account invitations, see app.accounts.services)
# ---------------------------------------------------------------------------
# Days until an invitation link expires; the admin can always Resend (new
# token + fresh timer). Documented in .env.example / README.
INVITE_EXPIRE_DAYS = env_int("INVITE_EXPIRE_DAYS", 14)

# ---------------------------------------------------------------------------
# Logging — console output for the project's own loggers (container-friendly).
# ``app.*`` (notifications, accounts adapter, …) logs INFO+ to stdout;
# Django's built-in loggers keep their defaults (disable_existing_loggers off).
# ---------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "app": {"format": "{asctime} {levelname} {name} {message}", "style": "{"},
    },
    "handlers": {
        "app_console": {"class": "logging.StreamHandler", "formatter": "app"},
    },
    "loggers": {
        "app": {
            "handlers": ["app_console"],
            "level": env("DJANGO_LOG_LEVEL", "INFO"),
            # Keep propagating: test capture (caplog) and any root handler
            # still see the records; production has no root handlers, so the
            # messages appear exactly once.
            "propagate": True,
        },
    },
}


# ---------------------------------------------------------------------------
# Security hardening (Phase 9) — enable when served behind HTTPS
# ---------------------------------------------------------------------------
# Redirects HTTP -> HTTPS and switches session/CSRF cookies to secure.
SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT")
# Cookies can also be forced secure independently of the redirect (e.g. TLS
# terminated at the proxy while the app itself keeps serving HTTP internally).
SESSION_COOKIE_SECURE = env_bool(
    "DJANGO_SESSION_COOKIE_SECURE", "True" if SECURE_SSL_REDIRECT else "False"
)
CSRF_COOKIE_SECURE = env_bool(
    "DJANGO_CSRF_COOKIE_SECURE", "True" if SECURE_SSL_REDIRECT else "False"
)

# HSTS: 0 disables; set e.g. 31536000 once HTTPS is stable for the domain.
SECURE_HSTS_SECONDS = env_int("DJANGO_SECURE_HSTS_SECONDS", 0)
SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_SECONDS > 0
SECURE_HSTS_PRELOAD = SECURE_HSTS_SECONDS > 0

# Always-on hardening (Django defaults stated explicitly for review).
SESSION_COOKIE_HTTPONLY = True
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"

# Reverse proxy: trust X-Forwarded-Proto when TLS is terminated in front of the
# app (Synology DSM, nginx, …) so request.is_secure() and the CSRF origin check
# see the original https:// scheme instead of the container's plain HTTP.
# Enable ONLY when the proxy always sets (or strips) the header — over direct
# plain HTTP a client could otherwise spoof it. Default: off.
SECURE_PROXY_SSL_HEADER = (
    ("HTTP_X_FORWARDED_PROTO", "https") if env_bool("DJANGO_SECURE_PROXY_SSL_HEADER") else None
)

# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Widget templates are overridable (app/templates/django/forms/widgets).
    "django.forms",
]

THIRD_PARTY_APPS = [
    "allauth",
    "allauth.account",
    # django-notifications-hq: in-app notifications (admin bell). Its app
    # label "notifications" is claimed by the package, so the model-less
    # local app "app.notifications" uses the label "app_notifications".
    "notifications",
]

LOCAL_APPS = [
    "app.core",
    "app.accounts",
    "app.teams",
    "app.players",
    "app.matchdays",
    "app.penalties",
    "app.dashboard",
    "app.notifications",
    "app.elo",
    "app.backup",
    "inertia",
    "django_vite",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

AUTH_USER_MODEL = "accounts.User"

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    # django-allauth: e-mail based login (ACCOUNT_LOGIN_METHODS)
    "allauth.account.auth_backends.AuthenticationBackend",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # WhiteNoise right after SecurityMiddleware so static files bypass app middleware
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    # LocaleMiddleware after Session, before CommonMiddleware (per Django docs)
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # UserLanguageMiddleware: after AuthenticationMiddleware (request.user) and
    # after LocaleMiddleware (detect explicit session/cookie override)
    "app.core.middleware.UserLanguageMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    # ApprovalGateMiddleware: after Messages (flash on rejected sessions) —
    # logs out authenticated users whose approval_status is not "approved".
    "app.accounts.middleware.ApprovalGateMiddleware",
    # Per-user module access (Elo / Penalty) - 403 for foreign modules.
    "app.core.access.ModuleAccessMiddleware",
    # Inertia: React + Mantine pages; shared props (user, menu, rights, i18n).
    "app.core.inertia_utils.InertiaJsonFormMiddleware",
    "inertia.middleware.InertiaMiddleware",
    "app.core.inertia_share.InertiaShareMiddleware",
    "app.core.inertia_share.InertiaFallbackMiddleware",
    "app.accounts.entrance.InertiaEntranceMiddleware",
    # django-allauth (requires sessions + auth; see allauth docs)
    "allauth.account.middleware.AccountMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "app" / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.i18n",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "app.core.context_processors.site_context",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# ---------------------------------------------------------------------------
# Database (SQLite; relative SQLITE_PATH values resolve against BASE_DIR)
# ---------------------------------------------------------------------------
SQLITE_PATH = Path(env("SQLITE_PATH", "data/db.sqlite3"))
if not SQLITE_PATH.is_absolute():
    SQLITE_PATH = BASE_DIR / SQLITE_PATH
SQLITE_PATH.parent.mkdir(parents=True, exist_ok=True)

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": SQLITE_PATH,
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Password validation
# ---------------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

# ---------------------------------------------------------------------------
# Internationalization
# ---------------------------------------------------------------------------
LANGUAGES = [
    ("de", "Deutsch"),
    ("en", "English"),
]
LANGUAGE_CODE = env("DJANGO_LANGUAGE_CODE", "de")
TIME_ZONE = env("DJANGO_TIME_ZONE", "Europe/Berlin")
USE_I18N = True
USE_TZ = True
LOCALE_PATHS = [BASE_DIR / "locale"]

# ---------------------------------------------------------------------------
# Static files (WhiteNoise via MIDDLEWARE + STORAGES)
# ---------------------------------------------------------------------------
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "app" / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
# Uploaded pictures (player avatars) live on the data volume next to the DB.
MEDIA_ROOT = Path(env("MEDIA_ROOT", "") or (SQLITE_PATH.parent / "media"))
# Safety copies taken automatically before a backup is restored (last 5 kept).
BACKUP_DIR = Path(env("BACKUP_DIR", "") or (SQLITE_PATH.parent / "backups"))

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

# ---------------------------------------------------------------------------
# Authentication (django-allauth for signup/login/logout/password flows)
# ---------------------------------------------------------------------------
LOGIN_URL = "account_login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "account_login"

# Our custom User has no username column — login is e-mail only.
ACCOUNT_USER_MODEL_USERNAME_FIELD = None
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_UNIQUE_EMAIL = True
# Settings -> "Change e-mail": the new address replaces the old one once confirmed.
ACCOUNT_CHANGE_EMAIL = True
ACCOUNT_EMAIL_CONFIRMATION_AUTHENTICATED_REDIRECT_URL = "/accounts/settings/"
ACCOUNT_EMAIL_VERIFICATION = env("ACCOUNT_EMAIL_VERIFICATION", "mandatory")
ACCOUNT_PASSWORD_INPUT_RENDER_VALUE = False
# POST-only logout (the navbar already submits a form).
ACCOUNT_LOGOUT_ON_GET = False
# Gate: never log in a user whose approval_status is pending/rejected.
ACCOUNT_FORMS = {
    "login": "app.accounts.forms.ApprovalLoginForm",
    # Self-registration collects "Vorname + Name" for the player assignment
    # at approval time (see app.accounts.forms.SignupForm).
    "signup": "app.accounts.forms.SignupForm",
    # "Forgot password" skips the shared club account (portal admins set it).
    "reset_password": "app.accounts.forms.ClubAwareResetPasswordForm",
}
# Custom adapter: missing/broken SMTP must not break auth flows (logged instead).
ACCOUNT_ADAPTER = "app.accounts.adapters.AccountAdapter"

# Spam protection for self-registration (allauth built-ins, no external service):
# - Honeypot: invisible form field; bots that fill it get a fake "verification
#   sent" response and NO account is created (set empty to disable).
ACCOUNT_SIGNUP_FORM_HONEYPOT_FIELD = "website"
# - Per-IP signup rate limit (stored in the Django cache, "amount/duration[/scope]").
#   Tests get a huge limit so the suite never trips its own guard.
ACCOUNT_RATE_LIMITS = {
    "signup": "10000/m/ip" if TESTING else (env("SIGNUP_RATE_LIMIT") or "10/m/ip,50/h/ip")
}
# - Behind a reverse proxy set the number of trusted proxies (env) so the rate
#   limiter keys on the real client IP instead of the shared proxy address.
ALLAUTH_TRUSTED_PROXY_COUNT = env_int("ALLAUTH_TRUSTED_PROXY_COUNT", 0)

# ---------------------------------------------------------------------------
# Legal — Imprint / Privacy Policy (env-driven, same pattern as EloRankingSystem)
# ---------------------------------------------------------------------------
# Legacy imprint (optional): IMPRINT_NAME doubles as company fallback.
# ---------------------------------------------------------------------------
# Club portal: name and modules
# ---------------------------------------------------------------------------
# Shown in the navbar, page titles and e-mails.
SITE_NAME = env("SITE_NAME", "Darts Club Portal")
# Enabled feature modules (see app/core/modules.py): "penalty", "elo".
# Default "penalty" keeps an upgraded DartsPenaltySystem install unchanged.
MODULES = env_list("MODULES", "elo,penalty")

# Start page for accounts that did not choose one: "elo", "penalty" or "overview".
# Frontend: React + Mantine pages via Inertia, built by Vite into app/static/dist.
INERTIA_LAYOUT = "inertia_layout.html"
INERTIA_VERSION = env("APP_VERSION", "dev")


class _Utf8JsonEncoder(DjangoJSONEncoder):
    """Inertia page data as real UTF-8 (umlauts instead of \u00fc escapes)."""

    def __init__(self, *args, **kwargs):
        kwargs["ensure_ascii"] = False
        super().__init__(*args, **kwargs)


INERTIA_JSON_ENCODER = _Utf8JsonEncoder
DJANGO_VITE = {
    "default": {
        # VITE_DEV_MODE=true: assets come from the Vite dev server (npm run dev).
        "dev_mode": env_bool("VITE_DEV_MODE", "False"),
        "manifest_path": BASE_DIR / "app" / "static" / "dist" / ".vite" / "manifest.json",
        "static_url_prefix": "dist",
    }
}

# Form widgets render through the project templates (Bootstrap classes).
FORM_RENDERER = "django.forms.renderers.TemplatesSetting"

DEFAULT_START_PAGE = env("DEFAULT_START_PAGE", "elo")

# Old printed QR codes of the Elo system (see app/accounts/qr.py):
# ELO_LEGACY_JWT_SECRET = the JWT_SECRET of the old Elo installation,
# ELO_LEGACY_QR_LOGIN = false refuses the oldest password-in-URL codes.
ELO_LEGACY_JWT_SECRET = env("ELO_LEGACY_JWT_SECRET", "") or ""
ELO_LEGACY_QR_LOGIN = env_bool("ELO_LEGACY_QR_LOGIN", "True")

# Elo module knobs (see app/elo/conf.py).
ELO = {
    "DEFAULT_ELO": env_int("ELO_DEFAULT_ELO", 1200),
    "K_FACTOR": env_int("ELO_K_FACTOR", 32),
    "INACTIVITY_MONTHS": env_int("ELO_INACTIVITY_MONTHS", 3),
    "HIGH_FINISH_MIN": env_int("ELO_HIGH_FINISH_MIN", 100),
    "HIGH_FINISH_MAX": env_int("ELO_HIGH_FINISH_MAX", 170),
    "LOW_DARTS_MIN": env_int("ELO_LOW_DARTS_MIN", 9),
    "LOW_DARTS_MAX": env_int("ELO_LOW_DARTS_MAX", 21),
    "BEST_OF_LEGS": env_int("ELO_BEST_OF_LEGS", 5),
}

IMPRINT_NAME = env("IMPRINT_NAME")
IMPRINT_URL = env("IMPRINT_URL")

# Contact block rendered on the Imprint and Privacy Policy pages.
CONTACT_COMPANY = env("CONTACT_COMPANY", "")
CONTACT_NAME = env("CONTACT_NAME", "")
CONTACT_STREET = env("CONTACT_STREET", "")
CONTACT_CITY = env("CONTACT_CITY", "")
CONTACT_EMAIL = env("CONTACT_EMAIL", "")
