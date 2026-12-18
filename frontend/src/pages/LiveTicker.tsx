import { Head, Link, router, usePage } from "@inertiajs/react";
import { Badge, Box, Button, CopyButton, Group, Paper, Progress, SimpleGrid, Stack, Switch, Text, UnstyledButton, useComputedColorScheme } from "@mantine/core";
import { IconBroadcast, IconChartBar, IconChevronDown, IconCheck, IconChevronUp, IconCopy, IconDeviceTv, IconExternalLink, IconMaximize, IconPlayerStop, IconQrcode, IconTarget, IconX } from "@tabler/icons-react";
import dayjs from "dayjs";
import { Fragment, isValidElement, useCallback, useEffect, useMemo, useRef, useState, type ReactElement, type ReactNode } from "react";
import { Flash } from "../components/Flash";
import { GameStatsModal, MatchdayStatsModal } from "../components/LiveStats";
import { PointCelebration, type Celebration } from "../components/PointCelebration";
import type { DarthelferInfo, MatchdayRowData } from "../components/Matchdays";
import AppLayout from "../layout/AppLayout";
import { parseBoards, useDarthelferSocket, type Board, type BoardSide } from "../components/darthelferLive";
import { EmptyState, PageHeader } from "../components/ui";
import { KeepAwakeVideo, TvSchemeButton } from "../components/TvScreen";
import { StartBroadcastButton, type BroadcastUrls } from "../components/LiveBroadcast";
import { TeamLogo, type Logo } from "../components/TeamLogo";
import { useT } from "../i18n";
import type { SharedProps } from "../types";

interface Game {
  no: number;
  type: string;
  home: string;
  guest: string;
  homeLegs: number | null;
  guestLegs: number | null;
  done: boolean;
  gameId?: string;
  /** Darthelfer's id of the league game (its statistics). */
  entityId?: string;
  homeId?: string;
  /** Not created at Darthelfer yet. */
  placeholder?: boolean;
}

interface TickerMatchday {
  id: number;
  teamId: number;
  team: string;
  opponent: string;
  home: boolean;
  venue: string;
  time: string;
  location: string;
  own: boolean;
  /** Two of our teams play each other: home team first, every game won is ours. */
  derby?: boolean;
  darthelfer: DarthelferInfo | null;
  games: Game[];
  running: Board[];
  homeIsOwn: boolean;
  legsToWin?: number | null;
  /** Games a matchday of this team usually has (placeholders for the rest). */
  expectedGames?: number | null;
  checked: string | null;
  eventId?: string;
  /** A Darthelfer match shown by hand (no matchday). */
  broadcast?: { neutral: boolean; startedBy: string; stopUrl: string } | null;
  /** Club logos (optional; ours: the header logo). */
  teamLogo?: Logo | null;
  opponentLogo?: Logo | null;
}

interface Props {
  matchdays: TickerMatchday[];
  linked: boolean;
  socket?: string;
  now: string;
  /** TV view (?tv=1): for a screen in the club house, without the menu. */
  tv?: boolean;
  /** TV view, nobody plays today: the next matchdays. */
  upcoming?: MatchdayRowData[];
  /** An approved live screen without an account: nothing to leave to. */
  screen?: boolean;
  /** Where a TV opens the live view (shown below the ticker). */
  liveUrl?: string;
  /** Start a live broadcast (members, not a live screen). */
  broadcastUrls?: BroadcastUrls | null;
}

/** One matchday as shown: the server's data with the boards pushed live on top. */
interface View {
  m: TickerMatchday;
  boards: Board[];
  games: Game[];
  own: number | null;
  opponent: number | null;
  played: number;
  total: number;
}

// Polling the server: every 10 s while live, 30 s otherwise. With the
// websocket the boards (and the legs of the running games) come live, the
// server is then only asked every 30 s for state, finished games and names.
const LIVE_SECONDS = 10;
const IDLE_SECONDS = 30;
// Back from hidden or asleep: the games decided meanwhile arrive within this
// time (the catch-up request, the socket connecting again) and are not
// celebrated any more.
const CATCH_UP_MS = 20000;
const BEAT_MS = 5000;
// TV view with several matchdays: the last games decided shown per matchday.
const RECENT_GAMES = 2;

/** The running games' legs from the boards; the score counted from the games. */
function merge(m: TickerMatchday, pushed: Board[] | undefined): View {
  const dh = m.darthelfer;
  const boards = dh?.finished ? [] : pushed ?? m.running;
  const byGame = new Map(boards.filter((b) => b.game !== null).map((b) => [b.game as number, b]));
  const need = m.legsToWin ?? null;
  const games = m.games.map((g) => {
    const b = byGame.get(g.no);
    if (!b || g.done || b.home.legs === null || b.guest.legs === null) return g;
    const [hl, gl] = [b.home.legs, b.guest.legs];
    const done = hl !== gl && (!!b.done || (need !== null && Math.max(hl, gl) >= need));
    return { ...g, homeLegs: hl, guestLegs: gl, done };
  });
  // Darthelfer creates the games one after another: the rest as placeholders
  // (as many games as the team's matchdays usually have).
  const expected = dh ? m.expectedGames ?? 0 : 0;
  let next = games.reduce((n, g) => Math.max(n, g.no || 0), 0);
  while (games.length < expected) {
    next += 1;
    games.push({ no: next, type: "", home: "", guest: "", homeLegs: null, guestLegs: null, done: false, placeholder: true });
  }
  let own: number | null = null;
  let opponent: number | null = null;
  let played = dh?.played ?? 0;
  if (dh?.score && games.length) {
    let home = 0;
    let guest = 0;
    for (const g of games) {
      if (!g.done || g.homeLegs === null || g.guestLegs === null) continue;
      if (g.homeLegs > g.guestLegs) home += 1;
      else guest += 1;
    }
    [own, opponent] = m.homeIsOwn ? [home, guest] : [guest, home];
    played = home + guest;
  } else if (dh?.score && dh.total) {
    // No league games (e.g. a tournament linked by hand): no team score.
    [own, opponent] = dh.score.split(":").map(Number);
  }
  return { m, boards, games, own, opponent, played, total: Math.max(dh?.total ?? 0, games.length) };
}

