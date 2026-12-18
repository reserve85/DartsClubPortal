import { Badge, Box, Button, Center, Group, Loader, Modal, SegmentedControl, Stack, Text, UnstyledButton } from "@mantine/core";
import { useMediaQuery } from "@mantine/hooks";
import { IconArrowLeft, IconChevronDown, IconChevronRight, IconChevronUp, IconExternalLink } from "@tabler/icons-react";
import { useEffect, useState, type ReactNode } from "react";
import { useT } from "../i18n";
import type { Board, BoardSide } from "./darthelferLive";
import { TeamMark, type TeamSide } from "./TeamLogo";

/** The numbers Darthelfer shows for a player, a pair or a team. */
export interface Numbers {
  average: number | null;
  first9?: number | null;
  first12?: number | null;
  first15?: number | null;
  darts: number | null;
  points?: number | null;
  legsWon: number | null;
  legsLost: number | null;
  t100: number;
  t140: number;
  t171: number;
  t180: number;
  bestLeg: number | null;
  worstLeg?: number | null;
  highscores?: number[];
  highFinishes?: number[];
  highFinish?: number | null;
  checkout?: number | null;
  doubles?: (number | null)[];
  /** Visits by points: 0-9, 10-19, ... 170-180. */
  scoring?: number[];
  /** Visits without a point (also counted in 0-9). */
  zeros?: number;
  /** A team: games won. */
  games?: number;
}

interface Visit {
  score: number | null;
  rest: number | null;
}

interface LegSide {
  won: boolean;
  darts: number | null;
  average: number | null;
  first9?: number | null;
  visits: Visit[];
  /** Left when the other side checked. */
  rest?: number | null;
  /** Decided by bulling out. */
  bull?: boolean;
}

interface GameStats {
  no: number;
  type: string;
  minutes: number | null;
  start?: string;
  end?: string;
  home: { name: string; won: boolean; stats: Numbers };
  guest: { name: string; won: boolean; stats: Numbers };
  legs: { leg: number; home: LegSide | null; guest: LegSide | null }[];
}

interface PlayerRow extends Numbers {
  id: string;
  name: string;
  pair: boolean;
  side: "home" | "guest";
  won: number;
  lost: number;
}

interface MatchGame {
  no: number;
  type: string;
  home: string;
  guest: string;
  homeLegs: number | null;
  guestLegs: number | null;
  done: boolean;
  entityId: string;
  homeId: string | null;
  guestId: string | null;
  homeStats: { average: number | null; first9: number | null } | null;
  guestStats: { average: number | null; first9: number | null } | null;
}

interface Highlight {
  key: "t180" | "t171" | "highFinishes" | "highscores" | "bestLeg" | "worstLeg" | "average";
  rows: { place: number; id: string; name: string; side: "home" | "guest"; value: number; details: [number, number][] }[];
}

interface MatchdayStats {
  home: { team: string; total: Numbers; players: PlayerRow[] };
  guest: { team: string; total: Numbers; players: PlayerRow[] };
  games?: MatchGame[];
  highlights?: Highlight[];
}

/** JSON from the portal (read from Darthelfer on request, nothing stored). */
function useJson<T>(url: string | null) {
  const [state, setState] = useState<{ data: T | null; error: boolean }>({ data: null, error: false });
  useEffect(() => {
    if (!url) return;
    let alive = true;
    setState({ data: null, error: false });
    fetch(url, { headers: { Accept: "application/json" }, credentials: "same-origin" })
      .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then((data) => alive && setState({ data, error: false }))
      .catch(() => alive && setState({ data: null, error: true }));
    return () => {
      alive = false;
    };
  }, [url]);
  return state;
}

function Shell({ opened, onClose, title, link, children }: { opened: boolean; onClose: () => void; title: ReactNode; link?: string; children: ReactNode }) {
  const t = useT();
  const phone = useMediaQuery("(max-width: 36em)");
  return (
    <Modal opened={opened} onClose={onClose} title={title} size="lg" fullScreen={phone} centered classNames={{ title: "stats-title" }}>
      {/* The match at Darthelfer, for everything the portal does not show. */}
      {link && (
        <Group justify="flex-end" mb="xs">
          <Button component="a" href={link} target="_blank" rel="noopener noreferrer" variant="light" color="gray" size="compact-xs" rightSection={<IconExternalLink size={12} />}>
            {t("Open at Darthelfer")}
          </Button>
        </Group>
      )}
      {children}
    </Modal>
  );
}

function Loading({ error }: { error: boolean }) {
  const t = useT();
  return (
    <Center py="xl">
      {error ? <Text c="dimmed">{t("The statistics could not be loaded from Darthelfer.")}</Text> : <Loader size="sm" />}
    </Center>
  );
}

function Section({ title, extra, children }: { title: ReactNode; extra?: ReactNode; children: ReactNode }) {
  return (
    <Box>
      <Group justify="space-between" gap="xs" mb={6} wrap="nowrap">
        <Text size="xs" fw={800} tt="uppercase" c="dimmed" style={{ letterSpacing: ".06em" }}>{title}</Text>
        {extra ? <Text size="xs" c="dimmed" ta="right">{extra}</Text> : null}
      </Group>
      {children}
    </Box>
  );
}

