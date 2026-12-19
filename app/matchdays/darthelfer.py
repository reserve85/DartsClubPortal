"""Darthelfer: link the matchdays to their live-scoring event, follow the score.

Darthelfer (darthelfer.de) is where the clubs score their league matchdays
live. It has no documented API, but its public pages read open JSON
addresses (no login), which this module reads sparingly:

* ``/api/public/tournaments/v2`` - every coming event of every club (about
  1 MB), read once a day with the nuLiga import. The events of our teams
  (home AND away - the host creates the event) are found by name.
* ``/api/public/eventoperator/<id>`` - the events of one club, including the
  finished ones: our own club and the clubs hosting us, so matchdays that
  were already played are linked too.
* ``/api/public/tournament/<id>`` - one matchday with its games and player
  statistics, read every ``DARTHELFER_LIVE_MINUTES`` while it is played.

Only matching matchdays are linked: same day, our team's exact name on the
right side (home or away) and the same opponent. "Oscheff Wildboars" never
matches "Oscheff Wildboars II". Names come from nuLiga on both sides.
"""

import json
import logging
import re
import urllib.request
from datetime import date, datetime, time, timedelta
from difflib import SequenceMatcher

from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from app.matchdays.models import Matchday, NuligaLink, Season, VenueChoice

logger = logging.getLogger("app.matchdays")

BASE = "https://www.darthelfer.de"
PUBLIC_URL = BASE + "/public/tournament/{id}"
SOCKET_URL = "wss://www.darthelfer.de/api/websocket/websocket"
TIMEOUT = 20
MAX_BYTES = 8_000_000
USER_AGENT = "DartsClubPortal (+https://github.com/reserve85/DartsClubPortal)"
LEAGUE = "LIGASPIELTAG"
NEW, LIVE, CLOSED = "neu", "gestartet", "abgeschlossen"
# A running matchday is followed from 1.5 hours before to 8 hours after its start.
BEFORE, AFTER = timedelta(hours=1, minutes=30), timedelta(hours=8)
MAX_OPERATORS = 40
MAX_BACKFILL = 5

_last_link_day: date | None = None
_last_link_try: datetime | None = None


class DarthelferError(Exception):
    pass


def enabled() -> bool:
    return bool(getattr(settings, "DARTHELFER_SYNC", True))


def socket_url() -> str:
    """Darthelfer's STOMP websocket for the browser ("" = poll only).

    Its live page subscribes to ``/topic/public/tournament/game/infos/<id>``
    (SockJS; the plain websocket transport is ``…/websocket``). Every visit
    thrown is pushed there, so the ticker's boards follow without polling.
    """
    if not enabled() or not getattr(settings, "DARTHELFER_SOCKET", True):
        return ""
    return SOCKET_URL


def live_every() -> timedelta:
    return timedelta(minutes=max(1, int(getattr(settings, "DARTHELFER_LIVE_MINUTES", 2))))