/** Live ticker of the whole club: every matchday of today, live from Darthelfer. */
export default function LiveTicker({ matchdays, now, socket = "", tv = false, upcoming = [], screen = false, liveUrl = "", broadcastUrls = null }: Props) {
  const t = useT();
  const [pushed, setPushed] = useState<Record<string, Board[]>>({});
  const eventIds = matchdays.map((m) => m.eventId || "").filter(Boolean);
  const onBoards = useCallback(
    (eventId: string, infos: Record<string, unknown>[]) => {
      const m = matchdays.find((x) => x.eventId === eventId);
      if (m) setPushed((p) => ({ ...p, [eventId]: parseBoards(infos, m.games) }));
    },
    [matchdays],
  );
  const socketState = useDarthelferSocket(socket, eventIds, onBoards);
  const realtime = socketState === "live";

  const views = useMemo(
    () => matchdays.map((m) => merge(m, realtime && m.eventId ? pushed[m.eventId] : undefined)),
    [matchdays, pushed, realtime],
  );

  // A game of a live matchday is decided: show it (ours with logo and burst,
  // theirs calmly). Each game once - also when it flickers (socket lost,
  // server a tick behind) - and only for a game seen being decided live:
  // nothing for the games done at the first look, nor for those decided while
  // the page was hidden or asleep (phone locked, tab in the background) and
  // only caught up with on return.
  const seenDone = useRef<Record<number, Set<number>>>({});
  const [party, setParty] = useState<Celebration[]>([]);
  const quietUntil = useRef(0);
  useEffect(() => {
    const hush = () => {
      quietUntil.current = Math.max(quietUntil.current, Date.now() + CATCH_UP_MS);
    };
    const visibility = () => {
      if (document.visibilityState !== "visible") setParty([]);
      hush();
    };
    // A page the browser froze (no timers run) shows as a gap in this beat,
    // also where no visibility event comes (a TV that slept).
    let beat = Date.now();
    const timer = window.setInterval(() => {
      const now = Date.now();
      if (now - beat > 4 * BEAT_MS) hush();
      beat = now;
    }, BEAT_MS);
    const events = ["pageshow", "online"] as const;
    document.addEventListener("visibilitychange", visibility);
    document.addEventListener("resume", hush);
    events.forEach((e) => window.addEventListener(e, hush));
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", visibility);
      document.removeEventListener("resume", hush);
      events.forEach((e) => window.removeEventListener(e, hush));
    };
  }, []);
  useEffect(() => {
    const quiet = document.visibilityState !== "visible" || Date.now() < quietUntil.current;
    const decided: Celebration[] = [];
    for (const v of views) {
      if (v.own === null || v.opponent === null) continue;
      const first = !seenDone.current[v.m.id];
      const seen = (seenDone.current[v.m.id] ??= new Set());
      for (const g of v.games) {
        if (!g.done || g.homeLegs === null || g.guestLegs === null || seen.has(g.no)) continue;
        seen.add(g.no);
        if (first || quiet || !v.m.darthelfer?.live || v.m.broadcast?.neutral) continue;
        const homeWon = g.homeLegs > g.guestLegs;
        if (v.m.derby) {
          // Derby: whoever wins, it is ours - the winning team first.
          const [win, lose] = homeWon ? [v.m.team, v.m.opponent] : [v.m.opponent, v.m.team];
          decided.push({
            key: `${v.m.id}-${g.no}`,
            ours: true,
            derby: true,
            team: win,
            opponentTeam: lose,
            own: homeWon ? v.own : v.opponent,
            opponent: homeWon ? v.opponent : v.own,
            ourPlayer: homeWon ? g.home : g.guest,
            theirPlayer: homeWon ? g.guest : g.home,
            ourLegs: homeWon ? g.homeLegs : g.guestLegs,
            theirLegs: homeWon ? g.guestLegs : g.homeLegs,
          });
          continue;
        }
        const [ourPlayer, theirPlayer] = v.m.homeIsOwn ? [g.home, g.guest] : [g.guest, g.home];
        const [ourLegs, theirLegs] = v.m.homeIsOwn ? [g.homeLegs, g.guestLegs] : [g.guestLegs, g.homeLegs];
        decided.push({
          key: `${v.m.id}-${g.no}`,
          ours: homeWon === v.m.homeIsOwn,
          team: v.m.team,
          opponentTeam: v.m.opponent,
          own: v.own,
          opponent: v.opponent,
          ourPlayer,
          theirPlayer,
          ourLegs,
          theirLegs,
        });
      }
    }
    if (decided.length) setParty((p) => [...p, ...decided].slice(-4));
  }, [views]);
  const partyDone = useCallback(() => setParty((p) => p.slice(1)), []);

  const live = matchdays.filter((m) => m.darthelfer?.live).length;
  // The games of each matchday: shown by default with at most one live
  // matchday; with several, the boards of all of them fit on one screen.
  // A choice holds while the page is open (not stored).
  const [chosen, setChosen] = useState<boolean | null>(null);
  const showGames = chosen ?? live < 2;
  const seconds = live && !realtime ? LIVE_SECONDS : IDLE_SECONDS;
  // Always asking, also when every match is finished: a broadcast that a
  // member stops (or starts) on another phone, a new day, a matchday that
  // starts. Asking while nothing runs costs the server next to nothing.
  useEffect(() => {
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") // AJAX: only the data, the page stays where it is (no reload, no jump).
        router.reload({ only: ["matchdays", "now"] });
    }, seconds * 1000);
    // Back on the page (phone unlocked, tab shown again): catch up at once.
    const back = () => {
      if (document.visibilityState === "visible") router.reload({ only: ["matchdays", "now"] });
    };
    document.addEventListener("visibilitychange", back);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", back);
    };
  }, [seconds]);

  const celebration = party.length > 0 && <PointCelebration key={party[0].key} item={party[0]} onDone={partyDone} />;
  if (tv) {
    // Large cards for the running matchdays only; the finished (and later)
    // ones as one large line each, so everything stays readable from afar.
    // A matchday started at Darthelfer long before its first dart (lineup
    // entered early) stays a line ("starts soon") while another one is
    // played - large only from the first throw on.
    const live = views.filter((v) => v.m.darthelfer?.live);
    const thrown = live.filter(hasThrown);
    const running = thrown.length > 0 ? thrown : live;
    const big = running.length > 0 ? running : views.length <= 2 ? views : [];
    const small = views.filter((v) => !big.includes(v));
    // One large card: every game (beside the boards). Several side by side:
    // the running games and the last ones decided, so that all of them fit.
    const tvGames = big.length === 1 ? "all" : "recent";
    // What changes the layout itself (not a visit or a score): the zoom is
    // searched anew only then.
    const layoutKey = [
      big.map((v) => `${v.m.id}:${v.boards.length}:${v.games.length}`).join(","),
      small.map((v) => v.m.id).join(","),
      upcoming.length,
    ].join("|");
    return (
      <TvView now={now} live={running.length} realtime={realtime} celebration={celebration} upcoming={upcoming} screen={screen} layoutKey={layoutKey}>
        {matchdays.length > 0 && (
          <Stack gap={16}>
            {big.length > 0 && (
              <div className={big.length > 1 ? "tv-grid is-multi" : "tv-grid"}>
                {big.map((v) => (
                  <TickerCard key={v.m.id} v={v} showGames tv={tvGames} />
                ))}
              </div>
            )}
            {small.length > 0 && (
              <div className={small.length > 1 ? "tv-results is-multi" : "tv-results"}>
                {small.map((v) => (
                  <TvResult key={v.m.id} v={v} soon={!!v.m.darthelfer?.live && !hasThrown(v)} />
                ))}
              </div>
            )}
          </Stack>
        )}
      </TvView>
    );
  }

  return (
    <>
      <Head title={t("Live ticker")} />
      {celebration}
      <PageHeader
        title={t("Live ticker")}
        subtitle={[dayjs(now).format("dd, DD.MM.YYYY"), live ? t("%(n)s live", { n: live }) : null].filter(Boolean).join(" · ")}
        left={<IconBroadcast size={40} stroke={1.5} />}
        actions={
          <Group gap="md" wrap="wrap" justify="flex-end" className="ticker-actions">
            {broadcastUrls && <StartBroadcastButton urls={broadcastUrls} />}
            {views.some((v) => v.games.length > 0) && (
              <Switch checked={showGames} onChange={(e) => setChosen(e.currentTarget.checked)} label={t("Game overview")} />
            )}
            <Button component={Link} href="/schedule/" color="gray">
              {t("Schedule")}
            </Button>
            <Button
              color="gray"
              visibleFrom="sm"
              leftSection={<IconDeviceTv size={16} />}
              title={t("Full screen for a TV in the club house: no menu, large, the screen stays on.")}
              onClick={() => {
                // Full screen needs the click itself; then into the TV view.
                document.documentElement.requestFullscreen?.().catch(() => undefined);
                router.visit("/live/?tv=1");
              }}
            >
              {t("TV view")}
            </Button>
            <Button
              component={Link}
              href="/live/screens/"
              color="gray"
              visibleFrom="sm"
              leftSection={<IconQrcode size={16} />}
              title={t("Screens that show the live view without an account")}
            >
              {t("Live screens")}
            </Button>
          </Group>
        }
      >
        <Group gap="xs" wrap="nowrap" align="center">
          {realtime && (
            <Badge variant="light" color="teal" leftSection={<span className="live-dot-sm is-teal" />} style={{ flexShrink: 0 }}>
              {t("Real time")}
            </Badge>
          )}
          <Text size="sm" c="dimmed">
            {realtime
              ? t("Every matchday of the club today. Every visit appears at once.")
              : t("Every matchday of the club today. The scores update every %(n)s seconds.", { n: seconds })}
          </Text>
        </Group>
      </PageHeader>

      {matchdays.length === 0 ? (
        <EmptyState>{t("No team plays today.")}</EmptyState>
      ) : (
        <Stack gap="md">
          {views.length > 1 && <QuickOverview views={views} />}
          {views.map((v) => (
            <TickerCard key={v.m.id} v={v} showGames={showGames} />
          ))}
        </Stack>
      )}
      {liveUrl && <TvHint url={liveUrl} />}
    </>
  );
}

