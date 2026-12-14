// Overhead view: the model seen from above. Every element is drawn as its outline on the plan (the simplified convex hull of its vertices,
// overheadHull.ts; the bounds rectangle when the source has no mesh), filled with the element's colour made a little lighter the higher its top
// is, with a thin darker outline, and painted from the lowest top to the highest so that a roof covers what is under it. Paving and slabs at
// grade are drawn very light and without an outline. Pure. Tested in tests/issues-overhead-map.test.ts.
//
// Staying small (the same caps as the rectangles of overheadFootprints.ts): a part under 1/2000 of the region is dropped; equal outlines are
// drawn once (the highest top wins); over the cap the smallest parts go first; over the point budget the outlines are simplified further.
// Shapes of one colour and one height band share one <path>, so a thousand parts cost one element, not a thousand.

import { simplifyHull } from './overheadHull';
import type { PlanHulls } from './overheadHull';
import { DEFAULT_MAX_RECTS } from './overheadFootprints';
import type { FootStats, PreparedPlan, Rect } from './overheadFootprints';

/** Height bands, lowest first (the paint order is by band, then by top inside a group). */
export const SHAPE_BANDS = 16;
/** The most points of all outlines together, as a multiple of the shape cap. */
const POINTS_PER_SHAPE = 14;

export interface ShapeGroup {
  /** -1: slabs and paving at grade. 0 .. SHAPE_BANDS - 1: the height band of the tops. */
  band: number;
  fill: string;
  /** Empty: no outline. */
  stroke: string;
  alpha: number;
  /** Index into FOOT_KINDS (slab, wall, equipment, line): the cutaway look paints walls dark and slabs pale by it. */
  kind: number;
  /** The shapes are elements an issue is anchored to (painted after the others in the looks that stress them). */
  anchor: boolean;
  /** The shapes are faded in the see-through look (the outside of the building). Absent: not. */
  faded?: boolean;
  /** The shapes are context: other building elements drawn as light outlines under the plan, no fill (overheadContext.ts). Absent: not. */
  ctx?: boolean;
  /** Outlines, flat: point count, then x, y pairs (plan frame, metres), for each shape in paint order. */
  polys: number[];
  count: number;
}

export interface ShapeSet {
  groups: ShapeGroup[];
  /** The tops (IFC z, metres) the lightest and the darkest band stand for. */
  zLow: number;
  zHigh: number;
  /** Elevation below which a slab counts as at grade. */
  grade: number;
}

export interface ShapeResult {
  shapes: ShapeSet;
  stats: FootStats;
}

interface Cand {
  poly: number[];
  top: number;
  bottom: number;
  rgb: number;
  kind: number;
  size: number;
  anchor: boolean;
  faded: boolean;
}

/** Paint order of the kinds in a layered plan (cutaway): slabs first, walls last, so the cut walls stand on the floor. By index into FOOT_KINDS. */
const LAYER_RANK = [0, 3, 1, 2] as const;

const hex2 = (n: number): string => (n < 16 ? '0' : '') + Math.round(n).toString(16);
const hexOf = (r: number, g: number, b: number): string => `#${hex2(r)}${hex2(g)}${hex2(b)}`;
/** Mix a colour with `to` (0 or 255) by `k` (0..1). */
const mix = (c: number, to: number, k: number): number => Math.max(0, Math.min(255, Math.round(c + (to - c) * k)));

/** Band of a top at elevation `z`, given the span of the drawing. */
export function bandOf(z: number, low: number, high: number): number {
  if (!(high - low > 1e-6)) return Math.floor(SHAPE_BANDS / 2);
  const t = (z - low) / (high - low);
  return Math.max(0, Math.min(SHAPE_BANDS - 1, Math.floor(t * SHAPE_BANDS)));
}

/**
 * The shapes for the elements `pass` lets through, clipped to `region` (elements outside it are not offered). `hulls` are in the viewer frame
 * (see overheadHull.ts); `shift` is the origin shift that takes them to the plan frame.
 */
