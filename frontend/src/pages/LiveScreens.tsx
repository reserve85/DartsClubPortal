import { Head, Link, router } from "@inertiajs/react";
import { Badge, Button, Group, Paper, Stack, Text } from "@mantine/core";
import { IconBroadcast, IconDeviceTv, IconLogout } from "@tabler/icons-react";
import dayjs from "dayjs";
import { EmptyState, PageHeader, Section } from "../components/ui";
import { useT } from "../i18n";

interface Screen {
  id: number;
  name: string;
  approvedBy: string;
  createdAt: string;
  lastSeenAt: string;
  /** The screen collected its pass. */
  connected: boolean;
  revokeUrl: string;
}

interface Props {
  screens: Screen[];
  liveUrl: string;
  days: number;
}

/** Screens that show the live view without an account; every member may sign one out. */
export default function LiveScreens({ screens, liveUrl, days }: Props) {
  const t = useT();
  const when = (iso: string) => dayjs(iso).format("DD.MM.YYYY HH:mm");
  return (
    <>
      <Head title={t("Live screens")} />
      <PageHeader
        title={t("Live screens")}
        subtitle={t("Screens that show the live view without an account.")}
        left={<IconDeviceTv size={40} stroke={1.5} />}
        actions={
          <Button component={Link} href="/live/" variant="default" leftSection={<IconBroadcast size={16} />}>
            {t("Live ticker")}
          </Button>
        }
      />
      <Paper withBorder radius="md" p="md" mb="md">
        <Text fw={700}>{t("Add a screen")}</Text>
        <Text size="sm" c="dimmed" mt={4}>
          {t("Open %(url)s on the screen (e.g. the TV in the club house) and scan the code with your phone.", { url: liveUrl })}
        </Text>
        <Text size="sm" c="dimmed" mt={4}>
          {t("The screen shows only the live view: no Elo, no penalties, no account. An approval lasts %(n)s days from the last use.", { n: days })}
        </Text>
      </Paper>
      <Section title={t("Approved screens")}>
        {screens.length === 0 ? (
          <EmptyState>{t("No live screen yet.")}</EmptyState>
        ) : (
          <Stack gap="xs">
            {screens.map((s) => (
              <Paper key={s.id} withBorder p="sm" radius="md">
                <Group justify="space-between" wrap="nowrap" gap="sm">
                  <div style={{ minWidth: 0 }}>
                    <Group gap={6} wrap="wrap">
                      <Text fw={800} style={{ overflowWrap: "anywhere" }}>{s.name}</Text>
                      {!s.connected && <Badge size="sm" color="yellow" variant="light">{t("waiting for the screen")}</Badge>}
                    </Group>
                    <Text size="sm" c="dimmed">
                      {t("approved by %(name)s on %(date)s", { name: s.approvedBy || "–", date: when(s.createdAt) })}
                      {s.lastSeenAt ? ` · ${t("last active %(date)s", { date: when(s.lastSeenAt) })}` : ""}
                    </Text>
                  </div>
                  <Button
                    color="red"
                    variant="light"
                    size="compact-sm"
                    leftSection={<IconLogout size={14} />}
                    style={{ flexShrink: 0 }}
                    onClick={() => {
                      if (window.confirm(t("Sign this screen out? It shows the code again."))) router.post(s.revokeUrl);
                    }}
                  >
                    {t("Sign out")}
                  </Button>
                </Group>
              </Paper>
            ))}
          </Stack>
        )}
      </Section>
    </>
  );
}