# ------------------------------------------------------------------ fetching
def fetch_json(path: str, payload: dict | None = None):
    """GET (or POST ``payload``) a public Darthelfer JSON address (tests replace this)."""
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    body = None
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(BASE + path, data=body, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:  # fixed host
            body = response.read(MAX_BYTES + 1)
    except Exception as exc:
        raise DarthelferError(str(exc)) from exc
    if len(body) > MAX_BYTES:
        raise DarthelferError("answer too large")
    try:
        return json.loads(body.decode("utf-8"))
    except ValueError as exc:
        raise DarthelferError("no JSON") from exc


# ------------------------------------------------------------------ matching
def norm(name: str) -> str:
    """ "D.C. Heigenbrücken 2025 " -> "d c heigenbrücken 2025"."""
    return " ".join(re.sub(r"[^\w]+", " ", str(name or "").casefold()).split())


def same_opponent(a: str, b: str) -> bool:
    a, b = norm(a), norm(b)
    if not a or not b:
        return False
    return a == b or SequenceMatcher(None, a, b).ratio() >= 0.9


def split_title(title: str) -> tuple[str, str] | None:
    """ "Home vs. Guest" -> ("Home", "Guest")."""
    parts = re.split(r"\s+vs\.?\s+", str(title or ""), maxsplit=1, flags=re.IGNORECASE)
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        return None
    return parts[0].strip(), parts[1].strip()


def event_day(event: dict) -> date | None:
    raw = str(event.get("beginnString") or event.get("beginnMitUhrzeitString") or "")[:10]
    try:
        return datetime.strptime(raw, "%d.%m.%Y").date()
    except ValueError:
        return None


def own_names(matchday: Matchday, nuliga_names: dict) -> set[str]:
    names = {norm(matchday.team.name), norm(matchday.team.league_name)}
    if nuliga_names.get(matchday.team_id):
        names.add(norm(nuliga_names[matchday.team_id]))
    return names - {""}


def match_events(matchdays, events: list[dict], nuliga_names: dict) -> dict[int, dict]:
    """{matchday pk: event} - only clear, one-to-one matches."""
    by_day: dict[date, list[tuple[dict, str, str]]] = {}
    for event in events:
        if event.get("turniersystem") not in (None, LEAGUE):
            continue
        teams = split_title(event.get("bezeichnung"))
        day = event_day(event)
        if teams and day:
            by_day.setdefault(day, []).append((event, *teams))
    found: dict[int, dict] = {}
    for md in matchdays:
        names = own_names(md, nuliga_names)
        hits = []
        for event, home, guest in by_day.get(md.date, []):
            ours, theirs = (home, guest) if md.venue == VenueChoice.HOME else (guest, home)
            if norm(ours) in names and same_opponent(theirs, md.opponent):
                hits.append(event)
        if len({e["id"] for e in hits}) == 1:
            found[md.pk] = hits[0]
    # One event, one matchday - except a derby: both teams' matchdays share it.
    used: dict[str, list[int]] = {}
    for pk, event in found.items():
        used.setdefault(event["id"], []).append(pk)
    team_of = {md.pk: md.team_id for md in matchdays}

    def clear(event_id):
        pks = used[event_id]
        return len(pks) == 1 or (len(pks) == 2 and team_of[pks[0]] != team_of[pks[1]])

    return {pk: e for pk, e in found.items() if clear(e["id"])}


def _nuliga_names(season) -> dict:
    return {
        link.team_id: link.nuliga_name
        for link in NuligaLink.objects.filter(season=season).exclude(nuliga_name="")
    }


def _season():
    return Season.default() or Season.objects.order_by("-name").first()


GENERIC = ("dart", "sport", "freunde", "verein", "club")


def search_word(opponent: str) -> str:
    """The most telling word of a club name for the club search:
    "Dartfreunde Neuhütten II" -> "neuhütten", "TV Schweinheim" -> "schweinheim"."""
    words = [
        w
        for w in norm(opponent).split()
        if len(w) >= 5 and not w.isdigit() and not any(g in w for g in GENERIC)
    ]
    return max(words, key=len) if words else ""


def find_hosts(opponents: set[str]) -> set[str]:
    """Darthelfer clubs that may host our away matchdays (club search by name)."""
    found = set()
    for word in sorted({search_word(o) for o in opponents} - {""})[:MAX_OPERATORS]:
        try:
            answer = fetch_json("/api/public/eventoperators", {"text": word}) or {}
        except DarthelferError:
            continue
        found |= {c.get("id") for c in (answer.get("eventOperators") or [])[:3]} - {None, ""}
    return found


def collect_events(names: set[str], hosts: set[str] = frozenset()) -> list[dict]:
    """Every event of our teams: the coming ones of every club, then the
    finished ones of the clubs involved (ours, the hosts, the clubs found
    for away matchdays not linked yet)."""
    data = fetch_json("/api/public/tournaments/v2") or {}
    events = []
    for key, state in (("tournaments", NEW), ("liveTournaments", LIVE)):
        for event in data.get(key) or []:
            events.append({**event, "_state": state})

    def ours(event):
        teams = split_title(event.get("bezeichnung"))
        return bool(teams) and bool({norm(teams[0]), norm(teams[1])} & names)

    events = [e for e in events if ours(e)]
    operators = {e.get("eventOperatorId") for e in events} - {None, ""}
    operators |= set(
        Matchday.objects.exclude(darthelfer_data={})
        .values_list("darthelfer_data__operator", flat=True)
        .distinct()
    ) - {None, ""}
    if hosts:
        operators |= find_hosts(set(hosts))
    for operator in sorted(operators)[: MAX_OPERATORS * 2]:
        try:
            club = fetch_json(f"/api/public/eventoperator/{operator}") or {}
        except DarthelferError:
            logger.info("Darthelfer club %s could not be read.", operator)
            continue
        for key, state in (
            ("allTournamentsNew", NEW),
            ("allTournamentsStarted", LIVE),
            ("allTournamentsClosed", CLOSED),
        ):
            events += [{**e, "_state": state} for e in club.get(key) or [] if ours(e)]
    seen, unique = set(), []
    for event in events:
        if event.get("id") and event["id"] not in seen:
            seen.add(event["id"])
            unique.append(event)
    return unique


def link_season(season=None) -> int:
    """Link the season's matchdays without a Darthelfer event; returns how many."""
    season = season or _season()
    if season is None:
        return 0
    nuliga_names = _nuliga_names(season)
    open_matchdays = list(
        Matchday.objects.filter(season=season, darthelfer_id="").select_related("team")
    )
    if not open_matchdays:
        return 0
    names = set()
    for md in open_matchdays:
        names |= own_names(md, nuliga_names)
    hosts = {md.opponent for md in open_matchdays if md.venue != VenueChoice.HOME}
    events = collect_events(names, hosts)
    linked = 0
    # An event already linked to a matchday of the same team is taken (a derby
    # links one event to the matchdays of two teams).
    taken = set(Matchday.objects.exclude(darthelfer_id="").values_list("darthelfer_id", "team_id"))
    team_of = {md.pk: md.team_id for md in open_matchdays}
    for pk, event in match_events(open_matchdays, events, nuliga_names).items():
        if (event["id"], team_of[pk]) in taken:
            continue
        Matchday.objects.filter(pk=pk).update(
            darthelfer_id=event["id"],
            darthelfer_data={
                "state": event.get("_state") or NEW,
                "operator": event.get("eventOperatorId") or "",
            },
        )
        linked += 1
    if linked:
        logger.info("Darthelfer: %s matchday(s) linked.", linked)
    return linked


# ------------------------------------------------------------------ score
def _legs_to_win(main: dict) -> int | None:
    for modus in main.get("tournamentModusEntities") or []:
        best = modus.get("bestOfLegs")
        if best:
            return int(best) // 2 + 1
    return None


def _num(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def is_paired(game: dict) -> bool:
    """Both teams have entered their player (or pair) for this league game."""
    return bool(game.get("player1Id")) and bool(game.get("player2Id"))


def public_game(game: dict) -> dict:
    """A stored game as the live ticker may show it: without the raw ids,
    and without players until both sides have entered theirs (also for data
    stored before that rule)."""
    shown = {k: v for k, v in game.items() if k != "ids"}
    if not (shown.get("home") and shown.get("guest")):
        shown.update(home="", guest="", homeId="")
    return shown


def parse_tournament(data: dict, home_is_own: bool, derby: bool = False) -> dict:
    """State, score and games of one matchday (``/api/public/tournament/<id>``).

    Every league game has the home side as player 1 and the guest side as
    player 2 (singles players and doubles pairs) with the legs each side won;
    a game counts once one side has the legs to win (as Darthelfer counts).
    """
    main = data.get("turnierMain") or {}
    names = {
        p.get("id"): " ".join(str(p.get("name") or "").split())
        for p in (main.get("tournamentPlayerEntities") or [])
        + (main.get("ranglistePlayerEntities") or [])
    }
    need = _legs_to_win(main)
    home_wins = guest_wins = 0
    games = []
    for g in sorted(
        main.get("tournamentLeagueGameEntities") or [], key=lambda g: g.get("counter") or 0
    ):
        home_legs, guest_legs = _num(g.get("anzahlPlayer1")), _num(g.get("anzahlPlayer2"))
        done = home_legs is not None and guest_legs is not None and home_legs != guest_legs
        if done and need:
            done = max(home_legs, guest_legs) >= need
        if done:
            if home_legs > guest_legs:
                home_wins += 1
            else:
                guest_wins += 1
        # Darthelfer's public data names a team's players as soon as that team
        # has entered them; the opponent must not see them before it has
        # entered its own. A game shows its players once both sides are in.
        one, two = (g.get("player1Id"), g.get("player2Id")) if is_paired(g) else (None, None)
        games.append(
            {
                "no": g.get("counter"),
                "type": g.get("type") or "",
                "home": names.get(one, "") if one else "",
                "guest": names.get(two, "") if two else "",
                "homeLegs": home_legs,
                "guestLegs": guest_legs,
                "done": done,
                # Links a game to its board on the live view (and its socket).
                "gameId": g.get("gameId") or "",
                # The game's statistics at Darthelfer (gameausarchiv) use this id.
                "entityId": g.get("id") or "",
                "homeId": one or "",
                "ids": [one, two],
            }
        )
    own, opponent = (home_wins, guest_wins) if home_is_own else (guest_wins, home_wins)
    return {
        "state": main.get("tournamentstatus") or NEW,
        "home": main.get("mannschaftHeim") or "",
        "guest": main.get("mannschaftGast") or "",
        "homeIsOwn": home_is_own,
        # Both teams are ours: every game won is ours.
        "derby": derby,
        "own": own,
        "opponent": opponent,
        "played": home_wins + guest_wins,
        "total": len(games),
        "legsToWin": need,
        "games": games,
        "operator": main.get("eventOperatorId") or "",
    }


VISITS = 3  # the last visits of the current leg shown per player


def _side(info: dict, n: int) -> dict:
    """One player (or doubles pair) of a board: ``n`` is 1 or 2."""
    pid = info.get(f"spieler{n}Id") or ""
    leg = info.get(f"legSpieler{n}") or {}
    scores = sorted(leg.get("scores") or [], key=lambda s: s.get("counter") or 0)
    visits = [
        _num(s.get("value")) for s in scores if s.get("value") is not None and not s.get("invalid")
    ]
    return {
        "id": pid,
        "name": " ".join(str(info.get(f"spieler{n}Name") or "").split()),
        "legs": _num(info.get(f"spieler{n}Legs")),
        "rest": _num(info.get(f"spieler{n}Togo")),
        "average": info.get(f"spieler{n}Average"),
        "lastThrow": _num(info.get(f"spieler{n}LastThrow")),
        "visits": visits[-VISITS:],
        "active": bool(pid) and info.get("spielerIdActive") == pid,
        "starter": bool(pid) and info.get("spielerIdLegAnwurf") == pid,
        "canCheck": bool(info.get(f"canCheckSpieler{n}")),
        "t180": _num(info.get(f"spieler{n}Count180er")) or 0,
        # The game so far (live view of a running game).
        "stats": {
            "first9": info.get(f"spieler{n}AverageFirst9"),
            "legAverage": info.get(f"spieler{n}AverageLeg"),
            "bestLeg": _num(info.get(f"spieler{n}Best")),
            "worstLeg": _num(info.get(f"spieler{n}WorstLeg")),
            "highFinish": _num(info.get(f"spieler{n}HighOut")),
            "t100": _num(info.get(f"spieler{n}Count100Plus")) or 0,
            "t140": _num(info.get(f"spieler{n}Count140Plus")) or 0,
            "t171": _num(info.get(f"spieler{n}Count171er")) or 0,
        },
        # Every visit of the current leg: score, rest, bust.
        "leg": [
            {
                "score": _num(s.get("value")),
                "rest": _num(s.get("togo")),
                "bust": bool(s.get("invalid")),
            }
            for s in scores
            if s.get("value") is not None
        ],
    }


def parse_running(short: dict, games: list[dict]) -> list[dict]:
    """The boards (``gameshortinfos``, also pushed on the websocket), home side first.

    A board belongs to a league game through ``gameId``; that game says which
    player is the home side. Finished games stay on the boards for a few
    minutes at Darthelfer (``done``). Unfinished boards first, then by name.
    Frontend twin: ``parseBoards`` in ``frontend/src/components/darthelferLive.ts``.
    """
    by_game = {g.get("gameId"): g for g in games if g.get("gameId")}
    home_ids = {g.get("homeId") or (g.get("ids") or [None])[0] for g in games} - {None, ""}
    running = []
    for info in (short or {}).get("gameShortInfos") or []:
        one, two = _side(info, 1), _side(info, 2)
        game = by_game.get(info.get("gameId"))
        if game is not None:
            home_id = game.get("homeId") or (game.get("ids") or [None])[0]
            swap = bool(home_id) and two["id"] == home_id
        else:
            swap = two["id"] in home_ids and one["id"] not in home_ids
        if swap:
            one, two = two, one
        running.append(
            {
                "key": info.get("gameId") or info.get("boardId") or info.get("id") or "",
                "board": info.get("boardName") or "",
                "game": game.get("no") if game else None,
                "home": one,
                "guest": two,
                "inGame": bool(info.get("inGame")),
                "done": bool(info.get("abgeschlossen")),
                "soon": bool(info.get("startssoon")),
                "bestOf": _num(info.get("bestOfLegs")),
                "leg": _num((info.get("legSpieler1") or {}).get("legnummer")),
            }
        )
    running.sort(key=lambda r: (r["done"], _natural(r["board"])))
    return running


def _natural(text: str) -> list:
    """ "Board 10" after "Board 9"."""
    return [int(p) if p.isdigit() else p.casefold() for p in re.split(r"(\d+)", text or "")]


GONE = object()  # the event was deleted at Darthelfer


def home_is_ours(matchday: Matchday, main: dict, own: set[str]) -> bool:
    """Which side of the Darthelfer event is this matchday's team.

    Chosen by hand on the matchday (``side``), else by the team names at
    Darthelfer (the event may have home and away the other way round than
    nuLiga), else nuLiga's home/away.
    """
    side = (matchday.darthelfer_data or {}).get("side")
    if side in ("home", "guest"):
        return side == "home"
    home, guest = norm(main.get("mannschaftHeim")), norm(main.get("mannschaftGast"))
    if home in own and guest not in own:
        return True
    if guest in own and home not in own:
        return False
    return matchday.venue == VenueChoice.HOME


def read(matchday: Matchday, now: datetime | None = None, names=None):
    """Fetch one linked matchday (network only, no database: may run in a thread).

    ``names``: ``derby.team_names()`` (read before, in the calling thread).
    Returns the new ``darthelfer_data``, or ``GONE``. Never raises.
    """
    now = now or timezone.now()
    data = dict(matchday.darthelfer_data or {})
    try:
        answer = fetch_json(f"/api/public/tournament/{matchday.darthelfer_id}")
    except DarthelferError as exc:
        logger.info("Darthelfer %s: %s", matchday.darthelfer_id, exc)
        data["checked"] = now.isoformat()
        return data
    if not isinstance(answer, dict) or not answer.get("turnierMain"):
        return GONE
    names = names or {}
    own = names.get(matchday.team_id, set())
    club = set().union(*names.values()) if names else set()
    main = answer.get("turnierMain") or {}
    derby = (
        bool(club)
        and {
            norm(main.get("mannschaftHeim")),
            norm(main.get("mannschaftGast")),
        }
        <= club
    )
    data.update(parse_tournament(answer, home_is_ours(matchday, main, own), derby))
    data["running"] = []
    if data["state"] == LIVE:
        try:
            short = fetch_json(f"/api/public/tournament/gameshortinfos/{matchday.darthelfer_id}")
            data["running"] = parse_running(short, data["games"])
        except DarthelferError as exc:
            logger.info("Darthelfer live games %s: %s", matchday.darthelfer_id, exc)
    data["checked"] = now.isoformat()
    return data


def store(matchday: Matchday, data) -> None:
    if data is GONE:
        # The event is gone (deleted at Darthelfer): link again tomorrow.
        Matchday.objects.filter(pk=matchday.pk).update(darthelfer_id="", darthelfer_data={})
        matchday.darthelfer_id, matchday.darthelfer_data = "", {}
        return
    Matchday.objects.filter(pk=matchday.pk).update(darthelfer_data=data)
    matchday.darthelfer_data = data


def _names():
    from app.matchdays.derby import team_names

    return team_names()


def refresh(matchday: Matchday, now: datetime | None = None) -> None:
    """Read one linked matchday's state, score and games. Never raises."""
    store(matchday, read(matchday, now, _names()))


def refresh_stale(matchdays, seconds: int = 30) -> None:
    """The live ticker is open: read again what is older than ``seconds``.

    Several matchdays are fetched in parallel (each needs one or two slow
    requests); the database is written afterwards, in this thread.
    """
    now = timezone.now()
    stale = [
        md
        for md in matchdays
        if (checked := _checked(md)) is None or now - checked >= timedelta(seconds=seconds)
    ]
    if not stale:
        return
    names = _names()
    if len(stale) == 1:
        store(stale[0], read(stale[0], now, names))
        return
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=min(len(stale), 8)) as pool:
        answers = list(pool.map(lambda md: read(md, now, names), stale))
    for md, data in zip(stale, answers, strict=True):
        store(md, data)


def refresh_if_stale(matchday: Matchday, seconds: int = 30) -> None:
    """The live ticker is open: read again when older than ``seconds``."""
    refresh_stale([matchday], seconds)


def _start(md: Matchday) -> datetime:
    local = timezone.get_current_timezone()
    return datetime.combine(md.date, md.start_time or time(12, 0), tzinfo=local)


def _checked(md: Matchday) -> datetime | None:
    raw = (md.darthelfer_data or {}).get("checked")
    try:
        return datetime.fromisoformat(raw) if raw else None
    except ValueError:
        return None


def due_refresh(now: datetime | None = None) -> list[Matchday]:
    """Linked matchdays to read now: running ones every few minutes, the
    ones of the last days once an hour until finished, and finished ones
    that were never read (to show their final score)."""
    now = now or timezone.now()
    today = timezone.localdate(now)
    due, backfill = [], []
    rows = (
        Matchday.objects.exclude(darthelfer_id="")
        .filter(date__lte=today)
        .select_related("team")
        .order_by("-date")
    )
    for md in rows:
        data = md.darthelfer_data or {}
        checked = _checked(md)
        if data.get("state") == CLOSED:
            if "played" not in data and len(backfill) < MAX_BACKFILL:
                backfill.append(md)
            continue
        start = _start(md)
        if start - BEFORE <= now <= start + AFTER:
            if checked is None or now - checked >= live_every():
                due.append(md)
        elif md.date >= today - timedelta(days=3):
            if checked is None or now - checked >= timedelta(hours=1):
                due.append(md)
        elif checked is None and len(backfill) < MAX_BACKFILL:
            backfill.append(md)
    return due + backfill


def tick(now: datetime | None = None) -> None:
    """Scheduler tick (every 30 s): link once a day, follow running matchdays."""
    global _last_link_day, _last_link_try
    if not enabled():
        return
    from app.matchdays.nuliga import daily_from

    now = now or timezone.now()
    local = timezone.localtime(now)
    if (
        local.time() >= daily_from()
        and _last_link_day != local.date()
        and (_last_link_try is None or now - _last_link_try >= timedelta(hours=1))
    ):
        _last_link_try = now
        try:
            link_season()
            _last_link_day = local.date()
        except DarthelferError as exc:
            logger.warning("Darthelfer link failed: %s", exc)
    names = _names()
    for md in due_refresh(now):
        store(md, read(md, now, names))


def link_now() -> int:
    """With "Sync with nuLiga now": link right away. Never raises."""
    if not enabled():
        return 0
    try:
        return link_season()
    except Exception:
        logger.exception("Darthelfer link failed.")
        return 0


# ------------------------------------------------------------------ by hand
EVENT_ID = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE
)


