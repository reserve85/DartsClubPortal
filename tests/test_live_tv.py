"""TV view of the live ticker (?tv=1): a screen in the club house."""

from datetime import timedelta

import pytest
from django.utils import timezone

from app.matchdays.models import Matchday, Season
from tests.conftest import inertia_props


@pytest.fixture
def season(db, team, other_team):
    s = Season.objects.create(name="2026/2027", is_default=True)
    s.teams.set([team, other_team])
    return s


@pytest.mark.django_db
class TestTvView:
    def test_normal_ticker_is_no_tv(self, admin_client, season):
        props = inertia_props(admin_client.get("/live/"))
        assert props["tv"] is False
        assert props["upcoming"] == []

    def test_nobody_plays_today_shows_the_next_matchdays(self, admin_client, season, team):
        today = timezone.localdate()
        Matchday.objects.create(
            team=team, season=season, opponent="SV Gast", date=today + timedelta(days=3)
        )
        props = inertia_props(admin_client.get("/live/?tv=1"))
        assert props["tv"] is True
        assert props["matchdays"] == []
        assert [r["opponent"] for r in props["upcoming"]] == ["SV Gast"]

    def test_matchday_today_no_upcoming_list(self, admin_client, season, team):
        today = timezone.localdate()
        Matchday.objects.create(team=team, season=season, opponent="SV Heute", date=today)
        Matchday.objects.create(
            team=team, season=season, opponent="SV Gast", date=today + timedelta(days=3)
        )
        props = inertia_props(admin_client.get("/live/?tv=1"))
        assert [m["opponent"] for m in props["matchdays"]] == ["SV Heute"]
        assert props["upcoming"] == []

    def test_tv_keeps_the_session_alive(self, admin_client, season):
        # Every update of the TV view renews the session cookie (two weeks
        # from the last update), so the screen stays signed in.
        response = admin_client.get("/live/?tv=1")
        assert "sessionid" in response.cookies
        assert "sessionid" not in admin_client.get("/live/").cookies

    def test_anonymous_gets_the_pairing_page(self, client, season):
        # Without an account the screen shows a code to approve it (live screens).
        response = client.get("/live/?tv=1")
        assert response.status_code == 200
        assert "matchdays" not in inertia_props(response)
