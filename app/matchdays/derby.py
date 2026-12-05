"""Derby: two teams of the club play each other.

nuLiga lists the match in the schedules of both teams, so the portal has two
matchdays for it - one per team (each with its own participants, penalties
and cash box), e.g. "Bullseye 1 at home vs. Bullseye 2" and "Bullseye 2 away
at Bullseye 1". Penalties stay per team; everything that shows the match
(schedule, overview, live ticker, calendar) shows it once, as a derby, and the
Darthelfer event belongs to both matchdays.

A team's names: its name, the name nuLiga shows (link of the season) and the
optional "name in nuLiga / Darthelfer".

A derby is played by two league teams or by two cup teams of the club - a
cup team may carry a league team's name, so a league team and a cup team
never make a derby.
"""

from collections import defaultdict

from app.matchdays.models import Matchday, NuligaLink


def norm(name: str) -> str:
    from app.matchdays.darthelfer import norm as _norm

    return _norm(name)


class Names(dict):
    """{team id: normalized names}; ``cup``: the ids of the cup teams."""

    cup: frozenset = frozenset()


def team_names(season=None) -> Names:
    """{team id: normalized names} of every team (nuLiga names of ``season``)."""
    from app.teams.models import Team

    names: dict[int, set[str]] = defaultdict(set)
    cup = set()
    for team in Team.objects.all():
        names[team.pk] |= {norm(team.name), norm(team.league_name)}
        if team.is_cup:
            cup.add(team.pk)
    links = NuligaLink.objects.exclude(nuliga_name="")
    if season is not None:
        links = links.filter(season=season)
    for link in links:
        names[link.team_id].add(norm(link.nuliga_name))
    result = Names({pk: values - {""} for pk, values in names.items()})
    result.cup = frozenset(cup)
    return result


def club_names(names: dict[int, set[str]]) -> set[str]:
    return set().union(*names.values()) if names else set()


def opponent_team(matchday: Matchday, names: dict[int, set[str]]) -> int | None:
    """The club's team the matchday is played against (a derby), else ``None``.

    Only a team of the same kind: league against league, cup against cup.
    """
    opponent = norm(matchday.opponent)
    cup = getattr(names, "cup", frozenset())
    ours_cup = matchday.team_id in cup
    for team_id, own in names.items():
        if team_id != matchday.team_id and (team_id in cup) == ours_cup and opponent in own:
            return team_id
    return None


def pairs(matchdays, names: dict[int, set[str]] | None = None) -> dict[int, int]:
    """{matchday pk: partner matchday pk} for every derby found in ``matchdays``.

    Partners: same day, each one's opponent is the other one's team.
    """
    rows = list(matchdays)
    if names is None:
        names = team_names()
    by_key = {(m.date, m.team_id): m for m in rows}
    found: dict[int, int] = {}
    for m in rows:
        other = opponent_team(m, names)
        if other is None:
            continue
        partner = by_key.get((m.date, other))
        if partner is not None and opponent_team(partner, names) == m.team_id:
            found[m.pk] = partner.pk
    return found


def secondary(matchday: Matchday, partner: Matchday) -> bool:
    """Which half of a derby is not shown when both are listed: the away one
    (or, both "home" by mistake, the one with the higher pk)."""
    if matchday.venue != partner.venue:
        return matchday.venue != "home"
    return matchday.pk > partner.pk


def fold(rows, names: dict[int, set[str]] | None = None):
    """``rows`` with each derby once: ``(shown, partner)``.

    ``partner`` maps the pk of every derby matchday (shown or not) to its
    partner matchday. The away half is left out when both halves are in
    ``rows``; a half alone (e.g. a schedule filtered to one team) stays.
    """
    rows = list(rows)
    found = pairs(rows, names)
    by_pk = {m.pk: m for m in rows}
    partner = {pk: by_pk[other] for pk, other in found.items()}
    shown = [m for m in rows if not (m.pk in partner and secondary(m, partner[m.pk]))]
    return shown, partner
