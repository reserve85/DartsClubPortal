import { Badge, Box, Center, Group, Loader, Modal, Stack, Table, Text, UnstyledButton } from "@mantine/core";
import { useMediaQuery } from "@mantine/hooks";
import { IconChevronDown, IconChevronUp } from "@tabler/icons-react";
import { useEffect, useState, type ReactNode } from "react";
import { useT } from "../i18n";
import type { Board, BoardSide } from "./darthelferLive";

/** The numbers Darthelfer shows for a player, a pair or a team. */
export interface Numbers {
  average: number | null;
  first9?: number | null;
  darts: number | null;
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
}

interface Visit {
  score: number | null;
  rest: number | null;
}

interface LegSide {
  won: boolean;
  darts: number | null;
  average: number | null;
  visits: Visit[];
}

interface GameStats {
  no: number;
  type: string;
  minutes: number | null;
  home: { name: string; won: boolean; stats: Numbers };
  guest: { name: string; won: boolean; stats: Numbers };
  legs: { leg: number; home: LegSide | null; guest: LegSide | null }[];
}

interface PlayerRow extends Numbers {
  name: string;
  pair: boolean;
  won: number;
  lost: number;
}

interface MatchdayStats {
  home: { team: string; total: Numbers; players: PlayerRow[] };
  guest: { team: string; total: Numbers; players: PlayerRow[] };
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

function Shell({ opened, onClose, title, children }: { opened: boolean; onClose: () => void; title: ReactNode; children: ReactNode }) {
  const phone = useMediaQuery("(max-width: 36em)");
  return (
    <Modal opened={opened} onClose={onClose} title={title} size="lg" fullScreen={phone} centered classNames={{ title: "stats-title" }}>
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

/** A strong visit stands out in the visit lists (180, 140+, 100+). */
const strong = (score: number | null | undefined) =>
  score === null || score === undefined ? undefined : score >= 180 ? "visit-180" : score >= 140 ? "visit-140" : score >= 100 ? "visit-100" : undefined;

const num = (v: number | null | undefined, digits = 0) =>
  v === null || v === undefined || Number.isNaN(v) ? "–" : digits ? v.toFixed(digits) : String(v);

/** One line of a comparison: left value, label, right value; the better one bright. */
function Compare({ label, a, b, better = "high", digits = 0, raw }: { label: string; a: number | null | undefined; b: number | null | undefined; better?: "high" | "low" | "none"; digits?: number; raw?: [ReactNode, ReactNode] }) {
  const has = a !== null && a !== undefined && b !== null && b !== undefined && a !== b && better !== "none";
  const aWins = has && (better === "high" ? (a as number) > (b as number) : (a as number) < (b as number));
  const bWins = has && !aWins;
  return (
    <Box className="cmp-row">
      <Text className={aWins ? "cmp-val is-best num" : "cmp-val num"} ta="right">{raw ? raw[0] : num(a, digits)}</Text>
      <Text className="cmp-label" ta="center">{label}</Text>
      <Text className={bWins ? "cmp-val is-best num" : "cmp-val num"}>{raw ? raw[1] : num(b, digits)}</Text>
    </Box>
  );
}

function CompareTable({ a, b }: { a: Numbers; b: Numbers }) {
  const t = useT();
  const list = (xs?: number[]) => (xs && xs.length ? xs.join(", ") : "–");
  return (
    <Stack gap={0} className="cmp">
      <Compare label={t("Average")} a={a.average} b={b.average} digits={2} />
      {(a.first9 !== undefined || b.first9 !== undefined) && <Compare label={t("First 9 average")} a={a.first9} b={b.first9} digits={2} />}
      <Compare label={t("Legs")} a={a.legsWon} b={b.legsWon} />
      {(a.darts !== null || b.darts !== null) && <Compare label={t("Darts")} a={a.darts} b={b.darts} better="none" />}
      <Compare label="100+" a={a.t100} b={b.t100} />
      <Compare label="140+" a={a.t140} b={b.t140} />
      <Compare label="171+" a={a.t171} b={b.t171} />
      <Compare label="180" a={a.t180} b={b.t180} />
      <Compare label={t("Best leg (darts)")} a={a.bestLeg} b={b.bestLeg} better="low" />
      {(a.highFinish || b.highFinish) ? <Compare label={t("High finish")} a={a.highFinish} b={b.highFinish} /> : null}
      {a.highFinishes && b.highFinishes && (a.highFinishes.length > 0 || b.highFinishes.length > 0) && (
        <Compare label={t("High finishes")} a={null} b={null} better="none" raw={[list(a.highFinishes), list(b.highFinishes)]} />
      )}
      {a.highscores && b.highscores && (a.highscores.length > 0 || b.highscores.length > 0) && (
        <Compare label={t("High scores")} a={null} b={null} better="none" raw={[list(a.highscores), list(b.highscores)]} />
      )}
      {a.checkout !== undefined && b.checkout !== undefined && (a.doubles?.[1] || b.doubles?.[1]) ? (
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
    </Stack>
  );
}

/** Two names over the comparison, ours left (as in the ticker). */
function Heads({ left, right, leftWon, rightWon, mid }: { left: ReactNode; right: ReactNode; leftWon?: boolean; rightWon?: boolean; mid?: ReactNode }) {
  return (
    <Box className="cmp-head">
      <Text fw={leftWon ? 900 : 700} ta="right" className="cmp-name">{left}</Text>
      <Box ta="center">{mid}</Box>
      <Text fw={rightWon ? 900 : 700} className="cmp-name">{right}</Text>
    </Box>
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
    highFinish: st?.highFinish ?? null,
  };
}

/**
 * A running game as it stands, from the boards (pushed live with every
 * visit): the game so far and every visit of the current leg. Darthelfer
 * shows the visits of earlier legs only once the game is over.
 */
function LiveGame({ board, swap }: { board: Board; swap: boolean }) {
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

/**
 * Statistics of one game: both sides, then every leg with its visits. A
 * running game (``live``: its board) shows the game so far instead, live.
 */
export function GameStatsModal({ url, swap, onClose, live = null, no = null }: { url: string | null; swap: boolean; onClose: () => void; live?: Board | null; no?: number | null }) {
  const t = useT();
  const running = !!live && !live.done;
  const { data, error } = useJson<GameStats>(running ? null : url);
  const [openLeg, setOpenLeg] = useState<number | null>(null);
  const [a, b] = data ? (swap ? [data.guest, data.home] : [data.home, data.guest]) : [null, null];
  const title = data ? t("Game %(n)s", { n: data.no }) : no ? t("Game %(n)s", { n: no }) : t("Game");
  // Just finished: until Darthelfer has the game in its archive, the board.
  const board = running || (error && live) ? live : null;
  return (
    <Shell opened={!!url} onClose={onClose} title={title}>
      {board ? (
        <LiveGame board={board} swap={swap} />
      ) : !data || !a || !b ? (
        <Loading error={error} />
      ) : (
        <Stack gap="md">
          <Heads
            left={a.name}
            right={b.name}
            leftWon={a.won}
            rightWon={b.won}
            mid={
              <Stack gap={0} align="center">
                <Text fw={900} fz={28} lh={1} className="num">
                  {num(a.stats.legsWon)}:{num(b.stats.legsWon)}
                </Text>
                {data.minutes ? <Text size="xs" c="dimmed">{t("%(n)s min.", { n: data.minutes })}</Text> : null}
              </Stack>
            }
          />
          <CompareTable a={a.stats} b={b.stats} />
          {data.legs.length > 0 && (
            <Box>
              <Text size="xs" fw={800} tt="uppercase" c="dimmed" mb={6} style={{ letterSpacing: ".06em" }}>{t("Legs")}</Text>
              <Stack gap={4}>
                {data.legs.map((leg) => {
                  const [la, lb] = swap ? [leg.guest, leg.home] : [leg.home, leg.guest];
                  const open = openLeg === leg.leg;
                  return (
                    <Box key={leg.leg} className="leg-box">
                      <UnstyledButton className="leg-line" onClick={() => setOpenLeg(open ? null : leg.leg)}>
                        <Text size="sm" fw={la?.won ? 800 : 500} ta="right" className="num">
                          {la?.darts ? t("%(n)s darts", { n: la.darts }) : "–"} · Ø {num(la?.average, 1)}
                        </Text>
                        <Badge variant="light" color="gray" className="leg-no">
                          {la?.won ? "◀ " : ""}
                          {t("Leg %(n)s", { n: leg.leg })}
                          {lb?.won ? " ▶" : ""}
                        </Badge>
                        <Group gap={6} wrap="nowrap" justify="space-between">
                          <Text size="sm" fw={lb?.won ? 800 : 500} className="num">
                            {lb?.darts ? t("%(n)s darts", { n: lb.darts }) : "–"} · Ø {num(lb?.average, 1)}
                          </Text>
                          {open ? <IconChevronUp size={14} /> : <IconChevronDown size={14} />}
                        </Group>
                      </UnstyledButton>
                      {open && (
                        <Box className="visit-grid" mt={6}>
                          {Array.from({ length: Math.max(la?.visits.length ?? 0, lb?.visits.length ?? 0) }, (_, k) => (
                            <Box key={k} className="visit-row">
                              <Text size="xs" ta="right" className="num">
                                {la?.visits[k] ? (<><b className={strong(la.visits[k].score)}>{num(la.visits[k].score)}</b><span className="visit-rest">{num(la.visits[k].rest)}</span></>) : null}
                              </Text>
                              <Text size="xs" c="dimmed" ta="center" className="num">{k + 1}</Text>
                              <Text size="xs" className="num">
                                {lb?.visits[k] ? (<><b className={strong(lb.visits[k].score)}>{num(lb.visits[k].score)}</b><span className="visit-rest">{num(lb.visits[k].rest)}</span></>) : null}
                              </Text>
                            </Box>
                          ))}
                        </Box>
                      )}
                    </Box>
                  );
                })}
              </Stack>
              <Text size="xs" c="dimmed" mt={6}>{t("Tap a leg for every visit (score · rest).")}</Text>
            </Box>
          )}
        </Stack>
      )}
    </Shell>
  );
}

function PlayersTable({ players }: { players: PlayerRow[] }) {
  const t = useT();
  return (
    <Table.ScrollContainer minWidth={420}>
      <Table fz="sm" verticalSpacing={4} horizontalSpacing="xs" className="stats-table">
        <Table.Thead>
          <Table.Tr>
            <Table.Th>{t("Player")}</Table.Th>
            <Table.Th ta="right">Ø</Table.Th>
            <Table.Th ta="right">{t("W-L")}</Table.Th>
            <Table.Th ta="right">180</Table.Th>
            <Table.Th ta="right">140+</Table.Th>
            <Table.Th ta="right">100+</Table.Th>
            <Table.Th ta="right">{t("Best leg")}</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {players.map((p, i) => (
            <Table.Tr key={i} className={p.pair ? "is-pair" : undefined}>
              <Table.Td fw={600}>{p.name}</Table.Td>
              <Table.Td ta="right" className="num" fw={700}>{num(p.average, 2)}</Table.Td>
              <Table.Td ta="right" className="num">{p.won}-{p.lost}</Table.Td>
              <Table.Td ta="right" className="num">{p.t180 || "–"}</Table.Td>
              <Table.Td ta="right" className="num">{p.t140 || "–"}</Table.Td>
              <Table.Td ta="right" className="num">{p.t100 || "–"}</Table.Td>
              <Table.Td ta="right" className="num">{num(p.bestLeg)}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
  );
}

/** Statistics of a whole matchday: both teams' totals, then every player. */
export function MatchdayStatsModal({ url, swap, names, onClose }: { url: string | null; swap: boolean; names?: [string, string]; onClose: () => void }) {
  const t = useT();
  const { data, error } = useJson<MatchdayStats>(url);
  const [a0, b0] = data ? (swap ? [data.guest, data.home] : [data.home, data.guest]) : [null, null];
  // Our team names (as in the ticker), not Darthelfer's spelling.
  const [a, b] = a0 && b0 && names ? [{ ...a0, team: names[0] || a0.team }, { ...b0, team: names[1] || b0.team }] : [a0, b0];
  return (
    <Shell opened={!!url} onClose={onClose} title={t("Matchday statistics")}>
      {!data || !a || !b ? (
        <Loading error={error} />
      ) : (
        <Stack gap="lg">
          <Heads left={a.team} right={b.team} mid={<Text size="xs" c="dimmed" fw={800} tt="uppercase">{t("Team")}</Text>} />
          <CompareTable a={a.total} b={b.total} />
          {[a, b].map((side) =>
            side.players.length ? (
              <Box key={side.team}>
                <Text size="xs" fw={800} tt="uppercase" c="dimmed" mb={4} style={{ letterSpacing: ".06em" }}>{side.team}</Text>
                <PlayersTable players={side.players} />
              </Box>
            ) : null,
          )}
          <Text size="xs" c="dimmed">{t("From Darthelfer. Shown only, nothing is stored or linked to the portal's players.")}</Text>
        </Stack>
      )}
    </Shell>
  );
}
