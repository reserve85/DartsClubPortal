"""Approval page after the decision; the name from the sign-up; the mail logo."""

import io

import pytest
from django.urls import reverse
from PIL import Image

from app.accounts.models import ApprovalStatus
from app.core import branding
from tests.conftest import inertia_props


@pytest.mark.django_db
class TestApproval:
    def test_shows_the_name_given_at_registration(self, admin_client, pending_user):
        pending_user.full_name = "Simon Reuss"
        pending_user.save()
        props = inertia_props(
            admin_client.get(reverse("accounts:approval", args=[pending_user.pk]))
        )
        assert props["pendingUser"]["name"] == "Simon Reuss"

    def test_decided_link_leads_to_the_account(self, admin_client, pending_user):
        pending_user.approval_status = ApprovalStatus.APPROVED
        pending_user.save()
        url = reverse("accounts:approval", args=[pending_user.pk])
        response = admin_client.get(url)
        assert response.status_code == 302
        assert response["Location"] == reverse("accounts:user_update", args=[pending_user.pk])
        # A second decision is not possible either.
        admin_client.post(url, {"action": "reject"})
        pending_user.refresh_from_db()
        assert pending_user.approval_status == ApprovalStatus.APPROVED

    def test_rejected_cannot_be_approved_by_the_old_link(self, admin_client, pending_user):
        pending_user.approval_status = ApprovalStatus.REJECTED
        pending_user.save()
        admin_client.post(
            reverse("accounts:approval", args=[pending_user.pk]), {"action": "approve"}
        )
        pending_user.refresh_from_db()
        assert pending_user.approval_status == ApprovalStatus.REJECTED


def _png(color, size=(300, 120)):
    buffer = io.BytesIO()
    Image.new("RGBA", size, color).save(buffer, "PNG")
    return buffer.getvalue()


class TestMailLogo:
    def test_logo_on_its_round_background_as_one_picture(self, settings, tmp_path, client):
        settings.MEDIA_ROOT = str(tmp_path)
        assert branding.mail_logo_url() == ""
        branding.save_logo("light", _png((200, 30, 30, 255)))
        url = branding.mail_logo_url()
        assert url.startswith(reverse("club_logo", args=["mail"]))
        image = Image.open(branding.mail_logo_path())
        assert image.size == (branding.MAIL_SIZE, branding.MAIL_SIZE)
        # Corner outside the circle: transparent; edge inside: white circle;
        # centre: the logo.
        assert image.getpixel((0, 0))[3] == 0
        assert image.getpixel((branding.MAIL_SIZE // 2, 4))[:3] == (255, 255, 255)
        assert image.getpixel((branding.MAIL_SIZE // 2, branding.MAIL_SIZE // 2))[:3] == (
            200,
            30,
            30,
        )
        response = client.get(url)
        assert response.status_code == 200 and response["Content-Type"] == "image/png"

    def test_dark_logo_sits_on_the_band_without_a_circle(self, settings, tmp_path):
        settings.MEDIA_ROOT = str(tmp_path)
        branding.save_logo("dark", _png((240, 240, 240, 255), size=(100, 200)))
        image = Image.open(branding.mail_logo_path())
        assert image.getpixel((2, 2))[3] == 0  # transparent next to the logo
        centre = branding.MAIL_SIZE // 2
        assert image.getpixel((centre, centre))[:3] == (240, 240, 240)
