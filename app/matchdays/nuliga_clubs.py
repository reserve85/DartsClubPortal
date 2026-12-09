"""The clubs of the teams in our leagues, read from nuLiga.

The group page (league table) links every team's page; a team page names
its club with nuLiga's club number (``clubInfoDisplay?club=4541``). Each
team page is read once - then the team is known (``ClubTeam.nuliga_id``).
Runs with the league tables (daily import, "Sync with nuLiga now") and by
hand on the club logo page. Logos are not in nuLiga.

nuLiga's numbers may change (a new season gives every team a new team
number). The portal therefore keeps its own clubs: logos and choices hang on
the portal's club, a team is found by number *and* name, and a club whose
team shows up under a new club number with the same club name keeps its
logo (its number is updated).
"""

import html
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin

from app.core.club_logos import club_name, norm, own_names
from app.core.models import Club, ClubTeam
from app.matchdays.nuliga_table import _teamtable, group_url

logger = logging.getLogger("app.matchdays")

TEAM_LINK = re.compile(r'href="([^"]*teamPortrait[^"]*)"[^>]*>\s*([^<]+?)\s*</a>', re.IGNORECASE)
CLUB_LINK = re.compile(r'clubInfoDisplay\?club=(\d+)"[^>]*>\s*([^<]+?)\s*</a>', re.IGNORECASE)
# Team pages read per group page at most (the rest follows next time).
MAX_READS = 40


def teams_of_group(page: str, url: str) -> list[tuple[int, str, str]]:
    """(team number, name, team page) of every team in a group page."""
    seen, out = set(), []
    for href, name in TEAM_LINK.findall(page):
        number = _teamtable(href)
        if not number.isdigit() or int(number) in seen:
            continue
        seen.add(int(number))
        out.append(
            (int(number), " ".join(html.unescape(name).split()), urljoin(url, html.unescape(href)))
        )
    return out


def club_of_team(page: str) -> tuple[int, str] | None:
    """(club number, club name) named on a team page."""
    found = CLUB_LINK.search(page)
    if not found:
        return None
    return int(found.group(1)), " ".join(html.unescape(found.group(2)).split())


def learn(page: str, url: str, own: set[str] = frozenset()) -> int:
    """Read the clubs of the teams not known yet. Never raises; new teams."""
    from app.matchdays.nuliga import NuligaError, _fetch

    known = {
        (number, norm(name))
        for number, name in ClubTeam.objects.exclude(nuliga_id=None).values_list(
            "nuliga_id", "name"
        )
    }
    todo = [
        t
        for t in teams_of_group(page, url)
        if (t[0], norm(t[1])) not in known and norm(club_name(t[1])) not in own
    ][:MAX_READS]
    if not todo:
        return 0

    def read(team):
        try:
            return team, club_of_team(_fetch(team[2]))
        except NuligaError as exc:
            logger.info("nuLiga team %s could not be read: %s", team[1], exc)
            return team, None

    with ThreadPoolExecutor(max_workers=min(len(todo), 6)) as pool:
        answers = list(pool.map(read, todo))
    found = 0
    for (number, name, _url), club_info in answers:
        if club_info is None:
            continue
        club_no, title = club_info
        row = next((t for t in ClubTeam.objects.all() if norm(t.name) == norm(name)), None)
        # nuLiga may hand a number out again: it is this team's now.
        ClubTeam.objects.filter(nuliga_id=number).exclude(pk=row.pk if row else None).update(
            nuliga_id=None
        )
        club = Club.objects.filter(nuliga_id=club_no).first()
        if club is None and row is not None and not row.manual:
            old = row.club
            if old.nuliga_id is not None and norm(old.name) == norm(title):
                # The same club under a new number: keeps its logo.
                old.nuliga_id = club_no
                old.save(update_fields=["nuliga_id", "updated_at"])
                club = old
        if club is None:
            club = Club.objects.create(nuliga_id=club_no, name=title[:120])
        if club.name != title[:120]:
            club.name = title[:120]
            club.save(update_fields=["name", "updated_at"])
        if row is not None and row.manual:
            # Assigned by hand: stays - but is known now.
            row.nuliga_id = number
            row.save(update_fields=["nuliga_id"])
            continue
        if row is None:
            ClubTeam.objects.create(club=club, name=name[:120], nuliga_id=number)
        else:
            row.club, row.nuliga_id = club, number
            row.save(update_fields=["club", "nuliga_id"])
        found += 1
    return found


def own_team_names() -> set[str]:
    """Our club (all teams, by club name): not one of the other clubs."""
    return own_names()


def sync_all() -> int:
    """Every group of this season's nuLiga links (by hand). New teams."""
    from app.matchdays.models import NuligaLink, Season
    from app.matchdays.nuliga import NuligaError, _fetch

    season = Season.default() or Season.objects.order_by("-name").first()
    links = NuligaLink.objects.all()
    if season is not None:
        links = links.filter(season=season)
    own = own_team_names()
    found = 0
    for url in sorted({group_url(link.team_url) for link in links} - {""}):
        try:
            found += learn(_fetch(url), url, own)
        except NuligaError as exc:
            logger.warning("nuLiga group %s could not be read: %s", url, exc)
    return found