def id_from_url(url: str) -> str | None:
    """The event id of a Darthelfer address (``…/public/tournament/<id>``),
    ``None`` when it is no Darthelfer address with an event id."""
    from urllib.parse import urlsplit

    url = (url or "").strip()
    host = (urlsplit(url).hostname or "").lower()
    if host not in ("darthelfer.de", "www.darthelfer.de"):
        return None
    match = EVENT_ID.search(url)
    return match.group(0).lower() if match else None


def set_by_hand(matchday: Matchday, event_id: str) -> None:
    """Link (or with "" unlink) a matchday by hand; a link is read at once.

    Useful when the event on Darthelfer is not up to date (another day,
    home/away swapped) - the automatic link only takes clear matches.
    Empty: linked automatically again (next daily run).
    """
    if event_id == matchday.darthelfer_id:
        return
    data = {"state": NEW, "manual": True} if event_id else {}
    Matchday.objects.filter(pk=matchday.pk).update(darthelfer_id=event_id, darthelfer_data=data)
    matchday.darthelfer_id, matchday.darthelfer_data = event_id, data
    if event_id:
        refresh(matchday)


def set_side(matchday: Matchday, side: str) -> None:
    """Which side of the Darthelfer matchday is ours: "home", "guest" or ""
    (automatic). Read again at once, so score and games turn round."""
    data = dict(matchday.darthelfer_data or {})
    if side in ("home", "guest"):
        data["side"] = side
    else:
        data.pop("side", None)
    Matchday.objects.filter(pk=matchday.pk).update(darthelfer_data=data)
    matchday.darthelfer_data = data
    if matchday.darthelfer_id:
        refresh(matchday)