/** Where to find the live view for a TV: the address, no account needed. */
function TvHint({ url }: { url: string }) {
  const t = useT();
  return (
    <Paper withBorder radius="md" p="md" mt="lg">
      <Group gap="md" wrap="nowrap" align="flex-start">
        <IconDeviceTv size={32} stroke={1.5} style={{ flexShrink: 0, marginTop: 2 }} />
        <Stack gap={6} style={{ minWidth: 0, flex: 1 }}>
          <Text fw={800}>{t("Live view on a TV")}</Text>
          <Text size="sm" c="dimmed">
            {t("Open this address on the TV - no account needed. It shows a QR code: scan it with your phone and approve the screen.")}
          </Text>
          <Group gap="xs" wrap="wrap">
            <Text fw={800} fz="lg" className="num" style={{ overflowWrap: "anywhere" }}>{url}</Text>
            <CopyButton value={url}>
              {({ copied, copy }) => (
                <Button
                  size="compact-sm"
                  variant="light"
                  color={copied ? "teal" : undefined}
                  leftSection={copied ? <IconCheck size={14} /> : <IconCopy size={14} />}
                  onClick={copy}
                >
                  {copied ? t("Copied") : t("Copy")}
                </Button>
              )}
            </CopyButton>
          </Group>
          <Group gap="xs">
            <Button component={Link} href="/live/screens/" size="compact-sm" color="gray" leftSection={<IconQrcode size={14} />}>
              {t("Live screens")}
            </Button>
          </Group>
        </Stack>
      </Group>
    </Paper>
  );
}

/** All teams at a glance: status, score, progress - a tap jumps to the details. */
function QuickOverview({ views }: { views: View[] }) {
  const t = useT();
  return (
    <SimpleGrid cols={{ base: views.length >= 4 ? 2 : 1, xs: 2, md: Math.min(views.length, 3) }} spacing={views.length >= 4 ? 8 : "sm"} className={views.length >= 4 ? "quick-grid is-many" : "quick-grid"}>
      {views.map(({ m, own, opponent, played, total }) => {
        const dh = m.darthelfer;
        // A derby has no "behind": both teams are ours.
        const lead = m.derby || m.broadcast?.neutral || own === null || opponent === null ? 0 : Math.sign(own - opponent);
        return (
          <UnstyledButton
            key={m.id}
            className={dh?.live ? "quick-tile is-live" : "quick-tile"}
            onClick={() => document.getElementById(`md-${m.id}`)?.scrollIntoView({ behavior: "smooth", block: "start" })}
          >
            <Group justify="space-between" wrap="nowrap" gap="sm">
              <Box style={{ minWidth: 0 }}>
                <Group gap={6} wrap="nowrap">
                  {dh?.live ? <span className="live-dot-sm is-red" /> : null}
                  <Text size="xs" fw={800} tt="uppercase" c={dh?.live ? "red" : "dimmed"} style={{ letterSpacing: ".06em" }}>
                    {dh?.live ? t("Live") : dh?.finished ? t("Final score") : t("not started")}
                  </Text>
                </Group>
                <Text fw={800} size="sm" lineClamp={2} mt={2} lh={1.25}>{m.team}</Text>
                <Text size="xs" c="dimmed" truncate>{m.broadcast ? `${t("Broadcast")} · ${t("vs.")}` : m.derby ? `${t("Derby")} · ${t("vs.")}` : m.home ? t("vs.") : t("at")} {m.opponent}</Text>
              </Box>
              <Box ta="right" style={{ flexShrink: 0 }}>
                {own === null ? (
                  <Text fw={800} fz={20} lh={1} className="num" c="dimmed">{dh?.live ? "–:–" : m.time || "–"}</Text>
                ) : (
                  <Text fw={900} fz={28} lh={1} className="num" c={lead > 0 ? "teal" : lead < 0 ? "red" : undefined}>
                    <Flash value={`${own}:${opponent}`}>{own}:{opponent}</Flash>
                  </Text>
                )}
                {total ? (
                  <Text size="xs" c="dimmed" mt={4} className="num">{played}/{total}</Text>
                ) : null}
              </Box>
            </Group>
            {total ? (
              <Progress size={4} radius="xl" mt={8} value={(100 * played) / total} color={dh?.live ? "red" : "gray"} />
            ) : null}
          </UnstyledButton>
        );
      })}
    </SimpleGrid>
  );
}

/** TV view: every game, or the running ones and the last ones decided. */
type TvGames = "all" | "recent";

