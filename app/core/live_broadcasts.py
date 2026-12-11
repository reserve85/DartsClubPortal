"""Live broadcasts: any Darthelfer match in the live ticker, started by hand.

A signed-in member pastes the link of a Darthelfer match (a cup match, a
match of another club ...). It shows as an extra card in the live ticker -
for every member and on every live screen - with score, boards, visits and
games, read from Darthelfer like a linked matchday. No matchday is made:
nothing in the schedule, the calendar, statistics or penalties, no e-mails.

It ends when a member stops it, an hour after Darthelfer finished the match,
or at midnight at the latest.
"""

from datetime import datetime, time, timedelta

from django.utils import timezone
from django.utils.translation import gettext as _

from app.core.models import AuditAction, LiveBroadcast
from app.core.services import log_action
from app.matchdays import darthelfer

# A finished match stays this long, then the broadcast ends by itself.
AFTER_FINISH = timedelta(hours=1)
SIDES = ("home", "guest")


class BroadcastError(Exception):
    """A link that cannot be broadcast (the message says why)."""


def _fetch(event_id: str) -> dict:
    try:
        answer = darthelfer.fetch_json(f"/api/public/tournament/{event_id}")
    except darthelfer.DarthelferError as exc:
        raise BroadcastError(
            _("Darthelfer does not answer right now. Try again in a moment.")
        ) from exc
    main = answer.get("turnierMain") if isinstance(answer, dict) else None
    if not main:
        raise BroadcastError(_("This match does not exist at Darthelfer."))
    if not (main.get("mannschaftHeim") and main.get("mannschaftGast")):
        raise BroadcastError(_("Only team matches (league or cup) can be broadcast."))
    return answer


def event_id(url: str) -> str:
    found = darthelfer.id_from_url(url)
    if not found:
        raise BroadcastError(
            _("This is no Darthelfer match link (darthelfer.de/public/tournament/...).")
        )
    return found


def preview(url: str) -> dict:
    """What the link shows: the teams and whether the match runs."""
    answer = _fetch(event_id(url))
    main = answer["turnierMain"]
    state = main.get("tournamentstatus") or darthelfer.NEW
    day = darthelfer.event_day(main)
    home = " ".join(str(main.get("mannschaftHeim")).split())
    guest = " ".join(str(main.get("mannschaftGast")).split())
    return {
        "home": home,
        "guest": guest,
        "live": state == darthelfer.LIVE,
        "finished": state == darthelfer.CLOSED,
        "date": day.isoformat() if day else "",
        **club_choices(home, guest),
    }


def club_choices(home: str, guest: str) -> dict:
    """The logos found for both sides, and the clubs with a logo to choose."""
    from app.core.club_logos import Logos
    from app.core.models import Club

    logos = Logos()
    clubs = [c for c in Club.objects.all() if c.light or c.dark]

    def side(team):
        own = logos.is_own(team)
        club = None if own else logos.club_of(team)
        return {
            "own": own,
            "club": club if club in logos.logo else None,
            "logo": logos.find(team),
        }

    return {
        "sides": {"home": side(home), "guest": side(guest)},
        "clubs": [{"id": c.pk, "name": c.name, "logo": logos.logo[c.pk]} for c in clubs],
    }


def _logo_choice(value) -> str | int | None:
    value = str(value or "").strip()
    if value == "none":
        return "none"
    return int(value) if value.isdigit() else None


LIST_SECONDS = 60


