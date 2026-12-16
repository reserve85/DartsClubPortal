"""The club logo as app icon: browser tab, iPhone home screen, web app manifest."""

import io
import json

import pytest
from django.urls import reverse
from PIL import Image

from app.core import branding


def _png(color, size=(300, 120)):
    buffer = io.BytesIO()
    Image.new("RGBA", size, color).save(buffer, "PNG")
    return buffer.getvalue()


@pytest.fixture
def media(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    return tmp_path


class TestIconFiles:
    def test_no_logo_no_icon(self, media, client):
        assert branding.icon_urls() == {}
        assert branding.icon_path(180) is None
        assert client.get(reverse("app_icon", args=[180])).status_code == 404

    def test_square_opaque_icon_from_the_light_logo(self, media, client):
        branding.save_logo("light", _png((200, 30, 30, 255)))
        response = client.get(reverse("app_icon", args=[180]))
        assert response.status_code == 200
        assert response["Content-Type"] == "image/png"
        image = Image.open(io.BytesIO(response.content))
        assert image.size == (180, 180)
        assert image.mode == "RGB"  # iOS would fill transparency black
        assert image.getpixel((2, 2)) == (255, 255, 255)  # white margin
        assert image.getpixel((90, 90)) == (200, 30, 30)  # the artwork

    def test_dark_only_logo_sits_on_the_dark_background(self, media):
        branding.save_logo("dark", _png((240, 240, 240, 255)))
        image = Image.open(branding.icon_path(192))
        assert image.size == (192, 192)
        assert image.getpixel((2, 2)) == branding.ICON_DARK_BACKGROUND[:3]

    def test_unknown_size_is_not_served(self, media, client):
        branding.save_logo("light", _png((200, 30, 30, 255)))
        assert client.get(reverse("app_icon", args=[77])).status_code == 404

    def test_removing_the_light_logo_falls_back_to_the_dark_one(self, media):
        branding.save_logo("light", _png((200, 30, 30, 255)))
        branding.save_logo("dark", _png((240, 240, 240, 255)))
        assert Image.open(branding.icon_path(180)).getpixel((2, 2)) == (255, 255, 255)
        branding.remove_logo("light")
        assert (
            Image.open(branding.icon_path(180)).getpixel((2, 2))
            == (branding.ICON_DARK_BACKGROUND[:3])
        )
        branding.remove_logo("dark")
        assert branding.icon_urls() == {}


class TestManifest:
    def test_manifest_lists_the_icons(self, media, client, settings):
        settings.SITE_NAME = "Test Club"
        branding.save_logo("light", _png((200, 30, 30, 255)))
        response = client.get(reverse("web_manifest"))
        assert response.status_code == 200
        assert response["Content-Type"] == "application/manifest+json"
        data = json.loads(response.content)
        assert data["name"] == "Test Club"
        assert data["display"] == "standalone"
        assert [icon["sizes"] for icon in data["icons"]] == ["192x192", "512x512"]
        assert client.get(data["icons"][1]["src"]).status_code == 200

    def test_manifest_without_logo_has_no_icons(self, media, client):
        data = json.loads(client.get(reverse("web_manifest")).content)
        assert data["icons"] == []


@pytest.mark.django_db
class TestPageHead:
    def test_head_carries_the_icons_when_a_logo_is_uploaded(self, media, client):
        branding.save_logo("light", _png((200, 30, 30, 255)))
        html = client.get(reverse("account_login")).content.decode()
        assert 'rel="apple-touch-icon"' in html
        assert reverse("app_icon", args=[180]) in html
        assert reverse("web_manifest") in html

    def test_head_without_logo_stays_as_before(self, media, client):
        html = client.get(reverse("account_login")).content.decode()
        assert "apple-touch-icon" not in html
        assert 'rel="manifest"' not in html
