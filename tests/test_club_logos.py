"""Other clubs: from nuLiga or by hand, their teams and logos in the live ticker."""

import io
from datetime import date
from unittest import mock

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from app.core import branding, club_logos
from app.core.models import AuditAction, AuditLog, Club, ClubTeam
from app.matchdays import darthelfer, nuliga_clubs
from app.matchdays.models import Matchday, NuligaLink
from tests.conftest import inertia_props

GROUP = "https://bdv-dart.liga.nu/cgi-bin/WebObjects/nuLigaDARTDE.woa/wa/groupPage?championship=UFr&group=1"


def _png(color=(200, 30, 30, 255)) -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGBA", (600, 300), color).save(buf, "PNG")
    return buf.getvalue()


def _group_page(*teams):
    rows = "".join(
        f'<tr><td>{i}</td><td><a href="/cgi-bin/WebObjects/nuLigaDARTDE.woa/wa/teamPortrait?'
        f'teamtable={no}&amp;championship=UFr&amp;group=1">{name}</a></td></tr>'
        for i, (no, name) in enumerate(teams, 1)
    )
    return f'<table class="result-set">{rows}</table>'


def _team_page(club_no, club):
    return (
        '<table class="result-set"><tr><td><b>Club</b></td><td>'
        f'<a href="/cgi-bin/WebObjects/nuLigaDARTDE.woa/wa/clubInfoDisplay?club={club_no}">{club}</a>'
        "</td></tr></table>"
    )


@pytest.fixture(autouse=True)
def _media(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)


def _post(client, **data):
    return client.post("/clubs/", {k: str(v) for k, v in data.items()})


def _upload(client, club, kind="light", data=None):
    return client.post(
        "/clubs/",
        {
            "action": "upload",
            "club": str(club.pk),
            "kind": kind,
            "logo": SimpleUploadedFile("logo.png", data or _png(), "image/png"),
        },
    )


class TestNames:
    @pytest.mark.parametrize(
        ("team", "club"),
        [
            ("DJK Dipbach II", "DJK Dipbach"),
            ("1. DC Regensburg IV", "1. DC Regensburg"),
            ("Oscheff Wildboars (Pokal)", "Oscheff Wildboars"),
            ("Bullseye 1", "Bullseye"),
            ("Sisters of Anarchy 05", "Sisters of Anarchy 05"),
        ],
    )
    def test_club_name(self, team, club):
        assert club_logos.club_name(team) == club


@pytest.mark.django_db
class TestMatching:
    def test_known_team_then_same_club_then_name(self):
        dertingen = Club.objects.create(name="SV 1954 Dertingen e.V.", nuliga_id=4541, light=True)
        ClubTeam.objects.create(club=dertingen, name="SV Dertingen Ducks II", nuliga_id=1)
        gast = Club.objects.create(name="SV Gast", dark=True)
        nord = Club.objects.create(name="SV Gast Nord", light=True)
        logos = club_logos.Logos()
        # The team from nuLiga - its name says nothing about the club.
        assert logos.club_of("SV Dertingen Ducks II") == dertingen.pk
        # Another team of the same club ("... Ducks" + number).
        assert logos.club_of("SV Dertingen Ducks III") == dertingen.pk
        # By the club's name; the longest wins; whole words only.
        assert logos.club_of("SV Gast II") == gast.pk
        assert logos.club_of("SV Gast Nord 2") == nord.pk
        assert logos.club_of("SV Gastelhofen") is None
        assert logos.find("SV Dertingen Ducks II")["light"].startswith(
            f"/club-logos/{dertingen.pk}-"
        )

    def test_same_name_two_clubs(self):
        a = Club.objects.create(name="DC Bulls", nuliga_id=1, light=True)
        b = Club.objects.create(name="DC Bulls", nuliga_id=2, light=True)
        ClubTeam.objects.create(club=a, name="DC Bulls", nuliga_id=11)
        ClubTeam.objects.create(club=b, name="DC Bulls Nord", nuliga_id=12)
        logos = club_logos.Logos()
        assert logos.club_of("DC Bulls") == a.pk
        assert logos.club_of("DC Bulls Nord") == b.pk

    def test_choice_by_hand(self):
        club = Club.objects.create(name="X", light=True)
        logos = club_logos.Logos()
        assert logos.find("Anything", club.pk)["light"]
        assert logos.find("Anything", "none") is None

    def test_own_teams_get_the_club_logo(self, team):
        branding.save_logo("light", _png())
        assert club_logos.Logos().find("Bullseye 3") == branding.logo_urls()


