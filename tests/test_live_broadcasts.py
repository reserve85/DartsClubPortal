"""Live broadcasts: any Darthelfer match in the live ticker, started by hand."""

from datetime import timedelta
from unittest import mock

import pytest
from django.test import Client
from django.utils import timezone

from app.core import live_broadcasts
from app.core.models import AuditAction, AuditLog, LiveBroadcast
from app.matchdays import darthelfer
from app.matchdays.models import Matchday, Season
from tests.conftest import inertia_props
from tests.test_darthelfer import _tournament

EID = "3842e721-d7f6-4842-afcf-b8fcc7b16979"
URL = f"https://darthelfer.de/public/tournament/{EID}?app=undefined&tab=spiele"


@pytest.fixture
def member(player_user):
    client = Client()
    client.force_login(player_user)
    return client


@pytest.fixture(autouse=True)
def _darthelfer_on(settings):
    settings.DARTHELFER_SYNC = True


@pytest.fixture
def season(db, team):
    s = Season.objects.create(name="2026/2027", is_default=True)
    s.teams.set([team])
    return s


def _answers(status="gestartet"):
    """fetch_json: the match, and no boards."""

    def fetch(path, payload=None):
        if "gameshortinfos" in path:
            return {"gameShortInfos": []}
        return _tournament(status)

    return fetch


def _start(member, side=""):
    with mock.patch.object(darthelfer, "fetch_json", side_effect=_answers()):
        return member.post("/live/broadcasts/start/", {"url": URL, "side": side})


@pytest.mark.django_db
class TestStart:
    def test_preview(self, member):
        with mock.patch.object(darthelfer, "fetch_json", side_effect=_answers()):
            answer = member.get("/live/broadcasts/preview/", {"url": URL}).json()
        assert answer["ok"] is True
        assert (answer["home"], answer["guest"]) == ("Bullseye 1", "SV Gast")
        assert answer["live"] is True

    @pytest.mark.parametrize(
        "url", ["", "https://example.com/public/tournament/" + EID, "https://darthelfer.de/x"]
    )
    def test_preview_no_darthelfer_link(self, member, url):
        with mock.patch.object(darthelfer, "fetch_json") as fetch:
            answer = member.get("/live/broadcasts/preview/", {"url": url}).json()
        fetch.assert_not_called()
        assert answer["ok"] is False and answer["error"]

    def test_preview_no_team_match(self, member):
        with mock.patch.object(
            darthelfer, "fetch_json", return_value={"turnierMain": {"tournamentstatus": "neu"}}
        ):
            answer = member.get("/live/broadcasts/preview/", {"url": URL}).json()
        assert answer["ok"] is False

    def test_preview_needs_login(self, client):
        assert client.get("/live/broadcasts/preview/", {"url": URL}).status_code == 302

    def test_any_member_may_start(self, member, player_user, season):
        response = _start(member)
        assert response.status_code == 302
        b = LiveBroadcast.objects.get()
        assert (b.darthelfer_id, b.home, b.guest, b.side) == (EID, "Bullseye 1", "SV Gast", "")
        assert b.started_by == player_user
        assert b.darthelfer_data["state"] == "gestartet"
        assert timezone.localtime(b.ends_at).date() == timezone.localdate() + timedelta(days=1)
        assert AuditLog.objects.filter(action=AuditAction.LIVE_BROADCAST_STARTED).exists()

    def test_start_needs_login(self, client):
        client.post("/live/broadcasts/start/", {"url": URL})
        assert not LiveBroadcast.objects.exists()

    def test_not_twice(self, member, season):
        _start(member)
        _start(member)
        assert LiveBroadcast.objects.count() == 1

    def test_not_one_of_our_matchdays(self, member, season, team):
        Matchday.objects.create(
            team=team,
            season=season,
            opponent="SV Gast",
            date=timezone.localdate(),
            darthelfer_id=EID,
        )
        _start(member)
        assert not LiveBroadcast.objects.exists()