function TickerCard({ v, showGames, tv: tvGames }: { v: View; showGames: boolean; tv?: TvGames }) {
  const t = useT();
  const tv = !!tvGames;
  const { m, own, opponent, played, total, boards } = v;
  // One card can be opened or closed on its own; the switch on top resets it.
  const [open, setOpen] = useState(showGames);
  useEffect(() => setOpen(showGames), [showGames]);
  const dh = m.darthelfer;
  const lead = m.derby || m.broadcast?.neutral || own === null || opponent === null ? 0 : Math.sign(own - opponent);
  // Statistics (read from Darthelfer when opened, nothing stored).
  // A running game opens live (its board); a finished one Darthelfer's statistics.
  const [gameStats, setGameStats] = useState<{ url: string; no: number } | null>(null);
  const [mdStats, setMdStats] = useState<string | null>(null);
  // Darthelfer lists the home side first; the ticker shows our side first.
  const pair = (home: string, guest: string) => (m.homeIsOwn ? [home, guest] : [guest, home]);
  const legs = (a: number | null, b: number | null) => (m.homeIsOwn ? [a, b] : [b, a]);
  const onBoard = new Set(boards.filter((b) => !b.done && b.game !== null).map((b) => b.game));
  const isRunning = (g: Game) => {
    const [la, lb] = legs(g.homeLegs, g.guestLegs);
    return !g.done && (onBoard.has(g.no) || (la !== null && lb !== null && la + lb > 0));
  };
  const games = tvGames === "recent" ? recentGames(v.games, isRunning) : v.games;
  // The blocks of the evening as played (four singles, two doubles, ...),
  // each with its own score; only where Darthelfer tells singles and doubles.
  const blocks = gameBlocks(v.games, (g) => {
    const [la, lb] = legs(g.homeLegs, g.guestLegs);
    return g.done && la !== null && lb !== null ? (la > lb ? 1 : -1) : 0;
  });
  // TV, one card: the boards left, every game in one column right (a TV in
  // landscape does not scroll).
  const split = tvGames === "all" && boards.length > 0 && games.length > 0;
  // A broadcast's card has a negative id (never a matchday's).
  const statsBase = m.broadcast ? `/live/broadcasts/${-m.id}/` : `/live/${m.id}/`;
  const statsOf = (g: Game) => `${statsBase}game/${g.entityId}/`;
  const stats = !tv;
  const neutral = !!m.broadcast?.neutral;
  // A board of a league game opens that game live.
  const openBoard = (no: number | null) => {
    const g = stats && no !== null ? games.find((x) => x.no === no && x.entityId) : undefined;
    return g ? () => setGameStats({ url: statsOf(g), no: g.no }) : undefined;
  };

  return (
    <Paper id={`md-${m.id}`} withBorder radius="lg" p={0} className={dh?.live ? "ticker-card is-live" : "ticker-card"} style={{ overflow: "hidden", scrollMarginTop: 72 }}>
      {/* Status line */}
      <Group justify="space-between" px="md" pt="sm" gap="xs">
        <Group gap={6}>
          {dh?.live ? (
            <Badge color="red" variant="filled" leftSection={<span className="live-dot-sm" />}>{t("Live")}</Badge>
          ) : dh?.finished ? (
            <Badge color="gray" variant="filled">{t("Final score")}</Badge>
          ) : (
            <Badge color="gray" variant="light">{m.time ? t("from %(time)s", { time: m.time }) : t("not started")}</Badge>
          )}
          {m.broadcast ? (
            <Badge variant="filled" color="violet" title={m.broadcast.startedBy ? t("started by %(name)s", { name: m.broadcast.startedBy }) : undefined}>
              {t("Broadcast")}
            </Badge>
          ) : m.derby ? (
            <Badge variant="filled" color="orange">{t("Derby")}</Badge>
          ) : (
            <Badge variant="light" color="brand">{m.venue}</Badge>
          )}
          {m.own && <Badge variant="light" color="brand">{t("my team")}</Badge>}
        </Group>
        {!tv && <Group gap={4} wrap="nowrap">
        {m.broadcast && (
          <Button
            size="compact-xs"
            color="red"
            leftSection={<IconPlayerStop size={13} />}
            onClick={() => {
              if (window.confirm(t("Stop this live broadcast? It disappears everywhere, the live screens too."))) {
                router.post(m.broadcast!.stopUrl, {}, { preserveScroll: true });
              }
            }}
          >
            {t("Stop broadcast")}
          </Button>
        )}
        {stats && dh && (dh.live || dh.finished) && (
          <Button
            size="compact-xs"
            variant="light"
            color="gray"
            leftSection={<IconChartBar size={13} />}
            onClick={() => setMdStats(`${statsBase}stats/`)}
          >
            {t("Statistics")}
          </Button>
        )}
        {dh && (
          <Button
            component="a"
            href={dh.url}
            target="_blank"
            rel="noopener noreferrer"
            size="compact-xs"
            variant="light"
            color="gray"
            rightSection={<IconExternalLink size={12} />}
          >
            Darthelfer
          </Button>
        )}
        </Group>}
      </Group>
      <MatchdayStatsModal
        url={mdStats}
        swap={!m.homeIsOwn}
        names={[m.team, m.opponent]}
        link={dh?.url}
        onClose={() => setMdStats(null)}
        onGame={(entityId, no) => setGameStats({ url: `${statsBase}game/${entityId}/`, no })}
      />
      <GameStatsModal
        url={gameStats?.url ?? null}
        no={gameStats?.no ?? null}
        live={gameStats ? boards.find((r) => r.game === gameStats.no) ?? null : null}
        swap={!m.homeIsOwn}
        link={dh?.url}
        onClose={() => setGameStats(null)}
      />

      <div className={split ? "ticker-body is-split" : "ticker-body"}>
      <div className="ticker-main">
      {/* Scoreboard: our team - score - opponent */}
      <Box px="md" py="md" className="scoreboard">
        <Group gap={10} justify="flex-end" wrap="nowrap" className="scoreboard-side is-left">
          <Text fw={800} ta="right" lineClamp={2} className="scoreboard-name">{m.team}</Text>
          <TeamLogo logo={m.teamLogo} className="scoreboard-logo" />
        </Group>
        {own === null && m.time && !dh?.live ? (
          <Box className="scoreboard-score is-time">
            <span className="num">{m.time}</span>
          </Box>
        ) : (
          <Box className={dh?.live ? "scoreboard-score is-live" : "scoreboard-score"}>
            <Flash value={own} className="num" style={{ color: lead > 0 ? "var(--mantine-color-teal-5)" : undefined }}>{own ?? "–"}</Flash>
            <span className="scoreboard-colon">:</span>
            <Flash value={opponent} className="num" style={{ color: lead < 0 ? "var(--mantine-color-red-5)" : undefined }}>{opponent ?? "–"}</Flash>
          </Box>
        )}
        <Group gap={10} wrap="nowrap" className="scoreboard-side">
          <TeamLogo logo={m.opponentLogo} className="scoreboard-logo" />
          <Text fw={800} lineClamp={2} className="scoreboard-name">{m.opponent}</Text>
        </Group>
      </Box>

      {own !== null && total ? (
        <Box px="md" pb="sm">
          <Progress.Root size={6} radius="xl">
            <Progress.Section value={(100 * played) / total} color={dh?.live ? "red" : "gray"} />
          </Progress.Root>
          <Text size="xs" c="dimmed" mt={6} ta="center">
            {t("%(played)s of %(total)s games played", { played, total })}
          </Text>
        </Box>
      ) : null}

      {boards.length > 0 && (
        <Box px="md" pb="md">
          <SectionTitle>{t("On the boards now")}</SectionTitle>
          <SimpleGrid cols={split ? 1 : { base: 1, sm: 2 }} spacing="xs" className="board-grid">
            {boards.map((r) => {
              const [a, b] = m.homeIsOwn ? [r.home, r.guest] : [r.guest, r.home];
              return (
                <Paper
                  key={r.key || r.board}
                  radius="md"
                  p="sm"
                  className={[r.done ? "board-card is-done" : "board-card", openBoard(r.game) ? "is-link" : ""].join(" ").trim()}
                  onClick={openBoard(r.game)}
                  role={openBoard(r.game) ? "button" : undefined}
                  title={openBoard(r.game) ? t("Statistics") : undefined}
                >
                  <Group justify="space-between" mb={6} wrap="nowrap" gap="xs">
                    <Text size="xs" fw={800} tt="uppercase" c="dimmed" style={{ letterSpacing: ".06em" }} truncate>
                      {[r.board || t("Board"), r.game ? t("Game %(n)s", { n: r.game }) : null].filter(Boolean).join(" · ")}
                    </Text>
                    <Text size="xs" c="dimmed" style={{ flexShrink: 0 }}>
                      {r.done ? t("finished") : r.soon ? t("starts soon") : r.bestOf ? t("Best of %(n)s", { n: r.bestOf }) : null}
                    </Text>
                  </Group>
                  <BoardLine side={a} ours={!neutral && r.game !== null} done={!!r.done} soon={!!r.soon} won={!!r.done && (a.legs ?? 0) > (b.legs ?? 0)} />
                  <BoardLine side={b} ours={!!m.derby && r.game !== null} done={!!r.done} soon={!!r.soon} won={!!r.done && (b.legs ?? 0) > (a.legs ?? 0)} />
                </Paper>
              );
            })}
          </SimpleGrid>
          <Group gap="md" mt={6} className="board-legend">
            <Text size="xs" c="dimmed"><span className="throw-marker is-on" /> {t("throwing")}</Text>
            <Text size="xs" c="dimmed"><span className="starter-mark">A</span> {t("throws first in this leg")}</Text>
            <Text size="xs" c="dimmed">{t("Legs")} · {t("Rest")}</Text>
          </Group>
        </Box>
      )}
      </div>

      {games.length > 0 && !tv && (
        <Box px="md" pb="md">
          <Group justify="space-between" mb={8} wrap="nowrap" gap="xs">
            <SectionTitle mb={0}>{t("Games")}</SectionTitle>
            <Switch size="xs" checked={open} onChange={(e) => setOpen(e.currentTarget.checked)} label={t("Game overview")} />
          </Group>
          {!open && (
            <Button variant="light" color="gray" size="compact-sm" fullWidth onClick={() => setOpen(true)} rightSection={<IconChevronDown size={14} />}>
              {t("Show games (%(n)s)", { n: games.length })}
            </Button>
          )}
        </Box>
      )}

      {games.length > 0 && open && (
        <Box px="md" pb="md" mt={tv ? 0 : -8} className="ticker-games">
          <Stack gap={0} className="games-list">
            {/* Whose column is whose: our team left (with the club mark), the opponent right. */}
            <Box className="game-row game-head">
              <Text size="xs" w={22} />
              <Group gap={6} wrap="nowrap" style={{ flex: 1, minWidth: 0 }}>
                {neutral ? <TeamLogo logo={m.teamLogo} className="head-logo" /> : <ClubMark />}
                <Text size="xs" fw={800} tt="uppercase" truncate>{m.team}</Text>
              </Group>
              <Text size="xs" c="dimmed" className="game-score is-head">{t("Legs")}</Text>
              <Group gap={6} wrap="nowrap" justify="flex-end" style={{ flex: 1, minWidth: 0 }}>
                <Text size="xs" fw={800} tt="uppercase" c={m.derby ? undefined : "dimmed"} ta="right" truncate>{m.opponent}</Text>
                {m.derby ? <ClubMark /> : <TeamLogo logo={m.opponentLogo} className="head-logo" />}
              </Group>
            </Box>
            {games.map((g, i) => {
              const block = blocks.get(g.no);
              const opens = !!block && (i === 0 || blocks.get(games[i - 1].no) !== block);
              const [a, b] = pair(g.home, g.guest);
              const [la, lb] = legs(g.homeLegs, g.guestLegs);
              const win = g.done && la !== null && lb !== null ? la > lb : null;
              const running = isRunning(g);
              // Derby: every game won is ours (green), whoever wins it.
              const cls = win === null ? (running ? "game-score is-running" : "game-score") : neutral ? "game-score is-done" : win || m.derby ? "game-score is-win" : "game-score is-loss";
              const statsUrl = stats && g.entityId && (g.done || running) ? statsOf(g) : null;
              return (
                <Fragment key={g.no}>
                {opens && block && (
                  <Box className="game-block">
                    <Text className="game-block-label">{block.kind === "DP" ? t("Doubles") : t("Singles")}</Text>
                    {block.played > 0 && (
                      <Text
                        className="game-block-score num"
                        c={neutral || m.derby || block.won === block.lost ? "dimmed" : block.won > block.lost ? "teal" : "red"}
                      >
                        {block.won} : {block.lost}
                      </Text>
                    )}
                  </Box>
                )}
                <Box
                  className={statsUrl ? "game-row is-link" : "game-row"}
                  style={{ opacity: g.done || running ? 1 : 0.5 }}
                  onClick={statsUrl ? () => setGameStats({ url: statsUrl, no: g.no }) : undefined}
                  role={statsUrl ? "button" : undefined}
                  title={statsUrl ? t("Statistics") : undefined}
                >
                  <Text size="xs" c="dimmed" className="num" w={22}>{g.no}</Text>
                  <Text size="sm" fw={win === true ? 800 : 500} c={win === false && !m.derby ? "dimmed" : undefined} truncate style={{ flex: 1, minWidth: 0 }}>{a}</Text>
                  <Flash value={`${la}:${lb}:${g.done}`} className={cls}>{la !== null && lb !== null ? `${la} : ${lb}` : "– : –"}</Flash>
                  <Text size="sm" fw={win === false ? 800 : 500} c={win === true && !m.derby ? "dimmed" : undefined} ta="right" truncate style={{ flex: 1, minWidth: 0 }}>{b}</Text>
                </Box>
                </Fragment>
              );
            })}
          </Stack>
          {!tv && <Button variant="light" color="gray" size="compact-sm" fullWidth mt={6} onClick={() => setOpen(false)} rightSection={<IconChevronUp size={14} />}>
            {t("Hide games")}
          </Button>}
        </Box>
      )}
      </div>

      {!dh && (
        <Text size="xs" c="dimmed" px="md" pb="md">{t("Not linked with Darthelfer.")}</Text>
      )}
    </Paper>
  );
}

