"""Darthelfer: linking matchdays to their live-scoring event, score, live ticker."""

from datetime import datetime, time, timedelta
from unittest import mock

import pytest
from django.urls import reverse
from django.utils import timezone

from app.matchdays import darthelfer
from app.matchdays.models import Matchday, NuligaLink, Season
from tests.conftest import inertia_props

DAY = "19.12.2026"


def _event(eid, title, day=DAY, operator="club-a"):
    return {
        "id": eid,
        "bezeichnung": title,
        "beginnString": day,
        "beginnMitUhrzeitString": f"{day} 19:00",
        "turniersystem": "LIGASPIELTAG",
        "eventOperatorId": operator,
    }


def _tournament(status="gestartet", games=None, home_is_first=True):
    """A Darthelfer matchday: home players h1, h2; guest players g1, g2."""
    games = games or [
        ("h1", "g1", 3, 1),
        ("h2", "g2", 1, 3),
        ("h1", "g2", 3, 0),
        ("h2", "g1", 1, 1),  # running
        ("h1", "g1", None, None),  # not started
    ]
    players = [
        {"id": pid, "name": name}
        for pid, name in (("h1", "Anna"), ("h2", "Ben"), ("g1", "Carl"), ("g2", "Dora"))
    ]
    return {
        "turnierMain": {
            "tournamentstatus": status,
            "mannschaftHeim": "Bullseye 1",
            "mannschaftGast": "SV Gast",
            "eventOperatorId": "club-a",
            "tournamentModusEntities": [{"bestOfLegs": 5}],
            "tournamentPlayerEntities": players,
            "tournamentLeagueGameEntities": [
                {
                    "counter": i + 1,
                    "type": "EZ",
                    "player1Id": a,
                    "player2Id": b,
                    "anzahlPlayer1": x,
                    "anzahlPlayer2": y,
                }
                for i, (a, b, x, y) in enumerate(games)
            ],
        }
    }


SHORT = {
    "gameShortInfos": [
        {
            "boardName": "Board 1",
            "spieler1Id": "h2",
            "spieler1Name": "Ben",
            "spieler1Legs": 1,
            "spieler1Togo": 141,
            "spieler1LastThrow": 60,
            "spieler2Id": "g1",
            "spieler2Name": "Carl",
            "spieler2Legs": 1,
            "spieler2Togo": 80,
            "spielerIdActive": "g1",
            "inGame": True,
        }
    ]
}


@pytest.fixture
def season(db, team):
    return Season.objects.create(name="2026/2027", is_default=True)


@pytest.fixture
def home_md(season, team):
    return Matchday.objects.create(
        team=team, season=season, opponent="SV Gast", venue="home", date=datetime(2026, 12, 19)
    )


def _serve(answers):
    """Fake Darthelfer: ``answers`` maps a path (prefix) to the JSON it returns."""

    def fetch(path, payload=None):
        for prefix, answer in answers.items():
            if path.startswith(prefix):
                return answer(path, payload) if callable(answer) else answer
        raise darthelfer.DarthelferError("not found")

    return mock.patch.object(darthelfer, "fetch_json", side_effect=fetch)