def matches(now: datetime | None = None) -> list[dict]:
    """The team matches running now, and those of today still to come.

    From Darthelfer's list of events (about 1 MB, kept a minute). The
    matches of clubs from our leagues come first.
    """
    from django.core.cache import cache

    from app.core.club_logos import club_name, norm, own_names
    from app.core.models import ClubTeam
    from app.matchdays.models import Matchday

    data = cache.get("darthelfer:events")
    if data is None:
        try:
            data = darthelfer.fetch_json("/api/public/tournaments/v2") or {}
        except darthelfer.DarthelferError as exc:
            raise BroadcastError(
                _("Darthelfer does not answer right now. Try again in a moment.")
            ) from exc
        cache.set("darthelfer:events", data, LIST_SECONDS)
    today = timezone.localdate(now or timezone.now())
    # Our club, our opponents (schedule) and the clubs of our leagues (nuLiga).
    names = set(ClubTeam.objects.values_list("name", flat=True))
    names |= set(Matchday.objects.filter(nuliga_removed=False).values_list("opponent", flat=True))
    ours = own_names() | {norm(club_name(n)) for n in names}
    running = {b.darthelfer_id for b in active(now)}
    seen, out = set(), []
    for key, live in (("liveTournaments", True), ("tournaments", False)):
        for event in data.get(key) or []:
            eid = str(event.get("id") or "")
            teams = darthelfer.split_title(event.get("bezeichnung"))
            if not eid or eid in seen or not teams:
                continue
            if not live and darthelfer.event_day(event) != today:
                continue
            seen.add(eid)
            home, guest = (" ".join(t.split()) for t in teams)
            out.append(
                {
                    "id": eid,
                    "url": darthelfer.PUBLIC_URL.format(id=eid),
                    "home": home,
                    "guest": guest,
                    "live": live,
                    "time": str(event.get("beginnMitUhrzeitString") or "")[11:16],
                    "place": str(event.get("austragungsortOrt") or ""),
                    "ours": bool({norm(club_name(home)), norm(club_name(guest))} & ours),
                    "shown": eid in running,
                }
            )
    out.sort(key=lambda m: (not m["ours"], not m["live"], m["time"], m["home"].casefold()))
    return out


def _midnight(now: datetime) -> datetime:
    local = timezone.localtime(now)
    return datetime.combine(local.date() + timedelta(days=1), time(0, 0), tzinfo=local.tzinfo)


def is_active(broadcast: LiveBroadcast, now: datetime | None = None) -> bool:
    now = now or timezone.now()
    if broadcast.stopped_at is not None or broadcast.ends_at <= now:
        return False
    closed = (broadcast.darthelfer_data or {}).get("closedAt")
    if closed:
        try:
            return now - datetime.fromisoformat(closed) < AFTER_FINISH
        except ValueError:
            return True
    return True


def active(now: datetime | None = None) -> list[LiveBroadcast]:
    now = now or timezone.now()
    rows = LiveBroadcast.objects.filter(stopped_at__isnull=True, ends_at__gt=now)
    return [b for b in rows if is_active(b, now)]


def start(
    url: str, side: str, user, logos: dict | None = None, remember: bool = False
) -> LiveBroadcast:
    """Start a broadcast of the match behind ``url``; read it at once.

    ``logos``: the club logo per side chosen by hand ({"home": <club id> |
    "none"}); ``remember``: the chosen club is the team's club from now on
    (portal admins).
    """
    from app.matchdays.models import Matchday

    found = event_id(url)
    if any(b.darthelfer_id == found for b in active()):
        raise BroadcastError(_("This match is broadcast already."))
    if Matchday.objects.filter(darthelfer_id=found, date=timezone.localdate()).exists():
        raise BroadcastError(
            _("This match is one of our matchdays today: the ticker shows it already.")
        )
    answer = _fetch(found)
    main = answer["turnierMain"]
    now = timezone.now()
    broadcast = LiveBroadcast.objects.create(
        darthelfer_id=found,
        home=" ".join(str(main.get("mannschaftHeim")).split())[:120],
        guest=" ".join(str(main.get("mannschaftGast")).split())[:120],
        side=side if side in SIDES else "",
        logos={
            key: choice
            for key in SIDES
            if (choice := _logo_choice((logos or {}).get(key))) is not None
        },
        started_by=user,
        ends_at=_midnight(now),
    )
    store(broadcast, read(broadcast, now, answer))
    if remember:
        from app.core import club_logos
        from app.core.models import Club

        for key, team in (("home", broadcast.home), ("guest", broadcast.guest)):
            choice = broadcast.logos.get(key)
            club = Club.objects.filter(pk=choice).first() if isinstance(choice, int) else None
            if club is not None:
                club_logos.assign(club, team, user)
    log_action(
        AuditAction.LIVE_BROADCAST_STARTED,
        user=user,
        target=broadcast,
        metadata={"match": str(broadcast), "darthelfer": found},
    )
    return broadcast