@pytest.mark.django_db
class TestTicker:
    def _ticker(self, client):
        with mock.patch.object(darthelfer, "fetch_json", side_effect=_answers()):
            return inertia_props(client.get("/live/"))

    def test_shown_in_the_ticker(self, member, season):
        _start(member)
        props = self._ticker(member)
        [card] = props["matchdays"]
        assert card["id"] < 0
        assert (card["team"], card["opponent"]) == ("Bullseye 1", "SV Gast")
        assert card["broadcast"]["neutral"] is True
        assert card["darthelfer"]["live"] is True
        assert card["eventId"] == EID
        assert card["darthelfer"]["score"] == "2:1"
        assert props["broadcastUrls"]["start"] == "/live/broadcasts/start/"

    def test_our_side_is_the_guest(self, member, season):
        _start(member, side="guest")
        [card] = self._ticker(member)["matchdays"]
        assert (card["team"], card["opponent"]) == ("SV Gast", "Bullseye 1")
        assert card["broadcast"]["neutral"] is False
        assert card["darthelfer"]["score"] == "1:2"

    def test_on_a_live_screen(self, member, season):
        from tests.test_live_screens import _screen_client

        _start(member)
        screen_client, _ = _screen_client(member)
        props = self._ticker(screen_client)
        assert [c["team"] for c in props["matchdays"]] == ["Bullseye 1"]
        assert props["tv"] is True
        assert props["broadcastUrls"] is None

    def test_stop(self, member, player_user, season):
        _start(member)
        b = LiveBroadcast.objects.get()
        member.post(f"/live/broadcasts/{b.pk}/stop/")
        b.refresh_from_db()
        assert b.stopped_at is not None and b.stopped_by == player_user
        assert self._ticker(member)["matchdays"] == []
        assert AuditLog.objects.filter(action=AuditAction.LIVE_BROADCAST_STOPPED).exists()

    def test_stop_needs_login(self, member, season):
        _start(member)
        b = LiveBroadcast.objects.get()
        Client().post(f"/live/broadcasts/{b.pk}/stop/")
        b.refresh_from_db()
        assert b.stopped_at is None

    def test_ends_at_midnight(self, member, season):
        _start(member)
        LiveBroadcast.objects.update(ends_at=timezone.now() - timedelta(seconds=1))
        assert self._ticker(member)["matchdays"] == []

    def test_ends_an_hour_after_the_match(self, member, season):
        _start(member)
        b = LiveBroadcast.objects.get()
        now = timezone.now()
        data = live_broadcasts.read(b, now, _tournament("abgeschlossen"))
        assert data["closedAt"] == now.isoformat()
        live_broadcasts.store(b, data)
        assert live_broadcasts.is_active(b, now + timedelta(minutes=59))
        assert not live_broadcasts.is_active(b, now + timedelta(minutes=61))

    def test_finished_match_is_not_read_again(self, member, season):
        # The ticker keeps asking while it is open (a stop on another phone
        # shows everywhere); a finished match is not read from Darthelfer again.
        _start(member)
        b = LiveBroadcast.objects.get()
        live_broadcasts.store(
            b, live_broadcasts.read(b, timezone.now(), _tournament("abgeschlossen"))
        )
        LiveBroadcast.objects.update(
            darthelfer_data={**b.darthelfer_data, "checked": "2000-01-01T00:00:00+00:00"}
        )
        with mock.patch.object(darthelfer, "fetch_json") as fetch:
            [card] = inertia_props(member.get("/live/"))["matchdays"]
        assert not fetch.called
        assert card["darthelfer"]["finished"] is True

    def test_stopped_on_another_phone(self, member, player_user, season, admin_client):
        _start(member)
        b = LiveBroadcast.objects.get()
        assert len(self._ticker(admin_client)["matchdays"]) == 1
        member.post(f"/live/broadcasts/{b.pk}/stop/")
        # The other phone's next update (a partial reload) has it no more.
        with mock.patch.object(darthelfer, "fetch_json", side_effect=_answers()):
            response = admin_client.get(
                "/live/",
                HTTP_X_INERTIA="true",
                HTTP_X_INERTIA_PARTIAL_DATA="matchdays,now",
                HTTP_X_INERTIA_PARTIAL_COMPONENT="LiveTicker",
            )
        assert response.json()["props"]["matchdays"] == []

    def test_no_matchday_statistics_behind_a_broadcast(self, member, season):
        _start(member)
        b = LiveBroadcast.objects.get()
        # The card's id is negative: no matchday's statistics behind it.
        assert member.get(f"/live/{b.pk}/stats/").status_code in (403, 404)


