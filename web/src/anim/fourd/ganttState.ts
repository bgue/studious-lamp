// What the film's Gantt shows at a moment (pure): the style of the plan (`gantt`, or the old `strip` switch) is the start; the script's
// `gantt expand | collapse | strip | off` cues change it from their moment on. Expanding or collapsing the panel is drawn as a short glide,
// so `open` runs 0..1 while it moves. The HUD (src/anim/hud/fourd.ts) draws the panel with it, in the screen and in the video alike.

import type { Score } from '../score';
import { ganttMode } from './legend';
import type { GanttMode } from './legend';
import type { FourDPlan } from '../../schedule/types';

export interface GanttNow {
  mode: GanttMode;
  /** 1: the panel is fully expanded, 0: only its header. Meaningful in `panel` mode. */
  open: number;
}

/** Seconds the panel takes to expand or collapse. */
export const GANTT_GLIDE_S = 0.45;

const ease = (x: number): number => { const k = Math.min(1, Math.max(0, x)); return k * k * (3 - 2 * k); };

/** The starting state of a film: the plan's style; `startCollapsed` is the viewer's collapsed Gantt panel when a recording starts. */
export function ganttStart(plan: FourDPlan, startCollapsed = false): GanttNow {
  const mode = ganttMode(plan);
  return { mode, open: mode === 'panel' && startCollapsed ? 0 : 1 };
}

export function ganttAt(score: Score, t: number, plan: FourDPlan, startCollapsed = false): GanttNow {
  let cur = ganttStart(plan, startCollapsed);
  const cues = score.cues
    .map((c, i) => ({ c, i }))
    .filter((x): x is { c: Extract<Score['cues'][number], { kind: 'gantt' }>; i: number } => x.c.kind === 'gantt' && x.c.at <= t + 1e-9)
    .sort((a, b) => a.c.at - b.c.at || a.i - b.i);
  for (const { c } of cues) {
    const prev = cur;
    const next: GanttNow = c.mode === 'expand' ? { mode: 'panel', open: 1 } : c.mode === 'collapse' ? { mode: 'panel', open: 0 } : c.mode === 'strip' ? { mode: 'strip', open: 1 } : { mode: 'off', open: 1 };
    const from = prev.mode === 'panel' ? prev.open : 0;
    // a cue at the very start sets the starting state (a recording made from the viewer begins collapsed or expanded as the panel was)
    const k = c.at <= 0 ? 1 : ease((t - c.at) / GANTT_GLIDE_S);
    cur = next.mode === 'panel' ? { mode: 'panel', open: from + (next.open - from) * k } : next;
  }
  return cur;
}
