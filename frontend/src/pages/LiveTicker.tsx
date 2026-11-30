import { Head, Link, router } from "@inertiajs/react";
import { Badge, Box, Button, Group, Paper, Progress, SimpleGrid, Stack, Text, UnstyledButton } from "@mantine/core";
import { IconBroadcast, IconExternalLink } from "@tabler/icons-react";
import dayjs from "dayjs";
import { useEffect, type ReactNode } from "react";
import { Flash } from "../components/Flash";
import type { DarthelferInfo } from "../components/Matchdays";
import { EmptyState, PageHeader } from "../components/ui";
import { useT } from "../i18n";

interface Side {
  name: string;
  legs: number | null;
  rest: number | null;
  average: number | null;
  lastThrow?: number | null;
  active?: boolean;
}

interface Running {
  board: string;
  home: Side;
  guest: Side;
  inGame: boolean;
}

interface Game {
  no: number;
  type: string;
  home: string;
  guest: string;
  homeLegs: number | null;
  guestLegs: number | null;
  done: boolean;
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
  darthelfer: DarthelferInfo | null;
  games: Game[];
  running: Running[];
  homeIsOwn: boolean;
  checked: string | null;
}

interface Props {
  matchdays: TickerMatchday[];
  linked: boolean;
  now: string;
}

// Live: every 10 s in the background (AJAX), otherwise every 30 s.
const LIVE_SECONDS = 10;
const IDLE_SECONDS = 30;

/** Live ticker of the whole club: every matchday of today, live from Darthelfer. */
export default function LiveTicker({ matchdays, now }: Props) {
  const t = useT();
  const active = matchdays.some((m) => !m.darthelfer?.finished);
  const live = matchdays.filter((m) => m.darthelfer?.live).length;
  const seconds = live ? LIVE_SECONDS : IDLE_SECONDS;
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") // AJAX: only the data, the page stays where it is (no reload, no jump).
        router.reload({ only: ["matchdays", "now"] });
    }, seconds * 1000);
    return () => window.clearInterval(timer);
  }, [active, seconds]);

  return (
    <>
      <Head title={t("Live ticker")} />
      <PageHeader
        title={t("Live ticker")}
        subtitle={[dayjs(now).format("dd, DD.MM.YYYY"), live ? t("%(n)s live", { n: live }) : null].filter(Boolean).join(" · ")}
        left={<IconBroadcast size={40} stroke={1.5} />}
        actions={
          <Button component={Link} href="/schedule/" variant="default">
            {t("Schedule")}
          </Button>
        }
      >
        <Text size="sm" c="dimmed">
          {t("Every matchday of the club today. The scores update in the background every %(n)s seconds - the page is not reloaded.", { n: seconds })}
        </Text>
      </PageHeader>

      {matchdays.length === 0 ? (
        <EmptyState>{t("No team plays today.")}</EmptyState>
      ) : (
        <Stack gap="md">
          {matchdays.length > 1 && <QuickOverview matchdays={matchdays} />}
          {matchdays.map((m) => (
            <TickerCard key={m.id} m={m} />
          ))}
        </Stack>
      )}
    </>
  );
}

/** All teams at a glance: status, score, progress - a tap jumps to the details. */
function QuickOverview({ matchdays }: { matchdays: TickerMatchday[] }) {
  const t = useT();
  return (
    <SimpleGrid cols={{ base: 1, sm: Math.min(matchdays.length, 3) }} spacing="sm">
      {matchdays.map((m) => {
        const dh = m.darthelfer;
        const [own, opponent] = dh?.score ? dh.score.split(":").map(Number) : [null, null];
        const lead = own === null || opponent === null ? 0 : Math.sign(own - opponent);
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
                <Text size="xs" c="dimmed" truncate>{m.home ? t("vs.") : t("at")} {m.opponent}</Text>
              </Box>
              <Box ta="right" style={{ flexShrink: 0 }}>
                {own === null ? (
                  <Text fw={800} fz={20} lh={1} className="num" c="dimmed">{m.time || "–"}</Text>
                ) : (
                  <Text fw={900} fz={28} lh={1} className="num" c={lead > 0 ? "teal" : lead < 0 ? "red" : undefined}>
                    <Flash value={`${own}:${opponent}`}>{own}:{opponent}</Flash>
                  </Text>
                )}
                {dh?.total ? (
                  <Text size="xs" c="dimmed" mt={4} className="num"><Flash value={dh.played}>{dh.played ?? 0}/{dh.total}</Flash></Text>
                ) : null}
              </Box>
            </Group>
            {dh?.total ? (
              <Progress size={4} radius="xl" mt={8} value={(100 * (dh.played ?? 0)) / dh.total} color={dh.live ? "red" : "gray"} />
            ) : null}
          </UnstyledButton>
        );
      })}
    </SimpleGrid>
  );
}

