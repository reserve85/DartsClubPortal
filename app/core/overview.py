""" "My overview": one card per module the user may use (Elo + penalty)."""

from django.utils import timezone

from app.core.access import user_modules


def _elo_card(user) -> dict:
    from app.elo.models import EloProfile
    from app.elo.services import ranking as ranking_service
    from app.players.avatars import avatars_for

    today = timezone.localdate()
    month = ranking_service.generate_ranking(today.replace(day=1), today, include_inactive=True)
    top = month.entries[:3]
    pics = avatars_for(e.player_id for e in top)
    card = {
        "top": [
            {
                "playerId": e.player_id,
                "name": e.name,
                "avatar": pics.get(e.player_id, ""),
                "position": e.position,
                "elo": round(e.elo, 1),
                "eloChange": round(e.elo_change, 1),
            }
            for e in top
        ],
        "me": None,
    }
    pid = getattr(user, "player_link_id", None)
    profile = EloProfile.objects.filter(player_id=pid).first() if pid else None
    if profile is not None:
        entry = next((e for e in month.entries if e.player_id == pid), None)
        recent = list(
            ranking_service.player_matches(pid).order_by("-date", "-created_at", "-id")[:3]
        )
        card["me"] = {
            "playerId": pid,
            "elo": round(profile.current_elo, 1),
            "position": entry.position if entry else None,
            "monthChange": round(entry.elo_change, 1) if entry else 0,
            "recent": [
                {
                    "id": m.pk,
                    "date": m.date.isoformat(),
                    "won": m.winner_id == pid,
                    "oppName": (m.player_b if m.player_a_id == pid else m.player_a).name,
                    "me": m.legs(pid) or 0,
                    "opp": (m.score_b if m.player_a_id == pid else m.score_a) or 0,
                }
                for m in recent
            ],
        }
    return card


def _penalty_card(user) -> dict:
    from app.matchdays.models import Season
    from app.penalties.services import player_balance, player_total, player_total_paid

    player = getattr(user, "player_link", None)
    if player is None:
        return {"me": None}
    season = (
        Season.objects.filter(is_default=True).first() or Season.objects.order_by("-name").first()
    )
    return {
        "me": True,
        "season": season.name if season else "",
        "total": float(player_total(player, season=season)),
        "paid": float(player_total_paid(player, season=season)),
        "balance": float(player_balance(player, season=season)),
    }


NEXT_DAYS = 14


def _next_matchdays(user) -> list:
    """The coming matchdays by date: every one of the next two weeks, and
    always the next one of every team (even when it is further away).
    Same rows as the schedule."""
    from datetime import timedelta

    from app.core.access import has_module
    from app.core.modules import PENALTY
    from app.core.permissions import user_can_manage_team
    from app.matchdays.darthelfer import row_info as darthelfer_row
    from app.matchdays.models import Matchday, Season
    from app.teams.services import teams_for_season

    season = (
        Season.objects.filter(is_default=True).first() or Season.objects.order_by("-name").first()
    )
    if season is None:
        return []
    today = timezone.localdate()
    teams = list(teams_for_season(season))
    upcoming = list(
        Matchday.objects.filter(
            season=season, team__in=teams, date__gte=today, nuliga_removed=False
        )
        .select_related("team")
        .order_by("date", "start_time", "team__name")
    )
    first = {}
    for m in upcoming:
        first.setdefault(m.team_id, m.pk)
    shown = [
        m
        for m in upcoming
        if m.date <= today + timedelta(days=NEXT_DAYS) or first[m.team_id] == m.pk
    ]
    # A derby (two of our teams) once, as the home team's matchday.
    from app.matchdays import derby

    shown, partner = derby.fold(shown, derby.team_names(season))
    penalty = has_module(user, PENALTY)
    manage = {t.pk: penalty and user_can_manage_team(user, t) for t in teams}

    # The logos show whose team a player plays for (a game's statistics).
    from app.core.club_logos import Logos

    logos = Logos()

    def url(m):
        # A derby opens the matchday of the team the account manages.
        for md in (m, partner.get(m.pk)):
            if md is not None and manage.get(md.team_id):
                return f"/matchdays/{md.pk}/"
        return None

    return [
        {
            "id": m.pk,
            "date": m.date.isoformat(),
            "time": m.start_time.strftime("%H:%M") if m.start_time else "",
            "teamId": m.team_id,
            "team": m.team.label,
            "opponent": partner[m.pk].team.label if m.pk in partner else m.opponent,
            "derby": m.pk in partner,
            "partnerTeamId": partner[m.pk].team_id if m.pk in partner else None,
            "venue": m.get_venue_display(),
            "home": m.venue == "home",
            "location": m.location,
            "removed": False,
            "manual": bool(m.nuliga_uid) and m.nuliga_manual,
            "isToday": m.date == today,
            "isPast": False,
            "darthelfer": darthelfer_row(m),
            "url": url(m),
            "teamLogo": logos.find(m.team.label),
            "opponentLogo": logos.find(partner[m.pk].team.label if m.pk in partner else m.opponent),
        }
        for m in shown
    ]


