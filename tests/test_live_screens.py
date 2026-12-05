"""Live screens: /live/ on a screen without an account, approved by a member."""

from datetime import timedelta

import pytest
from django.test import Client
from django.utils import timezone

from app.core import live_screens
from app.core.models import AuditAction, AuditLog, LivePairing, LiveScreen
from app.matchdays.models import Season
from tests.conftest import inertia_props


@pytest.fixture
def season(db, team, other_team):
    s = Season.objects.create(name="2026/2027", is_default=True)
    s.teams.set([team, other_team])
    return s


@pytest.fixture
def member(player_user):
    client = Client()
    client.force_login(player_user)
    return client


def _component(response) -> str:
    import html
    import json
    import re

    text = response.content.decode()
    match = re.search(
        r'<script data-page="app" type="application/json">(.*?)</script>', text, re.DOTALL
    )
    if match:
        return json.loads(match.group(1))["component"]
    match = re.search(r'data-page="([^"]*)"', text)
    return json.loads(html.unescape(match.group(1)))["component"]


def _screen_client(member) -> tuple[Client, LiveScreen]:
    """A screen that showed its code, was approved and collected its pass."""
    screen_client = Client()
    props = inertia_props(screen_client.get("/live/"))
    member.post(f"/live/pair/{props['code']}/", {"name": "Vereinsheim"})
    assert screen_client.get("/live/pair/status/").json() == {"state": "approved"}
    return screen_client, LiveScreen.objects.get()


@pytest.mark.django_db
class TestPairing:
    def test_anonymous_live_shows_the_code(self, client, season):
        response = client.get("/live/")
        assert response.status_code == 200
        assert _component(response) == "LivePair"
        props = inertia_props(response)
        assert len(props["code"]) == 7 and props["code"][3] == "-"
        assert props["qr"].startswith("data:image/png;base64,")
        assert props["approveUrl"].endswith(f"/live/pair/{props['code'].replace('-', '')}/")
        assert live_screens.PAIR_COOKIE in response.cookies
        assert response.cookies[live_screens.PAIR_COOKIE]["httponly"]

    def test_the_same_screen_keeps_its_code(self, client, season):
        first = inertia_props(client.get("/live/"))["code"]
        assert inertia_props(client.get("/live/"))["code"] == first
        assert LivePairing.objects.count() == 1

    def test_only_hashes_are_stored(self, client, season):
        response = client.get("/live/")
        secret = response.cookies[live_screens.PAIR_COOKIE].value
        pairing = LivePairing.objects.get()
        assert secret not in pairing.secret_hash
        assert pairing.secret_hash == live_screens._hash(secret)

    def test_waiting(self, client, season):
        client.get("/live/")
        assert client.get("/live/pair/status/").json() == {"state": "waiting"}

    def test_no_cookie_is_expired(self, client):
        assert client.get("/live/pair/status/").json() == {"state": "expired"}

    def test_too_many_waiting(self, client, season, monkeypatch):
        monkeypatch.setattr(live_screens, "MAX_WAITING", 0)
        props = inertia_props(client.get("/live/"))
        assert props["busy"] is True
        assert props["code"] == ""


@pytest.mark.django_db
class TestApprove:
    def test_approve_needs_login(self, client, season):
        code = inertia_props(client.get("/live/"))["code"]
        response = Client().get(f"/live/pair/{code}/")
        assert response.status_code == 302
        assert "/accounts/login/" in response["Location"]

    def test_any_member_may_approve(self, client, member, player_user, season):
        code = inertia_props(client.get("/live/"))["code"]
        props = inertia_props(member.get(f"/live/pair/{code}/"))
        assert props["valid"] is True
        assert props["code"] == code
        response = member.post(f"/live/pair/{code}/", {"name": "Vereinsheim"})
        assert response.status_code == 302
        screen = LiveScreen.objects.get()
        assert screen.name == "Vereinsheim"
        assert screen.approved_by == player_user
        assert screen.token_hash is None
        log = AuditLog.objects.get(action=AuditAction.LIVE_SCREEN_APPROVED)
        assert log.user == player_user

    def test_code_without_dash_and_lowercase(self, client, member, season):
        code = inertia_props(client.get("/live/"))["code"]
        assert inertia_props(member.get(f"/live/pair/{code.lower()}/"))["valid"] is True

    def test_empty_name_gets_a_default(self, client, member, season):
        code = inertia_props(client.get("/live/"))["code"]
        member.post(f"/live/pair/{code}/", {"name": "  "})
        assert LiveScreen.objects.get().name

    def test_unknown_code(self, member, season):
        assert inertia_props(member.get("/live/pair/AAAAAA/"))["valid"] is False
        member.post("/live/pair/AAAAAA/", {"name": "x"})
        assert not LiveScreen.objects.exists()

    def test_expired_code(self, client, member, season):
        code = inertia_props(client.get("/live/"))["code"]
        LivePairing.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        assert inertia_props(member.get(f"/live/pair/{code}/"))["valid"] is False
        member.post(f"/live/pair/{code}/", {"name": "x"})
        assert not LiveScreen.objects.exists()
        assert client.get("/live/pair/status/").json() == {"state": "expired"}

    def test_a_code_is_approved_once(self, client, member, season):
        code = inertia_props(client.get("/live/"))["code"]
        member.post(f"/live/pair/{code}/", {"name": "A"})
        member.post(f"/live/pair/{code}/", {"name": "B"})
        assert list(LiveScreen.objects.values_list("name", flat=True)) == ["A"]


