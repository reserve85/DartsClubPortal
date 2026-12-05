"""Derby (two of our teams play each other) and the live statistics."""

from datetime import time
from unittest import mock

import pytest
from django.urls import reverse
from django.utils import timezone

from app.matchdays import darthelfer, derby
from app.matchdays.models import Matchday, Season
from tests.conftest import inertia_props
from tests.test_darthelfer import _event, _serve


def _derby_tournament(home="Bullseye 1", guest="Bullseye 2"):
    """Live derby at Darthelfer: home h1/h2, guest g1/g2; game 1 to home,
    game 2 to guest, game 3 running."""
    games = [("h1", "g1", 3, 1), ("h2", "g2", 0, 3), ("h1", "g2", 1, 1)]
    return {
        "turnierMain": {
            "tournamentstatus": "gestartet",
            "mannschaftHeim": home,
            "mannschaftGast": guest,
            "tournamentModusEntities": [{"bestOfLegs": 5}],
            "tournamentPlayerEntities": [
                {"id": pid, "name": name}
                for pid, name in (("h1", "Anna"), ("h2", "Ben"), ("g1", "Carl"), ("g2", "Dora"))
            ],
            "tournamentLeagueGameEntities": [
                {
                    "id": f"e{i + 1}",
                    "gameId": f"g{i + 1}",
                    "counter": i + 1,
                    "type": "EZ",
                    "player1Id": a,
                    "player2Id": b,
                    "anzahlPlayer1": x,
                    "anzahlPlayer2": y,
                }
                for i, (a, b, x, y) in enumerate(games)
            ],
        },
        "ranglisteWrapper": {
            "playerStatistiks": [
                {"playerid": "h1", "average": 61.5, "anzahlGeworfenerPunkteGesamt": 1500, "anzahlWuerfeGesamt": 75,
                 "_180er": 1, "_140Plus": 2, "_100Plus": 3, "bestLeg": 18, "gewonneneSpiele": 1, "verloreneSpiele": 0,
                 "gewonneneLegs": 3, "verloreneLegs": 1, "highscores": [180, 140]},
                {"playerid": "g2", "average": 48.0, "anzahlGeworfenerPunkteGesamt": 1000, "anzahlWuerfeGesamt": 62,
                 "_180er": 0, "_140Plus": 0, "_100Plus": 1, "bestLeg": 24, "gewonneneSpiele": 1, "verloreneSpiele": 0,
                 "gewonneneLegs": 3, "verloreneLegs": 0},
            ]
        },
    }  # fmt: skip


@pytest.fixture
def season(db, team, other_team):
    s = Season.objects.create(name="2026/2027", is_default=True)
    s.teams.set([team, other_team])
    return s


@pytest.fixture
def derby_pair(season, team, other_team):
    """Bullseye 1 at home vs Bullseye 2 - one matchday per team, as nuLiga gives them."""
    today = timezone.localdate()
    home = Matchday.objects.create(
        team=team, season=season, opponent="Bullseye 2", venue="home", date=today,
        start_time=time(19, 0),
    )  # fmt: skip
    away = Matchday.objects.create(
        team=other_team, season=season, opponent="Bullseye 1", venue="away", date=today,
        start_time=time(19, 0),
    )  # fmt: skip
    return home, away


class TestDerbyFound:
    def test_pairs_and_fold(self, derby_pair):
        home, away = derby_pair
        assert derby.pairs([home, away]) == {home.pk: away.pk, away.pk: home.pk}
        shown, partner = derby.fold([home, away])
        assert shown == [home] and partner[home.pk] == away
        # One half alone (a schedule filtered to one team) stays.
        assert derby.fold([away])[0] == [away]

    def test_other_opponent_is_no_derby(self, season, team):
        md = Matchday.objects.create(
            team=team, season=season, opponent="SV Gast", date=timezone.localdate()
        )
        assert derby.pairs([md]) == {}

    def test_both_matchdays_get_the_darthelfer_event(self, derby_pair, season):
        home, away = derby_pair
        day = timezone.localdate().strftime("%d.%m.%Y")
        events = {
            "/api/public/tournaments/v2": {
                "tournaments": [_event("e-derby", "Bullseye 1 vs. Bullseye 2", day)],
                "liveTournaments": [],
            },
            "/api/public/eventoperator/": {},
            "/api/public/eventoperators": {"eventOperators": []},
        }
        with _serve(events):
            assert darthelfer.link_season(season) == 2
        home.refresh_from_db()
        away.refresh_from_db()
        assert home.darthelfer_id == away.darthelfer_id == "e-derby"


