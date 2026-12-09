"""nuLiga league table: group page parsing, results, overview, table page."""

from datetime import date, datetime, timedelta
from unittest import mock

import pytest
from django.urls import reverse
from django.utils import timezone

from app.matchdays import nuliga, nuliga_table
from app.matchdays.models import Matchday, NuligaLink, Season
from tests.conftest import inertia_props

BASE = "https://bdv-dart.liga.nu/cgi-bin/WebObjects/nuLigaDARTDE.woa/wa/"
TEAM_PAGE = BASE + "teamPortrait?teamtable=11&championship=UFr+2026%2F27&group=99"


def _team_row(mark, rank, teamtable, name, points, diff="+4"):
    img = f'<img alt="{mark}" src="/img/up.svg" />' if mark else ""
    return f"""<tr>
      <td>{img}</td><td align="center">{rank}</td>
      <td nowrap="nowrap"><a href="/cgi-bin/WebObjects/nuLigaDARTDE.woa/wa/teamPortrait?teamtable={teamtable}&amp;championship=UFr+2026%2F27&amp;group=99">{name}</a></td>
      <td align="center">5</td><td align="center">4</td><td align="center">0</td><td align="center">1</td>
      <td align="center">50:30</td><td align="center">{diff}</td><td align="center">180:120</td>
      <td align="center">{points}</td>
    </tr>"""


PAGE = f"""<html><body>
<h1>
  Unterfranken 2026/27
  <br />
  3. Bezirksliga West
  <br />
  Tabelle und Spielplan (Aktuell)
</h1>
<h2>Tabelle</h2>
<table class="result-set">
  <tr><th></th><th>Rang</th><th>Team</th><th>Competitions</th><th>S</th><th>U</th><th>N</th>
      <th>Spiele</th><th>+/-</th><th>Legs</th><th>Punkte</th></tr>
  {_team_row("Aufsteiger", 1, 11, "Bullseye", "8:2")}
  {_team_row("", 2, 12, "SV Gast", "6:4")}
  {_team_row("Absteiger", 3, 13, "DC Letzter", "0:10", "-20")}
</table>
<h2>Spielplan (Aktuell)</h2>
<table class="result-set">
  <tr><th>Tag</th><th>Date</th><th>Zeit</th><th>Place</th><th>Runde</th><th>Nr.</th>
      <th>Heimmannschaft</th><th>Gastmannschaft</th><th>Spiele</th></tr>
  <tr><td>Fri</td><td>27.11.2026</td><td>20:00</td><td>1</td><td>5</td><td>18</td>
      <td>SV Gast</td><td>Bullseye</td><td>3:13</td></tr>
  <tr><td></td><td></td><td>20:00</td><td>1</td><td>5</td><td>19</td>
      <td>DC Letzter</td><td>Other</td><td>8:8</td></tr>
  <tr><td>Sat</td><td>05.12.2026</td><td>19:00</td><td>1</td><td>6</td><td>20</td>
      <td>Bullseye</td><td>DC Letzter</td><td></td></tr>
</table>
</body></html>"""


@pytest.fixture
def season(db, team):
    return Season.objects.create(name="2026/2027", is_default=True)


@pytest.fixture
def link(season, team):
    return NuligaLink.objects.create(
        season=season, team=team, team_url=TEAM_PAGE, nuliga_name="Bullseye"
    )


def test_group_url():
    assert nuliga_table.group_url(TEAM_PAGE) == (
        BASE + "groupPage?championship=UFr+2026%2F27&group=99"
    )
    assert nuliga_table.group_url("https://x.liga.nu/other") == ""


def test_parse_league_table_and_results():
    table = nuliga_table.parse_group(PAGE, TEAM_PAGE)
    assert table["league"] == "3. Bezirksliga West"
    first, second, last = table["rows"]
    assert (first["rank"], first["team"], first["points"], first["mark"]) == (
        "1",
        "Bullseye",
        "8:2",
        "up",
    )
    assert first["own"] and not second["own"]
    assert last["mark"] == "down" and last["diff"] == "-20"
    assert first["matches"] == "5" and first["won"] == "4" and first["games"] == "50:30"
    # A row without a date belongs to the day above; no score = not played yet.
    assert [(r["date"], r["home"], r["home_score"]) for r in table["results"]] == [
        ("2026-11-27", "SV Gast", 3),
        ("2026-11-27", "DC Letzter", 8),
    ]


def test_refresh_result_and_standings(link, season, team):
    with mock.patch.object(nuliga, "_fetch", return_value=PAGE) as fetch:
        assert nuliga_table.refresh_table(link)
    # First the group page (table and results), then the clubs of new teams.
    assert "groupPage" in fetch.call_args_list[0][0][0]
    link.refresh_from_db()
    away = Matchday.objects.create(
        team=team, season=season, opponent="SV Gast", venue="away", date=date(2026, 11, 27)
    )
    # Our side first: 13:3 although we were the guest.
    assert nuliga_table.result_for(away, link) == "13:3"
    assert nuliga_table.standings(season) == [
        {
            "teamId": team.pk,
            "team": team.name,
            "league": "3. Bezirksliga West",
            "rank": "1",
            "points": "8:2",
            "of": 3,
            "mark": "up",
        }
    ]


def test_a_broken_page_keeps_the_old_table(link):
    link.table = {"rows": [{"team": "old"}]}
    link.save()
    with mock.patch.object(nuliga, "_fetch", side_effect=nuliga.NuligaError("down")):
        assert not nuliga_table.refresh_table(link)
    link.refresh_from_db()
    assert link.table["rows"][0]["team"] == "old"


def test_tables_due_only_after_the_match(link, season, team):
    today = timezone.localdate()
    Matchday.objects.create(
        team=team,
        season=season,
        opponent="SV Gast",
        date=today,
        start_time=datetime.min.time().replace(hour=19),
    )
    midnight = timezone.make_aware(datetime.combine(today, datetime.min.time()))

    def at(hours):
        return midnight + timedelta(hours=hours)

    assert nuliga_table.tables_due(at(20)) == []
    assert nuliga_table.tables_due(at(21)) == [link]
    link.table_at = at(21)
    link.save()
    assert nuliga_table.tables_due(at(21.5)) == []
    assert nuliga_table.tables_due(at(22.1)) == [link]


@pytest.mark.django_db
def test_pages_show_the_table(player_client, link, season, team):
    with mock.patch.object(nuliga, "_fetch", return_value=PAGE):
        nuliga_table.refresh_table(link)
    props = inertia_props(player_client.get(reverse("league_table")))
    [entry] = props["tables"]
    assert entry["league"] == "3. Bezirksliga West" and len(entry["rows"]) == 3
    overview = inertia_props(player_client.get(reverse("overview")))
    assert overview["standings"][0]["rank"] == "1"
    Matchday.objects.create(
        team=team, season=season, opponent="SV Gast", venue="away", date=date(2026, 11, 27)
    )
    rows = inertia_props(player_client.get(reverse("schedule") + "?past=1"))["rows"]
    assert rows[0]["result"] == "13:3"
