// See through, the page side (src/field/view3d.ts): which batches of the pack are faded, how one slider sets the opacity and the colour loss together,
// and the choice kept for the page. Pure (no DOM, no three.js), so it is tested in node (tests/field-seethrough3d.test.ts). The pack tags each batch with a
// kind (modelPack.ts: KIND_WALL, KIND_ROOF); the studio's See-through mode (src/model/seeThrough.ts) has the same three targets and the same two values.

import { KIND_OTHER, KIND_ROOF, KIND_WALL } from './modelPack';
import type { Xm1 } from './modelPack';

export type SeeTarget = 'walls' | 'shell' | 'all';

/** The targets in the row, in order: what the select offers. */
export const SEE_TARGETS: ReadonlyArray<readonly [SeeTarget, string]> = [['walls', 'Outer walls'], ['shell', 'Shell'], ['all', 'Everything but the issue']];

/** The slider is 0 (solid) to 1; at 1 the opacity is `1 - SEE_MAX` and the colour loss `SEE_MAX`. At 0.87 it is the studio's 0.2 and 0.8. */
export const SEE_MAX = 0.92;
/** The first value of the slider when See through is turned on: the studio's default look (opacity 0.2, colour loss 0.8). */
export const SEE_START = 0.87;

const clamp01 = (v: number): number => (v > 1 ? 1 : v >= 0 ? v : 0);
export const opacityOf = (s: number): number => 1 - SEE_MAX * clamp01(s);
export const desaturateOf = (s: number): number => SEE_MAX * clamp01(s);

/** Whether a batch is faded: never the elements of the issues (`hl`); the other batches by the kind the pack gives them. */
export function isGhosted(target: SeeTarget, kind: number | undefined, hl: boolean): boolean {
  if (hl) return false;
  const k = kind ?? KIND_OTHER;
  if (target === 'all') return true;
  if (target === 'shell') return k === KIND_WALL || k === KIND_ROOF;
  return k === KIND_WALL;
}

/** The pack has batches tagged as outside (a pack from before the kinds, or a model with no exterior, has none: then only "everything" has an effect). */
export const hasKinds = (m: Pick<Xm1, 'clusters'>): boolean => m.clusters.some((c) => c.batches.some((b) => (b.k ?? 0) !== 0));

/** `rgb` (0xRRGGBB) with `d` (0..1) of its colour taken out, toward the cool grey the studio's ghosts use. */
export function ghostRgb(rgb: number, d: number): number {
  const k = clamp01(d);
  const r = (rgb >> 16) & 255, g = (rgb >> 8) & 255, b = rgb & 255;
  const y = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  const to = (c: number, grey: number): number => Math.max(0, Math.min(255, Math.round(c + (grey - c) * k)));
  return (to(r, y * 0.96) << 16) | (to(g, y * 0.99) << 8) | to(b, Math.min(255, y * 1.04));
}

// ---------------------------------------------------------------- what the page remembers

export interface SeePref { on: boolean; target: SeeTarget; s: number }
export const SEE_DEFAULT: Readonly<SeePref> = { on: false, target: 'walls', s: SEE_START };

/** A stored value made whole; anything unusable is the default (off). */
export function parseSee(v: unknown): SeePref {
  const o = (typeof v === 'string' ? safeJson(v) : v) as Partial<Record<keyof SeePref, unknown>> | null;
  if (!o || typeof o !== 'object') return { ...SEE_DEFAULT };
  const target = SEE_TARGETS.some((t) => t[0] === o.target) ? (o.target as SeeTarget) : SEE_DEFAULT.target;
  const s = typeof o.s === 'number' && Number.isFinite(o.s) ? clamp01(o.s) : SEE_DEFAULT.s;
  return { on: o.on === true, target, s };
}

function safeJson(t: string): unknown {
  try { return JSON.parse(t); } catch { return null; }
}