def usual_games(team_ids, recent: int = 10) -> dict[int, int]:
    """{team: games a matchday has}, when its last finished matchdays agree.

    Darthelfer creates the games of a matchday one after another; the live
    ticker shows placeholders for the ones still missing - only when the
    number is clear (no guess: otherwise just the games Darthelfer has).
    """
    found: dict[int, int] = {}
    today = timezone.localdate()
    for team_id in team_ids:
        rows = (
            Matchday.objects.filter(team_id=team_id, darthelfer_data__state=CLOSED, date__lt=today)
            .order_by("-date")
            .values_list("darthelfer_data", flat=True)[:recent]
        )
        totals = [int(d.get("total") or 0) for d in rows if d.get("total")]
        # Only when it is clear: at least two matchdays, all with as many games.
        if len(totals) >= 2 and len(set(totals)) == 1:
            found[team_id] = totals[0]
    return found


# ------------------------------------------------------------------ statistics
# Read from Darthelfer when somebody opens them and kept for a few seconds in
# the cache only: no statistic is stored, and Darthelfer's players are never
# linked to the portal's players or accounts - it is a display.
STATS_SECONDS = 20


def _cached(key: str, path: str):
    from django.core.cache import cache

    hit = cache.get(key)
    if hit is not None:
        return hit
    answer = fetch_json(path)
    cache.set(key, answer, STATS_SECONDS)
    return answer