@pytest.mark.django_db
class TestStatistics:
    """A broadcast has the statistics a linked matchday has."""

    def _broadcast(self, member):
        from django.core.cache import cache

        from tests.test_darthelfer import _serve
        from tests.test_derby import _derby_tournament

        cache.clear()
        with _serve(
            {
                "/api/public/tournament/gameshortinfos/": {"gameShortInfos": []},
                "/api/public/tournament/": _derby_tournament("FC Fremd", "SV Weit"),
            }
        ):
            member.post("/live/broadcasts/start/", {"url": URL, "side": ""})
        return LiveBroadcast.objects.get()

    def test_game(self, member, season):
        from django.urls import reverse

        from tests.test_darthelfer import _serve
        from tests.test_derby import GAME

        b = self._broadcast(member)
        before = dict(b.darthelfer_data)
        with _serve({f"/api/public/gameausarchiv/x01/{EID}/e2/": GAME}):
            response = member.get(reverse("live_broadcast_game_stats", args=[b.pk, "e2"]))
        data = response.json()
        assert data["home"]["name"] == "Ben" and data["guest"]["name"] == "Dora"
        assert data["guest"]["won"] and data["guest"]["stats"]["t180"] == 1
        assert data["legs"][0]["guest"]["visits"] == [{"score": 140, "rest": 361}]
        b.refresh_from_db()
        assert b.darthelfer_data == before  # a display only

    def test_match_totals(self, member, season):
        from django.urls import reverse

        from tests.test_darthelfer import _serve
        from tests.test_derby import _derby_tournament

        b = self._broadcast(member)
        with _serve({"/api/public/tournament/": _derby_tournament("FC Fremd", "SV Weit")}):
            data = member.get(reverse("live_broadcast_stats", args=[b.pk])).json()
        assert data["home"]["team"] == "FC Fremd"
        assert [p["name"] for p in data["home"]["players"]] == ["Anna"]
        assert [p["name"] for p in data["guest"]["players"]] == ["Dora"]

    def test_unknown_game_is_not_fetched(self, member, season):
        from django.urls import reverse

        b = self._broadcast(member)
        with mock.patch.object(darthelfer, "fetch_json") as fetch:
            response = member.get(reverse("live_broadcast_game_stats", args=[b.pk, "elsewhere"]))
        assert response.status_code == 404 and not fetch.called

    def test_darthelfer_down(self, member, season):
        from django.urls import reverse

        from tests.test_darthelfer import _serve

        b = self._broadcast(member)
        with _serve({}):
            response = member.get(reverse("live_broadcast_game_stats", args=[b.pk, "e2"]))
        assert response.status_code == 503

    def test_needs_login(self, member, season):
        from django.urls import reverse

        b = self._broadcast(member)
        assert Client().get(reverse("live_broadcast_stats", args=[b.pk])).status_code == 302

    def test_not_for_a_live_screen(self, member, season):
        from django.urls import reverse

        from tests.test_live_screens import _screen_client

        b = self._broadcast(member)
        screen_client, _ = _screen_client(member)
        response = screen_client.get(reverse("live_broadcast_stats", args=[b.pk]))
        assert response.status_code in (302, 403, 404)