@pytest.mark.django_db
class TestDerbyShownOnce:
    def _link(self, derby_pair):
        with _serve(
            {
                "/api/public/tournament/gameshortinfos/": {},
                "/api/public/tournament/": _derby_tournament(),
            }
        ):
            for md in derby_pair:
                darthelfer.set_by_hand(md, "e-derby")
        for md in derby_pair:
            md.refresh_from_db()

    def test_ticker_one_card_home_first(self, settings, admin_client, derby_pair):
        settings.DARTHELFER_SYNC = False
        self._link(derby_pair)
        home, away = derby_pair
        # Each half has its own side: home team = Darthelfer's home side.
        assert home.darthelfer_data["homeIsOwn"] and not away.darthelfer_data["homeIsOwn"]
        assert home.darthelfer_data["derby"] and away.darthelfer_data["derby"]
        [card] = inertia_props(admin_client.get(reverse("live_ticker")))["matchdays"]
        assert card["derby"] and card["homeIsOwn"]
        assert (card["team"], card["opponent"]) == ("Bullseye 1", "Bullseye 2")
        assert card["games"][0]["entityId"] == "e1"

    def test_overview_banner_schedule_and_calendar_once(self, settings, admin_client, derby_pair):
        settings.DARTHELFER_SYNC = False
        self._link(derby_pair)
        home, away = derby_pair
        props = inertia_props(admin_client.get(reverse("overview")))
        today = [r for r in props["nextMatchdays"] if r["isToday"]]
        assert [r["id"] for r in today] == [home.pk] and today[0]["derby"]
        assert today[0]["opponent"] == "Bullseye 2"
        assert [x["id"] for x in props["live"]] == [home.pk] and props["live"][0]["derby"]
        rows = inertia_props(admin_client.get(reverse("schedule")))["rows"]
        flags = {r["id"]: r["derbySecondary"] for r in rows}
        assert flags == {home.pk: False, away.pk: True}
        from app.matchdays.calendar import token_for

        ics = admin_client.get(
            reverse("matchdays:calendar", args=[token_for(None)])
        ).content.decode()
        assert ics.count("BEGIN:VEVENT") == 1


@pytest.mark.django_db
class TestOurSide:
    def test_names_decide_and_a_choice_by_hand_wins(self, season, team):
        md = Matchday.objects.create(
            team=team, season=season, opponent="SV Gast", venue="home", date=timezone.localdate()
        )
        own = {"bullseye 1"}
        # Darthelfer has the home right the other way round: by name we are the guest.
        main = {"mannschaftHeim": "SV Gast", "mannschaftGast": "Bullseye 1"}
        assert darthelfer.home_is_ours(md, main, own) is False
        # Names spelt differently: nuLiga's home/away decides ...
        main = {"mannschaftHeim": "Bulls Eye One", "mannschaftGast": "SV Gast"}
        assert darthelfer.home_is_ours(md, main, own) is True
        # ... unless chosen by hand.
        md.darthelfer_data = {"side": "guest"}
        assert darthelfer.home_is_ours(md, main, own) is False

    def test_side_from_the_matchday_form(self, admin_client, season, team):
        md = Matchday.objects.create(
            team=team, season=season, opponent="SV Gast", venue="home",
            date=timezone.localdate(), darthelfer_id="1ad2312a-ff0f-48da-b0fe-6ceef187e81a",
            darthelfer_data={"state": "neu", "home": "Bulls Eye One", "guest": "SV Gast"},
        )  # fmt: skip
        props = inertia_props(admin_client.get(reverse("matchdays:matchday_update", args=[md.pk])))
        # The choices name the teams as Darthelfer has them.
        assert "Bulls Eye One" in str(props["fields"])
        with mock.patch.object(darthelfer, "refresh") as refresh:
            response = admin_client.post(
                reverse("matchdays:matchday_update", args=[md.pk]),
                {
                    "team": team.pk, "season": season.pk, "opponent": "SV Gast", "venue": "home",
                    "date": md.date.strftime("%Y-%m-%d"), "start_time": "", "location": "",
                    "description": "", "darthelfer_url": darthelfer.PUBLIC_URL.format(id="1ad2312a-ff0f-48da-b0fe-6ceef187e81a"),
                    "darthelfer_side": "guest",
                },
            )  # fmt: skip
        assert response.status_code == 302, inertia_props(response).get("errors")
        md.refresh_from_db()
        assert md.darthelfer_data["side"] == "guest" and refresh.called