def _own_teams(user) -> list:
    from app.matchdays.models import Season
    from app.players.models import PlayerTeam

    own = {user.team_id} if user.team_id else set()
    player = getattr(user, "player_link", None)
    season = (
        Season.objects.filter(is_default=True).first() or Season.objects.order_by("-name").first()
    )
    if player is not None and season is not None:
        own |= set(
            PlayerTeam.objects.filter(player=player, season=season).values_list(
                "team_id", flat=True
            )
        )
    return sorted(own)


def _calendars(request, user) -> list:
    from app.matchdays.calendar import calendar_links
    from app.matchdays.models import Season
    from app.players.models import PlayerTeam
    from app.teams.services import teams_for_season

    season = (
        Season.objects.filter(is_default=True).first() or Season.objects.order_by("-name").first()
    )
    own = {user.team_id} if user.team_id else set()
    player = getattr(user, "player_link", None)
    if player is not None and season is not None:
        own |= set(
            PlayerTeam.objects.filter(player=player, season=season).values_list(
                "team_id", flat=True
            )
        )
    return calendar_links(request, teams_for_season(season).order_by("name"), own)


def _league_play() -> bool:
    """Matchdays exist with the penalty module; everybody may see the schedule."""
    from app.core.modules import PENALTY, is_enabled

    return is_enabled(PENALTY)


def _live_now(user) -> list:
    """Matchdays of the club running right now (Darthelfer): the banner
    that leads to the live ticker."""
    from app.matchdays import darthelfer, derby
    from app.matchdays.models import Matchday

    own = set(_own_teams(user))
    rows, partner = derby.fold(
        Matchday.objects.filter(date=timezone.localdate(), darthelfer_data__state=darthelfer.LIVE)
        .exclude(darthelfer_id="")
        .select_related("team")
        .order_by("start_time", "team__name")
    )
    out = []
    for m in rows:
        info = darthelfer.row_info(m) or {}
        other = partner.get(m.pk)
        out.append(
            {
                "id": m.pk,
                "team": m.team.label,
                "opponent": other.team.label if other else m.opponent,
                "derby": other is not None,
                "own": m.team_id in own or (other is not None and other.team_id in own),
                "score": info.get("score"),
                "played": info.get("played"),
                "total": info.get("total"),
            }
        )
    return out


def _standings() -> list:
    from app.matchdays.nuliga_table import standings

    return standings()


def build_overview(user, request=None) -> dict:
    mods = user_modules(user)
    return {
        "calendars": _calendars(request, user) if _league_play() else [],
        "elo": _elo_card(user) if mods.get("elo") else None,
        "penalty": _penalty_card(user) if mods.get("penalty") else None,
        "nextMatchdays": _next_matchdays(user) if _league_play() else [],
        "ownTeams": _own_teams(user) if _league_play() else [],
        "live": _live_now(user) if _league_play() else [],
        "standings": _standings() if _league_play() else [],
        "today": timezone.localdate().isoformat(),
    }