/** Tabs of a statistics window: one row, full width, readable on a phone. */
function Tabs<T extends string>({ value, onChange, data }: { value: T; onChange: (v: T) => void; data: { value: T; label: string }[] }) {
  return <SegmentedControl fullWidth size="sm" radius="md" value={value} onChange={(v) => onChange(v as T)} data={data} className="stats-tabs" />;
}

/** A strong visit stands out in the visit lists (180, 140+, 100+). */
const strong = (score: number | null | undefined) =>
  score === null || score === undefined ? undefined : score >= 180 ? "visit-180" : score >= 140 ? "visit-140" : score >= 100 ? "visit-100" : undefined;

const num = (v: number | null | undefined, digits = 0) =>
  v === null || v === undefined || Number.isNaN(v) ? "–" : digits ? v.toFixed(digits) : String(v);

const has = (v: number | null | undefined) => v !== null && v !== undefined;

/** One line of a comparison: left value, label, right value; the better one bright. */
function Compare({ label, a, b, better = "high", digits = 0, raw }: { label: string; a: number | null | undefined; b: number | null | undefined; better?: "high" | "low" | "none"; digits?: number; raw?: [ReactNode, ReactNode] }) {
  const differs = has(a) && has(b) && a !== b && better !== "none";
  const aWins = differs && (better === "high" ? (a as number) > (b as number) : (a as number) < (b as number));
  const bWins = differs && !aWins;
  return (
    <Box className="cmp-row">
      <Text className={aWins ? "cmp-val is-best num" : "cmp-val num"} ta="right">{raw ? raw[0] : num(a, digits)}</Text>
      <Text className="cmp-label" ta="center">{label}</Text>
      <Text className={bWins ? "cmp-val is-best num" : "cmp-val num"}>{raw ? raw[1] : num(b, digits)}</Text>
    </Box>
  );
}

/** "2× 100, 140" - the same score once with its count. */
function grouped(xs?: number[]) {
  if (!xs || !xs.length) return "–";
  const counts = new Map<number, number>();
  xs.forEach((x) => counts.set(x, (counts.get(x) ?? 0) + 1));
  return [...counts.entries()].map(([v, n]) => (n > 1 ? `${n}× ${v}` : String(v))).join(", ");
}

function CompareTable({ a, b }: { a: Numbers; b: Numbers }) {
  const t = useT();
  const either = (key: keyof Numbers) => has(a[key] as number | null | undefined) || has(b[key] as number | null | undefined);
  return (
    <Stack gap={0} className="cmp">
      {(has(a.games) || has(b.games)) && <Compare label={t("Games")} a={a.games} b={b.games} />}
      <Compare label={t("Legs")} a={a.legsWon} b={b.legsWon} />
      <Compare label={t("Average")} a={a.average} b={b.average} digits={2} />
      {either("first9") && <Compare label={t("First 9 average")} a={a.first9} b={b.first9} digits={2} />}
      {either("first12") && <Compare label={t("First 12 average")} a={a.first12} b={b.first12} digits={2} />}
      {either("first15") && <Compare label={t("First 15 average")} a={a.first15} b={b.first15} digits={2} />}
      <Compare label="180" a={a.t180} b={b.t180} />
      <Compare label="171+" a={a.t171} b={b.t171} />
      <Compare label="140+" a={a.t140} b={b.t140} />
      <Compare label="100+" a={a.t100} b={b.t100} />
      <Compare label={t("Best leg (darts)")} a={a.bestLeg} b={b.bestLeg} better="low" />
      {either("worstLeg") && <Compare label={t("Worst leg (darts)")} a={a.worstLeg} b={b.worstLeg} better="low" />}
      {(a.highFinish || b.highFinish) ? <Compare label={t("High finish")} a={a.highFinish} b={b.highFinish} /> : null}
      {a.highFinishes && b.highFinishes && (a.highFinishes.length > 0 || b.highFinishes.length > 0) && (
        <Compare label={t("High finishes")} a={null} b={null} better="none" raw={[grouped(a.highFinishes), grouped(b.highFinishes)]} />
      )}
      {a.highscores && b.highscores && (a.highscores.length > 0 || b.highscores.length > 0) && (
        <Compare label={t("High scores")} a={null} b={null} better="none" raw={[grouped(a.highscores), grouped(b.highscores)]} />
      )}
      {has(a.checkout) && has(b.checkout) && (a.doubles?.[1] || b.doubles?.[1]) ? (
        <Compare
          label={t("Checkout rate")}
          a={a.checkout}
          b={b.checkout}
          raw={[
            `${num(a.checkout, 1)} %${a.doubles?.[1] ? ` (${a.doubles[0]}/${a.doubles[1]})` : ""}`,
            `${num(b.checkout, 1)} %${b.doubles?.[1] ? ` (${b.doubles[0]}/${b.doubles[1]})` : ""}`,
          ]}
        />
      ) : null}
      {either("darts") && <Compare label={t("Darts")} a={a.darts} b={b.darts} better="none" />}
      {either("points") && <Compare label={t("Points")} a={a.points} b={b.points} better="none" />}
    </Stack>
  );
}