GAME = {
    "player1Id": "g2",  # Darthelfer lists the guest first here
    "player1Name": "Dora",
    "player2Id": "h2",
    "player2Name": "Ben",
    "gewonnenPlayerid": "g2",
    "dauer": 14,
    "player1Statistik": {"average": 55.2, "first9Average": 60.1, "gewonneneLegs": 3, "_180er": 1,
                         "anzahlWuerfeGesamt": 50, "highfinishes": [101], "doppelquote": 33.3,
                         "anzahlDoppelgetroffen": 3, "anzahlDoppelwuerfe": 9},
    "player2Statistik": {"average": 40.0, "gewonneneLegs": 0, "anzahlWuerfeGesamt": 48},
    "gameDetailsPlayer1": [{"id": "d1", "leg": 1, "gewonnen": True, "wuerfe": 15, "average": 100.2}],
    "gameDetailsPlayer2": [{"id": "d2", "leg": 1, "gewonnen": False, "wuerfe": 15, "average": 80.0}],
    "scores": [{"gamedetailId": "d1", "scores": [{"aufnahme": 140, "togo": 361, "scoregueltig": True},
                                                  {"aufnahme": None, "togo": 501, "scoregueltig": False}]}],
}  # fmt: skip


@pytest.mark.django_db
class TestStatistics:
    def _linked(self, season, team):
        md = Matchday.objects.create(
            team=team, season=season, opponent="Bullseye 2", venue="home", date=timezone.localdate()
        )
        with _serve(
            {
                "/api/public/tournament/gameshortinfos/": {},
                "/api/public/tournament/": _derby_tournament(),
            }
        ):
            darthelfer.set_by_hand(md, "e-derby")
        md.refresh_from_db()
        return md

    def test_game_home_side_first_nothing_stored(self, admin_client, season, team):
        from django.core.cache import cache

        cache.clear()
        md = self._linked(season, team)
        before = dict(md.darthelfer_data)
        with _serve({"/api/public/gameausarchiv/x01/e-derby/e2/": GAME}):
            data = admin_client.get(reverse("live_game_stats", args=[md.pk, "e2"])).json()
        assert data["home"]["name"] == "Ben" and data["guest"]["name"] == "Dora"
        assert data["guest"]["won"] and data["guest"]["stats"]["t180"] == 1
        assert data["guest"]["stats"]["highFinishes"] == [101]
        leg = data["legs"][0]
        assert leg["guest"]["won"] and leg["guest"]["visits"] == [{"score": 140, "rest": 361}]
        md.refresh_from_db()
        assert md.darthelfer_data == before  # a display only

    def test_unknown_game_is_not_fetched(self, admin_client, season, team):
        md = self._linked(season, team)
        with mock.patch.object(darthelfer, "fetch_json") as fetch:
            response = admin_client.get(reverse("live_game_stats", args=[md.pk, "elsewhere"]))
        assert response.status_code == 404 and not fetch.called

    def test_matchday_totals_by_side(self, admin_client, season, team):
        from django.core.cache import cache

        cache.clear()
        md = self._linked(season, team)
        with _serve({"/api/public/tournament/": _derby_tournament()}):
            data = admin_client.get(reverse("live_stats", args=[md.pk])).json()
        home, guest = data["home"], data["guest"]
        assert [p["name"] for p in home["players"]] == ["Anna"]
        assert [p["name"] for p in guest["players"]] == ["Dora"]
        assert home["total"]["average"] == 60.0 and home["total"]["t180"] == 1
        assert guest["total"]["bestLeg"] == 24

    def test_needs_a_login(self, client, season, team):
        md = self._linked(season, team)
        assert client.get(reverse("live_stats", args=[md.pk])).status_code == 302
