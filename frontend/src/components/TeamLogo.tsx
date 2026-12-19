import { usePage } from "@inertiajs/react";
import { useComputedColorScheme } from "@mantine/core";
import { IconTarget } from "@tabler/icons-react";
import type { SharedProps } from "../types";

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

/** A team as shown next to its players: name, logo, our club or not. */
export interface TeamSide {
  name: string;
  logo?: Logo | null;
  /** Our club's team (without a logo: the club badge). */
  own?: boolean;
  /** Also show the short tag beside the logo (a derby: both logos alike). */
  tagged?: boolean;
}

/**
 * Short tag of a team name: initials, an abbreviation kept ("SV", "DC"), the
 * team number kept ("OW II"). Years, "e.V." and "(Pokal)" are left out.
 */
export function teamTag(name: string): string {
  const words = name
    .replace(/\be\.\s?V\.?/gi, " ")
    .replace(/\([^)]*\)/g, " ")
    .split(/[\s\-/]+/)
    .filter(Boolean);
  const last = words.length > 1 && /^(I{1,3}|IV|V|VI{1,3}|[1-9])$/.test(words[words.length - 1]) ? words.pop() : "";
  const letters = words
    .filter((w) => !/^\d+\.?$/.test(w))
    .map((w) => (/^[A-ZÄÖÜ]{2,3}$/.test(w) ? w : w.charAt(0).toUpperCase()))
    .join("")
    .slice(0, 3);
  return [letters, last].filter(Boolean).join(" ");
}

/**
 * The mark before a player's name: whose team they play for. The team's
 * logo; without one our club badge, else the team's short tag.
 */
export function TeamMark({ team, className = "" }: { team: TeamSide; className?: string }) {
  const hasLogo = !!team.logo && (!!team.logo.light || !!team.logo.dark);
  const tag = teamTag(team.name);
  return (
    <span className={`team-mark ${className}`.trim()} title={team.name}>
      {hasLogo ? (
        <TeamLogo logo={team.logo} className="team-mark-logo" />
      ) : team.own ? (
        <span className="club-mark team-mark-own" aria-hidden><IconTarget size={11} stroke={2.2} /></span>
      ) : null}
      {(!hasLogo && !team.own) || team.tagged ? <span className="team-mark-tag">{tag || "?"}</span> : null}
    </span>
  );
}

/** Our club's small logo before our player on a board (else a club badge). */
export function ClubMark() {
  const { site } = usePage<SharedProps>().props;
  const scheme = useComputedColorScheme("dark");
  const logo = scheme === "dark" ? site.logo?.dark || site.logo?.light : site.logo?.light || site.logo?.dark;
  return (
    <span className="club-mark" title={site.name}>
      {logo ? <img src={logo} alt={site.name} /> : <IconTarget size={11} stroke={2.2} />}
    </span>
  );
}
