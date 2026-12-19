import { Head, router } from "@inertiajs/react";
import { Anchor, Badge, Box, Button, Group, Paper, Stack, Text } from "@mantine/core";
import { IconChevronDown, IconChevronUp, IconClipboardList, IconExternalLink } from "@tabler/icons-react";
import dayjs from "dayjs";
import { useEffect, useState } from "react";
import { ClubMark, TeamLogo, type Logo } from "../components/TeamLogo";
import { EmptyState, PageHeader } from "../components/ui";
import { useFormat, useT } from "../i18n";

interface Game {
  no: number;
  kind: "EZ" | "DP" | "";
  /** Our player (or doubles pair), empty until our team assigned one. */
  our: string;
  their: string;
  ourLegs: number | null;
  theirLegs: number | null;
  done: boolean;
  /** 1 won, -1 lost, 0 open. */
  result: number;
  /** The board it is played on right now. */
  board: string;
}

interface Round {
  no: number;
  kind: "EZ" | "DP" | "";
  games: Game[];
  done: boolean;
  won: number;
  lost: number;
}

interface Sheet {
  live: boolean;
  finished: boolean;
  own: number;
  opponent: number;
  rounds: Round[];
}

interface SheetMatchday {
  id: number;
  team: string;
  opponent: string;
  time: string;
  home: boolean;
  linked: boolean;
  url: string;
  teamLogo: Logo | null;
  opponentLogo: Logo | null;
  sheet: Sheet | null;
}

interface Props {
  matchdays: SheetMatchday[];
  upcoming: { date: string; time: string; team: string; opponent: string } | null;
  now: string;
}

/** Asked again every few seconds while the page is open: lineups come in during the evening. */
const REFRESH_SECONDS = 15;

/** Cheat sheet (captains): who is assigned to the boards, also before both teams are in. */
export default function CheatSheet({ matchdays, upcoming, now }: Props) {
  const t = useT();
  const fmt = useFormat();
  useEffect(() => {
    const reload = () => {
      if (document.visibilityState === "visible") router.reload({ only: ["matchdays", "now"] });
    };
    const timer = window.setInterval(reload, REFRESH_SECONDS * 1000);
    document.addEventListener("visibilitychange", reload);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", reload);
    };
  }, []);

  return (
    <>
      <Head title={t("Cheat sheet")} />
      <PageHeader
        title={t("Cheat sheet")}
        subtitle={t("Players assigned to the boards, as soon as one team has assigned them.")}
        left={<IconClipboardList size={40} stroke={1.5} />}
      />
      {matchdays.length === 0 ? (
        <EmptyState>
          <Stack gap={4} align="center">
            <Text fw={700}>{t("No matchday today.")}</Text>
            {upcoming && (
              <Text size="sm" c="dimmed" ta="center">
                {t("Next matchday: %(date)s %(time)s, %(team)s against %(opponent)s", {
                  date: `${dayjs(upcoming.date).format("dd")} ${fmt.date(upcoming.date)}`,
                  time: upcoming.time,
                  team: upcoming.team,
                  opponent: upcoming.opponent,
                })}
              </Text>
            )}
          </Stack>
        </EmptyState>
      ) : (
        <Stack gap="md">
          {matchdays.map((m) => (
            <MatchdayCard key={m.id} m={m} />
          ))}
          <Text size="xs" c="dimmed" ta="center">
            {t("As of %(when)s", { when: dayjs(now).format("HH:mm:ss") })}
          </Text>
        </Stack>
      )}
    </>
  );
}