function TickerCard({ m }: { m: TickerMatchday }) {
  const t = useT();
  const dh = m.darthelfer;
  const [own, opponent] = dh?.score ? dh.score.split(":").map(Number) : [null, null];
  const lead = own === null || opponent === null ? 0 : Math.sign(own - opponent);
  // Darthelfer lists the home side first; the ticker shows our side first.
  const pair = (home: string, guest: string) => (m.homeIsOwn ? [home, guest] : [guest, home]);
  const legs = (a: number | null, b: number | null) => (m.homeIsOwn ? [a, b] : [b, a]);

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
          <Badge variant="light" color="brand">{m.venue}</Badge>
          {m.own && <Badge variant="light" color="brand">{t("my team")}</Badge>}
        </Group>
        {dh && (
          <Button
            component="a"
            href={dh.url}
            target="_blank"
            rel="noopener noreferrer"
            size="compact-xs"
            variant="subtle"
            color="gray"
            rightSection={<IconExternalLink size={12} />}
          >
            Darthelfer
          </Button>
        )}
      </Group>

      {/* Scoreboard: our team - score - opponent */}
      <Box px="md" py="md" className="scoreboard">
        <Text fw={800} ta="right" lineClamp={2} className="scoreboard-name">{m.team}</Text>
        {own === null && m.time ? (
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
        <Text fw={800} lineClamp={2} className="scoreboard-name">{m.opponent}</Text>
      </Box>

      {dh?.score && dh.total ? (
        <Box px="md" pb="sm">
          <Progress.Root size={6} radius="xl">
            <Progress.Section value={(100 * (dh.played ?? 0)) / dh.total} color={dh.live ? "red" : "gray"} />
          </Progress.Root>
          <Text size="xs" c="dimmed" mt={6} ta="center">
            {t("%(played)s of %(total)s games played", { played: dh.played ?? 0, total: dh.total })}
          </Text>
        </Box>
      ) : null}

      {m.running.length > 0 && (
        <Box px="md" pb="md">
          <SectionTitle>{t("On the boards now")}</SectionTitle>
          <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="xs">
            {m.running.map((r, i) => {
              const [a, b] = m.homeIsOwn ? [r.home, r.guest] : [r.guest, r.home];
              return (
                <Paper key={i} radius="md" p="sm" className="board-card">
                  <Group justify="space-between" mb={6}>
                    <Text size="xs" fw={800} tt="uppercase" c="dimmed" style={{ letterSpacing: ".06em" }}>{r.board || t("Board")}</Text>
                    <Text size="xs" c="dimmed">{t("Legs")} · {t("Rest")}</Text>
                  </Group>
                  <BoardLine side={a} ours />
                  <BoardLine side={b} />
                </Paper>
              );
            })}
          </SimpleGrid>
        </Box>
      )}

      {m.games.length > 0 && (
        <Box px="md" pb="md">
          <SectionTitle>{t("Games")}</SectionTitle>
          <Stack gap={0}>
            {m.games.map((g) => {
              const [a, b] = pair(g.home, g.guest);
              const [la, lb] = legs(g.homeLegs, g.guestLegs);
              const win = g.done && la !== null && lb !== null ? la > lb : null;
              const running = !g.done && la !== null;
              const cls = win === null ? (running ? "game-score is-running" : "game-score") : win ? "game-score is-win" : "game-score is-loss";
              return (
                <Box key={g.no} className="game-row" style={{ opacity: g.done || running ? 1 : 0.5 }}>
                  <Text size="xs" c="dimmed" className="num" w={22}>{g.no}</Text>
                  <Text size="sm" fw={win === true ? 800 : 500} c={win === false ? "dimmed" : undefined} truncate style={{ flex: 1, minWidth: 0 }}>{a}</Text>
                  <Flash value={`${la}:${lb}:${g.done}`} className={cls}>{la !== null && lb !== null ? `${la} : ${lb}` : "–"}</Flash>
                  <Text size="sm" fw={win === false ? 800 : 500} c={win === true ? "dimmed" : undefined} ta="right" truncate style={{ flex: 1, minWidth: 0 }}>{b}</Text>
                </Box>
              );
            })}
          </Stack>
        </Box>
      )}

      {!dh && (
        <Text size="xs" c="dimmed" px="md" pb="md">{t("Not linked with Darthelfer.")}</Text>
      )}
    </Paper>
  );
}

function SectionTitle({ children }: { children: ReactNode }) {
  return (
    <Text size="xs" fw={800} tt="uppercase" c="dimmed" mb={8} style={{ letterSpacing: ".06em" }}>
      {children}
    </Text>
  );
}

/** One side of a board: name, "throwing" marker, last throw, legs, rest. */
function BoardLine({ side, ours = false }: { side: Side; ours?: boolean }) {
  const t = useT();
  return (
    <Group justify="space-between" wrap="nowrap" gap="xs" py={3} className={side.active ? "board-line is-active" : "board-line"}>
      <Group gap={6} wrap="nowrap" style={{ minWidth: 0 }}>
        <span className="throw-marker" title={side.active ? t("Throwing") : undefined} />
        <Text size="sm" fw={ours || side.active ? 700 : 500} truncate title={side.active ? `${side.name} · ${t("Throwing")}` : side.name}>{side.name}</Text>
      </Group>
      <Group gap={10} wrap="nowrap">
        {side.lastThrow !== null && side.lastThrow !== undefined && (
          <Text size="xs" c="dimmed" className="num" title={t("Last throw")}><Flash value={side.lastThrow}>{side.lastThrow}</Flash></Text>
        )}
        <Flash value={side.legs} className="leg-pill num">{side.legs ?? 0}</Flash>
        <Text size="sm" fw={side.active ? 800 : 500} c={side.active ? undefined : "dimmed"} className="num" w={34} ta="right"><Flash value={side.rest}>{side.rest ?? "–"}</Flash></Text>
      </Group>
    </Group>
  );
}
