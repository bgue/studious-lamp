// What the script's `legend` cue shows at a moment of the film (pure): the last legend cue that has started, unless it is `legend off`
// (entries null) or has run out (`legend ... for N`). The HUD layer draws it; it is in the video because the HUD layer is.

import type { Score } from '../score';
import { FADE_S, fadeAlpha } from '../hud/timing';

export interface LegendEntryOut {
  colour: string;
  label: string;
}

export interface LegendNow {
  title: string | null;
  entries: LegendEntryOut[];
  /** 0..1: 1 while a legend without `for` stays; a legend with `for N` fades in and out at its ends. */
  alpha: number;
  /** Index of the cue in the score (for the description). */
  index: number;
}

/** Most entries one legend shows (the rest are cut; `tint by` makes at most 12). */
export const MAX_LEGEND_ENTRIES = 24;

export function legendAt(score: Score, t: number): LegendNow | null {
  let best = -1;
  for (let i = 0; i < score.cues.length; i++) {
    const c = score.cues[i]!;
    if (c.kind !== 'legend' || c.at > t) continue;
    if (best < 0 || c.at >= (score.cues[best] as { at: number }).at) best = i;
  }
  if (best < 0) return null;
  const c = score.cues[best] as Extract<Score['cues'][number], { kind: 'legend' }>;
  if (!c.entries || c.entries.length === 0) return null;
  let alpha: number;
  if (c.dur > 0) {
    if (t > c.at + c.dur) return null;
    alpha = fadeAlpha(t, c.at, c.at + c.dur, FADE_S);
  } else alpha = 1;
  if (!(alpha > 0)) return null;
  return { title: c.title ?? null, entries: c.entries.slice(0, MAX_LEGEND_ENTRIES), alpha, index: best };
}

/** Is a legend on at `t`? (the HUD layer's `active`) */
export const legendOn = (score: Score, t: number): boolean => legendAt(score, t) !== null;