/** Two names over the comparison, ours left (as in the ticker). */
function Heads({ left, right, leftWon, rightWon, mid, teams }: { left: ReactNode; right: ReactNode; leftWon?: boolean; rightWon?: boolean; mid?: ReactNode; teams?: [TeamSide, TeamSide] }) {
  return (
    <Box className="cmp-head">
      <Box>
        <Text fw={leftWon ? 900 : 700} ta="right" className="cmp-name">{left}</Text>
        {teams && <PlayerTeam team={teams[0]} left />}
      </Box>
      <Box ta="center">{mid}</Box>
      <Box>
        <Text fw={rightWon ? 900 : 700} className="cmp-name">{right}</Text>
        {teams && <PlayerTeam team={teams[1]} />}
      </Box>
    </Box>
  );
}

/** Under a player's name: the team they play for (logo and name). */
function PlayerTeam({ team, left = false }: { team: TeamSide; left?: boolean }) {
  if (!team.name) return null;
  const mark = <TeamMark team={{ ...team, tagged: false }} />;
  const name = <span className="cmp-team-name">{team.name}</span>;
  return <Box className={left ? "cmp-team is-left" : "cmp-team"}>{left ? <>{name}{mark}</> : <>{mark}{name}</>}</Box>;
}

const BUCKETS = ["0–9", "10–19", "20–29", "30–39", "40–49", "50–59", "60–69", "70–79", "80–89", "90–99", "100–109", "110–119", "120–129", "130–139", "140–149", "150–159", "160–169", "170–180"];

/**
 * Visits by points: left side and right side mirrored (one side alone when
 * ``b`` is missing). Ranges above the highest score are left out.
 */
function Scoring({ a, b }: { a: Numbers; b?: Numbers }) {
  const t = useT();
  const sa = a.scoring ?? [];
  const sb = b?.scoring ?? [];
  const last = Math.max(9, ...BUCKETS.map((_, i) => ((sa[i] ?? 0) || (sb[i] ?? 0) ? i : 0)));
  const max = Math.max(1, ...sa, ...sb);
  const zeros = [a.zeros ?? 0, b?.zeros ?? 0];
  if (!sa.some(Boolean) && !sb.some(Boolean)) return null;
  const bar = (n: number, side: "a" | "b", i: number) => (
    <Box className={`score-bar is-${side}`}>
      <span className={i >= 10 ? "score-fill is-high" : "score-fill"} style={{ width: `${(100 * n) / max}%` }} />
      <span className="score-count num">{n || ""}</span>
    </Box>
  );
  return (
    <Section title={t("Visits by points")} extra={zeros.some(Boolean) ? (b ? t("without a point: %(a)s / %(b)s", { a: zeros[0], b: zeros[1] }) : t("without a point: %(n)s", { n: zeros[0] })) : undefined}>
      <Stack gap={3} className={b ? "score-chart" : "score-chart is-single"}>
        {BUCKETS.slice(0, last + 1).map((label, i) =>
          b ? (
            <Box key={label} className="score-row">
              {bar(sa[i] ?? 0, "a", i)}
              <Text className="score-label num">{label}</Text>
              {bar(sb[i] ?? 0, "b", i)}
            </Box>
          ) : (
            <Box key={label} className="score-row">
              <Text className="score-label num">{label}</Text>
              {bar(sa[i] ?? 0, "b", i)}
            </Box>
          ),
        )}
      </Stack>
    </Section>
  );
}

const float = (v: string | number | null | undefined) => {
  const n = v === null || v === undefined || v === "" ? NaN : Number(v);
  return Number.isFinite(n) && n > 0 ? n : null;
};

/** A board side as the numbers of the comparison (the game so far). */
function liveNumbers(side: BoardSide): Numbers {
  const st = side.stats;
  return {
    average: float(side.average),
    first9: float(st?.first9),
    darts: null,
    legsWon: side.legs,
    legsLost: null,
    t100: st?.t100 ?? 0,
    t140: st?.t140 ?? 0,
    t171: st?.t171 ?? 0,
    t180: side.t180 ?? 0,
    bestLeg: st?.bestLeg ?? null,
    worstLeg: st?.worstLeg ?? null,
    highFinish: st?.highFinish ?? null,
  };
}

/**
 * A running game as it stands, from the boards (pushed live with every
 * visit): the game so far and every visit of the current leg. Darthelfer
 * shows the visits of earlier legs only once the game is over.
 */
