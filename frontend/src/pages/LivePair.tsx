import { Head, usePage } from "@inertiajs/react";
import { Alert, Box, Button, Group, Image, Paper, Stack, Text, useComputedColorScheme } from "@mantine/core";
import { IconBroadcast, IconLogin } from "@tabler/icons-react";
import dayjs from "dayjs";
import { useEffect, useRef, useState, type ReactElement } from "react";
import { KeepAwakeVideo, TvSchemeButton } from "../components/TvScreen";
import { useT } from "../i18n";
import type { SharedProps } from "../types";

interface Props {
  /** The code shown on the screen, e.g. "K7M-4QX". */
  code: string;
  /** QR code (PNG data URI) that leads to the approval page. */
  qr: string;
  approveUrl: string;
  expiresAt: string;
  statusUrl: string;
  loginUrl: string;
  /** Too many screens wait at once: no code right now. */
  busy: boolean;
}

/** Width the page is laid out for; larger screens scale it up. */
const WIDTH = 1280;

/**
 * /live/ without an account: a screen (e.g. the TV in the club house) shows a
 * QR code; a member scans it with the phone and approves the screen. The
 * page asks every few seconds and shows the live view once approved.
 */
export default function LivePair({ code, qr, approveUrl, expiresAt, statusUrl, loginUrl, busy }: Props) {
  const t = useT();
  const { site } = usePage<SharedProps>().props;
  const scheme = useComputedColorScheme("dark");
  const logo = scheme === "dark" ? site.logo?.dark || site.logo?.light : site.logo?.light || site.logo?.dark;

  // Scaled up to the screen's width, down when the height would not hold it
  // (a TV does not scroll). The layout width stays fixed.
  const inner = useRef<HTMLDivElement>(null);
  const [fit, setFit] = useState({ zoom: 1, width: WIDTH });
  useEffect(() => {
    const el = inner.current;
    if (!el) return;
    const measure = () => {
      const wide = Math.min(2.5, Math.max(1, window.innerWidth / WIDTH));
      const width = window.innerWidth / wide;
      const tall = el.offsetHeight ? (window.innerHeight - 2) / el.offsetHeight : wide;
      const zoom = Math.max(0.5, Math.min(wide, tall));
      setFit((f) => (Math.abs(f.zoom - zoom) > 0.005 || Math.abs(f.width - width) > 1 ? { zoom, width } : f));
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    window.addEventListener("resize", measure);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", measure);
    };
  }, []);

  // Approved yet? Expired codes are replaced by a new one (reload).
  useEffect(() => {
    let stop = false;
    const ask = async () => {
      if (stop) return;
      if (expiresAt && dayjs().isAfter(dayjs(expiresAt))) {
        window.location.reload();
        return;
      }
      try {
        const answer = await fetch(statusUrl, { credentials: "same-origin", cache: "no-store" });
        const { state } = (await answer.json()) as { state: string };
        if (state === "approved" || state === "expired") {
          window.location.reload();
          return;
        }
      } catch {
        // Offline for a moment: ask again.
      }
      window.setTimeout(ask, 3000);
    };
    const first = window.setTimeout(ask, busy ? 60000 : 3000);
    return () => {
      stop = true;
      window.clearTimeout(first);
    };
  }, [statusUrl, expiresAt, busy]);

  // A phone that opens the live link without being signed in: scanning its
  // own screen is impossible, so it gets the sign-in instead of the TV page.
  const [phone] = useState(() => typeof window !== "undefined" && window.matchMedia("(max-width: 700px)").matches);
  if (phone)
    return (
      <>
        <Head title={`${t("Live ticker")} · ${site.name}`} />
        <Box className="live-pair-phone" p="lg">
          <Group gap="sm" wrap="nowrap" mb="xl">
            {logo ? <img src={logo} alt="" style={{ width: 44, height: 44, objectFit: "contain" }} /> : <IconBroadcast size={36} stroke={1.5} />}
            <Box style={{ minWidth: 0 }}>
              <Text fw={900} fz={22} lh={1.15}>{site.name}</Text>
              <Text c="dimmed" fw={700} size="sm">{t("Live ticker")}</Text>
            </Box>
          </Group>
          <Paper withBorder radius="lg" p="lg">
            <Text fw={800} fz={20} lh={1.3}>{t("Sign in to see the live ticker.")}</Text>
            <Button component="a" href={loginUrl} size="md" fullWidth mt="lg" leftSection={<IconLogin size={18} />}>
              {t("Sign in")}
            </Button>
            <Text c="dimmed" size="sm" mt="lg">
              {t("For a TV in the club house: open this page there and scan the code it shows with your phone.")}
            </Text>
          </Paper>
          <Group justify="center" mt="lg">
            <TvSchemeButton />
          </Group>
        </Box>
      </>
    );

  return (
    <>
      <Head title={`${t("Live ticker")} · ${site.name}`} />
      <div className="tv live-pair">
        <KeepAwakeVideo />
        <div className="tv-zoom" ref={inner} style={{ zoom: fit.zoom, width: fit.width }}>
          <header className="tv-head">
            <Group gap="md" wrap="nowrap" style={{ minWidth: 0 }}>
              {logo ? <img src={logo} alt="" className="tv-logo" /> : <IconBroadcast size={44} stroke={1.5} />}
              <Box style={{ minWidth: 0 }}>
                <Text fw={900} fz={32} lh={1.1} truncate>{site.name}</Text>
                <Text c="dimmed" fw={700} fz={20} mt={4}>{t("Live ticker")}</Text>
              </Box>
            </Group>
            <Group gap="xs" wrap="nowrap">
            <TvSchemeButton />
            <Button component="a" href={loginUrl} leftSection={<IconLogin size={16} />}>
              {t("Sign in on this device")}
            </Button>
            </Group>
          </header>

          <Paper withBorder radius="lg" p="xl" className="live-pair-card">
            <Text fw={900} fz={46} lh={1.15} ta="center">{t("Live view on this screen")}</Text>
            <Text c="dimmed" fz={22} ta="center" mt={8}>
              {t("The screen only shows the live view - no Elo, no penalties, no account.")}
            </Text>
            {busy ? (
              <Alert color="yellow" variant="light" mt="xl" styles={{ message: { fontSize: 22 } }}>
                {t("Too many screens are waiting right now. Try again in a few minutes.")}
              </Alert>
            ) : (
              <Group gap={48} mt="xl" justify="center" wrap="nowrap" align="center">
                <Image src={qr} alt="" w={420} h={420} radius="md" className="live-pair-qr" />
                <Stack gap="lg" maw={560}>
                  <Step n={1}>{t("Scan the code with your phone.")}</Step>
                  <Step n={2}>{t("Sign in and compare the code.")}</Step>
                  <Step n={3}>{t('Tap "Approve" - the live view starts here.')}</Step>
                  <Box mt="sm">
                    <Text fz={18} fw={800} tt="uppercase" c="dimmed" style={{ letterSpacing: ".08em" }}>{t("Code")}</Text>
                    <Text fw={900} fz={88} lh={1.05} className="num live-pair-code">{code}</Text>
                  </Box>
                  <Text fz={18} c="dimmed" style={{ wordBreak: "break-all" }}>
                    {t("Valid until %(time)s - then a new code appears.", { time: dayjs(expiresAt).format("HH:mm") })}
                    <br />
                    {approveUrl}
                  </Text>
                </Stack>
              </Group>
            )}
          </Paper>
        </div>
      </div>
    </>
  );
}

function Step({ n, children }: { n: number; children: string }) {
  return (
    <Group gap="md" wrap="nowrap" align="center">
      <Text className="live-pair-step" fw={900}>{n}</Text>
      <Text fw={800} fz={28} lh={1.25}>{children}</Text>
    </Group>
  );
}

// Full screen, no app shell (menu, header).
LivePair.layout = (page: ReactElement) => page;
