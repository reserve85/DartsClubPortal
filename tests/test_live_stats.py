"""Live statistics from Darthelfer: nearly every figure Darthelfer shows,
per game, per leg, per player (or pair), per team and the highlights.

Names are made up; the JSON follows Darthelfer's public answers.
"""

import pytest
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone

from app.matchdays import darthelfer
from app.matchdays.models import Matchday, Season
from tests.test_darthelfer import _serve

EVENT = "e-match"


def _stat(pid, average, points, darts, *, won=0, lost=0, legs=(0, 0), **extra):
    return {
        "playerid": pid,
        "average": average,
        "first9Average": average + 5,
        "first12Average": average + 3,
        "first15Average": average + 2,
        "anzahlGeworfenerPunkteGesamt": points,
        "anzahlWuerfeGesamt": darts,
        "anzahlGeworfenerPunkteFirst9": 300,
        "anzahlWuerfeFirst9": 18,
        "gewonneneSpiele": won,
        "verloreneSpiele": lost,
        "gewonneneLegs": legs[0],
        "verloreneLegs": legs[1],
        **extra,
    }


def _tournament():
    """Home: Anna, Ben and the pair Anna / Ben; guest: Carl and Dora."""
    names = [("h1", "Anna"), ("h2", "Ben"), ("hp", "Anna / Ben"), ("g1", "Carl"), ("g2", "Dora"),
             ("gp", "Carl / Dora")]  # fmt: skip
    games = [("h1", "g1", 3, 1, "EZ"), ("h2", "g2", 2, 3, "EZ"), ("hp", "gp", 3, 0, "DP")]
    return {
        "turnierMain": {
            "tournamentstatus": "abgeschlossen",
            "mannschaftHeim": "FC Fremd",
            "mannschaftGast": "SV Weit",
            "tournamentModusEntities": [{"bestOfLegs": 5}],
            "tournamentPlayerEntities": [{"id": pid, "name": n} for pid, n in names],
            "tournamentLeagueGameEntities": [
                {
                    "id": f"e{i + 1}",
                    "gameId": f"g{i + 1}",
                    "counter": i + 1,
                    "type": kind,
                    "player1Id": a,
                    "player2Id": b,
                    "anzahlPlayer1": x,
                    "anzahlPlayer2": y,
                }
                for i, (a, b, x, y, kind) in enumerate(games)
            ],
        },
        "ranglisteWrapper": {
            "playerStatistiks": [
                _stat(
                    "h1",
                    60.0,
                    1200,
                    60,
                    won=1,
                    legs=(3, 1),
                    _180er=1,
                    _100Plus=2,
                    highscores=[180, 100, 100],
                    highfinishes=[121],
                    bestLeg=15,
                    worstLeg=24,
                    aufnahmen0Bis9=2,
                    aufnahmen100Bis109=2,
                    aufnahmen170Bis180=1,
                ),
                _stat(
                    "h2",
                    40.0,
                    800,
                    60,
                    lost=1,
                    legs=(2, 3),
                    _140Plus=1,
                    highscores=[140],
                    bestLeg=21,
                    worstLeg=30,
                    aufnahmen0=1,
                    aufnahmen0Bis9=4,
                ),
                _stat("hp", 50.0, 500, 30, won=1, legs=(3, 0), bestLeg=18),
                _stat("g1", 45.0, 900, 60, lost=1, legs=(1, 3), _171er=1, bestLeg=21),
                _stat(
                    "g2",
                    55.0,
                    1100,
                    60,
                    won=1,
                    legs=(3, 2),
                    highfinishes=[101],
                    bestLeg=15,
                    aufnahmen0Bis9=1,
                ),
                _stat("gp", 30.0, 300, 30, lost=1, legs=(0, 3)),
            ]
        },
    }


COURSE = [
    {"gameId": "g1", "spieler1Name": "Anna", "spieler2Name": "Carl",
     "spieler1": {"average": 61.2, "first9Average": 70.0}, "spieler2": {"average": 44.4}},
    # Listed guest first: turned round by the names.
    {"gameId": "g2", "spieler1Name": "Dora", "spieler2Name": "Ben",
     "spieler1": {"average": 55.5}, "spieler2": {"average": 40.4}},
]  # fmt: skip

