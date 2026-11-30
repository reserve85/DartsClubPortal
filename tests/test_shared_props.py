"""No page may replace the shared props of the layout (menu, links, user).

A page prop with the same name as a shared one (``urls``, ``nav``, ...)
wins over it: on that page the menu lost "My overview", logout and the
settings link.
"""

import pytest
from django.urls import reverse

from app.players.models import Player
from tests.conftest import inertia_props

SHARED = ("site", "auth", "flash", "nav", "i18n", "urls", "counts", "nuligaReport")
MENU_LINKS = ("overview", "settings", "logout", "notifications")


def _check(client, url):
    response = client.get(url)
    assert response.status_code == 200, url
    props = inertia_props(response)
    for key in MENU_LINKS:
        assert props["urls"].get(key), f"{url}: shared urls.{key} is missing"
    assert props["nav"], url


@pytest.mark.django_db
def test_every_menu_page_keeps_the_layout_links(admin_client, team):
    props = inertia_props(admin_client.get(reverse("overview")))
    pages = {i["href"] for g in props["nav"] for i in g["items"]}
    pages |= {
        reverse("notifications:all"),
        reverse("notifications:unread"),
        reverse("accounts:settings"),
        reverse("players:player_detail", args=[Player.objects.create(name="Probe").pk]),
    }
    assert reverse("data_transfer") in pages and reverse("players:player_list") in pages
    for url in sorted(pages):
        _check(admin_client, url)


def test_page_props_do_not_reuse_shared_names():
    """Static guard: views must not pass a prop named like a shared one."""
    import pathlib
    import re

    root = pathlib.Path(__file__).resolve().parents[1] / "app"
    names = "|".join(SHARED)
    clash = re.compile(rf'^\s*"({names})":', re.MULTILINE)
    offenders = []
    for path in root.rglob("*.py"):
        if path.name == "inertia_share.py" or "migrations" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        if "inertia_render" not in text:
            continue
        offenders += [f"{path.relative_to(root)}: {m.group(1)}" for m in clash.finditer(text)]
    assert not offenders, offenders
