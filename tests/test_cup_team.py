"""Cup team: plays its matchdays only - no players, penalties, cash box or finance."""

from datetime import date

import pytest
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from app.matchdays import darthelfer, derby
from app.matchdays.models import Matchday, Season
from app.penalties.models import TeamCatalogAmount
from app.players.members import editable_teams
from app.teams.models import Team
from tests.conftest import inertia_props

# Pages answer in the site language: English or German.
LABELS = {"Bullseye 1 (Cup)", "Bullseye 1 (Pokal)"}


@pytest.fixture
def cup(db):
    return Team.objects.create(name="Bullseye 1", is_cup=True)


@pytest.fixture
def cup_season(db, team, cup):
    s = Season.objects.create(name="2026/2027", is_default=True)
    s.teams.set([team, cup])
    return s


@pytest.mark.django_db
class TestCupTeam:
    def test_label_shows_cup(self, team, cup):
        from django.utils import translation

        assert team.label == "Bullseye 1"
        with translation.override("en"):
            assert cup.label == "Bullseye 1 (Cup)"
        assert str(cup) == cup.label

    def test_cup_team_may_share_a_league_name_but_not_twice(self, team, cup):
        with pytest.raises(IntegrityError), transaction.atomic():
            Team.objects.create(name="Bullseye 1", is_cup=True)
        with pytest.raises(IntegrityError), transaction.atomic():
            Team.objects.create(name="Bullseye 1")

    def test_create_with_the_checkbox_assigns_no_catalog_fees(self, admin_client, catalog_normal):
        response = admin_client.post(
            reverse("teams:team_create"), {"name": "Wildboars", "is_cup": "on"}
        )
        assert response.status_code == 302
        new = Team.objects.get(name="Wildboars")
        assert new.is_cup
        assert not TeamCatalogAmount.objects.filter(team=new).exists()

    def test_no_finance_catalog_cash_box_or_players(self, admin_client, cup_season, team, cup):
        props = inertia_props(admin_client.get(reverse("dashboard:financial_overview")))
        assert [t["id"] for t in props["teams"]] == [team.pk]
        assert (
            admin_client.get(
                reverse("dashboard:financial_overview") + f"?team={cup.pk}"
            ).status_code
            == 404
        )
        catalog = inertia_props(admin_client.get(reverse("penalties:catalog_list")))
        assert not any(label in str(catalog) for label in LABELS)
        cashiers = admin_client.get(reverse("teams:cashier_list"))
        assert cup not in list(cashiers.context["teams"])
        page = inertia_props(admin_client.get(reverse("teams:team_list")))
        assert [c["id"] for c in page["columns"]] == [team.pk]
        row = next(t for t in page["teams"] if t["id"] == cup.pk)
        assert row["cup"] and row["financeUrl"] is None and row["name"] in LABELS

    def test_members_cannot_be_assigned(self, admin_user, cup_season, team):
        assert editable_teams(admin_user, cup_season) == [team]

    def test_matchday_without_participants_and_penalties(self, admin_client, cup_season, cup):
        md = Matchday.objects.create(
            team=cup, season=cup_season, opponent="DC Eicha", venue="away", date=date(2026, 12, 5)
        )
        props = inertia_props(admin_client.get(reverse("matchdays:matchday_detail", args=[md.pk])))
        assert props["matchday"]["cup"] is True
        assert props["matchday"]["team"] in LABELS
        assert (
            admin_client.post(
                reverse("matchdays:matchday_participants", args=[md.pk]), {"participants": ["1"]}
            ).status_code
            == 404
        )
        assert (
            admin_client.get(reverse("penalties:penalty_create", args=[md.pk])).status_code == 404
        )

    def test_schedule_ticker_and_calendar_show_the_cup(self, admin_client, cup_season, cup):
        from app.matchdays.calendar import token_for

        md = Matchday.objects.create(
            team=cup,
            season=cup_season,
            opponent="DC Eicha",
            venue="away",
            date=timezone.localdate(),
        )
        rows = inertia_props(admin_client.get(reverse("schedule")))["rows"]
        assert next(r["team"] for r in rows if r["id"] == md.pk) in LABELS
        ticker = inertia_props(admin_client.get("/live/"))
        assert next(m["team"] for m in ticker["matchdays"]) in LABELS
        ics = admin_client.get(reverse("matchdays:calendar", args=[token_for(cup.pk)]))
        assert any(f"DC Eicha - {label}" in ics.content.decode() for label in LABELS)

    def test_cup_team_named_like_a_league_team_is_no_derby(self, cup_season, team, other_team, cup):
        # A league derby Bullseye 2 - Bullseye 1 stays one, the cup team
        # "Bullseye 1 (Cup)" is not drawn in.
        day = timezone.localdate()
        league = Matchday.objects.create(
            team=other_team, season=cup_season, opponent="Bullseye 1", venue="away", date=day
        )
        home = Matchday.objects.create(
            team=team, season=cup_season, opponent="Bullseye 2", venue="home", date=day
        )
        cup_md = Matchday.objects.create(
            team=cup, season=cup_season, opponent="Bullseye 2", venue="home", date=day
        )
        found = derby.pairs([league, home, cup_md], derby.team_names(cup_season))
        assert found == {league.pk: home.pk, home.pk: league.pk}

    def test_two_cup_teams_make_a_derby(self, cup_season, team, cup):
        other_cup = Team.objects.create(name="Bullseye 2", is_cup=True)
        day = timezone.localdate()
        a = Matchday.objects.create(
            team=cup, season=cup_season, opponent="Bullseye 2", venue="home", date=day
        )
        b = Matchday.objects.create(
            team=other_cup, season=cup_season, opponent="Bullseye 1", venue="away", date=day
        )
        # The league team "Bullseye 1" plays elsewhere that day: no part of it.
        Matchday.objects.create(
            team=team, season=cup_season, opponent="SV Gast", venue="home", date=day
        )
        assert derby.pairs(Matchday.objects.all()) == {a.pk: b.pk, b.pk: a.pk}

    def test_no_captains_and_no_cashier(self, team, cup):
        from app.accounts.forms import UserCreateForm
        from app.teams.forms import CashierForm

        assert list(UserCreateForm().fields["team"].queryset) == [team]
        assert list(CashierForm().fields["team"].queryset) == [team]