interface GameBlock {
  /** "EZ" singles, "DP" doubles (Darthelfer's game types). */
  kind: "EZ" | "DP";
  /** Games decided in the block, won and lost from our side. */
  played: number;
  won: number;
  lost: number;
}

/** Singles or doubles: Darthelfer's type, else a pair's "A / B" name. */
function gameKind(g: Game): "EZ" | "DP" | "" {
  if (g.type === "DP" || g.type === "EZ") return g.type;
  if (g.home.includes(" / ") || g.guest.includes(" / ")) return "DP";
  return g.home || g.guest ? "EZ" : "";
}

/**
 * The games in blocks of one kind in a row (4 singles, 2 doubles, ...), by
 * game number. Empty where Darthelfer does not say (no doubles at all, or
 * nothing known): then the list stays as it is.
 */
function gameBlocks(games: Game[], result: (g: Game) => number): Map<number, GameBlock> {
  const out = new Map<number, GameBlock>();
  const kinds = games.map(gameKind);
  if (!kinds.includes("DP") || !kinds.includes("EZ")) return out;
  let block: GameBlock | null = null;
  for (let i = 0; i < games.length; i++) {
    const kind: GameBlock["kind"] | "" = kinds[i] || (block ? (block as GameBlock).kind : "");
    if (!kind) continue;
    if (!block || block.kind !== kind) block = { kind, played: 0, won: 0, lost: 0 };
    const r = result(games[i]);
    if (r) {
      block.played += 1;
      if (r > 0) block.won += 1;
      else block.lost += 1;
    }
    out.set(games[i].no, block);
  }
  return out;
}

