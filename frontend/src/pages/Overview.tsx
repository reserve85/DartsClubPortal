import { Head, Link, usePage } from "@inertiajs/react";
import { Badge, Box, Button, Group, Paper, SimpleGrid, Stack, Text, UnstyledButton } from "@mantine/core";
import { IconBroadcast, IconChevronRight, IconCoins, IconPlus, IconTrophy } from "@tabler/icons-react";
import { BalanceTiles } from "../components/BalanceTiles";
import { CalendarSubscribe, type CalendarLink } from "../components/CalendarSubscribe";
import { isOwnRow, MatchdayRow, useLiveReload, type MatchdayRowData } from "../components/Matchdays";
import { PlayerAvatar } from "../components/PlayerAvatar";
import { Delta, EmptyState, PageHeader, StatGrid, StatTile } from "../components/ui";
import { useFormat, useT } from "../i18n";
import type { SharedProps } from "../types";

interface Props {
  elo: {
    top: { playerId: number; name: string; avatar: string; position: number; elo: number; eloChange: number }[];
    me: { playerId: number; elo: number; position: number | null; monthChange: number; recent: { id: number; date: string; won: boolean; oppName: string; me: number; opp: number }[] } | null;
  } | null;
  penalty: { me: boolean | null; season?: string; total?: number; paid?: number; balance?: number } | null;
  nextMatchdays: MatchdayRowData[];
  live: LiveNow[];
  standings: Standing[];
  ownTeams: number[];
  calendars: CalendarLink[];
  today: string;
}
interface Standing {
  teamId: number;
  team: string;
  league: string;
  rank: string;
  points: string;
  of: number;
  mark: string;
}

/** Place and points of every team in its league (nuLiga). */
function Standings({ rows }: { rows: Standing[] }) {
  const t = useT();
  return (
    <Paper withBorder p="md">
      <Group justify="space-between" mb="sm" gap="xs">
        <Text fw={800}>🏆 {t("League table")}</Text>
        <Button size="xs" component={Link} href="/table/">{t("All tables")}</Button>
      </Group>
      <Stack gap="xs">
        {rows.map((r) => (
          <UnstyledButton key={r.teamId} component={Link} href="/table/" className="standing-row">
            <Box className="standing-rank">
              <Text fw={900} fz={22} lh={1} className="num">{r.rank}.</Text>
              <Text size="xs" c="dimmed" lh={1.2}>{t("of %(n)s", { n: r.of })}</Text>
            </Box>
            <Box style={{ minWidth: 0, flex: 1 }}>
              <Text fw={700} truncate>{r.team}</Text>
              <Text size="xs" c="dimmed" truncate>{r.league}</Text>
            </Box>
            <Box ta="right" style={{ flexShrink: 0 }}>
              <Text fw={800} className="num">{r.points}</Text>
              <Text size="xs" c="dimmed">{t("points")}</Text>
            </Box>
          </UnstyledButton>
        ))}
      </Stack>
    </Paper>
  );
}

interface LiveNow {
  id: number;
  team: string;
  opponent: string;
  own: boolean;
  score: string | null;
  played: number | null;
  total: number | null;
}

/** "Live now": a matchday of the club has started - straight to the live ticker. */
function LiveBanner({ live }: { live: LiveNow[] }) {
  const t = useT();
  return (
    <Paper
      component={Link}
      href="/live/"
      withBorder
      radius="lg"
      p="md"
      mb="md"
      className="live-banner"
      style={{ display: "block", textDecoration: "none", color: "inherit" }}
    >
      <Group justify="space-between" wrap="nowrap" gap="md">
        <Group gap="md" wrap="nowrap" style={{ minWidth: 0 }}>
          <Box className="live-dot" />
          <Box style={{ minWidth: 0 }}>
            <Group gap={8}>
              <Text fw={900} tt="uppercase" c="red" size="sm" style={{ letterSpacing: ".08em" }}>{t("Live now")}</Text>
              <IconBroadcast size={16} color="var(--mantine-color-red-6)" />
            </Group>
            <Stack gap={2} mt={4}>
              {live.map((m) => (
                <Group key={m.id} gap={8} wrap="nowrap">
                  <Text fw={700} truncate style={{ minWidth: 0 }}>{m.team} – {m.opponent}</Text>
                  {/* The score never shrinks: the names give way first. */}
                  {m.score && <Badge color="red" variant="filled" size="lg" className="num" style={{ flexShrink: 0, overflow: "visible" }}>{m.score}</Badge>}
                  {m.total ? <Text size="xs" c="dimmed" visibleFrom="xs">{m.played}/{m.total}</Text> : null}
                </Group>
              ))}
            </Stack>
          </Box>
        </Group>
        <Group gap={4} wrap="nowrap" style={{ flexShrink: 0 }}>
          <Text fw={700} c="red" size="sm" visibleFrom="sm">{t("Live ticker")}</Text>
          <IconChevronRight size={20} color="var(--mantine-color-red-6)" />
        </Group>
      </Group>
    </Paper>
  );
}

const row = { display: "flex", alignItems: "center", gap: 12, borderBottom: "1px solid var(--mantine-color-default-border)" } as const;

