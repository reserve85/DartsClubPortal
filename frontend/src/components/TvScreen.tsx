import { Button, useComputedColorScheme, useMantineColorScheme } from "@mantine/core";
import { IconMoon, IconSun } from "@tabler/icons-react";
import { useEffect, useRef, useState } from "react";
import keepAwakeVideo from "../assets/keepawake.mp4?no-inline";
import { useT } from "../i18n";

/** TV browsers without a wake lock (LG webOS and the like). */
function needsVideo(): boolean {
  const ua = navigator.userAgent;
  const nav = navigator as Navigator & { wakeLock?: unknown };
  return /web0s|webos|netcast|smart-?tv|tizen|hbbtv/i.test(ua) || !nav.wakeLock;
}

/** How often the video starts over as a new player (webOS: a starting player ends the screensaver). */
const RESTART_MS = 60_000;

/**
 * Keeps a TV's screensaver away: LG webOS does not start it while a video
 * plays full screen (fixed at 0,0, the size of the screen, no opacity,
 * border or transform). A silent black video with a (silent) sound track
 * loops behind the page. Newer webOS browsers start the screensaver even
 * so, but a video that starts playing ends it: so the video is replaced by
 * a new one every minute, and started again whenever it stops.
 */
export function KeepAwakeVideo() {
  const [active] = useState(needsVideo);
  const [round, setRound] = useState(0);
  const video = useRef<HTMLVideoElement>(null);

  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => setRound((r) => r + 1), RESTART_MS);
    return () => window.clearInterval(timer);
  }, [active]);

  useEffect(() => {
    const el = video.current;
    if (!el) return;
    const play = () => {
      if (el.paused) el.play().catch(() => undefined);
    };
    play();
    const events = ["pause", "stalled", "canplay"] as const;
    events.forEach((e) => el.addEventListener(e, play));
    document.addEventListener("visibilitychange", play);
    return () => {
      events.forEach((e) => el.removeEventListener(e, play));
      document.removeEventListener("visibilitychange", play);
      // Free the player at once, so that the next round starts a new one.
      el.pause();
      el.removeAttribute("src");
      el.load();
    };
  }, [active, round]);

  const [debug] = useState(() => new URLSearchParams(window.location.search).has("tvdebug"));
  const player = (
    <video
      key={round}
      ref={video}
      className="tv-keepawake"
      src={keepAwakeVideo}
      autoPlay
      muted
      loop
      playsInline
      disablePictureInPicture
      aria-hidden="true"
      tabIndex={-1}
    />
  );
  return (
    <>
      {active && player}
      {debug && <KeepAwakeDebug active={active} round={round} video={video} />}
    </>
  );
}

/** ?tvdebug=1: shows on the TV whether the keep-awake video is there and playing. */
function KeepAwakeDebug({ active, round, video }: { active: boolean; round: number; video: React.RefObject<HTMLVideoElement | null> }) {
  const [, tick] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => tick((n) => n + 1), 1000);
    return () => window.clearInterval(timer);
  }, []);
  const el = video.current;
  const nav = navigator as Navigator & { wakeLock?: unknown };
  const lines = [
    `video: ${active ? "on" : "off (wake lock used)"}`,
    el ? `state: ${el.paused ? "paused" : "playing"}, time ${el.currentTime.toFixed(1)} s, ready ${el.readyState}${el.error ? `, error ${el.error.code}` : ""}` : "state: -",
    `restarts: ${round}`,
    `wake lock api: ${nav.wakeLock ? "yes" : "no"}, visible: ${document.visibilityState}`,
    navigator.userAgent,
  ];
  return <pre className="tv-keepawake-debug">{lines.join("\n")}</pre>;
}

/** Light / dark for the screen; a screen without an account keeps it in a cookie. */
export function TvSchemeButton() {
  const t = useT();
  const { setColorScheme } = useMantineColorScheme();
  const dark = useComputedColorScheme("dark") === "dark";
  const next = dark ? "light" : "dark";
  return (
    <Button
      color="gray"
      leftSection={dark ? <IconSun size={16} /> : <IconMoon size={16} />}
      onClick={() => {
        setColorScheme(next);
        document.cookie = `dpm_theme=${next}; path=/; max-age=31536000; samesite=lax`;
      }}
    >
      {dark ? t("Light") : t("Dark")}
    </Button>
  );
}

/** The TV pages (pairing code, TV view) start dark unless a scheme was chosen. */
export function isTvPage(component: string, props: Record<string, unknown>): boolean {
  return component === "LivePair" || (component === "LiveTicker" && props.tv === true);
}
