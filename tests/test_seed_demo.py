"""seed_demo fills an empty portal, league play included (invented names)."""

import pytest
from django.core.management import call_command
from django.utils import timezone

from app.matchdays import darthelfer
from app.matchdays.models import Matchday, NuligaLink
from app.matchdays.nuliga_table import standings


@pytest.mark.django_db
def test_seed_demo_with_league_play():
    call_command("seed_demo", years=1, matches=60)
    today = timezone.localdate()
    links = NuligaLink.objects.all()
    assert links.count() == 4 and all(link.table["rows"] for link in links)
    live = Matchday.objects.filter(date=today, darthelfer_data__state=darthelfer.LIVE)
    assert live.count() == 2
    info = darthelfer.row_info(live.first())
    assert info["live"] and info["score"]
    # Every team has a coming matchday; places are shown on the overview.
    for link in links:
        assert Matchday.objects.filter(team=link.team, date__gt=today).exists()
    assert {row["rank"] for row in standings()} == {"1", "2", "4", "6"}