def _float(value) -> float | None:
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return None


# The visits by points, as Darthelfer counts them: "0-9" includes the
# visits without a point (counted once more on their own: ``zeros``).
BUCKETS = (
    "0Bis9", "10Bis19", "20Bis29", "30Bis39", "40Bis49", "50Bis59", "60Bis69", "70Bis79",
    "80Bis89", "90Bis99", "100Bis109", "110Bis119", "120Bis129", "130Bis139", "140Bis149",
    "150Bis159", "160Bis169", "170Bis180",
)  # fmt: skip


def _scores(values) -> list[int]:
    return sorted((v for v in (_num(x) for x in values or []) if v), reverse=True)


def _per_darts(points, darts) -> float | None:
    """Points per visit (3 darts), as Darthelfer's averages."""
    return round(points / darts * 3, 2) if darts else None


def _player_stats(st: dict) -> dict:
    """The numbers Darthelfer shows for a player (or pair) - same keys for
    a game and for a whole matchday."""
    st = st or {}
    return {
        "average": _float(st.get("average")),
        "first9": _float(st.get("first9Average")),
        "first12": _float(st.get("first12Average")),
        "first15": _float(st.get("first15Average")),
        "darts": _num(st.get("anzahlWuerfeGesamt")),
        "points": _num(st.get("anzahlGeworfenerPunkteGesamt")),
        # For the team's first-9 average (sums of points and darts).
        "first9Points": _num(st.get("anzahlGeworfenerPunkteFirst9")),
        "first9Darts": _num(st.get("anzahlWuerfeFirst9")),
        "legsWon": _num(st.get("gewonneneLegs")),
        "legsLost": _num(st.get("verloreneLegs")),
        "t100": _num(st.get("_100Plus")) or 0,
        "t140": _num(st.get("_140Plus")) or 0,
        "t171": _num(st.get("_171er")) or 0,
        "t180": _num(st.get("_180er")) or 0,
        "bestLeg": _num(st.get("bestLeg")) or None,
        "worstLeg": _num(st.get("worstLeg")) or None,
        "highscores": _scores(st.get("highscores")),
        "highFinishes": _scores(st.get("highfinishes")),
        "checkout": _float(st.get("doppelquote")),
        "doubles": [_num(st.get("anzahlDoppelgetroffen")), _num(st.get("anzahlDoppelwuerfe"))],
        "scoring": [_num(st.get(f"aufnahmen{key}")) or 0 for key in BUCKETS],
        "zeros": _num(st.get("aufnahmen0")) or 0,
    }