class TestMatching:
    def test_home_and_away_only_exact_team_and_same_day(self, season, team, home_md):
        away = Matchday.objects.create(
            team=team, season=season, opponent="DC Heim", venue="away", date=datetime(2027, 1, 9)
        )
        moved = Matchday.objects.create(
            team=team, season=season, opponent="TV Weg", venue="home", date=datetime(2027, 2, 1)
        )
        events = {
            "/api/public/tournaments/v2": {
                "tournaments": [
                    _event("e1", "Bullseye 1 vs. SV Gast"),
                    _event("e2", "DC Heim vs. Bullseye 1", "09.01.2027", "club-b"),
                    # Another team of ours on the same day: never ours.
                    _event("e3", "Bullseye 12 vs. SV Gast"),
                    # Darthelfer has another day: not linked.
                    _event("e4", "Bullseye 1 vs. TV Weg", "02.02.2027"),
                    _event("x", "Somebody vs. Else"),
                ],
                "liveTournaments": [],
            },
            "/api/public/eventoperator/": {},
            "/api/public/eventoperators": {"eventOperators": []},
        }
        with _serve(events):
            assert darthelfer.link_season(season) == 2
        home_md.refresh_from_db()
        away.refresh_from_db()
        moved.refresh_from_db()
        assert home_md.darthelfer_id == "e1" and away.darthelfer_id == "e2"
        assert moved.darthelfer_id == ""
        assert home_md.darthelfer_data["state"] == "neu"

    def test_nuliga_name_and_finished_events_of_the_clubs(self, season, team):
        NuligaLink.objects.create(
            season=season, team=team, team_url="https://x.liga.nu/", nuliga_name="Oscheff Boars"
        )
        played = Matchday.objects.create(
            team=team,
            season=season,
            opponent="TV Schweinheim",
            venue="away",
            date=datetime(2026, 11, 27),
        )
        searched = []

        def search(path, payload):
            searched.append(payload["text"])
            return {"eventOperators": [{"id": "club-s"}]}

        events = {
            "/api/public/tournaments/v2": {"tournaments": [], "liveTournaments": []},
            "/api/public/eventoperators": search,
            "/api/public/eventoperator/club-s": {
                "allTournamentsClosed": [
                    _event("old", "TV Schweinheim vs. Oscheff Boars", "27.11.2026", "club-s")
                ]
            },
        }
        with _serve(events):
            assert darthelfer.link_season(season) == 1
        played.refresh_from_db()
        assert played.darthelfer_id == "old"
        assert played.darthelfer_data["state"] == "abgeschlossen"
        assert searched == ["schweinheim"]

    def test_search_word(self):
        assert darthelfer.search_word("Dartfreunde Neuhütten II") == "neuhütten"
        assert darthelfer.search_word("D.C. Heigenbrücken 2025") == "heigenbrücken"
        assert darthelfer.search_word("TV Schweinheim") == "schweinheim"


