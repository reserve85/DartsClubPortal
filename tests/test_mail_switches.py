"""Every e-mail that is not strictly transactional can be switched off."""

import pytest
from django.core import mail
from django.urls import reverse

from app.matchdays import nuliga
from app.notifications import unsubscribe
from app.notifications.services import NotificationService
from tests.conftest import inertia_props
from tests.test_nuliga import AWAY, HOME, _feed, _serve, link, season  # noqa: F401


def _fields(client):
    return set(inertia_props(client.get(reverse("accounts:settings")))["fields"])


@pytest.mark.django_db
class TestSettingsShowWhatYouGet:
    def test_player_sees_no_staff_mails(self, player_client):
        fields = _fields(player_client)
        assert {"repayment_notify", "club_news_optin"} <= fields
        assert not {"schedule_notify", "admin_notify", "system_notify"} & fields

    def test_captain_gets_schedule_changes(self, captain_client):
        fields = _fields(captain_client)
        assert "schedule_notify" in fields and "admin_notify" not in fields

    def test_admin_gets_registrations(self, admin_client):
        assert {"schedule_notify", "admin_notify"} <= _fields(admin_client)

    def test_switching_off_is_saved(self, captain_client, captain_user):
        data = {
            "preferred_language": "de",
            "preferred_theme": "auto",
            "penalty_notify_mode": "daily",
            "penalty_notify_time": "08:00",
            "repayment_notify": "True",
            "club_news_optin": "False",
            "schedule_notify": "False",
        }
        captain_client.post(reverse("accounts:settings"), data)
        captain_user.refresh_from_db()
        assert captain_user.schedule_notify is False


@pytest.mark.django_db
def test_nuliga_changes_mail_respects_the_switch(link, captain_user):  # noqa: F811
    captain_user.schedule_notify = False
    captain_user.save()
    with _serve(_feed(HOME, AWAY)):
        nuliga.sync_link(link)
    mail.outbox.clear()
    with _serve(_feed(HOME.replace("20270109T140000", "20270110T150000"))):
        nuliga.sync_link(link)
    assert mail.outbox == []
    # The message in the app still comes.
    from notifications.models import Notification

    assert Notification.objects.filter(recipient=captain_user).count() == 2


@pytest.mark.django_db
def test_nuliga_changes_mail_has_an_unsubscribe_link(link, captain_user):  # noqa: F811
    with _serve(_feed(HOME, AWAY)):
        nuliga.sync_link(link)
    mail.outbox.clear()
    with _serve(_feed(HOME.replace("20270109T140000", "20270110T150000"))):
        nuliga.sync_link(link)
    [message] = mail.outbox
    assert "/unsubscribe/" in message.body or "abmelden" in message.body.lower()


@pytest.mark.django_db
def test_registration_mail_skips_admins_who_switched_it_off(settings, admin_user, player_user):
    settings.SUPPORT_EMAIL = ""
    admin_user.admin_notify = False
    admin_user.save()
    mail.outbox.clear()
    NotificationService().send_registration_received(player_user)
    assert all(admin_user.email not in m.to + m.bcc for m in mail.outbox)


@pytest.mark.django_db
def test_every_switch_has_an_unsubscribe_kind(captain_user):
    for kind in (
        "penalty",
        "repayment",
        "news",
        "elo_match",
        "elo_monthly",
        "schedule",
        "admin",
        "system",
    ):
        user, read = unsubscribe.read_token(unsubscribe.make_token(captain_user, kind))
        assert user == captain_user and read == kind
    unsubscribe.unsubscribe(captain_user, "schedule")
    captain_user.refresh_from_db()
    assert captain_user.schedule_notify is False