@pytest.mark.django_db
class TestMatchList:
    def _events(self):
        today = timezone.localdate().strftime("%d.%m.%Y")
        tomorrow = (timezone.localdate() + timedelta(days=1)).strftime("%d.%m.%Y")

        def event(eid, title, day=today, at="19:30"):
            return {
                "id": eid,
                "bezeichnung": title,
                "beginnString": day,
                "beginnMitUhrzeitString": f"{day} {at}",
                "austragungsortOrt": "Dipbach",
            }

        return {
            "liveTournaments": [
                event("a", "FC Fremd vs. SV Weit"),
                event("b", "SV Gast II vs. DC Nord"),
            ],
            "tournaments": [
                event("a", "FC Fremd vs. SV Weit"),  # live: listed once
                event("c", "Bullseye 2 vs. SV Weit", at="20:00"),
                event("d", "Bullseye 3 vs. SV Weit", day=tomorrow),  # not today
                event("e", "Wintercompetition 26/27"),  # no team match
            ],
        }

    def test_list(self, member, team, season):
        from django.core.cache import cache

        cache.delete("darthelfer:events")
        Matchday.objects.create(
            team=team, season=season, opponent="SV Gast", date=timezone.localdate()
        )
        with mock.patch.object(darthelfer, "fetch_json", return_value=self._events()):
            answer = member.get("/live/broadcasts/matches/").json()
        rows = [(m["id"], m["live"], m["ours"]) for m in answer["matches"]]
        # Our leagues first (our club "Bullseye", opponent "SV Gast"), live before later.
        assert rows == [("b", True, True), ("c", False, True), ("a", True, False)]
        assert answer["matches"][1]["time"] == "20:00"
        assert answer["matches"][0]["url"].endswith("/public/tournament/b")

    def test_darthelfer_down(self, member):
        from django.core.cache import cache

        cache.delete("darthelfer:events")
        with mock.patch.object(
            darthelfer, "fetch_json", side_effect=darthelfer.DarthelferError("x")
        ):
            answer = member.get("/live/broadcasts/matches/").json()
        assert answer["ok"] is False and answer["matches"] == []

    def test_needs_login(self, client):
        assert client.get("/live/broadcasts/matches/").status_code == 302


@pytest.mark.django_db
class TestLogos:
    def test_preview_shows_the_clubs(self, member, season):
        from app.core.models import Club, ClubTeam

        club = Club.objects.create(name="Gast e.V.", light=True)
        ClubTeam.objects.create(club=club, name="SV Gast")
        with mock.patch.object(darthelfer, "fetch_json", side_effect=_answers()):
            answer = member.get("/live/broadcasts/preview/", {"url": URL}).json()
        assert answer["sides"]["guest"]["club"] == club.pk
        assert answer["sides"]["home"]["own"] is True  # Bullseye 1: ours
        assert [c["id"] for c in answer["clubs"]] == [club.pk]

    def test_chosen_by_hand(self, member, season):
        from app.core.models import Club

        club = Club.objects.create(name="Other", light=True)
        with mock.patch.object(darthelfer, "fetch_json", side_effect=_answers()):
            member.post(
                "/live/broadcasts/start/",
                {
                    "url": URL,
                    "side": "",
                    "home_logo": "none",
                    "guest_logo": str(club.pk),
                    "remember": "1",
                },
            )
        b = LiveBroadcast.objects.get()
        assert b.logos == {"home": "none", "guest": club.pk}
        assert not club.teams.exists()  # members do not change the clubs
        with mock.patch.object(darthelfer, "fetch_json", side_effect=_answers()):
            [card] = inertia_props(member.get("/live/"))["matchdays"]
        assert card["teamLogo"] is None
        assert card["opponentLogo"]["light"].startswith(f"/club-logos/{club.pk}-")

    def test_admin_keeps_the_club(self, admin_client, season):
        from app.core.models import Club

        club = Club.objects.create(name="Other", light=True)
        with mock.patch.object(darthelfer, "fetch_json", side_effect=_answers()):
            admin_client.post(
                "/live/broadcasts/start/",
                {"url": URL, "guest_logo": str(club.pk), "remember": "1"},
            )
        assert [t.name for t in club.teams.all()] == ["SV Gast"]
