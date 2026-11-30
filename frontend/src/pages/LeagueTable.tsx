import { Head } from "@inertiajs/react";
import { Anchor, Badge, Box, Group, Paper, Stack, Table, Text } from "@mantine/core";
import { IconArrowDownRight, IconArrowUpRight, IconExternalLink, IconListNumbers } from "@tabler/icons-react";
import dayjs from "dayjs";
import { EmptyState, PageHeader } from "../components/ui";
import { useT } from "../i18n";

interface Row {
  rank?: string;
  team?: string;
  matches?: string;
  won?: string;
  drawn?: string;
  lost?: string;
  games?: string;
  diff?: string;
  legs?: string;
  points?: string;
  mark: "" | "up" | "down" | "relegation";
  own: boolean;
}

interface TeamTable {
  teamId: number;
  team: string;
  own: boolean;
  league: string;
  url: string;
  rows: Row[];
  updated: string | null;
}

interface Props {
  season: string;
  tables: TeamTable[];
}

/** The league table of every team (nuLiga), own row highlighted. */
export default function LeagueTable({ season, tables }: Props) {
  const t = useT();
  const shown = tables.filter((x) => x.rows.length > 0);
  return (
    <>
      <Head title={t("League table")} />
      <PageHeader title={t("League table")} subtitle={season} left={<IconListNumbers size={40} stroke={1.5} />}>
        <Group gap="md">
          <Group gap={6}>
            <span className="table-mark is-up" />
            <Text size="xs" c="dimmed">{t("Promotion place")}</Text>
          </Group>
          <Group gap={6}>
            <span className="table-mark is-down" />
            <Text size="xs" c="dimmed">{t("Relegation place")}</Text>
          </Group>
        </Group>
      </PageHeader>
      {shown.length === 0 ? (
        <EmptyState>{t("No table yet - it is read from nuLiga with the daily import.")}</EmptyState>
      ) : (
        <Stack gap="md">
          {shown.map((x) => (
            <TableCard key={x.teamId} table={x} />
          ))}
        </Stack>
      )}
    </>
  );
}

function TableCard({ table }: { table: TeamTable }) {
  const t = useT();
  const own = table.rows.find((r) => r.own);
  return (
    <Paper withBorder radius="lg" p={0} style={{ overflow: "hidden" }}>
      <Group justify="space-between" align="flex-start" px="md" pt="md" pb="sm" gap="sm" wrap="nowrap">
        <Box style={{ minWidth: 0 }}>
          <Text fw={800} size="lg" truncate>{table.team}</Text>
          <Text size="sm" c="dimmed" truncate>{table.league}</Text>
        </Box>
        {own && (
          <Box ta="right" style={{ flexShrink: 0 }}>
            <Group gap={4} justify="flex-end" wrap="nowrap">
              {own.mark === "up" && <IconArrowUpRight size={20} color="var(--mantine-color-teal-6)" />}
              {own.mark === "down" && <IconArrowDownRight size={20} color="var(--mantine-color-red-6)" />}
              <Text fw={900} fz={30} lh={1} className="num">{own.rank}.</Text>
            </Group>
            <Text size="xs" c="dimmed">{t("of %(n)s · %(points)s points", { n: table.rows.length, points: own.points ?? "" })}</Text>
          </Box>
        )}
      </Group>
      <Table.ScrollContainer minWidth={280}>
        <Table verticalSpacing={8} horizontalSpacing="sm" fz="sm" className="league-table">
          <Table.Thead>
            <Table.Tr>
              <Table.Th w={44} ta="center">#</Table.Th>
              <Table.Th>{t("Team")}</Table.Th>
              <Table.Th ta="center" title={t("Matches")}>{t("MP")}</Table.Th>
              <Table.Th ta="center" visibleFrom="sm">{t("W")}</Table.Th>
              <Table.Th ta="center" visibleFrom="sm">{t("D")}</Table.Th>
              <Table.Th ta="center" visibleFrom="sm">{t("L")}</Table.Th>
              <Table.Th ta="center" visibleFrom="sm">{t("Games")}</Table.Th>
              <Table.Th ta="center" visibleFrom="xs">+/-</Table.Th>
              <Table.Th ta="center">{t("Pts")}</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {table.rows.map((r, i) => (
              <Table.Tr key={i} className={[r.own ? "is-own" : "", r.mark ? `is-${r.mark}` : ""].join(" ")}>
                <Table.Td ta="center" fw={800} className="num">{r.rank}</Table.Td>
                <Table.Td fw={r.own ? 800 : 500} style={{ maxWidth: 0, width: "100%" }}>
                  <Group gap={6} wrap="nowrap">
                    <Text inherit truncate style={{ minWidth: 0 }}>{r.team}</Text>
                    {r.own && <Badge size="xs" variant="light" color="brand">{t("us")}</Badge>}
                  </Group>
                </Table.Td>
                <Table.Td ta="center" className="num">{r.matches}</Table.Td>
                <Table.Td ta="center" className="num" visibleFrom="sm">{r.won}</Table.Td>
                <Table.Td ta="center" className="num" visibleFrom="sm">{r.drawn}</Table.Td>
                <Table.Td ta="center" className="num" visibleFrom="sm">{r.lost}</Table.Td>
                <Table.Td ta="center" className="num" visibleFrom="sm">{r.games}</Table.Td>
                <Table.Td ta="center" className="num" visibleFrom="xs" c={r.diff?.startsWith("+") ? "teal" : r.diff?.startsWith("-") ? "red" : "dimmed"}>{r.diff}</Table.Td>
                <Table.Td ta="center" fw={800} className="num">{r.points}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
      <Group justify="space-between" px="md" py="sm" gap="xs">
        <Text size="xs" c="dimmed">
          {table.updated ? t("As of %(when)s", { when: dayjs(table.updated).format("DD.MM. HH:mm") }) : ""}
        </Text>
        {table.url && (
          <Anchor href={table.url} target="_blank" rel="noopener noreferrer" size="xs" c="dimmed">
            <Group gap={4} wrap="nowrap">
              nuLiga <IconExternalLink size={12} />
            </Group>
          </Anchor>
        )}
      </Group>
    </Paper>
  );
}