GAME = {
    "player1Id": "h1",
    "player1Name": "Anna",
    "player2Id": "g1",
    "player2Name": "Carl",
    "gewonnenPlayerid": "h1",
    "dauer": 21,
    "startzeitpunkt": "2026-12-10T19:07:42",
    "endezeitpunkt": "2026-12-10T19:28:59",
    "player1Statistik": {"average": 60.0, "first9Average": 70.0, "first12Average": 66.0,
                         "gewonneneLegs": 3, "verloreneLegs": 1, "worstLeg": 24, "aufnahmen0": 1,
                         "aufnahmen0Bis9": 3, "aufnahmen140Bis149": 1, "highscores": [140]},
    "player2Statistik": {"average": 45.0, "gewonneneLegs": 1, "verloreneLegs": 3},
    # Darthelfer lists the legs in any order.
    "gameDetailsPlayer1": [
        {"id": "a2", "leg": 2, "gewonnen": False, "wuerfe": 18, "average": 50.0,
         "first9Average": 61.0},
        {"id": "a1", "leg": 1, "gewonnen": True, "wuerfe": 15, "average": 100.2,
         "first9Average": 120.0, "ausgebullt": False},
    ],
    "gameDetailsPlayer2": [
        {"id": "b1", "leg": 1, "gewonnen": False, "wuerfe": 15, "average": 80.0},
        {"id": "b2", "leg": 2, "gewonnen": True, "wuerfe": 18, "average": 83.5,
         "ausgebullt": True},
    ],
    "scores": [
        {"gamedetailId": "a2", "scores": [{"aufnahme": 140, "togo": 361, "scoregueltig": True},
                                          {"aufnahme": 60, "togo": 32, "scoregueltig": True}]},
        {"gamedetailId": "a1", "scores": [{"aufnahme": None, "togo": 501, "scoregueltig": False},
                                          {"aufnahme": 100, "togo": 401, "scoregueltig": True}]},
    ],
}  # fmt: skip


@pytest.fixture
def season(db, team):
    s = Season.objects.create(name="2026/2027", is_default=True)
    s.teams.set([team])
    return s


@pytest.fixture
def linked(season, team, settings):
    settings.DARTHELFER_SYNC = False
    cache.clear()
    md = Matchday.objects.create(
        team=team, season=season, opponent="SV Weit", venue="home", date=timezone.localdate()
    )
    with _serve({"/api/public/tournament/": _tournament()}):
        darthelfer.set_by_hand(md, EVENT)
    md.refresh_from_db()
    cache.clear()
    return md


def _match(admin_client, md, course=COURSE):
    answers = {"/api/public/tournament/": _tournament()}
    if course is not None:
        answers["/api/public/tournamentverlauf/"] = course
    with _serve(answers):
        return admin_client.get(reverse("live_stats", args=[md.pk])).json()