def _game_of(matchday: Matchday, entity_id: str) -> dict | None:
    for game in (matchday.darthelfer_data or {}).get("games") or []:
        if game.get("entityId") and game.get("entityId") == entity_id:
            return game
    return None


def _clock(value) -> str:
    """ "2026-12-10T19:07:42" -> "19:07"."""
    match = re.search(r"T(\d{2}:\d{2})", str(value or ""))
    return match.group(1) if match else ""


def game_stats(matchday: Matchday, entity_id: str) -> dict | None:
    """One game of a linked matchday: both sides' numbers, every leg with
    its visits. Home side first (as Darthelfer). ``None``: no such game."""
    game = _game_of(matchday, entity_id)
    if game is None or not matchday.darthelfer_id:
        return None
    data = (
        _cached(
            f"dh-game-{entity_id}",
            f"/api/public/gameausarchiv/x01/{matchday.darthelfer_id}/{entity_id}/tournamentgameid",
        )
        or {}
    )
    one, two = data.get("player1Id"), data.get("player2Id")
    first_is_home = not (game.get("homeId") and two == game.get("homeId"))
    sides = [
        {
            "id": one,
            "name": " ".join(str(data.get("player1Name") or "").split()),
            "stats": _player_stats(data.get("player1Statistik")),
            "legs": data.get("gameDetailsPlayer1") or [],
        },
        {
            "id": two,
            "name": " ".join(str(data.get("player2Name") or "").split()),
            "stats": _player_stats(data.get("player2Statistik")),
            "legs": data.get("gameDetailsPlayer2") or [],
        },
    ]
    if not first_is_home:
        sides.reverse()
    visits = {
        block.get("gamedetailId"): [
            {"score": _num(v.get("aufnahme")), "rest": _num(v.get("togo"))}
            for v in block.get("scores") or []
            if v.get("scoregueltig")
        ]
        for block in data.get("scores") or []
    }

    def per_leg(side):
        legs = {}
        for d in side["legs"]:
            shown = visits.get(d.get("id"), [])
            legs[_num(d.get("leg"))] = {
                "won": bool(d.get("gewonnen")),
                "darts": _num(d.get("wuerfe")),
                "average": _float(d.get("average")),
                "first9": _float(d.get("first9Average")),
                "visits": shown,
                # Left when the other side checked (Darthelfer: "(rest)").
                "rest": shown[-1]["rest"] if shown and not d.get("gewonnen") else None,
                "bull": bool(d.get("ausgebullt")),
                "done": bool(d.get("abgeschlossen")),
            }
        return legs

    home_legs, guest_legs = per_leg(sides[0]), per_leg(sides[1])
    legs = [
        {"leg": n, "home": home_legs.get(n), "guest": guest_legs.get(n)}
        for n in sorted({*home_legs, *guest_legs} - {None})
    ]
    winner = data.get("gewonnenPlayerid")
    return {
        "no": game.get("no"),
        "type": game.get("type") or "",
        "minutes": _num(data.get("dauer")),
        "start": _clock(data.get("startzeitpunkt")),
        "end": _clock(data.get("endezeitpunkt")),
        "home": {
            "name": sides[0]["name"] or game.get("home"),
            "stats": sides[0]["stats"],
            "won": bool(winner) and winner == sides[0]["id"],
        },
        "guest": {
            "name": sides[1]["name"] or game.get("guest"),
            "stats": sides[1]["stats"],
            "won": bool(winner) and winner == sides[1]["id"],
        },
        "legs": legs,
    }


