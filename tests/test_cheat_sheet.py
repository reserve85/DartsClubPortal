"""Cheat sheet for captains: the players assigned to the boards (Darthelfer)."""

from datetime import timedelta

import pytest
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone

from app.matchdays import cheat_sheet
from app.matchdays.models import Matchday
from tests.conftest import inertia_props
from tests.test_darthelfer import SHORT, _serve, _tournament

# Two singles, then two doubles. Game 2: only we have assigned our player;
# game 3: only the opponent; game 4: nobody yet.
GAMES = [
    ("h1", "g1", 3, 1),
    ("h2", None, None, None),
    (None, "g2", None, None),
    (None, None, None, None),
]


def _answer():
    data = _tournament(games=GAMES)
    main = data["turnierMain"]
    for game, kind in zip(
        main["tournamentLeagueGameEntities"], ["EZ", "EZ", "DP", "DP"], strict=True
    ):
        game["type"] = kind
    return data


@pytest.fixture(autouse=True)
def _fresh_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def today_md(season, team):
    return Matchday.objects.create(
        team=team,
        season=season,
        opponent="SV Gast",
        venue="home",
        date=timezone.localdate(),
        darthelfer_id="e1",
    )


class TestLineup:
    def test_shows_a_lineup_only_one_team_has_entered(self, today_md):
        with _serve({"/api/public/tournament/gameshortinfos/": SHORT, "/api/public/": _answer()}):
            sheet = cheat_sheet.lineup(today_md)
        games = [g for r in sheet["rounds"] for g in r["games"]]
        assert [(g["our"], g["their"]) for g in games] == [
            ("Anna", "Carl"),
            ("Ben", ""),
            ("", "Dora"),
            ("", ""),
        ]
        assert games[0]["done"] and games[0]["result"] == 1
        assert sheet["live"] and (sheet["own"], sheet["opponent"]) == (1, 0)

    def test_doubles_pair_chosen_before_the_game_exists(self, today_md):
        # Darthelfer names a pair's two players before it creates the game;
        # here only the guest team has chosen its pair.
        data = _answer()
        game = data["turnierMain"]["tournamentLeagueGameEntities"][3]
        game.update(doppelpartner2Player1Id="g1", doppelpartner2Player2Id="g2")
        with _serve({"/api/public/tournament/gameshortinfos/": SHORT, "/api/public/": data}):
            sheet = cheat_sheet.lineup(today_md)
        fourth = sheet["rounds"][1]["games"][1]
        assert (fourth["our"], fourth["their"]) == ("", "Carl / Dora")

    def test_rounds_by_game_type(self, today_md):
        with _serve({"/api/public/tournament/gameshortinfos/": SHORT, "/api/public/": _answer()}):
            sheet = cheat_sheet.lineup(today_md)
        first, second = sheet["rounds"]
        assert (first["kind"], [g["no"] for g in first["games"]]) == ("EZ", [1, 2])
        assert (second["kind"], [g["no"] for g in second["games"]]) == ("DP", [3, 4])
        assert not first["done"] and first["won"] == 1

    def test_our_side_first_when_we_are_the_guest(self, season, team):
        away = Matchday.objects.create(
            team=team,
            season=season,
            opponent="Bullseye 1",
            venue="away",
            date=timezone.localdate(),
            darthelfer_id="e2",
        )
        data = _answer()
        data["turnierMain"].update(mannschaftHeim="SV Heim", mannschaftGast="Bullseye 1")
        names = {team.pk: {"bullseye 1"}}
        with _serve({"/api/public/tournament/gameshortinfos/": SHORT, "/api/public/": data}):
            sheet = cheat_sheet.lineup(away, names)
        games = [g for r in sheet["rounds"] for g in r["games"]]
        assert (games[1]["our"], games[1]["their"]) == ("", "Ben")
        assert (games[2]["our"], games[2]["their"]) == ("Dora", "")
        assert games[0]["result"] == -1

    def test_no_link_or_no_answer(self, today_md):
        Matchday.objects.filter(pk=today_md.pk).update(darthelfer_id="")
        today_md.refresh_from_db()
        assert cheat_sheet.lineup(today_md) is None
        today_md.darthelfer_id = "e1"
        with _serve({}):
            assert cheat_sheet.lineup(today_md) is None

    def test_rounds_from_darthelfer(self, today_md):
        # Darthelfer's "bereich": two singles rounds in a row stay apart.
        data = _answer()
        for game, kind, part in zip(
            data["turnierMain"]["tournamentLeagueGameEntities"],
            ["EZ", "EZ", "EZ", "EZ"],
            [1, 1, 2, 2],
            strict=True,
        ):
            game.update(type=kind, bereich=part)
        with _serve({"/api/public/tournament/gameshortinfos/": SHORT, "/api/public/": data}):
            sheet = cheat_sheet.lineup(today_md)
        assert [[g["no"] for g in r["games"]] for r in sheet["rounds"]] == [[1, 2], [3, 4]]
        assert [r["kind"] for r in sheet["rounds"]] == ["EZ", "EZ"]

    def test_rounds_without_any_type(self):
        games = [
            {"no": n, "type": "", "our": "", "their": "", "done": False, "result": 0}
            for n in (1, 2)
        ]
        [only] = cheat_sheet.rounds(games)
        assert [g["no"] for g in only["games"]] == [1, 2]