/** The coming matchdays of every team by date (next two weeks, at least three). */
function NextMatchdays({ rows, ownTeams, calendars }: { rows: MatchdayRowData[]; ownTeams: number[]; calendars: CalendarLink[] }) {
  const t = useT();
  return (
    <Paper withBorder p="md">
      <Group justify="space-between" mb="sm" gap="xs">
        <Text fw={800}>📅 {t("Next matchdays")}</Text>
        <Group gap={6}>
          <Button size="xs" component={Link} href="/schedule/">{t("Schedule")}</Button>
          <CalendarSubscribe calendars={calendars} size="xs" />
        </Group>
      </Group>
      <Stack gap="xs">
        {rows.map((r) => (
          <MatchdayRow key={r.id} row={r} own={isOwnRow(r, new Set(ownTeams))} />
        ))}
      </Stack>
    </Paper>
  );
}

export default function Overview({ elo, penalty, nextMatchdays, live, standings, ownTeams, calendars, today }: Props) {
  useLiveReload(nextMatchdays, ["nextMatchdays", "live"]);
  const t = useT();
  const f = useFormat();
  const { auth } = usePage<SharedProps>().props;
  const user = auth.user!;
  return (
    <>
      <Head title={t("My overview")} />
      <PageHeader left={<PlayerAvatar name={user.name} src={user.avatar} size={56} />} title={t("Hello %(name)s", { name: user.name })} subtitle={f.date(today)} />
      {live?.length > 0 && <LiveBanner live={live} />}
      <SimpleGrid cols={{ base: 1, md: 2 }} spacing="md">
        {elo && (
          <Paper withBorder p="md">
            <Group justify="space-between" mb="sm">
              <Text fw={800}>🎯 Elo</Text>
              <Button size="xs" component={Link} href="/elo/matches/new/" leftSection={<IconPlus size={14} />}>{t("Enter match")}</Button>
            </Group>
            {elo.me && (
              <>
                <StatGrid>
                  <StatTile label={t("Elo")} value={f.elo(elo.me.elo)} color="brand" />
                  <StatTile label={t("Position")} value={elo.me.position ? `#${elo.me.position}` : "–"} />
                  <StatTile label={t("This month")} value={f.signed(elo.me.monthChange)} color={elo.me.monthChange >= 0 ? "teal" : "red"} />
                </StatGrid>
                {elo.me.recent.length > 0 && (
                  <Paper withBorder mt="sm" style={{ overflow: "hidden" }}>
                    {elo.me.recent.map((m) => (
                      <UnstyledButton key={m.id} component={Link} href={`/elo/matches/${m.id}/`} px="md" py={8} style={row}>
                        <Badge color={m.won ? "teal" : "red"} variant="filled" w={28} p={0}>{m.won ? t("W") : t("L")}</Badge>
                        <Box style={{ flex: 1, minWidth: 0 }}><Text fw={700} truncate>{t("vs %(opp)s", { opp: m.oppName })}</Text><Text size="xs" c="dimmed">{f.date(m.date)}</Text></Box>
                        <Text fw={900} className="num">{m.me}:{m.opp}</Text>
                      </UnstyledButton>
                    ))}
                  </Paper>
                )}
              </>
            )}
            {elo.top.length > 0 && (
              <>
                <Text size="xs" fw={800} tt="uppercase" c="dimmed" mt="md" mb={6}>{t("Top of the month")}</Text>
                <Paper withBorder style={{ overflow: "hidden" }}>
                  {elo.top.map((e) => (
                    <UnstyledButton key={e.playerId} component={Link} href={`/elo/players/${e.playerId}/`} px="md" py={8} style={row}>
                      <Text w={20} fw={800} c="dimmed" className="num">{e.position}</Text>
                      <PlayerAvatar name={e.name} src={e.avatar} size={30} />
                      <Text fw={700} style={{ flex: 1 }} truncate>{e.name}</Text>
                      <Box ta="right"><Text fw={800} className="num">{f.elo(e.elo)}</Text><Delta value={e.eloChange} size="xs" /></Box>
                    </UnstyledButton>
                  ))}
                </Paper>
              </>
            )}
            <Group mt="md" gap="xs">
              <Button size="xs" component={Link} href="/elo/" leftSection={<IconTrophy size={14} />}>{t("Ranking")}</Button>
              {elo.me && <Button size="xs" component={Link} href={`/elo/players/${elo.me.playerId}/`}>{t("My statistics")}</Button>}
            </Group>
          </Paper>
        )}
        {penalty && (
          <Paper withBorder p="md">
            <Group justify="space-between" mb="sm">
              <Text fw={800}>💶 Penalty</Text>
              {penalty.season && <Badge>{penalty.season}</Badge>}
            </Group>
            {penalty.me ? (
              <BalanceTiles total={penalty.total ?? 0} paid={penalty.paid ?? 0} balance={penalty.balance ?? 0} />
            ) : (
              <Text c="dimmed" size="sm">{t("Your account is not linked to a player yet.")}</Text>
            )}
            <Group mt="md">
              <Button size="xs" component={Link} href="/financial/" leftSection={<IconCoins size={14} />}>{t("Financial overview")}</Button>
            </Group>
          </Paper>
        )}
        {nextMatchdays.length > 0 && <NextMatchdays rows={nextMatchdays} ownTeams={ownTeams ?? []} calendars={calendars} />}
        {standings?.length > 0 && <Standings rows={standings} />}
        {!elo && !penalty && <EmptyState>{t("No module is available for your account. Please contact an administrator.")}</EmptyState>}
      </SimpleGrid>
    </>
  );
}