/** The running games and the last ones decided (in their order). */
function recentGames(games: Game[], isRunning: (g: Game) => boolean, last = RECENT_GAMES): Game[] {
  const done = games.filter((g) => g.done).slice(-last);
  return games.filter((g) => isRunning(g) || done.includes(g));
}

/** TV view: a matchday that does not run (finished, later today) in one large line. */
/** A dart thrown already: a game with a leg, or a board with a visit. */
function hasThrown(v: View): boolean {
  if (v.played > 0 || v.games.some((g) => (g.homeLegs ?? 0) + (g.guestLegs ?? 0) > 0)) return true;
  return v.boards.some((b) => [b.home, b.guest].some((s) => (s.legs ?? 0) > 0 || (s.visits?.length ?? 0) > 0 || (s.leg?.length ?? 0) > 0));
}

/** TV: a matchday that does not run as one large line. ``soon``: started at
 * Darthelfer, no dart thrown yet. */
function TvResult({ v, soon = false }: { v: View; soon?: boolean }) {
  const t = useT();
  const { m, own, opponent } = v;
  const dh = m.darthelfer;
  const lead = m.derby || m.broadcast?.neutral || own === null || opponent === null ? 0 : Math.sign(own - opponent);
  return (
    <Paper withBorder radius="lg" className="tv-result">
      <Group gap={8} className="tv-result-status" wrap="nowrap">
        {dh?.finished ? (
          <Badge color="gray" variant="filled">{t("Final score")}</Badge>
        ) : soon ? (
          <Badge color="red" variant="light" leftSection={<span className="live-dot-sm is-red" />}>{t("starts soon")}</Badge>
        ) : (
          <Badge color="gray" variant="light">{m.time ? t("from %(time)s", { time: m.time }) : t("not started")}</Badge>
        )}
        {m.broadcast ? (
          <Badge variant="filled" color="violet">{t("Broadcast")}</Badge>
        ) : m.derby ? (
          <Badge variant="filled" color="orange">{t("Derby")}</Badge>
        ) : (
          <Badge variant="light" color="brand">{m.venue}</Badge>
        )}
      </Group>
      <div className="tv-result-line">
        <Group gap={10} justify="flex-end" wrap="nowrap" className="scoreboard-side">
          <Text fw={800} ta="right" lineClamp={2} className="tv-result-name">{m.team}</Text>
          <TeamLogo logo={m.teamLogo} className="tv-result-logo" />
        </Group>
        {own === null || soon ? (
          <span className="tv-result-score is-time num">{m.time || "–"}</span>
        ) : (
          <span className="tv-result-score num">
            <span style={{ color: lead > 0 ? "var(--mantine-color-teal-5)" : undefined }}>{own}</span>
            <span className="scoreboard-colon">:</span>
            <span style={{ color: lead < 0 ? "var(--mantine-color-red-5)" : undefined }}>{opponent ?? "–"}</span>
          </span>
        )}
        <Group gap={10} wrap="nowrap" className="scoreboard-side">
          <TeamLogo logo={m.opponentLogo} className="tv-result-logo" />
          <Text fw={800} lineClamp={2} className="tv-result-name">{m.opponent}</Text>
        </Group>
      </div>
    </Paper>
  );
}

function SectionTitle({ children, mb = 8 }: { children: ReactNode; mb?: number }) {
  return (
    <Text size="xs" fw={800} tt="uppercase" c="dimmed" mb={mb} style={{ letterSpacing: ".06em" }}>
      {children}
    </Text>
  );
}

/** One side of a board: throwing marker, name, leg starter, last visits, legs, rest. */
function BoardLine({ side, ours = false, done = false, soon = false, won = false }: { side: BoardSide; ours?: boolean; done?: boolean; soon?: boolean; won?: boolean }) {
  const t = useT();
  const active = !done && !soon && !!side.active;
  const visits = (side.visits ?? []).filter((x): x is number => x !== null);
  const shown = visits.length ? visits : side.lastThrow !== null && side.lastThrow !== undefined ? [side.lastThrow] : [];
  // No average before the first visit (Darthelfer sends "0.00").
  const avg = Number(side.average) > 0 ? Number(side.average) : null;
  return (
    <Box py={4} className={active ? "board-line is-active" : "board-line"}>
      <Group justify="space-between" wrap="nowrap" gap="xs">
        <Group gap={6} wrap="nowrap" style={{ minWidth: 0 }}>
          <span className={active ? "throw-marker is-on" : "throw-marker"} title={active ? t("Throwing") : undefined} />
          {ours && <ClubMark />}
          <Text size="sm" fw={won ? 900 : ours || active ? 700 : 500} c={done && !won ? "dimmed" : undefined} truncate title={side.name}>{side.name}</Text>
          {side.starter && !done && <span className="starter-mark" title={t("throws first in this leg")}>A</span>}
        </Group>
        <Group gap={8} wrap="nowrap" style={{ flexShrink: 0 }}>
          <Flash value={side.legs} className="leg-pill num">{side.legs ?? 0}</Flash>
          {!done && <Text
            size="md"
            fw={800}
            c={side.canCheck ? "teal" : active ? undefined : "dimmed"}
            className="num board-rest"
            title={side.canCheck ? t("Checkout possible") : t("Rest")}
          >
            <Flash value={side.rest}>{side.rest ?? "–"}</Flash>
          </Text>}
        </Group>
      </Group>
      {!done && (shown.length > 0 || avg !== null) && (
        <Group gap={6} wrap="nowrap" pl={14} mt={2} className="board-meta">
          {shown.map((x, i) => (
            <span key={i} className={i === shown.length - 1 ? "visit is-last" : "visit"}>{x}</span>
          ))}
          {avg !== null && Number.isFinite(avg) && (
            <Text size="xs" c="dimmed" className="num" ml="auto" title={t("Average")}>Ø {avg.toFixed(1)}</Text>
          )}
          {side.t180 ? <Badge size="xs" color="yellow" variant="light">{side.t180}× 180</Badge> : null}
        </Group>
      )}
    </Box>
  );
}