function LiveGame({ board, swap, teams }: { board: Board; swap: boolean; teams?: [TeamSide, TeamSide] }) {
  const t = useT();
  const [a, b] = swap ? [board.guest, board.home] : [board.home, board.guest];
  const la = a.leg ?? [];
  const lb = b.leg ?? [];
  const rows = Math.max(la.length, lb.length);
  const name = (side: BoardSide) => (
    <>
      {side.active && !board.done && <span className="throw-marker is-on live-marker" title={t("Throwing")} />}
      {side.name}
    </>
  );
  const rest = (side: BoardSide, align: "left" | "right") => (
    <Stack gap={0} align={align === "right" ? "flex-end" : "flex-start"}>
      <Text fw={900} fz={30} lh={1} className="num" c={side.canCheck ? "teal" : undefined}>{side.rest ?? "–"}</Text>
      <Text size="xs" c={side.canCheck ? "teal" : "dimmed"}>{side.canCheck ? t("Checkout possible") : t("Rest")}</Text>
    </Stack>
  );
  const visit = (v: { score: number | null; rest: number | null; bust: boolean } | undefined) =>
    v ? (
      <>
        <b className={v.bust ? "visit-bust" : strong(v.score)} title={v.bust ? t("Does not count") : undefined}>{num(v.score)}</b>
        <span className="visit-rest">{num(v.rest)}</span>
      </>
    ) : null;
  return (
    <Stack gap="md">
      <Heads
        left={name(a)}
        right={name(b)}
        teams={teams}
        mid={
          <Stack gap={4} align="center">
            <Text fw={900} fz={28} lh={1} className="num">{num(a.legs)}:{num(b.legs)}</Text>
            {board.done ? (
              <Badge color="gray" variant="filled" size="sm">{t("finished")}</Badge>
            ) : (
              <Badge color="red" variant="filled" size="sm" leftSection={<span className="live-dot-sm" />}>{t("Live")}</Badge>
            )}
          </Stack>
        }
      />
      {!board.done && (
        <Box className="cmp-head live-rest">
          {rest(a, "right")}
          <Text size="xs" fw={800} tt="uppercase" c="dimmed" ta="center" style={{ letterSpacing: ".06em" }}>
            {board.leg ? t("Leg %(n)s", { n: board.leg }) : t("Leg")}
          </Text>
          {rest(b, "left")}
        </Box>
      )}
      <CompareTable a={liveNumbers(a)} b={liveNumbers(b)} />
      {rows > 0 && !board.done && (
        <Box className="leg-box">
          <Box className="leg-line is-static">
            <Text size="sm" fw={600} ta="right" className="num">Ø {num(float(a.stats?.legAverage), 1)}</Text>
            <Badge variant="light" color="red" className="leg-no">{t("Current leg")}</Badge>
            <Text size="sm" fw={600} className="num">Ø {num(float(b.stats?.legAverage), 1)}</Text>
          </Box>
          <Box className="visit-grid" mt={6}>
            {Array.from({ length: rows }, (_, k) => (
              <Box key={k} className="visit-row">
                <Text size="xs" ta="right" className="num">{visit(la[k])}</Text>
                <Text size="xs" c="dimmed" ta="center" className="num">{k + 1}</Text>
                <Text size="xs" className="num">{visit(lb[k])}</Text>
              </Box>
            ))}
          </Box>
        </Box>
      )}
      <Text size="xs" c="dimmed">
        {t("Live from the board, updated with every visit. The visits of earlier legs follow once the game is over.")}
      </Text>
    </Stack>
  );
}

/** The average of every leg, left and right side as mirrored bars; the leg's winner bright. */
function LegAverages({ legs }: { legs: { leg: number; a: LegSide | null; b: LegSide | null }[] }) {
  const t = useT();
  const max = Math.max(1, ...legs.flatMap((l) => [l.a?.average ?? 0, l.b?.average ?? 0]));
  const bar = (side: LegSide | null, cls: "a" | "b") => (
    <Box className={`score-bar is-${cls}`}>
      <span className={side?.won ? "score-fill is-won" : "score-fill"} style={{ width: `${(100 * (side?.average ?? 0)) / max}%` }} />
      <span className="score-count num">{num(side?.average, 1)}</span>
    </Box>
  );
  return (
    <Section title={t("Average per leg")}>
      <Stack gap={3} className="score-chart is-legs">
        {legs.map((l) => (
          <Box key={l.leg} className="score-row">
            {bar(l.a, "a")}
            <Text className="score-label num">{t("Leg %(n)s", { n: l.leg })}</Text>
            {bar(l.b, "b")}
          </Box>
        ))}
      </Stack>
    </Section>
  );
}

/** One side of a leg: darts when won, else the rest left; average and first 9. */
function LegNumbers({ side, align }: { side: LegSide | null; align: "left" | "right" }) {
  const t = useT();
  if (!side) return <Text size="sm" ta={align}>–</Text>;
  return (
    <Box ta={align} style={{ minWidth: 0 }}>
      <Text size="sm" fw={side.won ? 900 : 500} c={side.won ? "teal" : undefined} className="num" lh={1.3}>
        {side.won ? (side.bull ? t("Bull-out") : side.darts ? t("%(n)s darts", { n: side.darts }) : "–") : has(side.rest) ? t("Rest %(n)s", { n: side.rest }) : "–"}
      </Text>
      <Text size="xs" c="dimmed" className="num" lh={1.3}>
        Ø {num(side.average, 1)}{has(side.first9) ? ` · ${t("F9")} ${num(side.first9, 1)}` : ""}
      </Text>
    </Box>
  );
}