@pytest.mark.django_db
class TestNuliga:
    def test_learn_clubs_of_a_group(self, team):
        page = _group_page((1, "Bullseye 1"), (2, "SV Dertingen Ducks II"), (3, "DJK Dipbach"))
        pages = {
            "teamtable=2": _team_page(4541, "SV 1954 Dertingen e.V."),
            "teamtable=3": _team_page(77, "DJK Dipbach e.V."),
        }

        def fetch(url):
            return next(v for k, v in pages.items() if k in url)

        with mock.patch("app.matchdays.nuliga._fetch", side_effect=fetch) as read:
            assert nuliga_clubs.learn(page, GROUP, nuliga_clubs.own_team_names()) == 2
        assert read.call_count == 2  # our own team is not read
        assert ClubTeam.objects.get(name="SV Dertingen Ducks II").club.nuliga_id == 4541
        # Known now: not read again.
        with mock.patch("app.matchdays.nuliga._fetch") as read:
            assert nuliga_clubs.learn(page, GROUP, nuliga_clubs.own_team_names()) == 0
        read.assert_not_called()

    def test_by_hand_wins(self, admin_user):
        mine = Club.objects.create(name="Mine")
        club_logos.assign(mine, "DJK Dipbach", admin_user)
        page = _group_page((3, "DJK Dipbach"))
        with mock.patch(
            "app.matchdays.nuliga._fetch", return_value=_team_page(77, "DJK Dipbach e.V.")
        ):
            nuliga_clubs.learn(page, GROUP)
        team = ClubTeam.objects.get(name="DJK Dipbach")
        assert (team.club, team.manual, team.nuliga_id) == (mine, True, 3)

    def test_new_numbers_keep_the_club(self):
        """A new season: new team numbers, same club - logo stays."""
        club = Club.objects.create(name="SV 1954 Dertingen e.V.", nuliga_id=4541, light=True)
        ClubTeam.objects.create(club=club, name="SV Dertingen Ducks II", nuliga_id=1)
        page = _group_page((901, "SV Dertingen Ducks II"))
        with mock.patch(
            "app.matchdays.nuliga._fetch", return_value=_team_page(4541, "SV 1954 Dertingen e.V.")
        ):
            nuliga_clubs.learn(page, GROUP)
        team = ClubTeam.objects.get()
        assert (team.club, team.nuliga_id, Club.objects.count()) == (club, 901, 1)

    def test_new_club_number_keeps_the_logo(self):
        club = Club.objects.create(name="SV 1954 Dertingen e.V.", nuliga_id=4541, light=True)
        ClubTeam.objects.create(club=club, name="SV Dertingen Ducks II", nuliga_id=1)
        page = _group_page((901, "SV Dertingen Ducks II"))
        with mock.patch(
            "app.matchdays.nuliga._fetch", return_value=_team_page(9999, "SV 1954 Dertingen e.V.")
        ):
            nuliga_clubs.learn(page, GROUP)
        club.refresh_from_db()
        assert (club.nuliga_id, club.light, Club.objects.count()) == (9999, True, 1)

    def test_number_given_to_another_team(self):
        old = Club.objects.create(name="Old", nuliga_id=1)
        ClubTeam.objects.create(club=old, name="Old Team", nuliga_id=5)
        page = _group_page((5, "New Team"))
        with mock.patch("app.matchdays.nuliga._fetch", return_value=_team_page(2, "New e.V.")):
            assert nuliga_clubs.learn(page, GROUP) == 1
        assert ClubTeam.objects.get(name="New Team").nuliga_id == 5
        assert ClubTeam.objects.get(name="Old Team").nuliga_id is None

    def test_same_club_name_other_club_stays_apart(self):
        """Another club of the same name (new number, other team): its own club."""
        a = Club.objects.create(name="DC Bulls", nuliga_id=1, light=True)
        ClubTeam.objects.create(club=a, name="DC Bulls", nuliga_id=11)
        page = _group_page((12, "Bulls Nord"))
        with mock.patch("app.matchdays.nuliga._fetch", return_value=_team_page(2, "DC Bulls")):
            nuliga_clubs.learn(page, GROUP)
        assert Club.objects.count() == 2
        a.refresh_from_db()
        assert a.nuliga_id == 1

    def test_read_with_the_league_table(self, team, season):
        from app.matchdays import nuliga_table

        link = NuligaLink.objects.create(
            team=team,
            season=season,
            team_url="https://bdv-dart.liga.nu/cgi-bin/WebObjects/nuLigaDARTDE.woa/wa/teamPortrait?teamtable=1&championship=UFr&group=1",
        )
        with (
            mock.patch("app.matchdays.nuliga._fetch", return_value=_group_page((2, "SV Gast"))),
            mock.patch.object(nuliga_table, "parse_group", return_value={"rows": [{"team": "x"}]}),
            mock.patch.object(nuliga_clubs, "learn") as learn,
        ):
            assert nuliga_table.refresh_table(link)
        learn.assert_called_once()