/** Our club's small logo before our player on a board (else a club badge). */
function ClubMark() {
  const { site } = usePage<SharedProps>().props;
  const scheme = useComputedColorScheme("dark");
  const logo = scheme === "dark" ? site.logo?.dark || site.logo?.light : site.logo?.light || site.logo?.dark;
  return (
    <span className="club-mark" title={site.name}>
      {logo ? <img src={logo} alt={site.name} /> : <IconTarget size={11} stroke={2.2} />}
    </span>
  );
}

/** Width the TV view is laid out for; larger screens scale it up. */
const TV_WIDTH = 1280;
/** From this layout width on, the boards of a single card stand two in a row. */
const WIDE_LAYOUT = 1700;

/**
 * The ticker on a TV (club house): no menu, scaled to the screen, a clock,
 * the screen kept on (wake lock), full screen at a click. The buttons hide
 * (with the pointer) after a few seconds without input.
 */
function TvView({ now, live, realtime, celebration, upcoming, screen = false, layoutKey = "", children }: { now: string; live: number; realtime: boolean; celebration: ReactNode; upcoming: MatchdayRowData[]; screen?: boolean; layoutKey?: string; children: ReactNode }) {
  const t = useT();
  const { site } = usePage<SharedProps>().props;
  const scheme = useComputedColorScheme("dark");
  const logo = scheme === "dark" ? site.logo?.dark || site.logo?.light : site.logo?.light || site.logo?.dark;

  // Scale: laid out for TV_WIDTH, a screen in landscape scales it to its
  // width (up for full HD and more, down where a TV browser reports a smaller
  // viewport); more than fits the height (a TV does not scroll) is scaled
  // down to fit, and the layout gets wider by as much, so that it always
  // fills the width of the screen. Portrait (a tablet, a phone): the width
  // as it is, never scaled down; the page scrolls.
  //
  // The height of the layout depends on its width and the width on the
  // zoom, so the zoom is searched in one go, with the layout measured at
  // trial widths (synchronously, nothing is painted in between): the largest
  // zoom at which it fits the height. A full search runs only when the
  // window or the layout (cards, boards, lines) changes. Live updates (a
  // visit, a score) only ever make it smaller, where the page would no
  // longer fit: the picture never zooms back and forth with the game. In
  // landscape the page cannot scroll at all, so no scroll bar ever shows.
  const inner = useRef<HTMLDivElement>(null);
  const [fit, setFit] = useState({ zoom: 1, width: TV_WIDTH });
  // A layout much wider than TV_WIDTH (scaled down for the height): the
  // boards side by side, two in a row, so that the text can grow again.
  const [wideLayout, setWideLayout] = useState(false);
  const refit = useRef<() => void>(() => undefined);
  useEffect(() => {
    const el = inner.current;
    if (!el) return;
    const root = document.documentElement;
    // Height of the layout at a width, unscaled.
    const heightAt = (width: number, wideBoards: boolean) => {
      el.style.zoom = "1";
      el.style.width = `${width}px`;
      el.classList.toggle("is-wide", wideBoards);
      return el.offsetHeight;
    };
    // Largest zoom (at most `max`) at which the layout, as wide as the
    // window, fits its height.
    const search = (max: number, wideBoards: boolean) => {
      const room = window.innerHeight - 2;
      const fits = (zoom: number) => zoom * heightAt(window.innerWidth / zoom, wideBoards) <= room;
      if (fits(max)) return max;
      let lo = 0.3;
      let hi = max;
      while (hi - lo > 0.002) {
        const mid = (lo + hi) / 2;
        if (fits(mid)) lo = mid;
        else hi = mid;
      }
      return lo;
    };
    // The window the last full search was made for.
    let fitted = { width: 0, height: 0 };
    let current = { zoom: 1, width: TV_WIDTH, wideBoards: false };
    const overflows = () => el.getBoundingClientRect().bottom > window.innerHeight;
    const measure = (full: boolean) => {
      const landscape = window.innerWidth >= window.innerHeight;
      root.classList.toggle("tv-fit", landscape);
      if (fitted.width !== window.innerWidth || fitted.height !== window.innerHeight) full = true;
      // Content changed only: nothing to do while it fits.
      if (!full && (!landscape || !overflows())) return;
      const wide = Math.min(2.5, Math.max(landscape ? 0.4 : 1, window.innerWidth / TV_WIDTH));
      const max = full ? wide : current.zoom;
      let zoom: number;
      let width: number;
      let wideBoards = false;
      if (landscape) {
        zoom = search(max, false);
        width = window.innerWidth / zoom;
        if (width >= WIDE_LAYOUT) {
          wideBoards = true;
          zoom = search(max, true);
          width = window.innerWidth / zoom;
        }
      } else {
        zoom = wide;
        width = window.innerWidth / wide;
      }
      const apply = () => {
        el.style.zoom = String(zoom);
        el.style.width = `${width}px`;
      };
      el.classList.toggle("is-wide", wideBoards);
      apply();
      // Scaled text does not always round to exactly the measured height: a
      // pixel or two too much would be cut off, so a little smaller.
      for (let i = 0; landscape && i < 20 && zoom > 0.3 && overflows(); i++) {
        zoom = Math.max(0.3, zoom - 0.002);
        width = window.innerWidth / zoom;
        apply();
      }
      fitted = { width: window.innerWidth, height: window.innerHeight };
      current = { zoom, width, wideBoards };
      setWideLayout(wideBoards);
      setFit((f) => (f.zoom === zoom && f.width === width ? f : { zoom, width }));
    };
    // Once per frame at most (resizing a window sends many events); a full
    // search wins over a check of the content.
    let frame = 0;
    let pendingFull = false;
    const schedule = (full: boolean) => {
      pendingFull ||= full;
      if (!frame) frame = window.requestAnimationFrame(() => {
        frame = 0;
        const f = pendingFull;
        pendingFull = false;
        measure(f);
      });
    };
    refit.current = () => schedule(true);
    measure(true);
    // Web fonts arrive after the first measure and change every height.
    document.fonts?.ready.then(() => schedule(true)).catch(() => undefined);
    const observer = new ResizeObserver(() => schedule(false));
    observer.observe(el);
    const resize = () => schedule(true);
    window.addEventListener("resize", resize);
    return () => {
      window.cancelAnimationFrame(frame);
      observer.disconnect();
      window.removeEventListener("resize", resize);
      root.classList.remove("tv-fit");
      refit.current = () => undefined;
    };
  }, []);
  // The layout itself changed (a card, a board, a line more or less): a full
  // search again, so that it can also grow back.
  useEffect(() => {
    refit.current();
  }, [layoutKey]);

  // Clock.
  const [clock, setClock] = useState(() => dayjs());
  useEffect(() => {
    const timer = window.setInterval(() => setClock(dayjs()), 15000);
    return () => window.clearInterval(timer);
  }, []);

  // Keep the screen on while the page is shown (where the browser can).
  useEffect(() => {
    let lock: { release: () => Promise<void> } | null = null;
    const nav = navigator as Navigator & { wakeLock?: { request: (type: "screen") => Promise<{ release: () => Promise<void> }> } };
    const take = () => {
      if (document.visibilityState === "visible" && nav.wakeLock) {
        nav.wakeLock.request("screen").then((l) => (lock = l)).catch(() => undefined);
      }
    };
    take();
    document.addEventListener("visibilitychange", take);
    return () => {
      document.removeEventListener("visibilitychange", take);
      lock?.release().catch(() => undefined);
    };
  }, []);

  // Full screen: offered as a button while the page is not.
  const canFull = !!document.documentElement.requestFullscreen;
  const [full, setFull] = useState(() => !!document.fullscreenElement);
  useEffect(() => {
    const change = () => setFull(!!document.fullscreenElement);
    document.addEventListener("fullscreenchange", change);
    return () => document.removeEventListener("fullscreenchange", change);
  }, []);

  // Buttons and pointer hide after a few seconds without input.
  const [idle, setIdle] = useState(false);
  useEffect(() => {
    let timer = window.setTimeout(() => setIdle(true), 4000);
    const wake = () => {
      setIdle(false);
      window.clearTimeout(timer);
      timer = window.setTimeout(() => setIdle(true), 4000);
    };
    const events = ["mousemove", "mousedown", "keydown", "touchstart", "wheel"] as const;
    events.forEach((e) => window.addEventListener(e, wake, { passive: true }));
    return () => {
      window.clearTimeout(timer);
      events.forEach((e) => window.removeEventListener(e, wake));
    };
  }, []);

  const leave = () => {
    if (document.fullscreenElement) document.exitFullscreen().catch(() => undefined);
    router.visit("/live/");
  };

  return (
    <>
      <Head title={`${t("Live ticker")} · ${site.name}`} />
      {celebration}
      <div className={idle ? "tv is-idle" : "tv"}>
        <KeepAwakeVideo />
        <div className={wideLayout ? "tv-zoom is-wide" : "tv-zoom"} ref={inner} style={{ zoom: fit.zoom, width: fit.width }}>
          <header className="tv-head">
            <Group gap="md" wrap="nowrap" style={{ minWidth: 0 }}>
              {logo ? <img src={logo} alt="" className="tv-logo" /> : <IconBroadcast size={44} stroke={1.5} />}
              <Box style={{ minWidth: 0 }}>
                <Text fw={900} fz={32} lh={1.1} truncate>{site.name}</Text>
                <Group gap="xs" wrap="nowrap" mt={4}>
                  <Text c="dimmed" fw={700} fz={20}>{t("Live ticker")} · {dayjs(now).format("dd, DD.MM.YYYY")}</Text>
                  {live > 0 && <Badge color="red" variant="filled" leftSection={<span className="live-dot-sm" />}>{t("%(n)s live", { n: live })}</Badge>}
                  {realtime && <Badge variant="light" color="teal">{t("Real time")}</Badge>}
                </Group>
              </Box>
            </Group>
            <Group gap="lg" wrap="nowrap">
              <Group gap="xs" wrap="nowrap" className="tv-controls">
                <TvSchemeButton />
                {canFull && !full && (
                  <Button color="gray" leftSection={<IconMaximize size={16} />} onClick={() => document.documentElement.requestFullscreen().catch(() => undefined)}>
                    {t("Full screen")}
                  </Button>
                )}
                {!screen && (
                  <Button color="gray" leftSection={<IconX size={16} />} onClick={leave}>
                    {t("Exit TV view")}
                  </Button>
                )}
              </Group>
              <Text fw={900} fz={52} lh={1} className="num tv-clock">{clock.format("HH:mm")}</Text>
            </Group>
          </header>
          {children || <TvIdle upcoming={upcoming} />}
        </div>
      </div>
    </>
  );
}