function LegList({ legs }: { legs: { leg: number; a: LegSide | null; b: LegSide | null }[] }) {
  const t = useT();
  const [openLeg, setOpenLeg] = useState<number | null>(null);
  const visit = (v?: Visit) => (v ? (<><b className={strong(v.score)}>{num(v.score)}</b><span className="visit-rest">{num(v.rest)}</span></>) : null);
  return (
    <Section title={t("Legs")}>
      <Stack gap={4}>
        {legs.map(({ leg, a, b }) => {
          const open = openLeg === leg;
          const rows = Math.max(a?.visits.length ?? 0, b?.visits.length ?? 0);
          return (
            <Box key={leg} className={open ? "leg-box is-open" : "leg-box"}>
              <UnstyledButton className="leg-line" onClick={() => setOpenLeg(open ? null : leg)} disabled={!rows}>
                <LegNumbers side={a} align="right" />
                <Stack gap={0} align="center">
                  <Badge variant={a?.won || b?.won ? "light" : "outline"} color="gray" className="leg-no">
                    {t("Leg %(n)s", { n: leg })}
                  </Badge>
                  {rows ? (open ? <IconChevronUp size={14} /> : <IconChevronDown size={14} />) : null}
                </Stack>
                <LegNumbers side={b} align="left" />
              </UnstyledButton>
              {open && (
                <Box className="visit-grid" mt={6}>
                  {Array.from({ length: rows }, (_, k) => (
                    <Box key={k} className="visit-row">
                      <Text size="xs" ta="right" className="num">{visit(a?.visits[k])}</Text>
                      <Text size="xs" c="dimmed" ta="center" className="num">{k + 1}</Text>
                      <Text size="xs" className="num">{visit(b?.visits[k])}</Text>
                    </Box>
                  ))}
                </Box>
              )}
            </Box>
          );
        })}
      </Stack>
      <Text size="xs" c="dimmed" mt={6}>{t("Tap a leg for every visit (score · rest). The leg's winner in green with the darts needed, the other side with the rest left.")}</Text>
    </Section>
  );
}

type GameTab = "compare" | "legs" | "scoring";

/**
 * Statistics of one game: both sides, every leg with its visits and the
 * visits by points. A running game (``live``: its board) shows the game so
 * far instead, live.
 */
export function GameStatsModal({ url, swap, onClose, live = null, no = null, link, teams }: { url: string | null; swap: boolean; onClose: () => void; live?: Board | null; no?: number | null; link?: string; /** Our side first, as the ticker shows them. */ teams?: [TeamSide, TeamSide] }) {
  const t = useT();
  const running = !!live && !live.done;
  const { data, error } = useJson<GameStats>(running ? null : url);
  const [tab, setTab] = useState<GameTab>("compare");
  useEffect(() => setTab("compare"), [url]);
  const [a, b] = data ? (swap ? [data.guest, data.home] : [data.home, data.guest]) : [null, null];
  const title = data ? t("Game %(n)s", { n: data.no }) : no ? t("Game %(n)s", { n: no }) : t("Game");
  // Just finished: until Darthelfer has the game in its archive, the board.
  const board = running || (error && live) ? live : null;
  const legs = data ? data.legs.map((l) => ({ leg: l.leg, a: swap ? l.guest : l.home, b: swap ? l.home : l.guest })) : [];
  const time = data ? [data.start && data.end ? `${data.start}–${data.end}` : data.start, data.minutes ? t("%(n)s min.", { n: data.minutes }) : ""].filter(Boolean).join(" · ") : "";
  return (
    <Shell opened={!!url} onClose={onClose} link={link} title={<>{title}{data?.type === "DP" ? <Badge ml={8} variant="light" color="gray" size="sm">{t("Doubles")}</Badge> : null}</>}>
      {board ? (
        <LiveGame board={board} swap={swap} teams={teams} />
      ) : !data || !a || !b ? (
        <Loading error={error} />
      ) : (
        <Stack gap="md">
          <Heads
            left={a.name}
            right={b.name}
            teams={teams}
            leftWon={a.won}
            rightWon={b.won}
            mid={
              <Stack gap={2} align="center">
                <Text fw={900} fz={30} lh={1} className="num">
                  {num(a.stats.legsWon)}:{num(b.stats.legsWon)}
                </Text>
                <Text size="xs" c="dimmed" fw={700} className="num">Ø {num(a.stats.average, 1)} : {num(b.stats.average, 1)}</Text>
              </Stack>
            }
          />
          {time && <Text size="xs" c="dimmed" ta="center" mt={-8} className="num">{time}</Text>}
          <Tabs
            value={tab}
            onChange={setTab}
            data={[
              { value: "compare", label: t("Comparison") },
              { value: "legs", label: t("Legs") },
              { value: "scoring", label: t("Scoring") },
            ]}
          />
          {tab === "compare" && <CompareTable a={a.stats} b={b.stats} />}
          {tab === "legs" && legs.length > 0 && (
            <>
              <LegAverages legs={legs} />
              <LegList legs={legs} />
            </>
          )}
          {tab === "legs" && legs.length === 0 && <Text c="dimmed" ta="center" py="md">{t("No legs yet.")}</Text>}
          {tab === "scoring" && (
            <>
              <Heads left={a.name} right={b.name} />
              <Scoring a={a.stats} b={b.stats} />
              <HighChips title={t("High scores")} a={a.stats.highscores} b={b.stats.highscores} />
              <HighChips title={t("High finishes")} a={a.stats.highFinishes} b={b.stats.highFinishes} />
            </>
          )}
        </Stack>
      )}
    </Shell>
  );
}

