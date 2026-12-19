"""Cheat sheet for captains: who is assigned to the boards (from Darthelfer).

Darthelfer's public data names a team's players for a game as soon as that
team has assigned them to it. The live ticker shows a game's players only
once both teams are in (see ``darthelfer.parse_tournament``); the cheat
sheet is for captains and admins and shows every assigned player at once,
also when only one team has assigned its players.

Read from Darthelfer when the page is opened (kept a few seconds in the
cache), never stored.
"""

from __future__ import annotations

from django.core.cache import cache

from app.matchdays import darthelfer
from app.matchdays.models import Matchday

SECONDS = 10  # one answer serves every captain for a few seconds


def _fetch(key: str, path: str):
    hit = cache.get(key)
    if hit is not None:
        return hit
    answer = darthelfer.fetch_json(path)
    cache.set(key, answer, SECONDS)
    return answer


def _kind(game: dict) -> str:
    """ "EZ" singles, "DP" doubles: Darthelfer's type, else a pair's name."""
    if game["type"] in ("EZ", "DP"):
        return game["type"]
    if " / " in game["our"] or " / " in game["their"]:
        return "DP"
    return ""


def rounds(games: list[dict]) -> list[dict]:
    """The games in rounds: Darthelfer's round of each game (``bereich``),
    else games of one kind in a row (4 singles, 2 doubles, ...). Without
    either, every game is one round."""
    out: list[dict] = []
    for game in games:
        kind = _kind(game) or (out[-1]["kind"] if out else "")
        key = game.get("round") or kind
        if not out or out[-1]["key"] != key:
            out.append({"no": len(out) + 1, "key": key, "kind": kind, "games": []})
        out[-1]["games"].append(game)
    for item in out:
        item.pop("key")
        kinds = {_kind(g) for g in item["games"]} - {""}
        item["kind"] = kinds.pop() if len(kinds) == 1 else ""
        item["done"] = all(g["done"] for g in item["games"])
        item["won"] = sum(1 for g in item["games"] if g["result"] > 0)
        item["lost"] = sum(1 for g in item["games"] if g["result"] < 0)
    return out


def _pair(game: dict, side: int, players: dict) -> str:
    """The doubles pair of one side (1 home, 2 guest) from its two players."""
    ids = [game.get(f"doppelpartner{side}Player{n}Id") for n in (1, 2)]
    return " / ".join(players[i] for i in ids if i and players.get(i))


def lineup(matchday: Matchday, names: dict | None = None) -> dict | None:
    """Every game of a linked matchday with the players assigned so far, our
    side first. None without a link or when Darthelfer does not answer."""
    if not matchday.darthelfer_id:
        return None
    try:
        answer = _fetch(
            f"dh-lineup-{matchday.darthelfer_id}",
            f"/api/public/tournament/{matchday.darthelfer_id}",
        )
    except darthelfer.DarthelferError:
        return None
    main = (answer or {}).get("turnierMain") if isinstance(answer, dict) else None
    if not main:
        return None
    own = (names or {}).get(matchday.team_id, set())
    home_is_own = darthelfer.home_is_ours(matchday, main, own)
    parsed = darthelfer.parse_tournament(answer, home_is_own)

    players = {
        p.get("id"): " ".join(str(p.get("name") or "").split())
        for p in (main.get("tournamentPlayerEntities") or [])
        + (main.get("ranglistePlayerEntities") or [])
    }
    raw = {g.get("id"): g for g in main.get("tournamentLeagueGameEntities") or [] if g.get("id")}
    by_counter = {g.get("counter"): g for g in main.get("tournamentLeagueGameEntities") or []}

    boards = {}
    if parsed["state"] == darthelfer.LIVE:
        try:
            short = _fetch(
                f"dh-lineup-boards-{matchday.darthelfer_id}",
                f"/api/public/tournament/gameshortinfos/{matchday.darthelfer_id}",
            )
            for board in darthelfer.parse_running(short, parsed["games"]):
                if board["game"] is not None and not board["done"]:
                    boards[board["game"]] = board["board"]
        except darthelfer.DarthelferError:
            pass

    games = []
    for game in parsed["games"]:
        source = raw.get(game["entityId"]) or by_counter.get(game["no"]) or {}
        home = players.get(source.get("player1Id"), "") if source.get("player1Id") else ""
        guest = players.get(source.get("player2Id"), "") if source.get("player2Id") else ""
        # A doubles pair a team has chosen before Darthelfer creates the
        # game: only its two players are known (``doppelpartner<side>...``).
        home = home or _pair(source, 1, players)
        guest = guest or _pair(source, 2, players)
        our, their = (home, guest) if home_is_own else (guest, home)
        our_legs, their_legs = (
            (game["homeLegs"], game["guestLegs"])
            if home_is_own
            else (game["guestLegs"], game["homeLegs"])
        )
        result = 0
        if game["done"]:
            result = 1 if (our_legs or 0) > (their_legs or 0) else -1
        games.append(
            {
                "no": game["no"],
                "type": game["type"],
                "our": our,
                "their": their,
                "ourLegs": our_legs,
                "theirLegs": their_legs,
                "done": game["done"],
                "result": result,
                "board": boards.get(game["no"], ""),
                # Darthelfer's round of the game (1, 2, ...), when it says.
                "round": source.get("bereich"),
            }
        )
    for game in games:
        game["kind"] = _kind(game)
    return {
        "state": parsed["state"],
        "live": parsed["state"] == darthelfer.LIVE,
        "finished": parsed["state"] == darthelfer.CLOSED,
        "own": parsed["own"],
        "opponent": parsed["opponent"],
        "rounds": rounds(games),
    }
