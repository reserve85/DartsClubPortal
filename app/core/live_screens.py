"""Live screens: the live view on a screen without an account.

A screen (e.g. the TV in the club house) opens ``/live/`` without signing in
and shows a QR code with a short code. A signed-in member scans it with the
phone, compares the code and approves the screen. The screen then gets a
pass (a cookie) that opens the live view - and nothing else: no Elo, no
penalties, no account. The pass lasts 90 days from the last use; every member
can sign a screen out again.

Only hashes are stored: of the secret a waiting screen keeps in its cookie,
and of the pass.
"""

import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from app.core.models import AuditAction, LivePairing, LiveScreen
from app.core.services import log_action

PASS_COOKIE = "live_pass"
PAIR_COOKIE = "live_pairing"
# A pass lasts this long from the last use.
VALID_DAYS = 90
# A code shown on a screen waits this long for approval.
PAIR_MINUTES = 10
# Waiting screens at once (guards the table against floods).
MAX_WAITING = 200
# No 0/O, 1/I: the code is read from a screen.
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
# last_seen_at is written at most this often.
SEEN_EVERY = timedelta(minutes=10)


class TooManyWaiting(Exception):
    """Too many screens wait for approval at once."""


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _new_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(6))


def format_code(code: str) -> str:
    """ "K7M4QX" -> "K7M-4QX" (as shown)."""
    return f"{code[:3]}-{code[3:]}"


def normalize_code(text: str) -> str:
    return "".join(ch for ch in str(text or "").upper() if ch in ALPHABET)


def _waiting():
    return LivePairing.objects.filter(expires_at__gt=timezone.now())


def pairing_for_secret(secret: str | None) -> LivePairing | None:
    if not secret:
        return None
    return LivePairing.objects.select_related("screen").filter(secret_hash=_hash(secret)).first()


def start_pairing(secret: str | None) -> tuple[LivePairing, str]:
    """The waiting code of this screen (its cookie ``secret``), or a new one.

    Returns ``(pairing, secret)``; a new secret goes into the cookie.
    """
    pairing = pairing_for_secret(secret)
    if pairing is not None and pairing.screen_id is None and pairing.expires_at > timezone.now():
        return pairing, secret
    LivePairing.objects.filter(expires_at__lte=timezone.now()).delete()
    if _waiting().filter(screen__isnull=True).count() >= MAX_WAITING:
        raise TooManyWaiting
    secret = secrets.token_urlsafe(32)
    for _attempt in range(10):
        code = _new_code()
        if not LivePairing.objects.filter(code=code).exists():
            break
    pairing = LivePairing.objects.create(
        code=code,
        secret_hash=_hash(secret),
        expires_at=timezone.now() + timedelta(minutes=PAIR_MINUTES),
    )
    return pairing, secret


def waiting_pairing(code: str) -> LivePairing | None:
    """The screen waiting with this code (not approved, not expired)."""
    return _waiting().filter(code=normalize_code(code), screen__isnull=True).first()


def approve(pairing: LivePairing, user, name: str) -> LiveScreen:
    """A member approves the waiting screen; it collects its pass next."""
    screen = LiveScreen.objects.create(name=name.strip()[:80], approved_by=user)
    pairing.screen = screen
    pairing.save(update_fields=["screen"])
    log_action(
        AuditAction.LIVE_SCREEN_APPROVED,
        user=user,
        target=screen,
        metadata={"name": screen.name},
    )
    return screen


def collect_pass(secret: str | None) -> tuple[str, str | None]:
    """What the waiting screen asks every few seconds.

    Returns ``(state, pass)``: "waiting", "expired" or "approved" (then with
    the new pass, once - the pairing is gone afterwards).
    """
    pairing = pairing_for_secret(secret)
    if pairing is None:
        return "expired", None
    if pairing.screen_id is None:
        if pairing.expires_at <= timezone.now():
            pairing.delete()
            return "expired", None
        return "waiting", None
    screen = pairing.screen
    token = secrets.token_urlsafe(32)
    screen.token_hash = _hash(token)
    screen.last_seen_at = timezone.now()
    screen.save(update_fields=["token_hash", "last_seen_at"])
    pairing.delete()
    return "approved", token


def is_active(screen: LiveScreen, now=None) -> bool:
    now = now or timezone.now()
    seen = screen.last_seen_at or screen.created_at
    return screen.revoked_at is None and seen > now - timedelta(days=VALID_DAYS)


def screen_for_pass(token: str | None) -> LiveScreen | None:
    """The approved screen of this pass, when it is still valid; marks it seen."""
    if not token:
        return None
    screen = LiveScreen.objects.filter(token_hash=_hash(token)).first()
    now = timezone.now()
    if screen is None or not is_active(screen, now):
        return None
    if screen.last_seen_at is None or now - screen.last_seen_at > SEEN_EVERY:
        screen.last_seen_at = now
        screen.save(update_fields=["last_seen_at"])
    return screen


def revoke(screen: LiveScreen, user) -> None:
    """Sign a screen out: its pass stops working at once."""
    screen.revoked_at = timezone.now()
    screen.token_hash = None
    screen.save(update_fields=["revoked_at", "token_hash"])
    log_action(
        AuditAction.LIVE_SCREEN_REVOKED,
        user=user,
        target=screen,
        metadata={"name": screen.name},
    )


def set_pass_cookie(response, token: str) -> None:
    """The pass lasts VALID_DAYS - set again with every use (sliding)."""
    response.set_cookie(
        PASS_COOKIE,
        token,
        max_age=VALID_DAYS * 24 * 3600,
        secure=settings.SESSION_COOKIE_SECURE,
        httponly=True,
        samesite="Lax",
    )


def set_pair_cookie(response, secret: str) -> None:
    response.set_cookie(
        PAIR_COOKIE,
        secret,
        max_age=PAIR_MINUTES * 60,
        secure=settings.SESSION_COOKIE_SECURE,
        httponly=True,
        samesite="Lax",
    )