@pytest.mark.django_db
class TestMatch:
    def test_players_with_every_figure(self, admin_client, linked):
        data = _match(admin_client, linked)
        anna = data["home"]["players"][0]
        assert (anna["id"], anna["name"], anna["side"], anna["pair"]) == (
            "h1",
            "Anna",
            "home",
            False,
        )
        assert (anna["first9"], anna["first12"], anna["first15"]) == (65.0, 63.0, 62.0)
        assert (anna["points"], anna["darts"], anna["worstLeg"]) == (1200, 60, 24)
        assert anna["highscores"] == [180, 100, 100] and anna["highFinishes"] == [121]
        # Visits by points: 0-9 ... 170-180.
        assert len(anna["scoring"]) == 18
        assert (anna["scoring"][0], anna["scoring"][10], anna["scoring"][17]) == (2, 2, 1)
        assert data["home"]["players"][1]["zeros"] == 1
        # Singles first (best average first), pairs last.
        assert [p["name"] for p in data["home"]["players"]] == ["Anna", "Ben", "Anna / Ben"]

    def test_team_totals(self, admin_client, linked):
        home, guest = (_match(admin_client, linked)[k]["total"] for k in ("home", "guest"))
        assert (home["games"], guest["games"]) == (2, 1)
        assert (home["legsWon"], home["legsLost"]) == (8, 4)
        assert home["average"] == round(2500 / 150 * 3, 2)
        assert home["first9"] == 50.0  # 900 points with 54 darts
        assert (home["bestLeg"], home["worstLeg"]) == (15, 30)
        assert home["highscores"] == [180, 140, 100, 100]
        assert home["highFinish"] == 121 and guest["highFinish"] == 101
        assert home["scoring"][0] == 6 and home["zeros"] == 1

    def test_games_with_both_averages(self, admin_client, linked):
        games = _match(admin_client, linked)["games"]
        assert [(g["no"], g["type"], g["homeId"], g["guestId"]) for g in games] == [
            (1, "EZ", "h1", "g1"), (2, "EZ", "h2", "g2"), (3, "DP", "hp", "gp"),
        ]  # fmt: skip
        assert games[0]["homeStats"] == {"average": 61.2, "first9": 70.0}
        assert games[0]["guestStats"]["average"] == 44.4
        # Darthelfer named the guest first: the home side keeps its numbers.
        assert games[1]["homeStats"]["average"] == 40.4
        assert games[1]["guestStats"]["average"] == 55.5
        assert games[2]["homeStats"] is None  # not in the course (yet)

    def test_without_the_course(self, admin_client, linked):
        games = _match(admin_client, linked, course=None)["games"]
        assert len(games) == 3 and games[0]["homeStats"] is None

    def test_highlights(self, admin_client, linked):
        lists = {h["key"]: h["rows"] for h in _match(admin_client, linked)["highlights"]}
        assert [(r["name"], r["value"], r["side"]) for r in lists["t180"]] == [("Anna", 1, "home")]
        assert [(r["name"], r["value"]) for r in lists["t171"]] == [("Carl", 1)]
        assert [(r["name"], r["value"]) for r in lists["highFinishes"]] == [
            ("Anna", 121),
            ("Dora", 101),
        ]
        assert lists["highscores"][0]["details"] == [[180, 1], [100, 2]]
        # The fewest darts first; a tie shares the place.
        best = [(r["place"], r["name"], r["value"]) for r in lists["bestLeg"]]
        assert best[:3] == [(1, "Anna", 15), (1, "Dora", 15), (3, "Anna / Ben", 18)]
        assert lists["worstLeg"][0]["value"] == 30
        assert lists["average"][0]["name"] == "Anna"

    def test_no_highlights_before_the_first_visit(self, admin_client, linked):
        answer = _tournament()
        answer["ranglisteWrapper"]["playerStatistiks"] = []
        with _serve({"/api/public/tournament/": answer}):
            data = admin_client.get(reverse("live_stats", args=[linked.pk])).json()
        assert data["highlights"] == [] and data["home"]["total"]["average"] is None


@pytest.mark.django_db
class TestGame:
    def _game(self, admin_client, md):
        with _serve({f"/api/public/gameausarchiv/x01/{EVENT}/e1/": GAME}):
            return admin_client.get(reverse("live_game_stats", args=[md.pk, "e1"])).json()

    def test_times_and_figures(self, admin_client, linked):
        data = self._game(admin_client, linked)
        assert (data["start"], data["end"], data["minutes"]) == ("19:07", "19:28", 21)
        home = data["home"]["stats"]
        assert (home["first12"], home["worstLeg"], home["zeros"]) == (66.0, 24, 1)
        assert home["scoring"][0] == 3 and home["scoring"][14] == 1

    def test_legs_in_order_with_rest_and_bull_out(self, admin_client, linked):
        legs = self._game(admin_client, linked)["legs"]
        assert [leg["leg"] for leg in legs] == [1, 2]
        one, two = legs
        assert one["home"]["won"] and one["home"]["first9"] == 120.0
        assert one["home"]["rest"] is None
        # Leg 2: the home side was left on 32 when the guest checked (bulling out).
        assert two["home"]["rest"] == 32 and not two["home"]["won"]
        assert two["guest"]["won"] and two["guest"]["bull"]
        assert one["home"]["visits"] == [{"score": 100, "rest": 401}]