@pytest.mark.django_db
class TestPage:
    def test_only_portal_admins(self, player_client, captain_client, admin_client):
        assert player_client.get("/clubs/").status_code == 403
        assert captain_client.get("/clubs/").status_code == 403
        assert _post(captain_client, action="add_club", name="X").status_code == 403
        assert admin_client.get("/clubs/").status_code == 200

    def test_clubs_and_open_teams(self, admin_client, team, season):
        club = Club.objects.create(name="SV 1954 Dertingen e.V.", nuliga_id=4541)
        ClubTeam.objects.create(club=club, name="SV Dertingen Ducks II", nuliga_id=1)
        for opponent in ("SV Dertingen Ducks II", "DJK Leutershausen", "Bullseye 2"):
            Matchday.objects.create(
                team=team, season=season, opponent=opponent, date=date(2026, 12, 11)
            )
        props = inertia_props(admin_client.get("/clubs/"))
        assert [
            (c["name"], c["nuliga"], [t["name"] for t in c["teams"]]) for c in props["clubs"]
        ] == [("SV 1954 Dertingen e.V.", True, ["SV Dertingen Ducks II"])]
        # Not in our nuLiga leagues (e.g. cup) - and not our own team.
        assert props["openTeams"] == [{"name": "DJK Leutershausen", "club": "DJK Leutershausen"}]

    def test_new_club_for_an_open_team(self, admin_client):
        """DJK Dipbach II without a club: the club is "DJK Dipbach"."""
        _post(admin_client, action="add_club", name="DJK Dipbach", team="DJK Dipbach II")
        club = Club.objects.get()
        assert (club.name, [t.name for t in club.teams.all()]) == (
            "DJK Dipbach",
            ["DJK Dipbach II"],
        )
        assert club_logos.Logos().club_of("DJK Dipbach III") == club.pk

    def test_add_assign_unassign_rename_delete(self, admin_client):
        _post(
            admin_client, action="add_club", name="DJK Leutershausen e.V.", team="DJK Leutershausen"
        )
        club = Club.objects.get()
        assert [t.name for t in club.teams.all()] == ["DJK Leutershausen"]
        _post(admin_client, action="assign", club=club.pk, name="DJK Leutershausen II")
        team = ClubTeam.objects.get(name="DJK Leutershausen II")
        assert team.manual
        _post(admin_client, action="unassign", club=club.pk, team=team.pk)
        assert not ClubTeam.objects.filter(pk=team.pk).exists()
        _post(admin_client, action="rename", club=club.pk, name="DJK 1920 Leutershausen")
        club.refresh_from_db()
        assert club.name == "DJK 1920 Leutershausen"
        _post(admin_client, action="delete", club=club.pk)
        assert not Club.objects.exists()
        assert AuditLog.objects.filter(action=AuditAction.CLUB_CHANGED).count() == 6

    def test_assign_moves_the_team(self, admin_client):
        a = Club.objects.create(name="A", nuliga_id=1)
        b = Club.objects.create(name="B")
        ClubTeam.objects.create(club=a, name="Team X", nuliga_id=9)
        _post(admin_client, action="assign", club=b.pk, name="team  x")
        team = ClubTeam.objects.get()
        assert (team.club, team.manual) == (b, True)

    def test_clubs_from_nuliga_stay(self, admin_client):
        club = Club.objects.create(name="From nuLiga", nuliga_id=5)
        _post(admin_client, action="delete", club=club.pk)
        _post(admin_client, action="rename", club=club.pk, name="Other")
        club.refresh_from_db()
        assert club.name == "From nuLiga"

    def test_logo_upload_and_remove(self, admin_client, client):
        club = Club.objects.create(name="DJK Dipbach e.V.")
        _upload(admin_client, club)
        club.refresh_from_db()
        assert club.light and not club.dark
        url = club_logos.urls(club)["light"].split("?")[0]
        response = client.get(url)  # public: the live screens show it
        assert response.status_code == 200 and response["Content-Type"] == "image/png"
        from PIL import Image

        assert Image.open(io.BytesIO(response.content)).height == club_logos.HEIGHT
        _post(admin_client, action="remove", club=club.pk, kind="light")
        club.refresh_from_db()
        assert not club.light
        assert client.get(url).status_code == 404

    def test_not_a_picture(self, admin_client):
        club = Club.objects.create(name="X")
        _upload(admin_client, club, data=b"no picture")
        club.refresh_from_db()
        assert not club.light

    def test_sync_button(self, admin_client):
        with mock.patch.object(nuliga_clubs, "sync_all", return_value=3) as sync:
            _post(admin_client, action="sync")
        sync.assert_called_once()

    def test_in_the_backup(self):
        from app.backup.views import MEDIA_FOLDERS

        assert "club_logos" in MEDIA_FOLDERS


