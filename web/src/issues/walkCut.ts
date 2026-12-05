// The cutaway plan of an issue round, the maths without DOM (tests/issue-walk.test.ts): which elements the plan draws while the walker is on a
// level. A horizontal cut half way up the level: a slab belongs to the level whose floor it is, anything else is drawn when it stands in the slice
// between the floor and the cut (so the roof and the floors above are gone, and a tank or a column that passes through is cut). Elements come from
// overheadFootprints.ts (IFC frame, metres); nothing here changes the exported plan.

import type { PreparedPlan, Rect } from './overheadFootprints';

/** The cut is this far above the level's floor, metres. */
export const CUT_HEIGHT = 1.5;

export interface LevelCut {
  level: string;
  /** Elevation of the floor, IFC z, metres. */
  elevation: number;
  height: number;
}

/** Does element `i` show in the plan cut at `elevation + height`? Slabs (kind 0) when their top is at this floor; the rest when they reach into the slice. */
export function cutPass(prep: PreparedPlan, elevation: number, height = CUT_HEIGHT): (i: number) => boolean {
  return (i) => {
    const z0 = prep.z[i * 2]!;
    const z1 = prep.z[i * 2 + 1]!;
    if (prep.kind[i] === 0) return z1 >= elevation - 0.6 && z1 <= elevation + 0.5;
    return z0 < elevation + height && z1 > elevation + 0.05;
  };
}

/** The plan rectangle of what the cut draws (minx, miny, maxx, maxy), or null when nothing. */
export function cutExtent(prep: PreparedPlan, pass: (i: number) => boolean, within: Rect): Rect | null {
  let r: Rect | null = null;
  for (let i = 0; i < prep.n; i++) {
    if (prep.kind[i] === 255 || !pass(i)) continue;
    const x0 = Math.max(prep.rect[i * 4]!, within[0]);
    const y0 = Math.max(prep.rect[i * 4 + 1]!, within[1]);
    const x1 = Math.min(prep.rect[i * 4 + 2]!, within[2]);
    const y1 = Math.min(prep.rect[i * 4 + 3]!, within[3]);
    if (x1 < x0 || y1 < y0) continue;
    if (!r) r = [x0, y0, x1, y1];
    else { if (x0 < r[0]) r[0] = x0; if (y0 < r[1]) r[1] = y0; if (x1 > r[2]) r[2] = x1; if (y1 > r[3]) r[3] = y1; }
  }
  return r;
}

/** A view (centre and metres per pixel) that shows `box` and the point `also` in a pane of w x h pixels, with a margin. */
export function fitView(box: Rect, also: readonly [number, number] | null, w: number, h: number, margin = 1.12): { cx: number; cy: number; s: number } {
  const x0 = also ? Math.min(box[0], also[0]) : box[0];
  const y0 = also ? Math.min(box[1], also[1]) : box[1];
  const x1 = also ? Math.max(box[2], also[0]) : box[2];
  const y1 = also ? Math.max(box[3], also[1]) : box[3];
  return { cx: (x0 + x1) / 2, cy: (y0 + y1) / 2, s: Math.max((x1 - x0) / Math.max(1, w), (y1 - y0) / Math.max(1, h), 1e-4) * margin };
}

/** Is a point inside the middle `inner` (0..1) of a view of w x h pixels at `s` metres per pixel centred on (cx, cy)? Plan frame. */
export function inInner(x: number, y: number, v: { cx: number; cy: number; s: number }, w: number, h: number, inner = 0.7): boolean {
  return Math.abs(x - v.cx) <= (v.s * w * inner) / 2 && Math.abs(y - v.cy) <= (v.s * h * inner) / 2;
}
