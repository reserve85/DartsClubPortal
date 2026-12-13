import { router, usePage } from "@inertiajs/react";
import { Alert, Badge, Button, Checkbox, Group, Loader, Modal, Paper, SegmentedControl, Select, Stack, Text, TextInput, UnstyledButton } from "@mantine/core";
import { useMediaQuery } from "@mantine/hooks";
import { IconAlertTriangle, IconCheck, IconPlayerPlay, IconSearch } from "@tabler/icons-react";
import dayjs from "dayjs";
import { useEffect, useState } from "react";
import { useT } from "../i18n";
import { TeamLogo, type Logo } from "./TeamLogo";
import type { SharedProps } from "../types";

export interface BroadcastUrls {
  start: string;
  preview: string;
  matches: string;
  /** Portal admins: the chosen club logo can stay with the team. */
  canRemember?: boolean;
}

interface SideInfo {
  own: boolean;
  club: number | null;
  logo: Logo | null;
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
  sides?: { home: SideInfo; guest: SideInfo };
  clubs?: { id: number; name: string; logo: Logo }[];
}

/** Matches listed before a search or "show all" (per group). */
const LIST_SHORT = 6;

/** One match of today to tap: live or its time, the teams (wrapped), the place. */
function MatchCard({ m, picked, onPick }: { m: Match; picked: boolean; onPick: () => void }) {
  const t = useT();
  return (
    <UnstyledButton
      onClick={onPick}
      disabled={m.shown && !picked}
      className={picked ? "match-pick is-picked" : "match-pick"}
      aria-pressed={picked}
    >
      <Group gap={10} wrap="nowrap" align="flex-start">
        {m.live ? <Badge color="red" variant="filled" size="sm" mt={2} w={56} style={{ flexShrink: 0 }}>{t("Live")}</Badge> : <Badge color="gray" variant="light" size="sm" mt={2} w={56} style={{ flexShrink: 0 }}>{m.time || "–"}</Badge>}
        <div style={{ minWidth: 0, flex: 1 }}>
          <Text size="sm" fw={700} lh={1.3}>{m.home} – {m.guest}</Text>
          <Text size="xs" c="dimmed">{[m.place, m.shown ? t("broadcast already") : ""].filter(Boolean).join(" · ")}</Text>
        </div>
        {picked && <IconCheck size={18} color="var(--mantine-color-blue-5)" style={{ flexShrink: 0, marginTop: 2 }} />}
      </Group>
    </UnstyledButton>
  );
}

/** "Start live broadcast": paste a Darthelfer link, check the preview, start. */
export function StartBroadcastButton({ urls }: { urls: BroadcastUrls }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  // Phone: the whole screen, so the list of matches has room.
  const phone = useMediaQuery("(max-width: 36em)");
  return (
    <>
      <Button variant="filled" leftSection={<IconPlayerPlay size={16} />} onClick={() => setOpen(true)}>
        {t("Start live broadcast")}
      </Button>
      <Modal opened={open} onClose={() => setOpen(false)} title={t("Start live broadcast")} size="lg" centered fullScreen={!!phone}>
        {open && <StartBroadcast urls={urls} onDone={() => setOpen(false)} />}
      </Modal>
    </>
  );
}

