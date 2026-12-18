import { Link, router } from "@inertiajs/react";
import type { Logo } from "./TeamLogo";
import { Badge, Box, Button, Group, Paper, Text, UnstyledButton } from "@mantine/core";
import { IconAlertTriangle, IconChartBar, IconChevronRight, IconExternalLink, IconRefresh } from "@tabler/icons-react";
import dayjs from "dayjs";
import { useEffect, useState } from "react";
import { useT } from "../i18n";
import { GameStatsModal, MatchdayStatsModal } from "./LiveStats";

/** The matchday's Darthelfer event (live scoring), score from our side. */
export interface DarthelferInfo {
  url: string;
  /** The club's live ticker page. */
  ticker: string;
  live: boolean;
  finished: boolean;
  score: string | null;
  played?: number;
  total?: number;
  /** A matchday played: its statistics (JSON, read from Darthelfer when opened). */
  stats?: string;
  /** Darthelfer lists the home side first; our side is shown first. */
  homeIsOwn?: boolean;
}

/** One matchday as the schedule, the overview and the matchday list show it. */
export interface MatchdayRowData {
  id: number;
  date: string;
  time: string;
  teamId: number;
  team: string;
  opponent: string;
  venue: string;
  home: boolean;
  location: string;
  removed: boolean;
  manual?: boolean;
  isToday: boolean;
  isPast: boolean;
  url: string | null;
  darthelfer?: DarthelferInfo | null;
  /** Result entered in nuLiga, our side first ("13:3"). */
  result?: string | null;
  /** Two of our teams play each other (shown once, home team first). */
  derby?: boolean;
  partnerTeamId?: number | null;
  /** The away half of a derby: hidden when every team is shown. */
  derbySecondary?: boolean;
  /** Club logos (live ticker on a TV only). */
  teamLogo?: Logo | null;
  opponentLogo?: Logo | null;
}

/** Is the row one of the account's teams (a derby: either team)? */
export function isOwnRow(row: MatchdayRowData, own: { has: (id: number) => boolean }) {
  return own.has(row.teamId) || (!!row.partnerTeamId && own.has(row.partnerTeamId));
}

/** Reload the given props every minute while a matchday of today is (or is about to be) played. */
export function useLiveReload(rows: MatchdayRowData[], only: string[]) {
  const live = rows.some((r) => r.darthelfer?.live || (r.isToday && r.darthelfer && !r.darthelfer.finished));
  useEffect(() => {
    if (!live) return;
    const timer = window.setInterval(() => router.reload({ only }), 60_000); // AJAX: data only, the page keeps its place
    return () => window.clearInterval(timer);
  }, [live, only.join(",")]);
}

function scoreColor(score: string) {
  const [own, opponent] = score.split(":").map(Number);
  return own > opponent ? "teal" : own < opponent ? "red" : "gray";
}

