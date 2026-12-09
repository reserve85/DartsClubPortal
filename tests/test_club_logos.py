"""Club logos of other clubs: page, upload, matching, shown in the live ticker."""

import io
from datetime import date
from unittest import mock

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from app.core import branding, club_logos
from app.core.models import AuditAction, AuditLog, ClubLogo
from app.matchdays import darthelfer
from app.matchdays.models import Matchday
from tests.conftest import inertia_props


def _png(color=(200, 30, 30, 255)) -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGBA", (600, 300), color).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture(autouse=True)
def _media(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)


def _upload(client, name, kind="light", data=None):
    return client.post(
        "/club-logos/",
        {
            "action": "upload",
            "name": name,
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
            ("SV Gast", "SV Gast"),
        ],
    )
    def test_club_name(self, team, club):
        assert club_logos.club_name(team) == club

    def test_find_by_club_and_longest_name(self, db):
        a = ClubLogo.objects.create(name="SV Gast", light=True)
        b = ClubLogo.objects.create(name="SV Gast Nord", dark=True)
        logos = club_logos.Logos()
        assert logos.find("SV Gast II")["light"].startswith(f"/club-logos/{a.pk}-light.png")
        assert logos.find("SV Gast Nord 2")["dark"].startswith(f"/club-logos/{b.pk}-dark.png")
        assert logos.find("SV Gastelhofen") is None  # whole words only
        assert logos.find("") is None

    def test_own_teams_get_the_club_logo(self, team, settings):
        branding.save_logo("light", _png())
        logos = club_logos.Logos()
        assert logos.find("Bullseye 3") == branding.logo_urls()


@pytest.mark.django_db
class TestPage:
    def test_only_admins_and_captains(self, player_client, captain_client, admin_client):
        assert player_client.get("/club-logos/").status_code == 403
        assert captain_client.get("/club-logos/").status_code == 200
        assert admin_client.get("/club-logos/").status_code == 200

    def test_lists_this_seasons_opponents(self, admin_client, team, season):
        for opponent in ("DJK Dipbach II", "DJK Dipbach III", "SV Gast", "Bullseye 2"):
            Matchday.objects.create(
                team=team, season=season, opponent=opponent, date=date(2026, 12, 11)
            )
        props = inertia_props(admin_client.get("/club-logos/"))
        # One entry per club; our own club is not in the list.
        assert [c["name"] for c in props["clubs"]] == ["DJK Dipbach", "SV Gast"]
        assert all(c["opponent"] and c["id"] is None for c in props["clubs"])

    def test_upload_remove_delete(self, admin_client, admin_user):
        _upload(admin_client, "DJK Dipbach")
        logo = ClubLogo.objects.get()
        assert (logo.name, logo.light, logo.dark, logo.updated_by) == (
            "DJK Dipbach",
            True,
            False,
            admin_user,
        )
        url = club_logos.urls(logo)["light"].split("?")[0]
        response = admin_client.get(url)
        assert response.status_code == 200 and response["Content-Type"] == "image/png"
        from PIL import Image

        assert Image.open(io.BytesIO(response.content)).height == club_logos.HEIGHT

        _upload(admin_client, "djk  dipbach", kind="dark")  # same club, other spelling
        logo.refresh_from_db()
        assert ClubLogo.objects.count() == 1 and logo.dark

        admin_client.post(
            "/club-logos/", {"action": "remove", "name": "DJK Dipbach", "kind": "light"}
        )
        logo.refresh_from_db()
        assert not logo.light and logo.dark
        assert admin_client.get(url).status_code == 404

        admin_client.post("/club-logos/", {"action": "delete", "name": "DJK Dipbach"})
        assert not ClubLogo.objects.exists()
        assert AuditLog.objects.filter(action=AuditAction.CLUB_LOGO_CHANGED).count() == 4

    def test_add_by_hand(self, admin_client):
        admin_client.post("/club-logos/", {"action": "add", "name": "  Dart Hornets "})
        props = inertia_props(admin_client.get("/club-logos/"))
        assert [(c["name"], c["opponent"]) for c in props["clubs"]] == [("Dart Hornets", False)]

    def test_not_a_picture(self, admin_client):
        _upload(admin_client, "SV Gast", data=b"no picture")
        assert not ClubLogo.objects.filter(light=True).exists()

    def test_files_are_public(self, client, admin_client):
        _upload(admin_client, "SV Gast")
        logo = ClubLogo.objects.get()
        assert client.get(f"/club-logos/{logo.pk}-light.png").status_code == 200
        assert client.get(f"/club-logos/{logo.pk}-other.png").status_code == 404

    def test_in_the_backup(self, admin_client):
        from app.backup.views import MEDIA_FOLDERS

        assert "club_logos" in MEDIA_FOLDERS


@pytest.mark.django_db
def test_logos_in_the_live_ticker(player_client, team, season, settings):
    settings.DARTHELFER_SYNC = False
    Matchday.objects.create(
        team=team, season=season, opponent="DJK Dipbach II", date=timezone.localdate()
    )
    ClubLogo.objects.create(name="DJK Dipbach", light=True)
    branding.save_logo("dark", _png())
    with mock.patch.object(darthelfer, "fetch_json"):
        [card] = inertia_props(player_client.get("/live/"))["matchdays"]
    assert card["opponentLogo"]["light"].startswith("/club-logos/")
    assert card["teamLogo"] == branding.logo_urls()


@pytest.mark.django_db
def test_link_on_the_live_ticker(player_client, captain_client, settings):
    settings.DARTHELFER_SYNC = False
    assert inertia_props(player_client.get("/live/"))["clubLogosUrl"] is None
    assert inertia_props(captain_client.get("/live/"))["clubLogosUrl"] == "/club-logos/"
