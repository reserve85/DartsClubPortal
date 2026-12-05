import { useEffect, useRef, useState } from "react";

/**
 * Darthelfer's live boards, pushed by its websocket (STOMP over a plain
 * WebSocket, the transport its own live page uses via SockJS). Every visit
 * thrown arrives on ``/topic/public/tournament/game/infos/<event id>`` as the
 * whole list of boards of that event, so nothing has to be polled for them.
 * The page keeps polling the server (slower) for score, state and names.
 */

export interface BoardSide {
  id: string;
  name: string;
  legs: number | null;
  rest: number | null;
  average: string | number | null;
  lastThrow?: number | null;
  visits?: (number | null)[];
  active?: boolean;
  starter?: boolean;
  canCheck?: boolean;
  t180?: number;
  /** The game so far (live view of a running game). */
  stats?: LiveNumbers;
  /** Every visit of the current leg. */
  leg?: { score: number | null; rest: number | null; bust: boolean }[];
}

export interface LiveNumbers {
  first9: string | number | null;
  legAverage: string | number | null;
  bestLeg: number | null;
  worstLeg: number | null;
  highFinish: number | null;
  t100: number;
  t140: number;
  t171: number;
}

export interface Board {
  key: string;
  board: string;
  game: number | null;
  home: BoardSide;
  guest: BoardSide;
  inGame: boolean;
  done?: boolean;
  soon?: boolean;
  bestOf?: number | null;
  /** Number of the current leg. */
  leg?: number | null;
}

export interface GameLink {
  no: number;
  gameId?: string;
  homeId?: string;
}

export type SocketState = "off" | "connecting" | "live";

const VISITS = 3;

function num(value: unknown): number | null {
  if (value === null || value === undefined || value === "") return null;
  const n = Number(value);
  return Number.isFinite(n) ? Math.trunc(n) : null;
}

type Info = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any

function side(info: Info, n: 1 | 2): BoardSide {
  const id: string = info[`spieler${n}Id`] || "";
  const scores: Info[] = [...(info[`legSpieler${n}`]?.scores || [])].sort((a, b) => (a.counter || 0) - (b.counter || 0));
  const thrown = scores.filter((s) => s.value !== null && s.value !== undefined);
  const visits = thrown.filter((s) => !s.invalid).map((s) => num(s.value));
  return {
    id,
    name: String(info[`spieler${n}Name`] || "").replace(/\s+/g, " ").trim(),
    legs: num(info[`spieler${n}Legs`]),
    rest: num(info[`spieler${n}Togo`]),
    average: info[`spieler${n}Average`] ?? null,
    lastThrow: num(info[`spieler${n}LastThrow`]),
    visits: visits.slice(-VISITS),
    active: !!id && info.spielerIdActive === id,
    starter: !!id && info.spielerIdLegAnwurf === id,
    canCheck: !!info[`canCheckSpieler${n}`],
    t180: num(info[`spieler${n}Count180er`]) || 0,
    stats: {
      first9: info[`spieler${n}AverageFirst9`] ?? null,
      legAverage: info[`spieler${n}AverageLeg`] ?? null,
      bestLeg: num(info[`spieler${n}Best`]),
      worstLeg: num(info[`spieler${n}WorstLeg`]),
      highFinish: num(info[`spieler${n}HighOut`]),
      t100: num(info[`spieler${n}Count100Plus`]) || 0,
      t140: num(info[`spieler${n}Count140Plus`]) || 0,
      t171: num(info[`spieler${n}Count171er`]) || 0,
    },
    leg: thrown.map((s) => ({ score: num(s.value), rest: num(s.togo), bust: !!s.invalid })),
  };
}

function natural(text: string): string {
  return (text || "").replace(/\d+/g, (d) => d.padStart(6, "0")).toLowerCase();
}

