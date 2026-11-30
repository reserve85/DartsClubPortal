"""League play for ``seed_demo``: schedule, nuLiga tables, Darthelfer scores
and two matchdays running today - every name invented.

The nuLiga and Darthelfer addresses are placeholders: run a demo with
``NULIGA_SYNC=False`` and ``DARTHELFER_SYNC=False`` so nothing is fetched.
"""

import random
import uuid
from datetime import time, timedelta

from django.utils import timezone

from app.matchdays.models import Matchday, NuligaLink

LEAGUES = [
    ("District League North", ["DC Hammerfest", "SV Grünwald", "Dart Devils", "TSV Musterstadt", "FC Triple 20", "SG Nord", "DC Lindenhof"]),
    ("District League South", ["SV Eichenberg", "Steel Sharks", "DC Bergheim", "Arrows Altstadt", "SC Oberdorf", "TV Mühlbach", "DC Rheinblick"]),
    ("County League West", ["Bullseye Kings", "DC Talheim", "SV Rosenau", "Flight Club", "TSG Weiler", "DC Sonnenberg", "SV Brunnen"]),
    ("County League East", ["DC Waldhaus", "Ton 80 Club", "SV Kirchheim", "Double Top", "DC Seefeld", "FC Hohenstein", "SV Auental"]),
]  # fmt: skip
VENUE = "Clubhouse Old School: Schoolstreet 9, 12345 Sampletown"
AWAY = "{club} Hall: Main Street 1, 54321 {town}"
MODE = [
    "EZ",
    "EZ",
    "EZ",
    "EZ",
    "DP",
    "DP",
    "EZ",
    "EZ",
    "EZ",
    "EZ",
    "DP",
    "DP",
    "EZ",
    "EZ",
    "EZ",
    "EZ",
]


def _event_id() -> str:
    return str(uuid.uuid4())


# A plausible table after six matchdays (16 games each): won, drawn, game
# difference per place - the differences add up to zero.
TABLE = [
    (5, 1, 30),
    (5, 0, 22),
    (4, 0, 14),
    (3, 1, 6),
    (3, 0, -2),
    (2, 1, -10),
    (1, 1, -22),
    (0, 1, -38),
]


def _table(rnd, own_name, clubs, own_rank):
    names = clubs[:]
    rnd.shuffle(names)
    names.insert(own_rank - 1, own_name)
    rows = []
    for i, (name, (won, drawn, diff)) in enumerate(zip(names[:8], TABLE, strict=True)):
        lost = 6 - won - drawn
        games_for, games_against = 48 + diff // 2, 48 - diff // 2
        rows.append(
            {
                "rank": str(i + 1),
                "team": name,
                "matches": "6",
                "won": str(won),
                "drawn": str(drawn),
                "lost": str(lost),
                "games": f"{games_for}:{games_against}",
                "diff": f"{diff:+d}" if diff else "0",
                "legs": f"{games_for * 3 + 20}:{games_against * 3 + 20}",
                "points": f"{won * 2 + drawn}:{lost * 2 + drawn}",
                "mark": "up" if i == 0 else "down" if i == 7 else "",
                "own": name == own_name,
            }
        )
    return rows


def _games(rnd, home, guest, done, running=(), home_wins=None):
    """16 league games; ``done`` finished, ``running`` still on the boards.
    ``home_wins`` fixes who won each finished game (True = home side)."""
    games = []
    for i, kind in enumerate(MODE):
        a = home[i % len(home)] if kind == "EZ" else f"{home[i % 4]} / {home[(i + 1) % 4]}"
        b = guest[i % len(guest)] if kind == "EZ" else f"{guest[i % 4]} / {guest[(i + 1) % 4]}"
        entry = {
            "no": i + 1,
            "type": kind,
            "home": a,
            "guest": b,
            "homeLegs": None,
            "guestLegs": None,
            "done": False,
        }
        if i < done:
            win = home_wins[i] if home_wins else rnd.random() < 0.6
            lo = rnd.randint(0, 2)
            entry.update(homeLegs=3 if win else lo, guestLegs=lo if win else 3, done=True)
        elif i - done < len(running):
            entry.update(homeLegs=running[i - done][0], guestLegs=running[i - done][1])
        games.append(entry)
    return games


def _score(games, home_is_own):
    home = sum(1 for g in games if g["done"] and g["homeLegs"] > g["guestLegs"])
    guest = sum(1 for g in games if g["done"] and g["homeLegs"] < g["guestLegs"])
    own, opp = (home, guest) if home_is_own else (guest, home)
    return {"own": own, "opponent": opp, "played": home + guest, "total": len(games)}