class TestScore:
    def test_games_won_from_our_side(self):
        home = darthelfer.parse_tournament(_tournament(), home_is_own=True)
        assert (home["own"], home["opponent"], home["played"], home["total"]) == (2, 1, 3, 5)
        away = darthelfer.parse_tournament(_tournament(), home_is_own=False)
        assert (away["own"], away["opponent"]) == (1, 2)
        assert home["games"][0]["home"] == "Anna" and home["games"][0]["done"]
        assert not home["games"][3]["done"]  # 1:1 is still running

    def test_players_hidden_until_both_teams_entered_them(self):
        # Our lineup for games 2 and 3 is in, the opponent has not answered
        # yet (game 3: only the guest is in): nobody sees those players.
        games = [("h1", "g1", None, None), ("h2", None, None, None), (None, "g2", None, None)]
        parsed = darthelfer.parse_tournament(_tournament(games=games), True)["games"]
        assert (parsed[0]["home"], parsed[0]["guest"]) == ("Anna", "Carl")
        for game in parsed[1:]:
            assert (game["home"], game["guest"], game["homeId"]) == ("", "", "")
            assert game["ids"] == [None, None]

    def test_stored_one_sided_lineup_is_not_shown(self):
        # Data stored before the rule still carries a one-sided lineup.
        stored = {"no": 2, "home": "Ben", "guest": "", "homeId": "h2", "ids": ["h2", None]}
        shown = darthelfer.public_game(stored)
        assert (shown["home"], shown["guest"], shown["homeId"]) == ("", "", "")
        assert "ids" not in shown
        paired = darthelfer.public_game({"home": "Anna", "guest": "Carl", "ids": ["h1", "g1"]})
        assert (paired["home"], paired["guest"]) == ("Anna", "Carl")

    def test_running_boards_who_is_throwing(self):
        games = darthelfer.parse_tournament(_tournament(), True)["games"]
        board = darthelfer.parse_running(SHORT, games)[0]
        assert board["home"]["name"] == "Ben" and board["home"]["rest"] == 141
        assert board["guest"]["active"] and not board["home"]["active"]
        assert board["home"]["lastThrow"] == 60

    def test_board_details_and_orientation_by_game(self):
        """The board's game says who is home - even when Darthelfer lists the
        guest first; finished boards go last, the last visits are kept."""
        tournament = _tournament()
        for i, g in enumerate(tournament["turnierMain"]["tournamentLeagueGameEntities"]):
            g["gameId"] = f"game-{i + 1}"
        games = darthelfer.parse_tournament(tournament, True)["games"]
        assert darthelfer.parse_tournament(tournament, True)["legsToWin"] == 3
        running_game = {
            "gameId": "game-4",
            "boardName": "Board 10",
            "spieler1Id": "g1",  # the guest first
            "spieler1Name": "Carl",
            "spieler1Legs": 1,
            "spieler1Togo": 32,
            "canCheckSpieler1": True,
            "spieler1Count180er": "1",
            "legSpieler1": {
                "scores": [
                    {"counter": 5, "value": 100},
                    {"counter": 1, "value": 60},
                    {"counter": 3, "value": 140},
                    {"counter": 7, "value": 41},
                    {"counter": 9, "value": None},  # being thrown
                ]
            },
            "spieler2Id": "h2",
            "spieler2Name": "Ben",
            "spieler2Legs": 1,
            "spieler2Togo": 301,
            "spielerIdActive": "g1",
            "spielerIdLegAnwurf": "h2",
            "bestOfLegs": 5,
        }
        finished = {
            "gameId": "game-1",
            "boardName": "Board 2",
            "abgeschlossen": True,
            "spieler1Id": "h1",
            "spieler1Legs": 3,
            "spieler2Id": "g1",
            "spieler2Legs": 1,
        }
        soon = {"boardName": "Board 9", "startssoon": True, "spieler1Id": "x", "spieler2Id": "y"}
        boards = darthelfer.parse_running({"gameShortInfos": [finished, running_game, soon]}, games)
        assert [b["board"] for b in boards] == ["Board 9", "Board 10", "Board 2"]
        board = boards[1]
        assert board["game"] == 4 and board["key"] == "game-4" and board["bestOf"] == 5
        assert board["home"]["name"] == "Ben" and board["home"]["starter"]
        guest = board["guest"]
        assert guest["name"] == "Carl" and guest["active"] and guest["canCheck"]
        assert guest["visits"] == [140, 100, 41] and guest["t180"] == 1
        assert boards[2]["done"] and boards[2]["home"]["legs"] == 3
        assert boards[0]["soon"] and boards[0]["game"] is None

    def test_board_has_the_game_so_far_and_the_whole_leg(self):
        """Live view of a running game: the numbers of the game so far and
        every visit of the current leg (busts kept, marked)."""
        info = {
            "gameId": "game-x",
            "boardName": "Board 1",
            "spieler1Id": "a",
            "spieler1Name": "Anna",
            "spieler1AverageFirst9": "69.33",
            "spieler1AverageLeg": "48.17",
            "spieler1Best": 20,
            "spieler1WorstLeg": 24,
            "spieler1HighOut": 40,
            "spieler1Count100Plus": "2",
            "spieler1Count140Plus": "1",
            "spieler1Count171er": "0",
            "legSpieler1": {
                "legnummer": "2",
                "scores": [
                    {"counter": 3, "value": 60, "togo": 381},
                    {"counter": 1, "value": 60, "togo": 441},
                    {"counter": 5, "value": 99, "togo": 381, "invalid": True},
                    {"counter": 7, "value": None, "togo": None},
                ],
            },
            "spieler2Id": "b",
            "spieler2Name": "Ben",
        }
        board = darthelfer.parse_running({"gameShortInfos": [info]}, [])[0]
        assert board["leg"] == 2
        anna = board["home"]
        assert anna["stats"] == {
            "first9": "69.33",
            "legAverage": "48.17",
            "bestLeg": 20,
            "worstLeg": 24,
            "highFinish": 40,
            "t100": 2,
            "t140": 1,
            "t171": 0,
        }
        assert anna["leg"] == [
            {"score": 60, "rest": 441, "bust": False},
            {"score": 60, "rest": 381, "bust": False},
            {"score": 99, "rest": 381, "bust": True},
        ]
        assert anna["visits"] == [60, 60]
        assert board["guest"]["leg"] == [] and board["guest"]["stats"]["t100"] == 0

    def test_matchdays_are_read_in_parallel(self, season, team):
        """The ticker reads every stale matchday at once (threads), the
        database is written afterwards; fresh ones are not read."""
        today = timezone.localdate()
        fresh = timezone.now().isoformat()
        mds = [
            Matchday.objects.create(
                team=team,
                season=season,
                opponent=f"Gegner {i}",
                venue="home",
                date=today,
                darthelfer_id=f"e{i}",
                darthelfer_data={"state": "gestartet", **({"checked": fresh} if i == 2 else {})},
            )
            for i in range(3)
        ]
        read = []

        def tournament(path, payload):
            read.append(path)
            return _tournament()

        with _serve(
            {"/api/public/tournament/gameshortinfos/": SHORT, "/api/public/tournament/": tournament}
        ):
            darthelfer.refresh_stale(mds, seconds=10)
        assert sorted(read) == ["/api/public/tournament/e0", "/api/public/tournament/e1"]
        for md in mds[:2]:
            md.refresh_from_db()
            assert md.darthelfer_data["own"] == 2 and md.darthelfer_data["running"]

    def test_refresh_stores_state_score_and_boards(self, home_md):
        Matchday.objects.filter(pk=home_md.pk).update(darthelfer_id="e1")
        home_md.refresh_from_db()
        with _serve(
            {
                "/api/public/tournament/gameshortinfos/": SHORT,
                "/api/public/tournament/": _tournament(),
            }
        ):
            darthelfer.refresh(home_md)
        home_md.refresh_from_db()
        info = darthelfer.row_info(home_md)
        assert info["live"] and info["score"] == "2:1" and info["ticker"] == reverse("live_ticker")
        assert home_md.darthelfer_data["running"][0]["board"] == "Board 1"

    def test_deleted_event_is_unlinked(self, home_md):
        Matchday.objects.filter(pk=home_md.pk).update(darthelfer_id="gone")
        home_md.refresh_from_db()
        with _serve({"/api/public/tournament/": {"turnierMain": None}}):
            darthelfer.refresh(home_md)
        home_md.refresh_from_db()
        assert home_md.darthelfer_id == ""