/** Scores as chips ("2× 100"), the highest first. */
function Chips({ values, color }: { values?: number[]; color?: string }) {
  if (!values || !values.length) return <Text size="sm" c="dimmed">–</Text>;
  const counts = new Map<number, number>();
  values.forEach((x) => counts.set(x, (counts.get(x) ?? 0) + 1));
  return (
    <Group gap={4}>
      {[...counts.entries()].map(([v, n]) => (
        <Badge key={v} variant="light" color={color ?? (v >= 180 ? "yellow" : v >= 140 ? "orange" : "teal")} size="md" className="num" style={{ textTransform: "none" }}>
          {n > 1 ? `${n}× ${v}` : v}
        </Badge>
      ))}
    </Group>
  );
}

function HighChips({ title, a, b }: { title: string; a?: number[]; b?: number[] }) {
  if (!a?.length && !b?.length) return null;
  return (
    <Section title={title}>
      <Box className="chip-pair">
        <Box style={{ display: "flex", justifyContent: "flex-end" }}><Chips values={a} /></Box>
        <Chips values={b} />
      </Box>
    </Section>
  );
}

/** One figure of a player: the value large, its name below. */
function Figure({ label, value }: { label: string; value: ReactNode }) {
  return (
    <Box className="figure">
      <Text fw={900} fz={20} lh={1.1} className="num">{value}</Text>
      <Text size="xs" c="dimmed" lh={1.2} mt={2}>{label}</Text>
    </Box>
  );
}

function Ratio({ label, won, lost }: { label: string; won: number; lost: number }) {
  const t = useT();
  const total = won + lost;
  return (
    <Box>
      <Group justify="space-between" gap="xs" mb={4}>
        <Text size="sm" fw={700}>{label}</Text>
        <Text size="sm" className="num"><b>{won}</b> : {lost}{total ? ` · ${Math.round((100 * won) / total)} %` : ""}</Text>
      </Group>
      <Box className="ratio-bar" title={`${t("Won")} ${won} · ${t("Lost")} ${lost}`}>
        <span className="ratio-won" style={{ width: total ? `${(100 * won) / total}%` : "0%" }} />
      </Box>
    </Box>
  );
}

/** A player (or pair) of the match: every figure, the balance, the visits, the games. */
function PlayerDetail({ p, team, games, swap, onBack, onGame }: { p: PlayerRow; team: string; games: MatchGame[]; swap: boolean; onBack: () => void; onGame?: (g: MatchGame) => void }) {
  const t = useT();
  const own = games.filter((g) => g.homeId === p.id || g.guestId === p.id);
  return (
    <Stack gap="md">
      <Group gap="xs" wrap="nowrap">
        <UnstyledButton onClick={onBack} className="back-link" aria-label={t("Back")}>
          <IconArrowLeft size={18} />
        </UnstyledButton>
        <Box style={{ minWidth: 0 }}>
          <Text fw={900} fz="lg" lh={1.2} style={{ overflowWrap: "anywhere" }}>{p.name}</Text>
          <Text size="xs" c="dimmed">{team}{p.pair ? ` · ${t("Doubles")}` : ""}</Text>
        </Box>
      </Group>
      <Box className="figures">
        <Figure label={t("Average")} value={num(p.average, 2)} />
        <Figure label={t("First 9 average")} value={num(p.first9, 2)} />
        {has(p.first12) && <Figure label={t("First 12 average")} value={num(p.first12, 2)} />}
        {has(p.first15) && <Figure label={t("First 15 average")} value={num(p.first15, 2)} />}
        <Figure label={t("Best leg (darts)")} value={num(p.bestLeg)} />
        <Figure label={t("Worst leg (darts)")} value={num(p.worstLeg)} />
        <Figure label="100+" value={p.t100} />
        <Figure label="140+" value={p.t140} />
        <Figure label="171+" value={p.t171} />
        <Figure label="180" value={p.t180} />
        <Figure label={t("Darts")} value={num(p.darts)} />
        <Figure label={t("Points")} value={num(p.points)} />
      </Box>
      <Section title={t("Balance")}>
        <Stack gap="xs">
          <Ratio label={t("Games")} won={p.won} lost={p.lost} />
          <Ratio label={t("Legs")} won={p.legsWon ?? 0} lost={p.legsLost ?? 0} />
        </Stack>
      </Section>
      <Scoring a={p} />
      {p.highscores && p.highscores.length > 0 && <Section title={t("High scores")}><Chips values={p.highscores} /></Section>}
      {p.highFinishes && p.highFinishes.length > 0 && <Section title={t("High finishes")}><Chips values={p.highFinishes} color="grape" /></Section>}
      {own.length > 0 && (
        <Section title={t("Games")}>
          <GameList games={own} swap={swap} onGame={onGame} />
        </Section>
      )}
    </Stack>
  );
}

