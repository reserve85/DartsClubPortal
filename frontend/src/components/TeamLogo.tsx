import { useComputedColorScheme } from "@mantine/core";

/** A club logo: for light mode, and (optional) a variant for dark mode. */
export interface Logo {
  light: string;
  dark: string;
}

/**
 * The logo next to a team name. Without a variant for the current colour
 * scheme the other one sits on a small plate, so a dark logo never
 * disappears on the dark background (and a light one on the light).
 * Size: ``size`` px, else the CSS of ``className`` (default 24 px).
 */
export function TeamLogo({ logo, size, className = "" }: { logo?: Logo | null; size?: number; className?: string }) {
  const scheme = useComputedColorScheme("dark");
  if (!logo || (!logo.light && !logo.dark)) return null;
  const dark = scheme === "dark";
  const fits = dark ? logo.dark : logo.light;
  const src = fits || logo.light || logo.dark;
  const plate = fits ? "" : dark ? " is-plate-light" : " is-plate-dark";
  return (
    <span className={`team-logo${plate} ${className}`.trim()} style={size ? { width: size, height: size } : undefined}>
      <img src={src} alt="" loading="lazy" />
    </span>
  );
}