/** Date block, "Team – opponent", home/away, time, venue; own team and today stand out. */
export function MatchdayRow({ row, own }: { row: MatchdayRowData; own: boolean }) {
  const t = useT();
  const dh = row.darthelfer;
  // Statistics of a matchday played: the match, and from there every game.
  const [stats, setStats] = useState<string | null>(null);
  const [game, setGame] = useState<{ url: string; no: number } | null>(null);
  const highlight = dh?.live
    ? { background: "var(--mantine-color-red-light)", boxShadow: "inset 3px 0 0 var(--mantine-color-red-6)" }
    : row.isToday
      ? { background: "var(--mantine-color-teal-light)", boxShadow: "inset 3px 0 0 var(--mantine-color-teal-6)" }
      : own
        ? { background: "var(--mantine-color-brand-light)", boxShadow: "inset 3px 0 0 var(--mantine-color-brand-6)" }
        : undefined;
  const main = (
    <Group wrap="nowrap" gap="md">
      {/* Weekday on top, "27.11." below - readable at a glance. */}
      <Box
        ta="center"
        w={64}
        py={4}
        style={{
          flexShrink: 0,
          borderRadius: "var(--mantine-radius-sm)",
          background: row.isToday ? "var(--mantine-color-teal-6)" : "var(--mantine-color-default-hover)",
          color: row.isToday ? "white" : undefined,
        }}
      >
        <Text size="xs" fw={700} tt="uppercase" lh={1.2} c={row.isToday ? "white" : "dimmed"}>{dayjs(row.date).format("dd")}</Text>
        <Text fw={800} fz={17} lh={1.2} className="num">{dayjs(row.date).format("DD.MM.")}</Text>
      </Box>
      <Box style={{ minWidth: 0, flex: 1 }}>
        <Text fw={700} truncate td={row.removed ? "line-through" : undefined}>{row.team} – {row.opponent}</Text>
        <Group gap={6} mt={4}>
          {dh?.live && (
            <Badge color="red" variant="filled" className="live-badge">
              {t("Live")}{dh.score ? ` ${dh.score}` : ""}
            </Badge>
          )}
          {dh?.finished && dh.score ? (
            <Badge color={row.derby ? "orange" : scoreColor(dh.score)} variant="filled">{dh.score}</Badge>
          ) : row.result && !dh?.live ? (
            <Badge color={row.derby ? "orange" : scoreColor(row.result)} variant="filled">{row.result}</Badge>
          ) : null}
          {row.isToday && !dh?.live && <Badge color="teal" variant="filled">{t("Today")}</Badge>}
          {row.derby ? <Badge variant="filled" color="orange">{t("Derby")}</Badge> : <Badge variant="light" color="brand">{row.venue}</Badge>}
          {row.time && <Badge variant="light" color="gray">{row.time}</Badge>}
          {own && <Badge variant="light" color="brand">{t("my team")}</Badge>}
          {row.manual && <Badge color="yellow" variant="light">{t("managed by hand")}</Badge>}
          {row.removed && <Badge color="red" variant="light">{t("removed in nuLiga")}</Badge>}
        </Group>
        {dh?.live && dh.total ? (
          <Text size="xs" c="dimmed" mt={4}>{t("%(played)s of %(total)s games played", { played: dh.played ?? 0, total: dh.total })}</Text>
        ) : null}
        {row.location && !dh && <Text size="xs" c="dimmed" truncate mt={4}>{row.location}</Text>}
      </Box>
      {row.url && <IconChevronRight size={18} style={{ opacity: 0.5, flexShrink: 0 }} />}
    </Group>
  );
  return (
    <Paper withBorder p="sm" radius="md" style={{ ...highlight, opacity: row.isPast && !dh?.finished ? 0.7 : 1 }}>
      {row.url ? (
        <UnstyledButton component={Link} href={row.url} className="row-link" display="block">{main}</UnstyledButton>
      ) : (
        main
      )}
      {dh && (
        /* Outside the row link: venue address, live ticker, Darthelfer. */
        <Group justify="space-between" wrap="nowrap" gap={6} mt={6} pl={{ base: 0, xs: 80 }}>
          <Text size="xs" c="dimmed" truncate style={{ minWidth: 0 }}>{row.location}</Text>
          <Group gap={6} wrap="nowrap" style={{ flexShrink: 0 }}>
          {dh.live && (
            <Button component={Link} href={dh.ticker} size="compact-xs" color="red">
              {t("Live ticker")}
            </Button>
          )}
          {dh.stats && (
            <Button size="compact-xs" variant="light" color="gray" leftSection={<IconChartBar size={12} />} onClick={() => setStats(dh.stats!)}>
              {t("Statistics")}
            </Button>
          )}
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
          </Group>
        </Group>
      )}
      {dh?.stats && (
        <>
          <MatchdayStatsModal
            url={stats}
            swap={dh.homeIsOwn === false}
            names={[row.team, row.opponent]}
            link={dh.url}
            onClose={() => setStats(null)}
            onGame={(entityId, no) => setGame({ url: `${dh.stats!.replace(/stats\/$/, "game/")}${entityId}/`, no })}
          />
          <GameStatsModal
            url={game?.url ?? null}
            no={game?.no ?? null}
            swap={dh.homeIsOwn === false}
            teams={[
              { name: row.team, logo: row.teamLogo, own: true, tagged: !!row.derby },
              { name: row.opponent, logo: row.opponentLogo, own: !!row.derby, tagged: !!row.derby },
            ]}
            link={dh.url}
            onClose={() => setGame(null)}
          />
        </>
      )}
    </Paper>
  );
}

export interface NuligaInfo {
  syncUrl: string;
  teams: { name: string; lastSync: string | null; error: string; retrying: boolean; gaveUp: boolean }[];
}

/** "Sync with nuLiga now" plus the state of the daily import. */
export function NuligaBar({ info }: { info: NuligaInfo }) {
  const t = useT();
  const [busy, setBusy] = useState(false);
  const last = info.teams.map((x) => x.lastSync).filter(Boolean).sort().pop();
  const errors = info.teams.filter((x) => x.error);
  return (
    <Paper withBorder p="sm" radius="md" mb="md">
      <Group justify="space-between" gap="sm">
        <Box style={{ minWidth: 0 }}>
          <Text size="sm" fw={700}>nuLiga</Text>
          <Text size="xs" c="dimmed">
            {last ? t("Checked daily, last time %(when)s.", { when: dayjs(last).format("DD.MM. HH:mm") }) : t("Checked daily.")}
          </Text>
          {errors.map((x) => (
            <Box key={x.name} mt={4}>
              <Badge color="red" variant="light" leftSection={<IconAlertTriangle size={12} />}>
                {x.gaveUp ? t("Sync error with nuLiga - the system admin is informed") : t("Sync error with nuLiga - next try in about 1 hour")}
              </Badge>
              <Text size="xs" c="dimmed">{x.name}: {x.error}</Text>
            </Box>
          ))}
        </Box>
        <Button
          leftSection={<IconRefresh size={16} />}
          loading={busy}
          onClick={() => router.post(info.syncUrl, {}, { preserveScroll: true, onStart: () => setBusy(true), onFinish: () => setBusy(false) })}
        >
          {t("Sync with nuLiga now")}
        </Button>
      </Group>
    </Paper>
  );
}