class TestSchedule:
    def test_running_matchday_is_followed_every_few_minutes(self, home_md):
        start = timezone.make_aware(datetime(2026, 12, 19, 19, 0))
        Matchday.objects.filter(pk=home_md.pk).update(
            darthelfer_id="e1", start_time=time(19, 0), darthelfer_data={"state": "neu"}
        )
        assert [m.pk for m in darthelfer.due_refresh(start + timedelta(minutes=30))] == [home_md.pk]
        # Not the day before, and not again right after a check.
        assert darthelfer.due_refresh(start - timedelta(days=1)) == []
        checked = (start + timedelta(minutes=30)).isoformat()
        Matchday.objects.filter(pk=home_md.pk).update(
            darthelfer_data={"state": "gestartet", "checked": checked}
        )
        assert darthelfer.due_refresh(start + timedelta(minutes=31)) == []
        assert darthelfer.due_refresh(start + timedelta(minutes=33)) != []

    def test_followed_from_an_hour_and_a_half_before(self, home_md):
        start = timezone.make_aware(datetime(2026, 12, 19, 19, 0))
        checked = (start - timedelta(minutes=100)).isoformat()
        Matchday.objects.filter(pk=home_md.pk).update(
            darthelfer_id="e1",
            start_time=time(19, 0),
            darthelfer_data={"state": "neu", "checked": checked},
        )
        # 95 minutes before: not yet followed (an hourly check at most).
        assert darthelfer.due_refresh(start - timedelta(minutes=95)) == []
        # 85 minutes before: followed every few minutes.
        assert [m.pk for m in darthelfer.due_refresh(start - timedelta(minutes=85))] == [home_md.pk]

    def test_finished_and_read_is_left_alone(self, home_md):
        Matchday.objects.filter(pk=home_md.pk).update(
            darthelfer_id="e1", darthelfer_data={"state": "abgeschlossen", "played": 16}
        )
        later = timezone.make_aware(datetime(2026, 12, 19, 21, 0))
        assert darthelfer.due_refresh(later) == []

    def test_switched_off(self, settings, home_md):
        settings.DARTHELFER_SYNC = False
        with mock.patch.object(darthelfer, "fetch_json") as fetch:
            darthelfer.tick()
        fetch.assert_not_called()