/** Twin of ``parse_running`` in app/matchdays/darthelfer.py: home side first. */
export function parseBoards(infos: Info[], games: GameLink[]): Board[] {
  const byGame = new Map(games.filter((g) => g.gameId).map((g) => [g.gameId as string, g]));
  const homeIds = new Set(games.map((g) => g.homeId).filter(Boolean));
  const boards = (infos || []).map((info) => {
    let one = side(info, 1);
    let two = side(info, 2);
    const game = byGame.get(info.gameId);
    const swap = game ? !!game.homeId && two.id === game.homeId : homeIds.has(two.id) && !homeIds.has(one.id);
    if (swap) [one, two] = [two, one];
    return {
      key: info.gameId || info.boardId || info.id || "",
      board: info.boardName || "",
      game: game ? game.no : null,
      home: one,
      guest: two,
      inGame: !!info.inGame,
      done: !!info.abgeschlossen,
      soon: !!info.startssoon,
      bestOf: num(info.bestOfLegs),
      leg: num(info.legSpieler1?.legnummer),
    };
  });
  return boards.sort((a, b) => Number(a.done) - Number(b.done) || natural(a.board).localeCompare(natural(b.board)));
}

/** Split a websocket message into STOMP frames ({command, headers, body}). */
function frames(data: string) {
  return data
    .split("\0")
    .map((raw) => raw.replace(/^\n+/, ""))
    .filter(Boolean)
    .map((raw) => {
      const cut = raw.indexOf("\n\n");
      const head = (cut < 0 ? raw : raw.slice(0, cut)).split("\n");
      const headers: Record<string, string> = {};
      for (const line of head.slice(1)) {
        const i = line.indexOf(":");
        if (i > 0 && !(line.slice(0, i) in headers)) headers[line.slice(0, i)] = line.slice(i + 1);
      }
      return { command: head[0], headers, body: cut < 0 ? "" : raw.slice(cut + 2) };
    });
}

const TOPIC = "/topic/public/tournament/game/infos/";

/**
 * Follows the given Darthelfer events while the page is visible:
 * ``onBoards(eventId, gameShortInfos)`` for every push. Reconnects with a
 * growing pause; disconnects while the page is hidden (like Darthelfer).
 */
export function useDarthelferSocket(url: string, eventIds: string[], onBoards: (eventId: string, infos: Info[]) => void): SocketState {
  const [state, setState] = useState<SocketState>("off");
  const handler = useRef(onBoards);
  handler.current = onBoards;
  const key = [...new Set(eventIds.filter(Boolean))].sort().join(",");

  useEffect(() => {
    const ids = key ? key.split(",") : [];
    if (!url || ids.length === 0 || typeof WebSocket === "undefined") {
      setState("off");
      return;
    }
    let socket: WebSocket | null = null;
    let retry: number | undefined;
    let tries = 0;
    let stopped = false;

    const connect = () => {
      window.clearTimeout(retry);
      if (stopped || socket || document.visibilityState !== "visible") return;
      setState("connecting");
      let ws: WebSocket;
      try {
        ws = new WebSocket(url);
      } catch {
        setState("off");
        return;
      }
      socket = ws;
      ws.onopen = () => ws.send("CONNECT\naccept-version:1.1,1.2\nheart-beat:0,0\n\n\0");
      ws.onmessage = (event) => {
        if (typeof event.data !== "string") return;
        for (const f of frames(event.data)) {
          if (f.command === "CONNECTED") {
            tries = 0;
            setState("live");
            ids.forEach((id, i) => ws.send(`SUBSCRIBE\nid:sub-${i}\ndestination:${TOPIC}${id}\n\n\0`));
          } else if (f.command === "MESSAGE" && f.headers.destination?.startsWith(TOPIC)) {
            try {
              const body = JSON.parse(f.body);
              handler.current(f.headers.destination.slice(TOPIC.length), body.gameShortInfos || []);
            } catch {
              /* a broken message: the next one or the polling fixes it */
            }
          } else if (f.command === "ERROR") {
            ws.close();
          }
        }
      };
      ws.onclose = () => {
        if (socket === ws) socket = null;
        setState("off");
        if (stopped) return;
        tries += 1;
        retry = window.setTimeout(connect, Math.min(60, 5 * 2 ** Math.min(tries - 1, 4)) * 1000);
      };
      ws.onerror = () => ws.close();
    };

    const disconnect = () => {
      window.clearTimeout(retry);
      const ws = socket;
      socket = null;
      if (ws) {
        ws.onclose = null;
        ws.close();
      }
      setState("off");
    };

    const visibility = () => (document.visibilityState === "visible" ? connect() : disconnect());
    document.addEventListener("visibilitychange", visibility);
    connect();
    return () => {
      stopped = true;
      document.removeEventListener("visibilitychange", visibility);
      disconnect();
    };
  }, [url, key]);

  return state;
}