/** TV view, nobody plays today: the next matchdays of the club. */
function TvIdle({ upcoming }: { upcoming: MatchdayRowData[] }) {
  const t = useT();
  return (
    <Paper withBorder radius="lg" p="xl" className="tv-idle">
      <Text fw={900} fz={40} ta="center">{t("No team plays today.")}</Text>
      {upcoming.length > 0 && (
        <>
          <Text size="sm" fw={800} tt="uppercase" c="dimmed" ta="center" mt="xl" mb="md" style={{ letterSpacing: ".08em" }}>
            {t("Next matchdays")}
          </Text>
          <Stack gap="xs" mx="auto">
            {upcoming.map((r) => (
              <Group key={r.id} wrap="nowrap" gap="lg" className="tv-next">
                <Text fw={800} className="num" w={270}>{dayjs(r.date).format("dd, DD.MM.")}{r.time ? ` · ${r.time}` : ""}</Text>
                <Group gap={12} wrap="nowrap" style={{ flex: 1, minWidth: 0 }}>
                  <TeamLogo logo={r.teamLogo} className="tv-next-logo" />
                  <Text fw={800} style={{ minWidth: 0 }} lineClamp={2}>{r.team}</Text>
                </Group>
                <Text c="dimmed" fw={600} w={110} ta="center">{r.derby ? t("Derby") : r.home ? t("vs.") : t("at")}</Text>
                <Group gap={12} wrap="nowrap" style={{ flex: 1, minWidth: 0 }}>
                  <TeamLogo logo={r.opponentLogo} className="tv-next-logo" />
                  <Text fw={600} style={{ minWidth: 0 }} lineClamp={2}>{r.opponent}</Text>
                </Group>
              </Group>
            ))}
          </Stack>
        </>
      )}
    </Paper>
  );
}

// The TV view has no app shell (menu, header); the normal ticker has.
// Inertia first asks with the props (any element means "call me with the
// page"), then hands over the page itself.
LiveTicker.layout = (page: ReactElement<Props> | Props) => {
  if (!isValidElement<Props>(page)) return <></>;
  return page.props.tv ? page : <AppLayout>{page}</AppLayout>;
};