@pytest.mark.django_db
def test_logos_in_the_live_ticker(player_client, team, season, settings):
    settings.DARTHELFER_SYNC = False
    Matchday.objects.create(
        team=team, season=season, opponent="SV Dertingen Ducks II", date=timezone.localdate()
    )
    club = Club.objects.create(name="SV 1954 Dertingen e.V.", nuliga_id=4541, light=True)
    ClubTeam.objects.create(club=club, name="SV Dertingen Ducks II", nuliga_id=1)
    branding.save_logo("dark", _png())
    with mock.patch.object(darthelfer, "fetch_json"):
        [card] = inertia_props(player_client.get("/live/"))["matchdays"]
    assert card["opponentLogo"]["light"].startswith(f"/club-logos/{club.pk}-")
    assert card["teamLogo"] == branding.logo_urls()


@pytest.mark.django_db
def test_logos_in_schedule_and_overview(player_client, team, season):
    """A game's statistics show each player's team: the rows carry the logos."""
    Matchday.objects.create(
        team=team, season=season, opponent="SV Dertingen Ducks II", date=timezone.localdate()
    )
    club = Club.objects.create(name="SV 1954 Dertingen e.V.", nuliga_id=4541, light=True)
    ClubTeam.objects.create(club=club, name="SV Dertingen Ducks II", nuliga_id=1)
    branding.save_logo("dark", _png())
    [row] = inertia_props(player_client.get("/schedule/"))["rows"]
    assert row["opponentLogo"]["light"].startswith(f"/club-logos/{club.pk}-")
    assert row["teamLogo"] == branding.logo_urls()
    props = inertia_props(player_client.get("/overview/"))
    [nxt] = props["nextMatchdays"]
    assert nxt["opponentLogo"]["light"].startswith(f"/club-logos/{club.pk}-")