def seed_league(rnd: random.Random, teams, season, players, captains) -> str:
    """Matchdays, tables and scores for the current season of every team."""
    today = timezone.localdate()
    now = timezone.now().isoformat()
    roster = {
        t.pk: [p.name for i, p in enumerate(players) if i % 4 == n] for n, t in enumerate(teams)
    }
    opponents_of = {}
    for n, team in enumerate(teams):
        league, clubs = LEAGUES[n % len(LEAGUES)]
        opponents_of[team.pk] = clubs
        NuligaLink.objects.create(
            season=season,
            team=team,
            team_url=f"https://demo.liga.nu/cgi-bin/WebObjects/nuLigaDARTDE.woa/wa/teamPortrait?teamtable={n + 1}&championship=Demo&group={n + 1}",
            nuliga_name=team.name,
            last_sync_at=timezone.now(),
            table={
                "league": league,
                "url": f"https://demo.liga.nu/cgi-bin/WebObjects/nuLigaDARTDE.woa/wa/groupPage?championship=Demo&group={n + 1}",
                "rows": _table(rnd, team.name, clubs, own_rank=(1, 2, 4, 6)[n % 4]),
                "results": [],
            },
            table_at=timezone.now(),
        )

    created = 0

    def matchday(team, day, start, home, opponent, **extra):
        nonlocal created
        created += 1
        town = opponent.split()[-1]
        return Matchday.objects.create(
            team=team,
            season=season,
            date=day,
            start_time=start,
            venue="home" if home else "away",
            opponent=opponent,
            location=VENUE if home else AWAY.format(club=opponent, town=town),
            nuliga_uid=f"demo-{uuid.uuid4().hex[:12]}",
            created_by=captains[teams.index(team)],
            **extra,
        )

    # Today belongs to the live matchdays below: an older demo matchday on
    # this day moves to yesterday.
    Matchday.objects.filter(season=season, date=today).update(date=today - timedelta(days=1))
    # The season so far: every matchday linked to Darthelfer, final scores.
    for md in Matchday.objects.filter(season=season, date__lt=today).select_related("team"):
        home = md.pk % 2 == 0
        clubs = opponents_of[md.team_id]
        games = _games(
            rnd, roster[md.team_id], ["Guest A", "Guest B", "Guest C", "Guest D"], done=16
        )
        md.opponent = clubs[md.pk % len(clubs)]
        md.venue = "home" if home else "away"
        md.start_time = time(19, 0) if home else time(20, 0)
        md.location = VENUE if home else AWAY.format(club=md.opponent, town=md.opponent.split()[-1])
        md.darthelfer_id = _event_id()
        md.darthelfer_data = {"state": "abgeschlossen", **_score(games, home), "checked": now}
        md.save()

    # Today: two teams play right now, a third one tonight.
    live = [(0, time(18, 30), True, 9, [(2, 1), (1, 1)]), (1, time(19, 0), False, 6, [(0, 2)])]
    for n, start, home, done, running in live:
        team = teams[n]
        opponent = opponents_of[team.pk][0]
        guests = [f"{first} {opponent.split()[-1]}" for first in ("Alex", "Robin", "Sam", "Kai")]
        ours = roster[team.pk][:4]
        home_side, guest_side = (ours, guests) if home else (guests, ours)
        # Our side leads 6:3 in the first match; the second one is level.
        ours_won = [True, True, False] * 3 if n == 0 else [True, False] * 3
        home_wins = ours_won if home else [not w for w in ours_won]
        games = _games(rnd, home_side, guest_side, done=done, running=running, home_wins=home_wins)
        boards = []
        for b, (legs_home, legs_guest) in enumerate(running):
            game = games[done + b]
            boards.append(
                {
                    "board": f"Board {b + 1}",
                    "inGame": True,
                    "home": {"name": game["home"], "legs": legs_home, "rest": rnd.choice([32, 81, 141, 170]), "average": 58.4, "lastThrow": rnd.choice([60, 100, 45, 140]), "active": b == 0},
                    "guest": {"name": game["guest"], "legs": legs_guest, "rest": rnd.choice([40, 96, 207, 301]), "average": 55.1, "lastThrow": rnd.choice([26, 81, 100]), "active": b != 0},
                }
            )  # fmt: skip
        matchday(
            team,
            today,
            start,
            home,
            opponent,
            darthelfer_id=_event_id(),
            darthelfer_data={
                "state": "gestartet",
                **_score(games, home),
                "games": games,
                "running": boards,
                "homeIsOwn": home,
                "checked": now,
            },
        )
    matchday(
        teams[2],
        today,
        time(20, 0),
        True,
        opponents_of[teams[2].pk][1],
        darthelfer_id=_event_id(),
        darthelfer_data={"state": "neu"},
    )

    # The weeks to come: every team every other week; the fourth team only
    # in three weeks (the overview still shows its next matchday).
    first = (5, 6, 12, 24)
    for n, team in enumerate(teams):
        clubs = opponents_of[team.pk]
        for k in range(1, 7):
            day = today + timedelta(days=first[n % 4] + 14 * (k - 1))
            home = (k + n) % 2 == 0
            matchday(
                team,
                day,
                time(19, 0) if day.weekday() == 5 else time(20, 0),
                home,
                clubs[(k + 1) % len(clubs)],
                darthelfer_id=_event_id() if k < 4 else "",
                darthelfer_data={"state": "neu"} if k < 4 else {},
            )
    return f"{created} league matchdays, {len(teams)} league tables, 2 matchdays live today"
