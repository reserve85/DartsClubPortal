"""nuLiga league table and results of a team's group.

The team page (``teamPortrait?teamtable=..&championship=..&group=..``) belongs
to a group page (``groupPage?championship=..&group=..``) with the league
name, the table (rank, promotion/relegation marks, matches, won/drawn/lost,
games, legs, points) and the current fixtures with their results. It is read
with the daily nuLiga import, after "Sync with nuLiga now" and - on days the
team plays - every hour from two hours after the start until midnight.
"""

import html
import logging
import re
from datetime import date, datetime, timedelta
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

from django.utils import timezone

from app.matchdays.models import Matchday, NuligaLink, Season

logger = logging.getLogger("app.matchdays")

ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.DOTALL | re.IGNORECASE)
CELL = re.compile(r"<t([dh])[^>]*>(.*?)</t[dh]>", re.DOTALL | re.IGNORECASE)
TABLE = re.compile(
    r'<table[^>]*class="[^"]*result-set[^"]*"[^>]*>(.*?)</table>', re.DOTALL | re.IGNORECASE
)
H1 = re.compile(r"<h1[^>]*>(.*?)</h1>", re.DOTALL | re.IGNORECASE)
SCORE = re.compile(r"^\s*(\d+)\s*:\s*(\d+)\s*$")
# Header -> key (German and English nuLiga pages).
COLUMNS = {
    "rang": "rank",
    "platz": "rank",
    "rank": "rank",
    "team": "team",
    "mannschaft": "team",
    "begegnungen": "matches",
    "competitions": "matches",
    "matches": "matches",
    "s": "won",
    "u": "drawn",
    "n": "lost",
    "w": "won",
    "d": "drawn",
    "l": "lost",
    "spiele": "games",
    "games": "games",
    "+/-": "diff",
    "legs": "legs",
    "punkte": "points",
    "points": "points",
}