def stop(broadcast: LiveBroadcast, user) -> None:
    broadcast.stopped_at = timezone.now()
    broadcast.stopped_by = user
    broadcast.save(update_fields=["stopped_at", "stopped_by"])
    log_action(
        AuditAction.LIVE_BROADCAST_STOPPED,
        user=user,
        target=broadcast,
        metadata={"match": str(broadcast), "darthelfer": broadcast.darthelfer_id},
    )


def read(broadcast: LiveBroadcast, now: datetime | None = None, answer: dict | None = None) -> dict:
    """Fetch the match (network only: may run in a thread). Never raises."""
    now = now or timezone.now()
    data = dict(broadcast.darthelfer_data or {})
    try:
        answer = answer or darthelfer.fetch_json(
            f"/api/public/tournament/{broadcast.darthelfer_id}"
        )
    except darthelfer.DarthelferError:
        data["checked"] = now.isoformat()
        return data
    if not isinstance(answer, dict) or not answer.get("turnierMain"):
        data["checked"] = now.isoformat()
        return data
    # Neutral (another club's match): the home side first.
    data.update(darthelfer.parse_tournament(answer, broadcast.side != "guest"))
    data["running"] = []
    if data["state"] == darthelfer.LIVE:
        try:
            short = darthelfer.fetch_json(
                f"/api/public/tournament/gameshortinfos/{broadcast.darthelfer_id}"
            )
            data["running"] = darthelfer.parse_running(short, data["games"])
        except darthelfer.DarthelferError:
            pass
    if data["state"] == darthelfer.CLOSED and not data.get("closedAt"):
        data["closedAt"] = now.isoformat()
    data["checked"] = now.isoformat()
    return data


def store(broadcast: LiveBroadcast, data: dict) -> None:
    LiveBroadcast.objects.filter(pk=broadcast.pk).update(darthelfer_data=data)
    broadcast.darthelfer_data = data


def _checked(broadcast: LiveBroadcast) -> datetime | None:
    raw = (broadcast.darthelfer_data or {}).get("checked")
    try:
        return datetime.fromisoformat(raw) if raw else None
    except ValueError:
        return None


def refresh_stale(broadcasts, seconds: int = 10) -> None:
    """The ticker is open: read again what is older than ``seconds`` (in parallel)."""
    now = timezone.now()
    stale = [
        b
        for b in broadcasts
        # A finished match does not change any more.
        if not (b.darthelfer_data or {}).get("closedAt")
        and ((checked := _checked(b)) is None or now - checked >= timedelta(seconds=seconds))
    ]
    if not stale:
        return
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=min(len(stale), 4)) as pool:
        answers = list(pool.map(lambda b: read(b, now), stale))
    for b, data in zip(stale, answers, strict=True):
        store(b, data)


def info(broadcast: LiveBroadcast) -> dict:
    """Like ``darthelfer.row_info``: link, live/finished, score from our side."""
    data = broadcast.darthelfer_data or {}
    state = data.get("state") or darthelfer.NEW
    result = {
        "url": darthelfer.PUBLIC_URL.format(id=broadcast.darthelfer_id),
        "ticker": "",
        "live": state == darthelfer.LIVE,
        "finished": state == darthelfer.CLOSED,
        "score": None,
    }
    if state in (darthelfer.LIVE, darthelfer.CLOSED) and "played" in data:
        result["score"] = f"{data.get('own', 0)}:{data.get('opponent', 0)}"
        result["played"] = data.get("played", 0)
        result["total"] = data.get("total", 0)
    return result
