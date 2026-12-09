import { Button, useComputedColorScheme, useMantineColorScheme } from "@mantine/core";
import { IconMoon, IconSun } from "@tabler/icons-react";
import keepAwakeVideo from "../assets/keepawake.mp4?no-inline";
import { useT } from "../i18n";

/** TV browsers without a wake lock (LG webOS and the like). */
function needsVideo(): boolean {
  const ua = navigator.userAgent;
  const nav = navigator as Navigator & { wakeLock?: unknown };
  return /web0s|webos|netcast|smart-?tv|tizen|hbbtv/i.test(ua) || !nav.wakeLock;
}

/**
 * Keeps a TV's screensaver away: LG webOS does not start it while a video
 * plays full screen (fixed at 0,0, the size of the screen, no opacity,
 * border or transform). A silent black video loops behind the page.
 */
export function KeepAwakeVideo() {
  if (!needsVideo()) return null;
  return <video className="tv-keepawake" src={keepAwakeVideo} autoPlay muted loop playsInline disablePictureInPicture aria-hidden="true" tabIndex={-1} />;
}

/** Light / dark for the screen; a screen without an account keeps it in a cookie. */
export function TvSchemeButton() {
  const t = useT();
  const { setColorScheme } = useMantineColorScheme();
  const dark = useComputedColorScheme("dark") === "dark";
  const next = dark ? "light" : "dark";
  return (
    <Button
      variant="default"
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
