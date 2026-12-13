import { usePage } from "@inertiajs/react";
import { useComputedColorScheme } from "@mantine/core";
import { IconTarget } from "@tabler/icons-react";
import { useEffect } from "react";
import type { SharedProps } from "../types";

/** One finished game of a live matchday, from our side. */
export interface Celebration {
  key: string;
  /** true: we won the game (logo, shake, burst); false: the opponent (calm). */
  ours: boolean;
  /** Derby: both teams are ours (club logo on both sides). */
  derby?: boolean;
  /** Our team and the opponent team, with the matchday score after the game. */
  team: string;
  opponentTeam: string;
  own: number;
  opponent: number;
  /** Our player / pair and theirs in this game, with the legs (ours first). */
  ourPlayer: string;
  theirPlayer: string;
  ourLegs: number | null;
  theirLegs: number | null;
}

/** A player, or a doubles pair one name per line ("A / B"). */
function Names({ names, className }: { names: string; className: string }) {
  return (
    <span className={className}>
      {(names || "").split(" / ").map((n, i) => (
        <span key={i} className="boom-name">{n}</span>
      ))}
    </span>
  );
}

const SPARKS = 14;
// ms, keep in step with the CSS in app.css (.boom-overlay, .is-calm): long
// enough that the people in the club house turn round and still see it.
const DURATION = { ours: 12000, theirs: 9000 };

/**
 * A game of a live matchday is decided (live ticker). Ours: the club logo
 * pops in, shakes harder and harder and bursts. Theirs: the same text slides
 * in calmly, without logo or burst. Then "Game shot and the match!" with the
 * game (winner first and highlighted) and the matchday score (the team that
 * won the game highlighted). A tap closes it; reduced motion: no movement.
 */
export function PointCelebration({ item, onDone }: { item: Celebration; onDone: () => void }) {
  const { site } = usePage<SharedProps>().props;
  const scheme = useComputedColorScheme("dark");
  const logo = scheme === "dark" ? site.logo?.dark || site.logo?.light : site.logo?.light || site.logo?.dark;

  useEffect(() => {
    const timer = window.setTimeout(onDone, item.ours ? DURATION.ours : DURATION.theirs);
    return () => window.clearTimeout(timer);
  }, [item.key, item.ours, onDone]);

  // Our side left, theirs right (as everywhere in the ticker); the winner of
  // the game bright, the other dimmed.
  const [left, right] = item.ours ? ["is-winner", "is-loser"] : ["is-loser", "is-winner"];
  const legs = item.ourLegs !== null && item.theirLegs !== null ? `${item.ourLegs}:${item.theirLegs}` : "–:–";

  const text = (
    <div className={item.ours ? "boom-text" : "boom-text calm-text"}>
      {/* The darts call - in every language. */}
      <div className="boom-title">Game shot and the match!</div>
      {/* One block per side: players with their team below (ours with the
          club logo behind); the result and the matchday score in between. */}
      <div className="boom-duel">
        <div className={`boom-side is-ours ${left}`}>
          <span className="boom-mark" aria-hidden>
            {logo ? <img src={logo} alt="" /> : <IconTarget size={64} stroke={1.4} />}
          </span>
          <Names className="boom-players" names={item.ourPlayer} />
          <span className="boom-team">{item.team}</span>
        </div>
        <div className="boom-mid">
          <span className="boom-legs num">{legs}</span>
          <span className="boom-score num">{item.own}:{item.opponent}</span>
        </div>
        <div className={`boom-side is-theirs ${right}${item.derby ? " has-mark" : ""}`}>
          {item.derby && (
            <span className="boom-mark" aria-hidden>
              {logo ? <img src={logo} alt="" /> : <IconTarget size={64} stroke={1.4} />}
            </span>
          )}
          <Names className="boom-players" names={item.theirPlayer} />
          <span className="boom-team">{item.opponentTeam}</span>
        </div>
      </div>
    </div>
  );

  if (!item.ours) {
    return (
      <div className="boom-overlay is-calm" role="status" aria-live="polite" onClick={onDone}>
        {text}
      </div>
    );
  }
  return (
    <div className="boom-overlay" role="status" aria-live="polite" onClick={onDone}>
      <div className="boom-stage">
        <div className="boom-logo">
          {logo ? <img src={logo} alt="" /> : <span className="boom-badge"><IconTarget size={72} stroke={1.6} /></span>}
        </div>
        <div className="boom-flash" />
        {Array.from({ length: SPARKS }, (_, i) => (
          <span key={i} className="boom-spark" style={{ ["--a" as string]: `${(360 / SPARKS) * i}deg`, ["--d" as string]: `${110 + (i % 3) * 35}px` }} />
        ))}
      </div>
      {text}
    </div>
  );
}
