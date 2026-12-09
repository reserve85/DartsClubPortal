"""Audit log model + action enumeration.

Every user-initiated state change writes one ``AuditLog`` entry. Penalties
(group penalties included) write one entry per affected row so historical
aggregates stay fully auditable.
"""

from typing import ClassVar

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class AuditAction(models.TextChoices):
    LOGIN = "login", _("Login")
    LOGOUT = "logout", _("Logout")
    TEAM_CREATED = "team_created", _("Team created")
    TEAM_UPDATED = "team_updated", _("Team updated")
    TEAM_DELETED = "team_deleted", _("Team deleted")  # empty-team hard delete (B2)
    PLAYER_CREATED = "player_created", _("Player created")
    PLAYER_UPDATED = "player_updated", _("Player updated")
    PLAYER_DEACTIVATED = "player_deactivated", _("Player deactivated")
    MATCHDAY_CREATED = "matchday_created", _("Matchday created")
    MATCHDAY_UPDATED = "matchday_updated", _("Matchday updated")
    MATCHDAY_DELETED = "matchday_deleted", _("Matchday deleted")
    SEASON_CREATED = "season_created", _("Season created")
    SEASON_UPDATED = "season_updated", _("Season updated")
    SEASON_DELETED = "season_deleted", _("Season deleted")
    PENALTY_ASSIGNED = "penalty_assigned", _("Penalty assigned")
    PENALTY_EDITED = "penalty_edited", _("Penalty edited")
    PENALTY_DELETED = "penalty_deleted", _("Penalty deleted")
    # Legacy (kept for historical rows): per-row payments before the Payment model.
    PENALTY_PAID = "penalty_paid", _("Penalty paid")
    PENALTY_PAYMENT_REVERTED = "penalty_payment_reverted", _("Penalty payment reverted")
    PAYMENT_RECORDED = "payment_recorded", _("Payment recorded")
    PAYOUT_RECORDED = "payout_recorded", _("Payout recorded")
    PAYMENT_DELETED = "payment_deleted", _("Payment reverted")
    USER_CREATED = "user_created", _("User created")
    USER_UPDATED = "user_updated", _("User updated")
    USER_DEACTIVATED = "user_deactivated", _("User deactivated")
    USER_REGISTERED = "user_registered", _("User self-registered")
    USER_APPROVED = "user_approved", _("User approved")
    USER_REJECTED = "user_rejected", _("User rejected")
    CATALOG_ITEM_CREATED = "catalog_item_created", _("Catalog item created")
    CATALOG_ITEM_UPDATED = "catalog_item_updated", _("Catalog item updated")
    CATALOG_ITEM_DELETED = "catalog_item_deleted", _("Catalog item deleted")
    EMAIL_SENT = "email_sent", _("E-mail sent")
    EMAIL_FAILED = "email_failed", _("E-mail failed")
    USER_INVITE_SENT = "user_invite_sent", _("Invitation sent")
    USER_INVITE_RESENT = "user_invite_resent", _("Invitation resent")
    USER_INVITE_CANCELLED = "user_invite_cancelled", _("Invitation cancelled")
    USER_INVITE_ACCEPTED = "user_invite_accepted", _("Invitation accepted")
    USER_INVITE_OBSOLETED = "user_invite_obsoleted", _("Invitation obsolete")
    CASHIER_SET = "cashier_set", _("Cashier assigned")
    CASHIER_CLEARED = "cashier_cleared", _("Cashier removed")
    ELO_MATCH_CREATED = "elo_match_created", _("Elo match entered")
    ELO_MATCH_UPDATED = "elo_match_updated", _("Elo match edited")
    ELO_MATCH_DELETED = "elo_match_deleted", _("Elo match deleted")
    ELO_RECALCULATED = "elo_recalculated", _("Elo ranking recalculated")
    ELO_PLAYER_CREATED = "elo_player_created", _("Player added to the Elo ranking")
    ELO_PLAYER_UPDATED = "elo_player_updated", _("Elo player edited")
    ELO_PLAYER_DISABLED = "elo_player_disabled", _("Elo player disabled")
    ELO_PLAYER_REACTIVATED = "elo_player_reactivated", _("Elo player reactivated")
    DATA_IMPORTED = "data_imported", _("Data imported")
    DATA_EXPORTED = "data_exported", _("Data exported")
    LIVE_SCREEN_APPROVED = "live_screen_approved", _("Live screen approved")
    LIVE_SCREEN_REVOKED = "live_screen_revoked", _("Live screen signed out")
    LIVE_BROADCAST_STARTED = "live_broadcast_started", _("Live broadcast started")
    LIVE_BROADCAST_STOPPED = "live_broadcast_stopped", _("Live broadcast stopped")
    CLUB_CHANGED = "club_changed", _("Other club or its logo changed")