def _team_total(players: list[dict]) -> dict:
    """A team's numbers from its players (and pairs)."""

    def total(key):
        return sum(p[key] or 0 for p in players)

    legs = [p["bestLeg"] for p in players if p["bestLeg"]]
    worst = [p["worstLeg"] for p in players if p["worstLeg"]]
    finishes = sorted((f for p in players for f in p["highFinishes"]), reverse=True)
    return {
        "average": _per_darts(total("points"), total("darts")),
        "first9": _per_darts(total("first9Points"), total("first9Darts")),
        "darts": total("darts"),
        "points": total("points"),
        "games": total("won"),
        "legsWon": total("legsWon"),
        "legsLost": total("legsLost"),
        "t100": total("t100"),
        "t140": total("t140"),
        "t171": total("t171"),
        "t180": total("t180"),
        "bestLeg": min(legs) if legs else None,
        "worstLeg": max(worst) if worst else None,
        "highFinish": finishes[0] if finishes else None,
        "highFinishes": finishes,
        "highscores": sorted((h for p in players for h in p["highscores"]), reverse=True),
        "scoring": [sum(p["scoring"][i] for p in players) for i in range(len(BUCKETS))],
        "zeros": total("zeros"),
    }


def _highlights(players: list[dict]) -> list[dict]:
    """The best of the match, as Darthelfer's highlights: one ranked list
    each (empty lists left out). Ties share a place."""

    def ranked(key, rows, value, low=False):
        rows = sorted(rows, key=lambda r: (value(r) if low else -value(r), r["name"].casefold()))
        out, place = [], 0
        for i, r in enumerate(rows):
            if i == 0 or value(r) != value(rows[i - 1]):
                place = i + 1
            out.append({"place": place, "id": r["id"], "name": r["name"], "side": r["side"],
                        "value": value(r), "details": r.get("_details", [])})  # fmt: skip
        return {"key": key, "rows": out} if out else None

    def counted(values):
        """[140, 100, 100] -> [[140, 1], [100, 2]]."""
        seen: dict[int, int] = {}
        for v in values:
            seen[v] = seen.get(v, 0) + 1
        return [[v, n] for v, n in sorted(seen.items(), reverse=True)]

    lists = [
        ranked("t180", [p for p in players if p["t180"]], lambda p: p["t180"]),
        ranked("t171", [p for p in players if p["t171"]], lambda p: p["t171"]),
        ranked(
            "highFinishes",
            [{**p, "_details": counted(p["highFinishes"])} for p in players if p["highFinishes"]],
            lambda p: p["highFinishes"][0],
        ),
        ranked(
            "highscores",
            [{**p, "_details": counted(p["highscores"])} for p in players if p["highscores"]],
            lambda p: len(p["highscores"]),
        ),
        ranked("bestLeg", [p for p in players if p["bestLeg"]], lambda p: p["bestLeg"], low=True),
        ranked("worstLeg", [p for p in players if p["worstLeg"]], lambda p: p["worstLeg"]),
        ranked("average", [p for p in players if p["average"]], lambda p: p["average"]),
    ]
    return [x for x in lists if x]