function MatchdayCard({ m }: { m: SheetMatchday }) {
  const t = useT();
  const sheet = m.sheet;
  const rounds = sheet?.rounds ?? [];
  const next = rounds.findIndex((r) => !r.done);
  const played = next === -1 ? rounds : rounds.slice(0, next);
  const coming = next === -1 ? [] : rounds.slice(next);
  const [showPlayed, setShowPlayed] = useState(false);
  const state = !sheet ? null : sheet.live ? "live" : sheet.finished ? "done" : "soon";

  return (
    <Paper withBorder radius="lg" p={0} style={{ overflow: "hidden" }}>
      <Box px="md" pt="md" pb="sm">
        <Group justify="space-between" align="flex-start" gap="sm" wrap="nowrap">
          <Stack gap={6} style={{ minWidth: 0, flex: 1 }}>
            <Group gap={8} wrap="nowrap">
              {m.teamLogo ? <TeamLogo logo={m.teamLogo} /> : <ClubMark />}
              <Text fw={800} truncate>{m.team}</Text>
            </Group>
            <Group gap={8} wrap="nowrap">
              <TeamLogo logo={m.opponentLogo} />
              <Text fw={600} c="dimmed" truncate>{m.opponent}</Text>
            </Group>
          </Stack>
          <Stack gap={6} align="flex-end" style={{ flexShrink: 0 }}>
            {state === "live" ? (
              <Badge color="red" variant="filled">{t("Live")}</Badge>
            ) : state === "done" ? (
              <Badge color="gray" variant="light">{t("Finished")}</Badge>
            ) : (
              <Badge color="brand" variant="light">{m.time || t("Today")}</Badge>
            )}
            {sheet && (sheet.live || sheet.finished) && (
              <Text fw={900} fz={26} lh={1} className="num">{sheet.own}:{sheet.opponent}</Text>
            )}
          </Stack>
        </Group>
      </Box>

      {!m.linked ? (
        <Text size="sm" c="dimmed" px="md" pb="md">{t("Not linked to Darthelfer yet.")}</Text>
      ) : !sheet ? (
        <Text size="sm" c="dimmed" px="md" pb="md">{t("Darthelfer is not answering right now - trying again shortly.")}</Text>
      ) : rounds.length === 0 ? (
        <Text size="sm" c="dimmed" px="md" pb="md">{t("No games at Darthelfer yet.")}</Text>
      ) : (
        <Box px="md" pb="md">
          {coming.length === 0 && <Text size="sm" c="dimmed" mb="sm">{t("Every round is played.")}</Text>}
          <Stack gap="sm">
            {coming.map((r, i) => (
              <RoundBlock key={r.no} round={r} team={m.team} opponent={m.opponent} next={i === 0} />
            ))}
          </Stack>
          {played.length > 0 && (
            <>
              <Button
                mt="sm"
                size="compact-sm"
                fullWidth
                color="brand"
                onClick={() => setShowPlayed((v) => !v)}
                rightSection={showPlayed ? <IconChevronUp size={14} /> : <IconChevronDown size={14} />}
              >
                {showPlayed ? t("Hide played rounds") : t("Show played rounds (%(n)s)", { n: played.length })}
              </Button>
              {showPlayed && (
                <Stack gap="sm" mt="sm">
                  {played.map((r) => (
                    <RoundBlock key={r.no} round={r} team={m.team} opponent={m.opponent} next={false} />
                  ))}
                </Stack>
              )}
            </>
          )}
          {m.url && (
            <Group justify="flex-end" mt="sm">
              <Anchor href={m.url} target="_blank" rel="noopener noreferrer" size="xs" c="dimmed">
                <Group gap={4} wrap="nowrap">
                  Darthelfer <IconExternalLink size={12} />
                </Group>
              </Anchor>
            </Group>
          )}
        </Box>
      )}
    </Paper>
  );
}

function RoundBlock({ round, team, opponent, next }: { round: Round; team: string; opponent: string; next: boolean }) {
  const t = useT();
  const kind = round.kind === "DP" ? t("Doubles") : round.kind === "EZ" ? t("Singles") : "";
  const ours = round.games.filter((g) => g.our).length;
  const theirs = round.games.filter((g) => g.their).length;
  const total = round.games.length;
  return (
    <Box className={`cheat-round${next ? " is-next" : ""}${round.done ? " is-done" : ""}`}>
      <Group justify="space-between" gap="xs" wrap="nowrap" mb={6}>
        <Group gap={8} wrap="nowrap" style={{ minWidth: 0 }}>
          <Text fw={800} size="sm" tt="uppercase" truncate>
            {t("Round %(n)s", { n: round.no })}
            {kind ? ` · ${kind}` : ""}
          </Text>
          {next && <Badge size="sm" color="brand" variant="filled">{t("Next")}</Badge>}
        </Group>
        {round.done ? (
          <Text size="sm" fw={800} className="num" c={round.won >= round.lost ? "teal" : "red"}>{round.won}:{round.lost}</Text>
        ) : null}
      </Group>
      {!round.done && (
        <Group gap={6} mb={4} wrap="wrap">
          <Badge size="sm" variant="light" color={ours === total ? "teal" : ours ? "yellow" : "gray"} className="cheat-count">
            {t("%(team)s: %(n)s of %(total)s", { team, n: ours, total })}
          </Badge>
          <Badge size="sm" variant="light" color={theirs === total ? "teal" : theirs ? "yellow" : "gray"} className="cheat-count">
            {t("%(team)s: %(n)s of %(total)s", { team: opponent, n: theirs, total })}
          </Badge>
        </Group>
      )}
      <Stack gap={0}>
        {round.games.map((g) => (
          <GameLine key={g.no} g={g} />
        ))}
      </Stack>
    </Box>
  );
}

function GameLine({ g }: { g: Game }) {
  const t = useT();
  const open = <Text span inherit c="dimmed" fs="italic" fw={400}>{t("not assigned yet")}</Text>;
  const score =
    g.done && g.ourLegs !== null && g.theirLegs !== null ? (
      <Text size="sm" fw={800} className="num" c={g.result > 0 ? "teal" : "red"}>{g.ourLegs}:{g.theirLegs}</Text>
    ) : g.board ? (
      <Badge size="xs" color="red" variant="light" className="cheat-board">{g.board}</Badge>
    ) : (
      <Text size="xs" c="dimmed">{t("vs.")}</Text>
    );
  return (
    <Box className={`cheat-game${g.done ? " is-done" : ""}`}>
      <Text size="xs" c="dimmed" className="num cheat-no">{g.no}</Text>
      <Text size="sm" fw={g.our ? 700 : 400} className="cheat-name">{g.our || open}</Text>
      <Box className="cheat-mid">{score}</Box>
      <Text size="sm" fw={g.their ? 700 : 400} ta="right" className="cheat-name">{g.their || open}</Text>
    </Box>
  );
}
