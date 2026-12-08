// The two look controls of the 4D film that can change while it plays: how grey the inactive work is drawn, and what the temporary
// works (scaffold, falsework, formwork) look like. Pure: the style fields, their defaults and limits, and the set of inactive
// elements at a moment. The runner (runner.ts) applies them to the viewer sink and to the temporary works layer.

import type { FourDStyle } from '../../schedule/types';
import { S_ACTIVE, S_AHEAD, S_BEHIND, S_COMPLETE, S_EXISTING, S_FUTURE } from './timeline';

export type TempMode = 'off' | 'on' | 'alpha';

export interface FilmLook {
  /** 0..100: percent of the colour taken out of inactive work. */
  inactive: number;
  temp: TempMode;
  /** 0..100: opacity of the temporary works in `alpha` mode. */
  tempOpacity: number;
}

export const DEFAULT_TEMP_OPACITY = 40;
export const TEMP_MODES: readonly TempMode[] = ['off', 'on', 'alpha'];

const clampPct = (v: number): number => (Number.isFinite(v) ? Math.min(100, Math.max(0, Math.round(v))) : 0);

/** The look a film starts with: the style fields (absent: no desaturation, temporary works on, 40 percent when see-through). */
export function filmLookOf(style: Pick<FourDStyle, 'desaturateInactive' | 'temporaryWorks' | 'temporaryWorksOpacity'>): FilmLook {
  return {
    inactive: clampPct(style.desaturateInactive ?? 0),
    temp: style.temporaryWorks && TEMP_MODES.includes(style.temporaryWorks) ? style.temporaryWorks : 'on',
    tempOpacity: style.temporaryWorksOpacity === undefined ? DEFAULT_TEMP_OPACITY : clampPct(style.temporaryWorksOpacity),
  };
}

export const clampPercent = clampPct;

/** The colour level (1 = own colour, 0 = grey) of inactive work at `percent` desaturation. */
export const inactiveLevel = (percent: number): number => 1 - clampPct(percent) / 100;

/**
 * Inactive work: elements that are built (complete, ahead), existing, or not yet active but shown (a ghost view), while some other
 * work is active. With nothing active there is nothing to set the built work against, so nothing is inactive then.
 */
export function isInactiveState(code: number, anyActive: boolean): boolean {
  if (!anyActive) return false;
  return code === S_COMPLETE || code === S_AHEAD || code === S_EXISTING || code === S_FUTURE;
}

/** Which elements are inactive for the state codes of the evaluator: a 0/1 flag per element and the number of active elements. */
export function inactiveSet(codes: ArrayLike<number>, n: number): { flags: Uint8Array; active: number; inactive: number } {
  let active = 0;
  for (let e = 0; e < n; e++) {
    const c = codes[e]!;
    if (c === S_ACTIVE || c === S_BEHIND) active++;
  }
  const flags = new Uint8Array(n);
  let inactive = 0;
  for (let e = 0; e < n; e++) if (isInactiveState(codes[e]!, active > 0)) { flags[e] = 1; inactive++; }
  return { flags, active, inactive };
}