export function buildShapes(plan: PreparedPlan, hulls: PlanHulls | null, shift: readonly [number, number, number], region: Rect, pass: (i: number) => boolean, o: { maxRects?: number; anchored?: ReadonlySet<number>; faded?: ReadonlySet<number>; cut?: number | null; layered?: boolean } = {}): ShapeResult {
  const t0 = performance.now();
  const cap = o.maxRects ?? DEFAULT_MAX_RECTS;
  const side = Math.max(region[2] - region[0], region[3] - region[1], 1e-6);
  const tiny = side / 2000;
  const q = side / 4000;
  const stats: FootStats = { input: 0, tiny: 0, duplicate: 0, drawn: 0, cap, ms: 0, small: 0, simplified: 0 };
  const { rect, kind, z, rgb } = plan;
  const cands: Cand[] = [];
  const seen = new Map<string, number>();
  for (let i = 0; i < plan.n; i++) {
    const k = kind[i]!;
    if (k === 255) continue;
    const x0 = rect[i * 4]!;
    const y0 = rect[i * 4 + 1]!;
    const x1 = rect[i * 4 + 2]!;
    const y1 = rect[i * 4 + 3]!;
    if (x1 < region[0] || x0 > region[2] || y1 < region[1] || y0 > region[3]) continue;
    if (!pass(i)) continue;
    if (o.cut !== undefined && o.cut !== null && z[i * 2]! >= o.cut) continue;
    stats.input++;
    const size = Math.max(x1 - x0, y1 - y0);
    if (size < tiny) { stats.tiny++; continue; }
    let poly: number[];
    const hs = hulls && hulls.n === plan.n ? hulls.start[i]! : 0;
    const he = hulls && hulls.n === plan.n ? hulls.start[i + 1]! : 0;
    if (hulls && he - hs >= 3) {
      poly = new Array((he - hs) * 2);
      for (let j = 0; j < he - hs; j++) { poly[j * 2] = hulls.pts[(hs + j) * 2]! + shift[0]; poly[j * 2 + 1] = hulls.pts[(hs + j) * 2 + 1]! + shift[1]; }
    } else poly = [x0, y0, x1, y0, x1, y1, x0, y1];
    const top = z[i * 2 + 1]!;
    const key = `${k}|${Math.round(x0 / q)},${Math.round(y0 / q)},${Math.round(x1 / q)},${Math.round(y1 / q)}|${poly.length}`;
    const c: Cand = { poly, top, bottom: z[i * 2]!, rgb: (rgb[i * 3]! << 16) | (rgb[i * 3 + 1]! << 8) | rgb[i * 3 + 2]!, kind: k, size, anchor: o.anchored?.has(i) === true, faded: o.faded?.has(i) === true && o.anchored?.has(i) !== true };
    const at = seen.get(key);
    if (at !== undefined) {
      stats.duplicate++;
      const prev = cands[at]!;
      cands[at] = { ...(top > prev.top ? c : prev), anchor: prev.anchor || c.anchor };
      continue;
    }
    seen.set(key, cands.length);
    cands.push(c);
  }

  // over the cap: the smallest parts go first
  let list = cands;
  if (list.length > cap) {
    const sorted = list.map((c, i) => [c.size, i] as const).sort((a, b) => b[0] - a[0] || a[1] - b[1]).slice(0, cap).map((e) => e[1]).sort((a, b) => a - b);
    stats.small = list.length - sorted.length;
    list = sorted.map((i) => list[i]!);
  }
  // over the point budget: simplify the outlines further, the long ones first
  const budget = cap * POINTS_PER_SHAPE;
  for (const max of [12, 8, 5]) {
    const pts = list.reduce((a, c) => a + (c.poly.length >> 1), 0);
    if (pts <= budget) break;
    for (const c of list) if (c.poly.length >> 1 > max) { c.poly = simplifyHull(c.poly, max); stats.simplified++; }
  }

  // the grade: where the things that stand on the ground start
  const bottoms = list.filter((c) => c.kind !== 0 && c.kind !== 3).map((c) => c.bottom).sort((a, b) => a - b);
  const all = list.map((c) => c.bottom).sort((a, b) => a - b);
  const grade = bottoms.length ? bottoms[Math.floor(bottoms.length * 0.1)]! : all[0] ?? 0;
  const atGrade = (c: Cand): boolean => c.kind === 0 && c.top <= grade + 0.4;
  const tops = list.filter((c) => !atGrade(c)).map((c) => c.top).sort((a, b) => a - b);
  const zLow = tops.length ? tops[Math.floor(tops.length * 0.02)]! : 0;
  const zHigh = tops.length ? tops[Math.min(tops.length - 1, Math.floor(tops.length * 0.98))]! : 1;

  const groups = new Map<string, ShapeGroup & { key: number; tops: number[]; items: Cand[] }>();
  for (const c of list) {
    const r = (c.rgb >> 16) & 255;
    const g = (c.rgb >> 8) & 255;
    const b = c.rgb & 255;
    const grade0 = atGrade(c);
    const band = grade0 ? -1 : bandOf(c.top, zLow, zHigh);
    const cq = ((r >> 3) << 10) | ((g >> 3) << 5) | (b >> 3);
    const gk = `${band}|${cq}|${c.anchor ? 1 : 0}|${c.kind}|${c.faded ? 1 : 0}`;
    let grp = groups.get(gk);
    if (!grp) {
      const cr = Math.min(255, ((r >> 3) << 3) + 4);
      const cg = Math.min(255, ((g >> 3) << 3) + 4);
      const cb = Math.min(255, ((b >> 3) << 3) + 4);
      const t = grade0 ? 0 : (band + 0.5) / SHAPE_BANDS;
      const lift = grade0 ? 0.55 : 0.04 + 0.32 * t;
      const fr = mix(cr, 255, lift);
      const fg = mix(cg, 255, lift);
      const fb = mix(cb, 255, lift);
      grp = { band, fill: hexOf(fr, fg, fb), stroke: grade0 ? '' : hexOf(mix(fr, 0, 0.42), mix(fg, 0, 0.42), mix(fb, 0, 0.42)), alpha: grade0 ? 0.55 : 1, anchor: c.anchor, ...(c.faded ? { faded: true } : {}), polys: [], count: 0, kind: c.kind, key: ((o.layered ? LAYER_RANK[c.kind]! * 100 : 0) + band + 1) * 8e6 + cq * 8 + c.kind * 2 + (c.anchor ? 1 : 0) + (c.faded ? 4e6 : 0), tops: [], items: [] };
      groups.set(gk, grp);
    }
    grp.items.push(c);
  }
  const out: ShapeGroup[] = [];
  for (const g of [...groups.values()].sort((a, b) => a.key - b.key)) {
    g.items.sort((a, b) => a.top - b.top);
    for (const c of g.items) { g.polys.push(c.poly.length >> 1, ...c.poly); g.count++; }
    stats.drawn += g.count;
    out.push({ band: g.band, fill: g.fill, stroke: g.stroke, alpha: g.alpha, kind: g.kind, anchor: g.anchor, ...(g.faded ? { faded: true } : {}), polys: g.polys, count: g.count });
  }
  stats.ms = Math.round((performance.now() - t0) * 10) / 10;
  return { shapes: { groups: out, zLow, zHigh, grade }, stats };
}