class TestPage:
    def test_captain_sees_the_one_sided_lineup_of_their_team(
        self, captain_client, today_md, settings
    ):
        settings.DARTHELFER_SYNC = True
        with _serve({"/api/public/tournament/gameshortinfos/": SHORT, "/api/public/": _answer()}):
            props = inertia_props(captain_client.get(reverse("cheat_sheet")))
        [entry] = props["matchdays"]
        assert entry["team"] == "Bullseye 1" and entry["linked"]
        games = entry["sheet"]["rounds"][1]["games"]
        assert games[0]["their"] == "Dora" and games[0]["our"] == ""

    def test_captain_of_another_team_sees_nothing_of_it(
        self, other_captain_client, today_md, settings
    ):
        settings.DARTHELFER_SYNC = False
        props = inertia_props(other_captain_client.get(reverse("cheat_sheet")))
        assert props["matchdays"] == []

    def test_admin_sees_every_team(self, admin_client, today_md, settings):
        settings.DARTHELFER_SYNC = False
        props = inertia_props(admin_client.get(reverse("cheat_sheet")))
        [entry] = props["matchdays"]
        assert entry["sheet"] is None  # Darthelfer switched off

    def test_every_admin_area_and_the_system_account(self, admin_user, today_md, settings):
        from django.test import Client

        from app.accounts.models import User

        settings.DARTHELFER_SYNC = False
        admin_user.admin_elo, admin_user.admin_penalty, admin_user.admin_portal = True, False, False
        admin_user.save()
        system = User.objects.create_superuser(email="system@example.com", password="pw")
        for user in (admin_user, system):
            client = Client()
            client.force_login(user)
            props = inertia_props(client.get(reverse("cheat_sheet")))
            assert len(props["matchdays"]) == 1
            hrefs = [i["href"] for g in props["nav"] for i in g["items"]]
            assert reverse("cheat_sheet") in hrefs

    def test_players_have_no_access(self, player_client, today_md):
        assert player_client.get(reverse("cheat_sheet")).status_code == 403

    def test_next_matchday_when_nobody_plays_today(self, captain_client, today_md, settings):
        settings.DARTHELFER_SYNC = False
        later = timezone.localdate() + timedelta(days=5)
        Matchday.objects.filter(pk=today_md.pk).update(date=later)
        props = inertia_props(captain_client.get(reverse("cheat_sheet")))
        assert props["matchdays"] == []
        assert props["upcoming"]["date"] == later.isoformat()
        assert props["upcoming"]["opponent"] == "SV Gast"

    def test_menu_entry_for_captains_only(self, captain_client, player_client):
        def hrefs(client):
            props = inertia_props(client.get(reverse("schedule")))
            return [i["href"] for g in props["nav"] for i in g["items"]]

        assert reverse("cheat_sheet") in hrefs(captain_client)
        assert reverse("cheat_sheet") not in hrefs(player_client)