def _text(cell: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", cell)).split())


def group_url(team_url: str) -> str:
    """``.../wa/teamPortrait?teamtable=1&championship=X&group=2`` ->
    ``.../wa/groupPage?championship=X&group=2`` ("" when it is no team page)."""
    parts = urlsplit(team_url or "")
    query = parse_qs(parts.query)
    if "teamPortrait" not in parts.path or not query.get("group"):
        return ""
    path = parts.path.replace("teamPortrait", "groupPage")
    keep = {k: query[k][0] for k in ("championship", "group") if query.get(k)}
    return urlunsplit((parts.scheme, parts.netloc, path, urlencode(keep), ""))


def _teamtable(url: str) -> str:
    return (parse_qs(urlsplit(html.unescape(url or "")).query).get("teamtable") or [""])[0]


def parse_group(page: str, team_url: str, own_names: set[str] = frozenset()) -> dict:
    """League name, table and results of a nuLiga group page."""
    league = ""
    heading = H1.search(page)
    if heading:
        lines = [
            " ".join(html.unescape(re.sub(r"<[^>]+>", "", part)).split())
            for part in re.split(r"<br\s*/?>", heading.group(1), flags=re.IGNORECASE)
        ]
        lines = [line for line in lines if line]
        # "Unterfranken 2026/27" / "3. Bezirksliga West" / "Tabelle und Spielplan"
        league = lines[1] if len(lines) >= 2 else (lines[0] if lines else "")
    tables = TABLE.findall(page)
    own_id = _teamtable(team_url)
    rows = []
    if tables:
        head, *body = ROW.findall(tables[0])
        keys = [COLUMNS.get(_text(c).casefold()) for _, c in CELL.findall(head)]
        for row in body:
            cells = CELL.findall(row)
            if len(cells) < 3:
                continue
            entry = {"mark": ""}
            first = cells[0][1]
            if re.search(r'alt="(Aufsteiger|Promoted|Aufstieg)', first, re.IGNORECASE):
                entry["mark"] = "up"
            elif re.search(r'alt="(Absteiger|Relegated|Abstieg)', first, re.IGNORECASE):
                entry["mark"] = "down"
            elif re.search(r'alt="Relegation', first, re.IGNORECASE):
                entry["mark"] = "relegation"
            for key, (_, cell) in zip(keys, cells, strict=False):
                if key:
                    entry[key] = _text(cell)
            link = re.search(r'href="([^"]*teamPortrait[^"]*)"', row)
            team_id = _teamtable(link.group(1)) if link else ""
            entry["own"] = bool(own_id and team_id == own_id) or (
                entry.get("team", "").casefold() in own_names
            )
            if entry.get("team"):
                rows.append(entry)
    results = []
    if len(tables) > 1:
        head, *body = ROW.findall(tables[1])
        heads = [_text(c).casefold() for _, c in CELL.findall(head)]

        def col(*names):
            for name in names:
                if name in heads:
                    return heads.index(name)
            return None

        i_date = col("datum", "date")
        i_home = col("heimmannschaft", "home team", "home")
        i_guest = col("gastmannschaft", "guest team", "guest")
        i_score = col("spiele", "games", "ergebnis", "result")
        last_day = ""
        for row in body:
            cells = [_text(c) for _, c in CELL.findall(row)]
            if None in (i_date, i_home, i_guest, i_score) or len(cells) <= max(
                i_date, i_home, i_guest, i_score
            ):
                continue
            day = cells[i_date] or last_day
            last_day = day
            score = SCORE.match(cells[i_score])
            if not score:
                continue
            try:
                when = datetime.strptime(day, "%d.%m.%Y").date().isoformat()
            except ValueError:
                continue
            results.append(
                {
                    "date": when,
                    "home": cells[i_home],
                    "guest": cells[i_guest],
                    "home_score": int(score.group(1)),
                    "guest_score": int(score.group(2)),
                }
            )
    return {"league": league, "url": group_url(team_url), "rows": rows, "results": results}


def refresh_table(link: NuligaLink) -> bool:
    """Read the group page of one link. Never raises; True when stored."""
    from app.matchdays.nuliga import _fetch

    url = group_url(link.team_url)
    if not url:
        return False
    names = {n.casefold() for n in (link.nuliga_name, link.team.name, link.team.league_name) if n}
    try:
        page = _fetch(url)
        table = parse_group(page, link.team_url, names)
    except Exception as exc:
        logger.warning("nuLiga table of %s could not be read: %s", link, exc, exc_info=True)
        return False
    if not table["rows"]:
        return False
    link.table = table
    link.table_at = timezone.now()
    link.save(update_fields=["table", "table_at"])
    # The clubs of the other teams (for their logos): new teams only.
    try:
        from app.matchdays import nuliga_clubs

        nuliga_clubs.learn(page, url, nuliga_clubs.own_team_names())
    except Exception as exc:
        logger.warning("nuLiga clubs of %s could not be read: %s", link, exc, exc_info=True)
    return True


def tables_due(now: datetime | None = None) -> list[NuligaLink]:
    """On a day the team plays: every hour from 2 hours after the start until
    midnight (the result is entered in nuLiga after the match)."""
    now = timezone.localtime(now or timezone.now())
    season = Season.default() or Season.objects.order_by("-name").first()
    if season is None:
        return []
    playing = {
        m.team_id: m
        for m in Matchday.objects.filter(season=season, date=now.date(), nuliga_removed=False)
    }
    due = []
    for link in NuligaLink.objects.filter(season=season, team_id__in=playing).select_related(
        "team"
    ):
        m = playing[link.team_id]
        start = datetime.combine(m.date, m.start_time or datetime.min.time().replace(hour=19))
        start = timezone.make_aware(start, timezone.get_current_timezone())
        if now < start + timedelta(hours=2):
            continue
        last = timezone.localtime(link.table_at) if link.table_at else None
        if last is None or now - last >= timedelta(hours=1):
            due.append(link)
    return due


def norm(name: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", str(name or "").casefold()).split())


def result_for(matchday: Matchday, link: NuligaLink | None) -> str | None:
    """The nuLiga result of a matchday from our side ("13:3"), if entered."""
    if link is None or not link.table:
        return None
    ours = {norm(n) for n in (link.nuliga_name, matchday.team.name, matchday.team.league_name) if n}
    opponent = norm(matchday.opponent)
    day = matchday.date.isoformat() if isinstance(matchday.date, date) else str(matchday.date)
    for r in link.table.get("results") or []:
        if r.get("date") != day:
            continue
        home, guest = norm(r.get("home")), norm(r.get("guest"))
        if home in ours and guest == opponent:
            return f"{r['home_score']}:{r['guest_score']}"
        if guest in ours and home == opponent:
            return f"{r['guest_score']}:{r['home_score']}"
    return None


def standings(season=None) -> list[dict]:
    """Per team of the season: league, place, points - for the overview card."""
    season = season or Season.default() or Season.objects.order_by("-name").first()
    if season is None:
        return []
    out = []
    for link in (
        NuligaLink.objects.filter(season=season).select_related("team").order_by("team__name")
    ):
        rows = (link.table or {}).get("rows") or []
        own = next((r for r in rows if r.get("own")), None)
        if own is None:
            continue
        out.append(
            {
                "teamId": link.team_id,
                "team": link.team.name,
                "league": link.table.get("league", ""),
                "rank": own.get("rank", ""),
                "points": own.get("points", ""),
                "of": len(rows),
                "mark": own.get("mark", ""),
            }
        )
    return out