/** Every player (or pair) of a team: a card each, a tap opens the player. */
function PlayerCards({ players, onOpen }: { players: PlayerRow[]; onOpen: (p: PlayerRow) => void }) {
  const t = useT();
  return (
    <Stack gap={6}>
      {players.map((p) => (
        <UnstyledButton key={p.id || p.name} className={p.pair ? "player-card is-pair" : "player-card"} onClick={() => onOpen(p)}>
          <Box style={{ minWidth: 0, flex: 1 }}>
            <Text fw={700} size="sm" truncate>{p.name}</Text>
            <Text size="xs" c="dimmed" className="num">
              {t("Games")} {p.won}:{p.lost} · {t("Legs")} {num(p.legsWon)}:{num(p.legsLost)}
              {p.t180 ? ` · 180 ×${p.t180}` : ""}
              {p.t140 ? ` · 140+ ×${p.t140}` : ""}
              {p.t100 ? ` · 100+ ×${p.t100}` : ""}
            </Text>
          </Box>
          <Box ta="right" style={{ flexShrink: 0 }}>
            <Text fw={900} fz={20} lh={1} className="num">{num(p.average, 2)}</Text>
            <Text size="xs" c="dimmed">{t("Average")}</Text>
          </Box>
          <IconChevronRight size={16} className="player-card-go" />
        </UnstyledButton>
      ))}
    </Stack>
  );
}

/** The games of the match: both sides with their average; a tap opens the game. */
function GameList({ games, swap, onGame }: { games: MatchGame[]; swap: boolean; onGame?: (g: MatchGame) => void }) {
  const t = useT();
  return (
    <Stack gap={4}>
      {games.map((g) => {
        const [na, nb] = swap ? [g.guest, g.home] : [g.home, g.guest];
        const [la, lb] = swap ? [g.guestLegs, g.homeLegs] : [g.homeLegs, g.guestLegs];
        const [sa, sb] = swap ? [g.guestStats, g.homeStats] : [g.homeStats, g.guestStats];
        const started = la !== null && lb !== null && (la > 0 || lb > 0);
        const win = g.done && la !== null && lb !== null ? la > lb : null;
        const open = onGame && g.entityId && (g.done || started) ? () => onGame(g) : undefined;
        return (
          <UnstyledButton key={g.no} className={open ? "match-game is-link" : "match-game"} onClick={open} disabled={!open}>
            <Text size="xs" c="dimmed" className="num match-game-no">{g.no}</Text>
            <Box style={{ minWidth: 0 }} ta="right">
              <Text size="sm" fw={win === true ? 800 : 500} truncate>{na || "–"}</Text>
              <Text size="xs" c="dimmed" className="num">Ø {num(sa?.average, 2)}</Text>
            </Box>
            <Stack gap={0} align="center">
              <Text fw={900} className="num match-game-score">{la !== null && lb !== null ? `${la}:${lb}` : "–:–"}</Text>
              {g.type === "DP" && <Text size="xs" c="dimmed" fz={10} fw={700} tt="uppercase">{t("Doubles")}</Text>}
            </Stack>
            <Box style={{ minWidth: 0 }}>
              <Text size="sm" fw={win === false ? 800 : 500} truncate>{nb || "–"}</Text>
              <Text size="xs" c="dimmed" className="num">Ø {num(sb?.average, 2)}</Text>
            </Box>
          </UnstyledButton>
        );
      })}
    </Stack>
  );
}

