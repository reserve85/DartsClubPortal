"""Template context — site-wide data for base.html."""

from django.conf import settings
from django.utils import timezone

from app.core.choices import THEME_COOKIE_NAME, ThemeChoice
from app.core.modules import KNOWN_MODULES, PENALTY, enabled_modules
from app.core.permissions import user_is_portal_admin
from app.core.version import get_version_info
from app.matchdays.models import Season
from app.matchdays.services import season_for_request
from app.notifications.inapp import unread_count

# URL namespaces/names that belong to one navigation group (base.html).
_FINANCIAL = "financial"
_MATCHDAYS = "matchdays"
_ADMIN_AREA = "admin"
_PENALTY_ADMIN = "penalty_admin"


def _nav_section(request) -> str:
    """Navigation group of the current URL — drives the active highlight.

    Groups, in order: every user (``financial``) | matchdays (``matchdays``
    for captains and admins) | administration dropdown (``admin``: teams,
    players, penalty catalog, seasons, users, audit).
    """
    match = getattr(request, "resolver_match", None)
    if match is None:
        return ""
    namespace = match.namespace or ""
    name = match.url_name or ""

    if namespace == "elo":
        return "elo"
    if not namespace and name == "overview":
        return "overview"

    if namespace == "dashboard":
        # The dashboard namespace serves ONLY the financial overview now
        # (index + financial_overview) — the Dashboard/Übersicht is gone.
        return _FINANCIAL
    if namespace == "matchdays":
        return _MATCHDAYS
    if namespace in ("teams", "players"):
        return _PENALTY_ADMIN
    if namespace == "penalties":
        if name.startswith("catalog"):
            return _PENALTY_ADMIN
        if name.startswith("payment"):
            return _FINANCIAL
        # penalty assign/edit belongs to the matchday it was opened from
        return _MATCHDAYS
    if namespace == "accounts" and name.startswith(("user", "invite", "approval")):
        # user_list/user_create/… + invite_list/invite_create/… + approval_list
        # all live in the Administration dropdown (same highlight).
        return _ADMIN_AREA
    if name.startswith("season"):
        return _PENALTY_ADMIN
    if name in {
        "audit_list",
        "season_list",
        "season_create",
        "season_update",
        "season_delete",
        "season_set_default",
    }:
        return _ADMIN_AREA
    return ""


def _avatar_map(request) -> dict:
    """Name -> picture URL of every player with a picture (signed-in only)."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    from app.players.avatars import avatar_map

    return avatar_map()


def _penalty_page(request) -> bool:
    """True on pages of the penalty module (the season picker belongs there)."""
    from app.core.access import module_of

    return module_of(getattr(request, "resolver_match", None)) == PENALTY


def _unread_notifications(request) -> int:
    """Unread in-app notifications for the navbar bell (django-notifications-hq).

    Read is universal: EVERY signed-in account may see their own mailbox
    (payments, penalties, approval decisions — always in addition to e-mail),
    so every authenticated user spends the one COUNT query per page.
    """
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return 0
    return unread_count(user)


def _pending_approval_count(request) -> int:
    """Pending self-registrations for the LIVE admin badge (0 unless admin).

    Computed from ``User.approval_status`` — deliberately NOT from the
    notification rows: the badge must survive read/delete actions in the
    mailbox and drop exactly when an admin decides.
    """
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated or not user_is_portal_admin(user):
        return 0
    from django.contrib.auth import get_user_model

    from app.accounts.models import ApprovalStatus

    return get_user_model().objects.filter(approval_status=ApprovalStatus.PENDING).count()


def _theme_choice(request) -> str:
    """Effective theme choice rendered into ``data-theme-choice``.

    Signed-in users get their account preference. Anonymous visitors get the
    ``dpm_theme`` cookie written by the entrance pages — their toggle has no POST
    endpoint — so the next page is already server-rendered in the chosen mode
    instead of flashing bright while "auto" is resolved client-side.
    Invalid or missing values fall back to ``auto``.
    """
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        return getattr(user, "preferred_theme", None) or "auto"
    cookie = request.COOKIES.get(THEME_COOKIE_NAME)
    if cookie in ThemeChoice.values:
        return cookie
    return "auto"


def _app_icons() -> dict:
    """{size: url} of the club logo as app icon; empty without a logo."""
    from app.core.branding import icon_urls

    return {f"s{size}": url for size, url in icon_urls().items()}


def site_context(request):
    theme = _theme_choice(request)
    seasons = []
    active_season = None
    from app.core.access import has_module

    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated and has_module(user, PENALTY):
        # ONE query for the dropdown; the active season resolves from the same
        # list (session id -> default flag -> newest) without extra queries.
        seasons = list(Season.objects.order_by("-name"))
        active_season = season_for_request(request, seasons=seasons)

    from app.core.access import user_modules

    user = getattr(request, "user", None)
    modules = user_modules(user) if user is not None and user.is_authenticated else {}
    return {
        "site_name": settings.SITE_NAME,
        "app_icons": _app_icons(),
        # {"penalty": True, "elo": False} - drives menus and tiles.
        "modules": {name: bool(modules.get(name)) for name in KNOWN_MODULES},
        "modules_enabled": {name: name in enabled_modules() for name in KNOWN_MODULES},
        "current_year": timezone.now().year,
        "current_theme": theme,
        "site_languages": settings.LANGUAGES,
        "seasons": seasons,
        "active_season": active_season,
        "nav_section": _nav_section(request),
        "avatar_map": _avatar_map(request),
        "penalty_page": _penalty_page(request),
        "unread_notification_count": _unread_notifications(request),
        "pending_approval_count": _pending_approval_count(request),
        "cookie_consent_enabled": True,
        "IMPRINT_NAME": settings.IMPRINT_NAME,
        "IMPRINT_URL": settings.IMPRINT_URL,
        "CONTACT_COMPANY": settings.CONTACT_COMPANY,
        "CONTACT_NAME": settings.CONTACT_NAME,
        "CONTACT_STREET": settings.CONTACT_STREET,
        "CONTACT_CITY": settings.CONTACT_CITY,
        "CONTACT_EMAIL": settings.CONTACT_EMAIL,
        "version_info": get_version_info(settings.TIME_ZONE),
    }