@pytest.mark.django_db
class TestPages:
    def _live_today(self, md):
        Matchday.objects.filter(pk=md.pk).update(
            date=timezone.localdate(),
            darthelfer_id="e1",
            darthelfer_data={
                **darthelfer.parse_tournament(_tournament(), True),
                "running": darthelfer.parse_running(SHORT, []),
                "checked": timezone.now().isoformat(),
            },
        )

    def test_live_ticker_shows_the_club(self, player_client, home_md, settings):
        settings.DARTHELFER_SYNC = False
        self._live_today(home_md)
        props = inertia_props(player_client.get(reverse("live_ticker")))
        [entry] = props["matchdays"]
        assert entry["darthelfer"]["live"] and entry["darthelfer"]["score"] == "2:1"
        assert entry["running"][0]["board"] == "Board 1"
        assert "ids" not in entry["games"][0]
        # The browser follows the running matchday on Darthelfer's websocket.
        assert entry["eventId"] == "e1" and entry["legsToWin"] == 3
        assert props["socket"] == ""  # sync switched off: no socket either

    def test_live_ticker_hides_a_lineup_the_opponent_has_not_answered(
        self, player_client, home_md, settings
    ):
        settings.DARTHELFER_SYNC = False
        data = darthelfer.parse_tournament(_tournament(), True)
        data["games"][4].update(guest="", ids=["h1", None])  # stored by an older version
        Matchday.objects.filter(pk=home_md.pk).update(
            date=timezone.localdate(), darthelfer_id="e1", darthelfer_data=data
        )
        props = inertia_props(player_client.get(reverse("live_ticker")))
        games = props["matchdays"][0]["games"]
        assert games[0]["home"] == "Anna"
        assert (games[4]["home"], games[4]["guest"]) == ("", "")

    def test_number_of_games_for_placeholders_only_when_clear(self, season, team, home_md):
        def old(day, total):
            Matchday.objects.create(
                team=team,
                season=season,
                opponent=f"Alt {day}",
                venue="home",
                date=datetime(2026, 11, day),
                darthelfer_id=f"old{day}",
                darthelfer_data={"state": "abgeschlossen", "total": total},
            )

        old(1, 16)
        assert darthelfer.usual_games({team.pk}) == {}  # one matchday: not clear yet
        old(2, 16)
        # Today's matchday (being created at Darthelfer) does not count.
        Matchday.objects.create(
            team=team,
            season=season,
            opponent="Heute",
            venue="home",
            date=timezone.localdate(),
            darthelfer_id="today",
            darthelfer_data={"state": "abgeschlossen", "total": 3},
        )
        assert darthelfer.usual_games({team.pk}) == {team.pk: 16}
        old(3, 12)
        assert darthelfer.usual_games({team.pk}) == {}  # they differ: no placeholders

    def test_live_ticker_socket(self, player_client, home_md, settings):
        settings.DARTHELFER_SYNC = True
        Matchday.objects.filter(pk=home_md.pk).update(
            date=timezone.localdate(),
            darthelfer_id="e1",
            darthelfer_data={"state": "abgeschlossen"},
        )
        with mock.patch.object(darthelfer, "fetch_json") as fetch:
            props = inertia_props(player_client.get(reverse("live_ticker")))
        fetch.assert_not_called()  # finished: not read again
        assert props["socket"].startswith("wss://www.darthelfer.de/")
        assert props["matchdays"][0]["eventId"] == ""  # only live ones are followed
        settings.DARTHELFER_SOCKET = False
        assert inertia_props(player_client.get(reverse("live_ticker")))["socket"] == ""

    def test_overview_banner_and_row(self, player_client, home_md, settings):
        settings.DARTHELFER_SYNC = False
        self._live_today(home_md)
        props = inertia_props(player_client.get(reverse("overview")))
        assert props["live"][0]["score"] == "2:1"
        assert props["nextMatchdays"][0]["darthelfer"]["url"].endswith("/public/tournament/e1")

    def test_no_banner_without_a_running_matchday(self, player_client, home_md):
        assert inertia_props(player_client.get(reverse("overview")))["live"] == []

    def test_live_ticker_in_the_menu(self, player_client, season):
        nav = inertia_props(player_client.get(reverse("overview")))["nav"]
        assert reverse("live_ticker") in [i["href"] for g in nav for i in g["items"]]