@pytest.mark.django_db
class TestCupTeamNuligaDarthelfer:
    def test_keeps_its_darthelfer_name(self, admin_client):
        admin_client.post(
            reverse("teams:team_create"),
            {"name": "Wildboars", "is_cup": "on", "league_name": "Wildboars II"},
        )
        assert Team.objects.get(name="Wildboars").league_name == "Wildboars II"

    def test_not_in_nuliga(self, team, cup):
        from app.matchdays.forms import SeasonForm

        assert SeasonForm().nuliga_teams == [team]

    def test_darthelfer_links_it_by_its_darthelfer_name(self, cup_season, cup):
        from unittest import mock

        cup.league_name = "Bullseye Pokal"
        cup.save()
        md = Matchday.objects.create(
            team=cup, season=cup_season, opponent="DC Eicha", venue="away", date=date(2026, 12, 5)
        )
        event = {
            "id": "cup1",
            "bezeichnung": "DC Eicha vs. Bullseye Pokal",
            "beginnString": "05.12.2026",
            "beginnMitUhrzeitString": "05.12.2026 19:00",
            "turniersystem": "LIGASPIELTAG",
            "eventOperatorId": "club-a",
        }
        answers = {
            "/api/public/tournaments/v2": {"tournaments": [event], "liveTournaments": []},
            "/api/public/eventoperator/": {},
            "/api/public/eventoperators": {"eventOperators": []},
        }

        def fetch(path, payload=None):
            for prefix, answer in answers.items():
                if path.startswith(prefix):
                    return answer
            raise darthelfer.DarthelferError("not found")

        with mock.patch.object(darthelfer, "fetch_json", side_effect=fetch):
            assert darthelfer.link_season(cup_season) == 1
        md.refresh_from_db()
        assert md.darthelfer_id == "cup1"

    def test_our_side_by_its_darthelfer_name(self, cup_season, cup):
        cup.league_name = "Bullseye Pokal"
        cup.save()
        md = Matchday(team=cup, opponent="DC Eicha", venue="home")
        main = {"mannschaftHeim": "DC Eicha", "mannschaftGast": "Bullseye Pokal"}
        own = darthelfer._names()[cup.pk]
        assert darthelfer.home_is_ours(md, main, own) is False
