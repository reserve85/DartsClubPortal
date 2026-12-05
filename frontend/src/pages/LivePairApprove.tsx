import { Head, Link, router } from "@inertiajs/react";
import { Alert, Button, Group, List, Paper, Stack, Text, TextInput } from "@mantine/core";
import { IconAlertTriangle, IconCheck, IconDeviceTv } from "@tabler/icons-react";
import { useState } from "react";
import { PageHeader } from "../components/ui";
import { useT } from "../i18n";

interface Props {
  /** The code from the QR code, e.g. "K7M-4QX". */
  code: string;
  /** The screen still waits with this code. */
  valid: boolean;
  postUrl: string;
  screensUrl: string;
  days: number;
}

/** The page the QR code on a screen leads to: compare the code, name the screen, approve. */
export default function LivePairApprove({ code, valid, postUrl, screensUrl, days }: Props) {
  const t = useT();
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <>
      <Head title={t("Approve live screen")} />
      <PageHeader
        title={t("Approve live screen")}
        subtitle={t("The screen shows the live view without an account.")}
        left={<IconDeviceTv size={40} stroke={1.5} />}
      />
      {!valid ? (
        <Stack gap="md">
          <Alert color="red" variant="light" icon={<IconAlertTriangle />}>
            {t("The code has expired or was used already. Scan the new code on the screen.")}
          </Alert>
          <Group>
            <Button component={Link} href={screensUrl} variant="default">{t("Live screens")}</Button>
          </Group>
        </Stack>
      ) : (
        <Paper withBorder radius="lg" p="lg" maw={560}>
          <Stack gap="md">
            <div>
              <Text size="sm" fw={800} tt="uppercase" c="dimmed" style={{ letterSpacing: ".08em" }}>{t("Code on the screen")}</Text>
              <Text fw={900} fz={44} lh={1.1} className="num">{code}</Text>
              <Text size="sm" c="dimmed">{t("Does the screen show the same code? Only then approve.")}</Text>
            </div>
            <TextInput
              label={t("Name of the screen")}
              placeholder={t("e.g. club house")}
              value={name}
              maxLength={80}
              onChange={(e) => setName(e.currentTarget.value)}
            />
            <List size="sm" c="dimmed" spacing={4}>
              <List.Item>{t("The screen shows only the live view: no Elo, no penalties, no account.")}</List.Item>
              <List.Item>{t("The approval lasts %(n)s days from the last use. Every member can sign the screen out under Live screens.", { n: days })}</List.Item>
            </List>
            <Group>
              <Button
                leftSection={<IconCheck size={18} />}
                loading={busy}
                onClick={() => {
                  setBusy(true);
                  router.post(postUrl, { name }, { onFinish: () => setBusy(false) });
                }}
              >
                {t("Approve")}
              </Button>
              <Button component={Link} href={screensUrl} variant="default">{t("Cancel")}</Button>
            </Group>
          </Stack>
        </Paper>
      )}
    </>
  );
}