function StartBroadcast({ urls, onDone }: { urls: BroadcastUrls; onDone: () => void }) {
  const t = useT();
  const { site } = usePage<SharedProps>().props;
  const [url, setUrl] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [loading, setLoading] = useState(false);
  const [side, setSide] = useState("");
  const [busy, setBusy] = useState(false);
  const [choice, setChoice] = useState<{ home: string; guest: string }>({ home: "", guest: "" });
  const [remember, setRemember] = useState(false);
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

  // The matches as a list to tap (no dropdown: on a phone a searchable
  // dropdown brings up the keyboard and jumps around). A search field only
  // for a long list, and never focused on its own.
  const [query, setQuery] = useState("");
  // Phone: no search in the logo choice either (it would bring up the keyboard).
  const phone = useMediaQuery("(max-width: 36em)");
  const [all, setAll] = useState(false);
  const picked = matches?.find((m) => m.url === url.trim()) ?? null;
  const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const found = (matches ?? []).filter((m) => {
    const text = `${m.home} ${m.guest} ${m.place}`.toLowerCase();
    return words.every((w) => text.includes(w));
  });
  const groups = [
    { label: t("Clubs from our leagues"), items: found.filter((m) => m.ours) },
    { label: t("Other matches"), items: found.filter((m) => !m.ours) },
  ].filter((g) => g.items.length > 0);
  const capped = !all && !words.length;

  // The preview follows the link (asked once the typing stops).
  useEffect(() => {
    setPreview(null);
    setSide("");
    setChoice({ home: "", guest: "" });
    setRemember(false);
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
      <div>
        <Text size="sm" fw={600} mb={6}>
          {t("Running and today's matches")}
        </Text>
        {matches === null ? (
          <Group gap="xs" c="dimmed">
            <Loader size="xs" />
            <Text size="sm" c="dimmed">{t("Loading matches from Darthelfer ...")}</Text>
          </Group>
        ) : picked ? (
          // Picked: only this match, the preview right below it.
          <Stack gap={6}>
            <MatchCard m={picked} picked onPick={() => undefined} />
            <Group gap="sm">
              <Button color="gray" size="xs" onClick={() => setUrl("")}>
                {t("Choose another match")}
              </Button>
              {loading && <Loader size="xs" />}
            </Group>
          </Stack>
        ) : !matches.length ? (
          <Text size="sm" c="dimmed">{listError || t("No team match at Darthelfer today.")}</Text>
        ) : (
          <Stack gap="sm">
            {matches.length > LIST_SHORT && (
              <TextInput
                type="search"
                enterKeyHint="search"
                placeholder={t("Search team or place")}
                leftSection={<IconSearch size={16} />}
                value={query}
                onChange={(e) => setQuery(e.currentTarget.value)}
              />
            )}
            {groups.length === 0 && <Text size="sm" c="dimmed">{t("No match found")}</Text>}
            {groups.map((g) => {
              const items = capped ? g.items.slice(0, LIST_SHORT) : g.items;
              return (
                <div key={g.label}>
                  <Text size="xs" fw={800} tt="uppercase" c="dimmed" mb={6} style={{ letterSpacing: ".06em" }}>
                    {g.label}
                  </Text>
                  <Stack gap={6}>
                    {items.map((m) => (
                      <MatchCard key={m.id} m={m} picked={false} onPick={() => setUrl(m.url)} />
                    ))}
                  </Stack>
                  {items.length < g.items.length && (
                    <Button variant="subtle" color="gray" size="xs" mt={4} onClick={() => setAll(true)}>
                      {t("Show all (%(n)s)", { n: g.items.length })}
                    </Button>
                  )}
                </div>
              );
            })}
          </Stack>
        )}
      </div>
      {!picked && <TextInput
        label={t("or the Darthelfer link")}
        placeholder="https://darthelfer.de/public/tournament/..."
        value={url}
        onChange={(e) => setUrl(e.currentTarget.value)}
        rightSection={loading ? <Loader size="xs" /> : null}
      />}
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
            // Phone: one option per line, long club names stay readable.
            orientation={phone ? "vertical" : "horizontal"}
            radius={phone ? "md" : undefined}
            value={side}
            onChange={setSide}
            data={[
              { value: "", label: t("Neither (neutral)") },
              { value: "home", label: preview.home ?? "" },
              { value: "guest", label: preview.guest ?? "" },
            ]}
            styles={{ label: { whiteSpace: "normal", lineHeight: 1.2 } }}
          />
          <Text size="sm" fw={600} mt="md" mb={6}>
            {t("Club logos")}
          </Text>
          <Stack gap={8}>
            {(["home", "guest"] as const).map((key) => {
              const info = preview.sides?.[key];
              const team = key === "home" ? preview.home : preview.guest;
              const clubs = preview.clubs ?? [];
              const picked = choice[key];
              // What the ticker will show for this side.
              // Automatic: the side chosen as ours shows our logo.
              const ours = info?.own || side === key;
              const ownLogo = site.logo?.light || site.logo?.dark ? (site.logo as Logo) : null;
              const autoLogo = ours && ownLogo ? ownLogo : info?.logo ?? null;
              const logo = picked === "none" ? null : picked ? clubs.find((c) => String(c.id) === picked)?.logo ?? null : autoLogo;
              const auto = ours && ownLogo ? t("automatic: our logo") : info?.logo ? t("automatic: %(club)s", { club: clubs.find((c) => c.id === info.club)?.name ?? "" }) : t("automatic: none found");
              return (
                // Phone: team name beside the logo, the choice below at full width.
                <Group key={key} gap="sm" wrap={phone ? "wrap" : "nowrap"}>
                  {(logo || !phone) && (
                    <span style={{ width: 32, display: "inline-flex", justifyContent: "center" }}>
                      {logo ? <TeamLogo logo={logo} size={32} /> : null}
                    </span>
                  )}
                  <Text size="sm" fw={600} style={{ flex: phone ? "1 1 0" : "1 1 40%", minWidth: 0 }} lineClamp={2}>{team}</Text>
                  <Select
                    size="xs"
                    style={phone ? { flex: "1 1 100%" } : { flex: "1 1 55%" }}
                    value={picked}
                    onChange={(v) => setChoice((c) => ({ ...c, [key]: v ?? "" }))}
                    allowDeselect={false}
                    searchable={!phone}
                    data={[
                      { value: "", label: auto },
                      { value: "none", label: t("without logo") },
                      ...clubs.map((c) => ({ value: String(c.id), label: c.name })),
                    ]}
                    // Start-aligned: centred, the list slid off the right edge on a phone.
                    comboboxProps={{ withinPortal: true, position: "bottom-start" }}
                  />
                </Group>
              );
            })}
          </Stack>
          {urls.canRemember && (/^\d+$/.test(choice.home) || /^\d+$/.test(choice.guest)) && (
            <Checkbox mt="sm" size="xs" checked={remember} onChange={(e) => setRemember(e.currentTarget.checked)} label={t("Keep this club for the team (also for the ticker later)")} />
          )}
        </Paper>
      )}
      <Group justify="flex-end">
        <Button color="gray" onClick={onDone}>{t("Cancel")}</Button>
        <Button
          leftSection={<IconPlayerPlay size={16} />}
          disabled={!ok}
          loading={busy}
          onClick={() => {
            setBusy(true);
            router.post(
              urls.start,
              { url: url.trim(), side, home_logo: choice.home, guest_logo: choice.guest, remember: remember ? "1" : "" },
              { onFinish: () => { setBusy(false); onDone(); } },
            );
          }}
        >
          {t("Start broadcast")}
        </Button>
      </Group>
    </Stack>
  );
}