@pytest.mark.django_db
class TestPass:
    def test_the_pass_is_handed_out_once(self, member, season):
        screen_client, screen = _screen_client(member)
        token = screen_client.cookies[live_screens.PASS_COOKIE].value
        assert screen.token_hash == live_screens._hash(token)
        assert not LivePairing.objects.exists()
        # A second poll (another device with the old pairing cookie) gets nothing.
        assert screen_client.get("/live/pair/status/").json() == {"state": "expired"}

    def test_the_pass_shows_the_tv_view(self, member, season):
        screen_client, _ = _screen_client(member)
        response = screen_client.get("/live/")
        assert _component(response) == "LiveTicker"
        props = inertia_props(response)
        assert props["tv"] is True
        assert props["screen"] is True
        assert props["auth"]["user"] is None
        assert props["nav"] == []
        # The pass slides: set again with every visit.
        assert live_screens.PASS_COOKIE in response.cookies
        assert "sessionid" not in response.cookies

    def test_the_pass_opens_nothing_else(self, member, season):
        screen_client, _ = _screen_client(member)
        for url in [
            "/overview/",
            "/schedule/",
            "/players/",
            "/teams/",
            "/live/screens/",
            "/audit/",
        ]:
            response = screen_client.get(url)
            assert response.status_code in (302, 403, 404), url
        assert screen_client.get("/live/1/stats/").status_code in (302, 403, 404)

    def test_signed_in_member_sees_the_normal_ticker(self, member, season):
        props = inertia_props(member.get("/live/"))
        assert props["tv"] is False
        assert props["screen"] is False
        assert props["liveUrl"] == "http://testserver/live/"

    def test_revoke(self, member, player_user, season):
        screen_client, screen = _screen_client(member)
        props = inertia_props(member.get("/live/screens/"))
        assert [s["name"] for s in props["screens"]] == ["Vereinsheim"]
        member.post(props["screens"][0]["revokeUrl"])
        screen.refresh_from_db()
        assert screen.revoked_at is not None
        assert screen.token_hash is None
        assert _component(screen_client.get("/live/")) == "LivePair"
        assert inertia_props(member.get("/live/screens/"))["screens"] == []
        assert AuditLog.objects.filter(action=AuditAction.LIVE_SCREEN_REVOKED).exists()

    def test_revoke_needs_login(self, member, season):
        _, screen = _screen_client(member)
        Client().post(f"/live/screens/{screen.pk}/revoke/")
        screen.refresh_from_db()
        assert screen.revoked_at is None

    def test_pass_expires_after_90_days_unused(self, member, season):
        screen_client, screen = _screen_client(member)
        LiveScreen.objects.filter(pk=screen.pk).update(
            last_seen_at=timezone.now() - timedelta(days=live_screens.VALID_DAYS, minutes=1)
        )
        assert _component(screen_client.get("/live/")) == "LivePair"
        assert inertia_props(member.get("/live/screens/"))["screens"] == []

    def test_use_keeps_the_pass_alive(self, member, season):
        screen_client, screen = _screen_client(member)
        LiveScreen.objects.filter(pk=screen.pk).update(
            last_seen_at=timezone.now() - timedelta(days=live_screens.VALID_DAYS - 1)
        )
        assert _component(screen_client.get("/live/")) == "LiveTicker"
        screen.refresh_from_db()
        assert timezone.now() - screen.last_seen_at < timedelta(minutes=1)

    def test_forged_pass(self, client, season):
        client.cookies[live_screens.PASS_COOKIE] = "forged"
        assert _component(client.get("/live/")) == "LivePair"

    def test_screens_list_needs_login(self, client):
        assert client.get("/live/screens/").status_code == 302