/** One line for the export: what the plan shows, and what was simplified. */
export function shapeNote(s: FootStats, meshed: boolean): string {
  const parts = [`${s.input.toLocaleString('en-US')} elements drawn as ${s.drawn.toLocaleString('en-US')} shapes (cap ${s.cap.toLocaleString('en-US')})`];
  if (s.context) parts.push(`${s.context.toLocaleString('en-US')} other building elements (proxies, parts, members) as light outlines because walls and slabs do not cover the building`);
  if (s.tiny) parts.push(`${s.tiny.toLocaleString('en-US')} under a pixel left out`);
  if (s.duplicate) parts.push(`${s.duplicate.toLocaleString('en-US')} equal shapes drawn once`);
  if (s.small) parts.push(`${s.small.toLocaleString('en-US')} of the smallest parts left out for the cap`);
  if (s.simplified) parts.push(`${s.simplified.toLocaleString('en-US')} outlines simplified further`);
  const what = meshed
    ? 'The plan is the model seen from above: each element as its outline (simplified, at most 24 points), in its colour, lighter the higher its top, painted from low to high; paving at grade is very light.'
    : 'The plan is the model seen from above: each element as the bounds rectangle of its footprint, in its colour, lighter the higher its top, painted from low to high.';
  return `${what} ${parts.join('; ')}.`;
}