/** The best of the match: one ranked list per figure (as Darthelfer's highlights). */
function Highlights({ lists, names, swap }: { lists: Highlight[]; names: [string, string]; swap: boolean }) {
  const t = useT();
  const titles: Record<Highlight["key"], string> = {
    t180: "180",
    t171: "171+",
    highFinishes: t("High finishes"),
    highscores: t("High scores"),
    bestLeg: t("Best leg (darts)"),
    worstLeg: t("Worst leg (darts)"),
    average: t("Average"),
  };
  if (!lists.length) return <Text c="dimmed" ta="center" py="md">{t("No highlights yet.")}</Text>;
  // Our side (left in the ticker) in the brand colour, the other side grey.
  const left = swap ? "guest" : "home";
  return (
    <Stack gap="md">
      <Group gap="md" justify="center">
        <Group gap={6}><span className="side-dot is-left" /><Text size="xs" c="dimmed">{names[0]}</Text></Group>
        <Group gap={6}><span className="side-dot is-right" /><Text size="xs" c="dimmed">{names[1]}</Text></Group>
      </Group>
      {lists.map((list) => (
        <Section key={list.key} title={titles[list.key]}>
          <Stack gap={0} className="cmp">
            {list.rows.map((r, i) => (
              <Box key={`${r.id}-${i}`} className="rank-row">
                <Text size="sm" c="dimmed" fw={700} className="num rank-place">{r.place}.</Text>
                <Box style={{ minWidth: 0 }}>
                  <Group gap={6} wrap="nowrap">
                    <span className={r.side === left ? "side-dot is-left" : "side-dot is-right"} />
                    <Text size="sm" fw={600} truncate>{r.name}</Text>
                  </Group>
                  {r.details.length > 0 && (
                    <Text size="xs" c="dimmed" className="num" pl={14}>
                      {r.details.map(([v, n]) => (n > 1 ? `${n}× ${v}` : String(v))).join(", ")}
                    </Text>
                  )}
                </Box>
                <Text fw={900} className="num" ta="right">
                  {list.key === "average" ? num(r.value, 2) : list.key === "highscores" ? `${r.value}×` : r.value}
                </Text>
              </Box>
            ))}
          </Stack>
        </Section>
      ))}
    </Stack>
  );
}

type MatchTab = "teams" | "players" | "games" | "highlights";

/**
 * Statistics of a whole match (matchday or broadcast): both teams, every
 * player (a tap: all of the player's figures and games), every game with
 * both averages, and the highlights. A game opens its own statistics.
 */
export function MatchdayStatsModal({ url, swap, names, onClose, onGame, link }: { url: string | null; swap: boolean; names?: [string, string]; onClose: () => void; onGame?: (entityId: string, no: number) => void; link?: string }) {
  const t = useT();
  const { data, error } = useJson<MatchdayStats>(url);
  const [tab, setTab] = useState<MatchTab>("teams");
  const [player, setPlayer] = useState<PlayerRow | null>(null);
  useEffect(() => {
    setTab("teams");
    setPlayer(null);
  }, [url]);
  const [a0, b0] = data ? (swap ? [data.guest, data.home] : [data.home, data.guest]) : [null, null];
  // Our team names (as in the ticker), not Darthelfer's spelling.
  const [a, b] = a0 && b0 && names ? [{ ...a0, team: names[0] || a0.team }, { ...b0, team: names[1] || b0.team }] : [a0, b0];
  const games = data?.games ?? [];
  const openGame = onGame ? (g: MatchGame) => onGame(g.entityId, g.no) : undefined;
  return (
    <Shell opened={!!url} onClose={onClose} link={link} title={t("Match statistics")}>
      {!data || !a || !b ? (
        <Loading error={error} />
      ) : player ? (
        <PlayerDetail
          p={player}
          team={player.side === (swap ? "guest" : "home") ? a.team : b.team}
          games={games}
          swap={swap}
          onBack={() => setPlayer(null)}
          onGame={openGame}
        />
      ) : (
        <Stack gap="md">
          <Heads
            left={a.team}
            right={b.team}
            mid={
              <Stack gap={2} align="center">
                <Text fw={900} fz={30} lh={1} className="num">{num(a.total.games ?? null)}:{num(b.total.games ?? null)}</Text>
                <Text size="xs" c="dimmed" fw={700} className="num">{t("Legs")} {num(a.total.legsWon)}:{num(b.total.legsWon)}</Text>
              </Stack>
            }
          />
          <Tabs
            value={tab}
            onChange={setTab}
            data={[
              { value: "teams", label: t("Team") },
              { value: "players", label: t("Players") },
              { value: "games", label: t("Games") },
              { value: "highlights", label: t("Highlights") },
            ]}
          />
          {tab === "teams" && (
            <>
              <CompareTable a={{ ...a.total, games: undefined }} b={{ ...b.total, games: undefined }} />
              <Scoring a={a.total} b={b.total} />
            </>
          )}
          {tab === "players" &&
            [a, b].map((side) => (
              <Section key={side.team} title={side.team}>
                {side.players.length ? <PlayerCards players={side.players} onOpen={setPlayer} /> : <Text size="sm" c="dimmed">–</Text>}
              </Section>
            ))}
          {tab === "games" && (games.length ? <GameList games={games} swap={swap} onGame={openGame} /> : <Text c="dimmed" ta="center" py="md">{t("No games yet.")}</Text>)}
          {tab === "highlights" && <Highlights lists={data.highlights ?? []} names={[a.team, b.team]} swap={swap} />}
          <Text size="xs" c="dimmed">{t("From Darthelfer. Shown only, nothing is stored or linked to the portal's players.")}</Text>
        </Stack>
      )}
    </Shell>
  );
}