class AuditLog(models.Model):
    action = models.CharField(
        max_length=64, choices=AuditAction.choices, db_index=True, verbose_name=_("action")
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("user"),
    )
    target_type = models.CharField(max_length=120, blank=True, verbose_name=_("target type"))
    target_id = models.PositiveBigIntegerField(null=True, blank=True, verbose_name=_("target id"))
    metadata = models.JSONField(default=dict, blank=True, verbose_name=_("metadata"))
    created_at = models.DateTimeField(
        auto_now_add=True, db_index=True, verbose_name=_("created at")
    )

    def __str__(self):
        actor = self.user.email if self.user else "system"
        return f"{self.action} | {self.target_type}#{self.target_id} | {actor} | {self.created_at:%d.%m.%Y %H:%M}"

    class Meta:
        ordering: ClassVar[list] = ["-created_at"]
        verbose_name = _("audit log entry")
        verbose_name_plural = _("audit log entries")


class LiveScreen(models.Model):
    """A screen (e.g. the TV in the club house) that shows the live view
    without an account: approved by a signed-in member from a phone.

    The screen keeps a random pass in a cookie; only its hash is stored. The
    pass opens the live view and nothing else (no Elo, no penalties).
    """

    name = models.CharField(max_length=80, verbose_name=_("name"))
    token_hash = models.CharField(max_length=64, unique=True, null=True, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("approved by"),
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("created at"))
    last_seen_at = models.DateTimeField(null=True, blank=True, verbose_name=_("last seen"))
    revoked_at = models.DateTimeField(null=True, blank=True, verbose_name=_("signed out"))

    def __str__(self):
        return self.name

    class Meta:
        ordering: ClassVar[list] = ["-created_at"]
        verbose_name = _("live screen")
        verbose_name_plural = _("live screens")


class LivePairing(models.Model):
    """A screen waiting for approval: the code shown on it (and in its QR
    code) and the hash of the secret in its cookie. Valid for a few minutes."""

    code = models.CharField(max_length=6, unique=True)
    secret_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    screen = models.ForeignKey(LiveScreen, on_delete=models.CASCADE, null=True, blank=True)


class LiveBroadcast(models.Model):
    """A Darthelfer match shown in the live ticker (and on the live screens)
    by hand - e.g. a cup match or a match of another club. Not a matchday:
    nothing in the schedule, the calendar, statistics or penalties.

    Ends when stopped, an hour after the match was finished at Darthelfer,
    or at midnight at the latest.
    """

    darthelfer_id = models.CharField(max_length=64, db_index=True)
    darthelfer_data = models.JSONField(default=dict, blank=True)
    home = models.CharField(max_length=120, verbose_name=_("home"))
    guest = models.CharField(max_length=120, verbose_name=_("guest"))
    # Which side is ours: "home", "guest" or "" (neutral, another club's match).
    side = models.CharField(max_length=5, blank=True, default="")
    # The club logo per side: {"home": <club id> | "none"}; missing = found by name.
    logos = models.JSONField(default=dict, blank=True)
    started_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("started by"),
    )
    started_at = models.DateTimeField(auto_now_add=True, verbose_name=_("started at"))
    ends_at = models.DateTimeField(verbose_name=_("ends at"))
    stopped_at = models.DateTimeField(null=True, blank=True, verbose_name=_("stopped at"))
    stopped_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("stopped by"),
    )

    def __str__(self):
        return f"{self.home} - {self.guest}"

    class Meta:
        ordering: ClassVar[list] = ["started_at"]
        verbose_name = _("live broadcast")
        verbose_name_plural = _("live broadcasts")


class Club(models.Model):
    """Another club (opponents, any club) - with its teams and, optionally,
    its logo next to their names in the live ticker and on the live screens.

    Clubs of our leagues come from nuLiga (``nuliga_id`` = nuLiga's club
    number: two clubs of the same name stay apart); more can be added by
    hand. Pictures in ``MEDIA_ROOT/club_logos``; our own club uses the club
    logo of the header.
    """

    name = models.CharField(max_length=120, verbose_name=_("club"))
    nuliga_id = models.PositiveIntegerField(null=True, blank=True, unique=True)
    light = models.BooleanField(default=False)
    dark = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    def __str__(self):
        return self.name

    class Meta:
        ordering: ClassVar[list] = ["name"]
        verbose_name = _("club")
        verbose_name_plural = _("clubs")


class ClubTeam(models.Model):
    """A team of another club: from nuLiga, or assigned by hand (e.g. a cup
    opponent from another district or a team of a broadcast match)."""

    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name="teams")
    # One team name belongs to one club.
    name = models.CharField(max_length=120, unique=True, verbose_name=_("team"))
    # nuLiga's team number ("teamtable"): read once.
    nuliga_id = models.PositiveIntegerField(null=True, blank=True, unique=True)
    manual = models.BooleanField(default=False)

    def __str__(self):
        return self.name

    class Meta:
        ordering: ClassVar[list] = ["name"]