def _game_averages(event_id: str) -> dict:
    """{game id: (player 1 numbers, player 2 numbers, player 1 name)} from
    Darthelfer's course of the match; {} when it cannot be read."""
    try:
        rows = _cached(f"dh-course-{event_id}", f"/api/public/tournamentverlauf/{event_id}")
    except DarthelferError:
        return {}
    found = {}
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict) or not row.get("gameId"):
            continue

        def numbers(side):
            side = side or {}
            return {
                "average": _float(side.get("average")),
                "first9": _float(side.get("first9Average")),
            }

        found[row["gameId"]] = (
            numbers(row.get("spieler1")),
            numbers(row.get("spieler2")),
            " ".join(str(row.get("spieler1Name") or "").split()),
        )
    return found


def matchday_stats(matchday: Matchday) -> dict | None:
    """Both teams of a linked matchday (or broadcast): totals, every player
    (or pair), every game with both averages and the highlights.

    Home side first; the sides come from the league games (player 1 = home).
    """
    if not matchday.darthelfer_id:
        return None
    data = (
        _cached(
            f"dh-matchday-{matchday.darthelfer_id}",
            f"/api/public/tournament/{matchday.darthelfer_id}",
        )
        or {}
    )
    main = data.get("turnierMain") or {}
    league = main.get("tournamentLeagueGameEntities") or []
    # Only games both teams have entered: a lineup the opponent has not
    # answered yet stays hidden (see ``parse_tournament``).
    paired = [g for g in league if is_paired(g)]
    home_ids = {g.get("player1Id") for g in paired}
    guest_ids = {g.get("player2Id") for g in paired}
    names = {
        p.get("id"): " ".join(str(p.get("name") or "").split())
        for p in (main.get("tournamentPlayerEntities") or [])
        + (main.get("ranglistePlayerEntities") or [])
    }
    rows = {"home": [], "guest": []}
    for st in (data.get("ranglisteWrapper") or {}).get("playerStatistiks") or []:
        pid = st.get("playerid")
        side = "home" if pid in home_ids else "guest" if pid in guest_ids else None
        if side is None:
            continue
        stats = _player_stats(st)
        stats["won"] = _num(st.get("gewonneneSpiele")) or 0
        stats["lost"] = _num(st.get("verloreneSpiele")) or 0
        name = names.get(pid, "")
        rows[side].append({"id": pid, "name": name, "pair": " / " in name, "side": side, **stats})

    for players in rows.values():
        players.sort(key=lambda p: (p["pair"], -(p["average"] or 0)))

    games = parse_tournament(data, True)["games"] if main else []
    course = _game_averages(matchday.darthelfer_id) if games else {}
    for game in games:
        a, b, first = course.get(game["gameId"], ({}, {}, ""))
        # The course names player 1 first; turned round if that is the guest.
        if first and first == game["guest"] and first != game["home"]:
            a, b = b, a
        game["homeStats"], game["guestStats"] = a or None, b or None
        game["homeId"], game["guestId"] = (game.pop("ids") + [None, None])[:2]

    return {
        "home": {
            "team": main.get("mannschaftHeim") or "",
            "total": _team_total(rows["home"]),
            "players": rows["home"],
        },
        "guest": {
            "team": main.get("mannschaftGast") or "",
            "total": _team_total(rows["guest"]),
            "players": rows["guest"],
        },
        "games": games,
        "highlights": _highlights(rows["home"] + rows["guest"]),
    }


# ------------------------------------------------------------------ display
def row_info(md: Matchday) -> dict | None:
    """What the schedule shows: link, live/finished, score from our side."""
    if not md.darthelfer_id:
        return None
    data = md.darthelfer_data or {}
    state = data.get("state") or NEW
    info = {
        "url": PUBLIC_URL.format(id=md.darthelfer_id),
        "ticker": reverse("live_ticker"),
        "live": state == LIVE,
        "finished": state == CLOSED,
        "score": None,
    }
    if state in (LIVE, CLOSED) and "played" in data:
        info["score"] = f"{data.get('own', 0)}:{data.get('opponent', 0)}"
        info["played"] = data.get("played", 0)
        info["total"] = data.get("total", 0)
    if state == CLOSED:
        # A matchday played: its statistics (read from Darthelfer when opened),
        # also on the days after (the ticker only shows today).
        info["stats"] = reverse("live_stats", args=[md.pk])
        info["homeIsOwn"] = bool(data.get("homeIsOwn", md.venue == "home"))
    return info