def test_team_league_name_is_used_for_matching(season, team, home_md):
    team.league_name = "Boars Club"
    team.save()
    home_md.refresh_from_db()
    events = {
        "/api/public/tournaments/v2": {
            "tournaments": [_event("e9", "Boars Club vs. SV Gast")],
            "liveTournaments": [],
        },
        "/api/public/eventoperator/": {},
    }
    with _serve(events):
        assert darthelfer.link_season(season) == 1
    home_md.refresh_from_db()
    assert home_md.darthelfer_id == "e9"


class TestByHand:
    EVENT = "1ad2312a-ff0f-48da-b0fe-6ceef187e81a"

    def _post(self, client, md, team, season, url):
        return client.post(
            reverse("matchdays:matchday_update", args=[md.pk]),
            {
                "team": team.pk,
                "season": season.pk,
                "opponent": md.opponent,
                "venue": md.venue,
                "date": md.date.strftime("%Y-%m-%d"),
                "start_time": "",
                "location": "",
                "description": "",
                "darthelfer_url": url,
            },
        )

    def test_id_from_url(self):
        url = f"https://www.darthelfer.de/public/tournament/{self.EVENT}?app=false"
        assert darthelfer.id_from_url(url) == self.EVENT
        assert darthelfer.id_from_url(f"https://evil.example/{self.EVENT}") is None
        assert darthelfer.id_from_url("https://www.darthelfer.de/public/tournaments") is None

    def test_link_by_hand_is_read_at_once_and_kept(self, admin_client, season, team, home_md):
        url = f"https://www.darthelfer.de/public/tournament/{self.EVENT}"
        with _serve(
            {
                "/api/public/tournament/gameshortinfos/": SHORT,
                "/api/public/tournament/": _tournament(status="abgeschlossen"),
            }
        ):
            response = self._post(admin_client, home_md, team, season, url)
        assert response.status_code == 302
        home_md.refresh_from_db()
        assert home_md.darthelfer_id == self.EVENT
        assert (
            home_md.darthelfer_data["manual"]
            and home_md.darthelfer_data["state"] == "abgeschlossen"
        )
        # The daily run leaves a linked matchday alone.
        with _serve({"/api/public/tournaments/v2": {"tournaments": [], "liveTournaments": []}}):
            darthelfer.link_season(season)
        home_md.refresh_from_db()
        assert home_md.darthelfer_id == self.EVENT
        # The form shows the link.
        props = inertia_props(
            admin_client.get(reverse("matchdays:matchday_update", args=[home_md.pk]))
        )
        assert self.EVENT in str(props)

    def test_empty_means_automatic_again(self, admin_client, season, team, home_md):
        Matchday.objects.filter(pk=home_md.pk).update(
            darthelfer_id=self.EVENT, darthelfer_data={"state": "neu", "manual": True}
        )
        home_md.refresh_from_db()
        self._post(admin_client, home_md, team, season, "")
        home_md.refresh_from_db()
        assert home_md.darthelfer_id == "" and home_md.darthelfer_data == {}

    def test_other_addresses_are_refused(self, admin_client, season, team, home_md):
        response = self._post(admin_client, home_md, team, season, "https://example.com/x")
        assert response.status_code in (200, 302, 422)
        home_md.refresh_from_db()
        assert home_md.darthelfer_id == ""
