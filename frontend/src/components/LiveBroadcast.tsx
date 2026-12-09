import { router } from "@inertiajs/react";
import { Alert, Badge, Button, Group, Loader, Modal, Paper, SegmentedControl, Stack, Text, TextInput } from "@mantine/core";
import { IconAlertTriangle, IconPlayerPlay } from "@tabler/icons-react";
import dayjs from "dayjs";
import { useEffect, useState } from "react";
import { useT } from "../i18n";

export interface BroadcastUrls {
  start: string;
  preview: string;
}

interface Preview {
  ok: boolean;
  error?: string;
  home?: string;
  guest?: string;
  live?: boolean;
  finished?: boolean;
  date?: string;
}

/** "Start live broadcast": paste a Darthelfer link, check the preview, start. */
export function StartBroadcastButton({ urls }: { urls: BroadcastUrls }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button variant="filled" leftSection={<IconPlayerPlay size={16} />} onClick={() => setOpen(true)}>
        {t("Start live broadcast")}
      </Button>
      <Modal opened={open} onClose={() => setOpen(false)} title={t("Start live broadcast")} size="lg" centered>
        {open && <StartBroadcast urls={urls} onDone={() => setOpen(false)} />}
      </Modal>
    </>
  );
}

function StartBroadcast({ urls, onDone }: { urls: BroadcastUrls; onDone: () => void }) {
  const t = useT();
  const [url, setUrl] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [loading, setLoading] = useState(false);
  const [side, setSide] = useState("");
  const [busy, setBusy] = useState(false);

  // The preview follows the link (asked once the typing stops).
  useEffect(() => {
    setPreview(null);
    setSide("");
    const link = url.trim();
    if (!link) return;
    let stop = false;
    const timer = window.setTimeout(async () => {
      setLoading(true);
      try {
        const answer = await fetch(`${urls.preview}?url=${encodeURIComponent(link)}`, { credentials: "same-origin" });
        const data = (await answer.json()) as Preview;
        if (!stop) setPreview(data);
      } catch {
        if (!stop) setPreview({ ok: false, error: t("Darthelfer does not answer right now. Try again in a moment.") });
      } finally {
        if (!stop) setLoading(false);
      }
    }, 400);
    return () => {
      stop = true;
      window.clearTimeout(timer);
    };
  }, [url, urls.preview]); // eslint-disable-line react-hooks/exhaustive-deps

  const ok = !!preview?.ok;
  return (
    <Stack gap="md">
      <Text size="sm" c="dimmed">
        {t("Shows a Darthelfer match in the live ticker and on all live screens - e.g. a cup match or a match of another club. It ends when stopped, an hour after the match or at midnight.")}
      </Text>
      <TextInput
        label={t("Darthelfer link")}
        placeholder="https://darthelfer.de/public/tournament/..."
        value={url}
        onChange={(e) => setUrl(e.currentTarget.value)}
        rightSection={loading ? <Loader size="xs" /> : null}
        data-autofocus
      />
      {preview && !preview.ok && (
        <Alert color="red" variant="light" icon={<IconAlertTriangle />}>
          {preview.error}
        </Alert>
      )}
      {ok && preview && (
        <Paper withBorder radius="md" p="md">
          <Group gap={6} mb={6}>
            {preview.live ? (
              <Badge color="red" variant="filled">{t("Live")}</Badge>
            ) : preview.finished ? (
              <Badge color="gray" variant="filled">{t("Final score")}</Badge>
            ) : (
              <Badge color="gray" variant="light">{t("not started")}</Badge>
            )}
            {preview.date && <Badge color="gray" variant="light">{dayjs(preview.date).format("dd, DD.MM.YYYY")}</Badge>}
          </Group>
          <Text fw={800}>
            {preview.home} – {preview.guest}
          </Text>
          <Text size="sm" fw={600} mt="md" mb={6}>
            {t("Which side are we?")}
          </Text>
          <SegmentedControl
            fullWidth
            value={side}
            onChange={setSide}
            data={[
              { value: "", label: t("Neither (neutral)") },
              { value: "home", label: preview.home ?? "" },
              { value: "guest", label: preview.guest ?? "" },
            ]}
            styles={{ label: { whiteSpace: "normal", lineHeight: 1.2 } }}
          />
        </Paper>
      )}
      <Group justify="flex-end">
        <Button variant="default" onClick={onDone}>{t("Cancel")}</Button>
        <Button
          leftSection={<IconPlayerPlay size={16} />}
          disabled={!ok}
          loading={busy}
          onClick={() => {
            setBusy(true);
            router.post(urls.start, { url: url.trim(), side }, { onFinish: () => { setBusy(false); onDone(); } });
          }}
        >
          {t("Start broadcast")}
        </Button>
      </Group>
    </Stack>
  );
}
