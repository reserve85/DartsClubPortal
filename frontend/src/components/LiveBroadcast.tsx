import { router } from "@inertiajs/react";
import { Alert, Badge, Button, Group, Loader, Modal, Paper, SegmentedControl, Select, Stack, Text, TextInput } from "@mantine/core";
import { IconAlertTriangle, IconPlayerPlay } from "@tabler/icons-react";
import dayjs from "dayjs";
import { useEffect, useState } from "react";
import { useT } from "../i18n";

export interface BroadcastUrls {
  start: string;
  preview: string;
  matches: string;
}

/** A team match at Darthelfer, running now or still to come today. */
interface Match {
  id: string;
  url: string;
  home: string;
  guest: string;
  live: boolean;
  time: string;
  place: string;
  /** A club from our leagues plays. */
  ours: boolean;
  /** Broadcast already. */
  shown: boolean;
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
  const [matches, setMatches] = useState<Match[] | null>(null);
  const [listError, setListError] = useState("");

  // Today's matches at Darthelfer, for the list (read once per opening).
  useEffect(() => {
    let stop = false;
    fetch(urls.matches, { credentials: "same-origin" })
      .then((r) => r.json())
      .then((data: { ok: boolean; error?: string; matches: Match[] }) => {
        if (stop) return;
        setMatches(data.matches ?? []);
        setListError(data.ok ? "" : data.error ?? "");
      })
      .catch(() => {
        if (!stop) {
          setMatches([]);
          setListError(t("Darthelfer does not answer right now. Try again in a moment."));
        }
      });
    return () => {
      stop = true;
    };
  }, [urls.matches]); // eslint-disable-line react-hooks/exhaustive-deps

  const option = (m: Match) => ({
    value: m.id,
    label: [`${m.home} – ${m.guest}`, m.live ? t("Live") : m.time, m.place].filter(Boolean).join(" · "),
    disabled: m.shown,
  });
  const groups = matches
    ? [
        { group: t("Clubs from our leagues"), items: matches.filter((m) => m.ours).map(option) },
        { group: t("Other matches"), items: matches.filter((m) => !m.ours).map(option) },
      ].filter((g) => g.items.length > 0)
    : [];
  const picked = matches?.find((m) => m.url === url.trim())?.id ?? null;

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
      <Select
        label={t("Running and today's matches")}
        placeholder={matches === null ? t("Loading matches from Darthelfer ...") : matches.length ? t("Search team or place") : t("No team match at Darthelfer today.")}
        data={groups}
        value={picked}
        onChange={(id) => setUrl(matches?.find((m) => m.id === id)?.url ?? "")}
        searchable
        clearable
        nothingFoundMessage={t("No match found")}
        disabled={!matches?.length}
        rightSection={matches === null ? <Loader size="xs" /> : undefined}
        maxDropdownHeight={360}
        comboboxProps={{ withinPortal: true }}
        error={listError || undefined}
        renderOption={({ option: o }) => {
          const m = matches?.find((x) => x.id === o.value);
          if (!m) return o.label;
          return (
            <Group gap={8} wrap="nowrap" style={{ width: "100%" }}>
              {m.live ? <Badge color="red" variant="filled" size="sm">{t("Live")}</Badge> : <Badge color="gray" variant="light" size="sm">{m.time || "–"}</Badge>}
              <div style={{ minWidth: 0, flex: 1 }}>
                <Text size="sm" fw={700} lh={1.25}>{m.home} – {m.guest}</Text>
                <Text size="xs" c="dimmed">{[m.place, m.shown ? t("broadcast already") : ""].filter(Boolean).join(" · ")}</Text>
              </div>
            </Group>
          );
        }}
      />
      <TextInput
        label={t("or the Darthelfer link")}
        placeholder="https://darthelfer.de/public/tournament/..."
        value={url}
        onChange={(e) => setUrl(e.currentTarget.value)}
        rightSection={loading ? <Loader size="xs" /> : null}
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
