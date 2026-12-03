// Grid bays (docs/design/partitions.md, 4.2): the bay of an element in the IfcGrids of the file, as a pair of intervals between axes.
// Pure. Plan only, IFC project frame, metres. A point in a bay is found by binary search over the axes of each family.
//
// Per grid, the U axes are sorted by their offset along the normal of the first U axis (turned to the side the file lists the axes), the V axes likewise. A point has, per family,
// an interval between two neighbouring axes, or an axis when it lies within `SNAP` of one. The cell key is `<gridGuid>:C-D:3-4`
// (an interval) or `<gridGuid>:C:3` (an axis, or an axis and an interval); the name is `C–D / 3–4`, `C / 3`.
// Decisions the design leaves open: a point outside the grid by at most one end-bay width takes the end bay; a family needs two axes;
// a grid with curved or non-parallel axes is skipped with the reason.

import { newScheme } from './spatialTree';
import type { SchemeResult } from './spatialTree';
import type { Box6, GridRecord, PartitionCell, PartitionInput } from './types';

/** An element within this distance of an axis is on the axis, metres. */
export const SNAP = 0.3;
const PARALLEL_DEG = 1;

interface Family {
  /** Unit normal of the first axis of the family, and a point on it. */
  nx: number; ny: number; ox: number; oy: number;
  /** Axes sorted by offset along the normal. */
  off: number[];
  tag: string[];
}

export interface PreparedGrid {
  guid: string;
  name: string;
  index: number;
  u: Family;
  v: Family;
  /** Plan area of the extent (u range x v range), for "the smaller grid". */
  area: number;
}

function family(axes: GridRecord['u']): Family | string {
  if (axes.length < 2) return 'a direction has fewer than two axes';
  const dir = axes.map((a) => { const dx = a.b[0] - a.a[0], dy = a.b[1] - a.a[1]; const l = Math.hypot(dx, dy); return l > 1e-9 ? [dx / l, dy / l] as const : null; });
  if (dir.some((d) => d === null)) return 'an axis has no length';
  const d0 = dir[0]!;
  const cosMin = Math.cos((PARALLEL_DEG * Math.PI) / 180);
  for (const d of dir) if (Math.abs(d![0] * d0[0] + d![1] * d0[1]) < cosMin) return 'axes are not parallel';
  let nx = -d0[1], ny = d0[0];
  const ox = axes[0]!.a[0], oy = axes[0]!.a[1];
  // the normal points the way the file lists the axes (A, B, C ... give the bays A-B, B-C), so names read in the file's order
  const lastA = axes[axes.length - 1]!.a;
  if (nx * (lastA[0] - ox) + ny * (lastA[1] - oy) < 0) { nx = -nx; ny = -ny; }
  const list = axes.map((a, i) => ({ o: nx * (a.a[0] - ox) + ny * (a.a[1] - oy), tag: a.tag, i }));
  list.sort((p, q) => p.o - q.o || p.i - q.i);
  return { nx, ny, ox, oy, off: list.map((x) => x.o), tag: list.map((x) => x.tag) };
}

/** The usable grids of a model (skipped ones with their reason), in file order. */
export function prepareGrids(grids: readonly GridRecord[]): { grids: PreparedGrid[]; skipped: string[] } {
  const out: PreparedGrid[] = [];
  const skipped: string[] = [];
  grids.forEach((g, index) => {
    if (g.curved) { skipped.push(`${g.name || g.guid}: the grid has curved axes`); return; }
    const u = family(g.u), v = family(g.v);
    if (typeof u === 'string') { skipped.push(`${g.name || g.guid}: ${u}`); return; }
    if (typeof v === 'string') { skipped.push(`${g.name || g.guid}: ${v}`); return; }
    out.push({ guid: g.guid, name: g.name, index, u, v, area: (u.off[u.off.length - 1]! - u.off[0]!) * (v.off[v.off.length - 1]! - v.off[0]!) });
  });
  return { grids: out, skipped };
}

interface Place { pos: number; key: string; name: string }

/**
 * Where a point (its offset `t` across the family) lies: on an axis (`pos` 2i), in the interval after axis i (`pos` 2i+1), or in the
 * end interval when it is outside by at most the width of that end interval; null when it is further out.
 */
function locateIn(f: Family, t: number): Place | null {
  const { off, tag } = f;
  const last = off.length - 1;
  let lo = 0, hi = off.length; // first axis with offset >= t - SNAP
  while (lo < hi) { const m = (lo + hi) >> 1; if (off[m]! < t - SNAP) lo = m + 1; else hi = m; }
  if (lo <= last && off[lo]! <= t + SNAP) return { pos: 2 * lo, key: tag[lo]!, name: tag[lo]! };
  let i: number; // the interval is between axes i and i + 1
  if (lo === 0) { if (off[0]! - t > off[1]! - off[0]!) return null; i = 0; }
  else if (lo > last) { if (t - off[last]! > off[last]! - off[last - 1]!) return null; i = last - 1; }
  else i = lo - 1;
  return { pos: 2 * i + 1, key: `${tag[i]}-${tag[i + 1]}`, name: `${tag[i]}\u2013${tag[i + 1]}` };
}

export interface BayHit { key: string; name: string; grid: number; order: number }

/** The bay of a plan point in one grid, or null. `order` sorts the cells of a grid. */
export function bayInGrid(g: PreparedGrid, x: number, y: number): BayHit | null {
  const a = locateIn(g.u, g.u.nx * (x - g.u.ox) + g.u.ny * (y - g.u.oy));
  if (!a) return null;
  const b = locateIn(g.v, g.v.nx * (x - g.v.ox) + g.v.ny * (y - g.v.oy));
  if (!b) return null;
  return { key: `${g.guid}:${a.key}:${b.key}`, name: `${a.name} / ${b.name}`, grid: g.index, order: a.pos * 1e4 + b.pos };
}

/** Is the point inside the extent of the grid (first to last axis, with `SNAP`)? */
function inExtent(g: PreparedGrid, x: number, y: number): boolean {
  const tu = g.u.nx * (x - g.u.ox) + g.u.ny * (y - g.u.oy);
  const tv = g.v.nx * (x - g.v.ox) + g.v.ny * (y - g.v.oy);
  return tu >= g.u.off[0]! - SNAP && tu <= g.u.off[g.u.off.length - 1]! + SNAP && tv >= g.v.off[0]! - SNAP && tv <= g.v.off[g.v.off.length - 1]! + SNAP;
}

/**
 * The bay of a plan point over all grids: the grid whose extent holds it (the smaller when several do), else the smaller grid that
 * takes it in an end bay.
 */
export function bayOfPoint(grids: readonly PreparedGrid[], x: number, y: number): BayHit | null {
  let best: BayHit | null = null, bestArea = Infinity, bestIn = false, bestGuid = '';
  for (const g of grids) {
    const hit = bayInGrid(g, x, y);
    if (!hit) continue;
    const inside = inExtent(g, x, y);
    const better = best === null || (inside && !bestIn) || (inside === bestIn && (g.area < bestArea || (g.area === bestArea && g.guid < bestGuid)));
    if (better) { best = hit; bestArea = g.area; bestIn = inside; bestGuid = g.guid; }
  }
  return best;
}

/** Plan position of an element: the centre of its bounds, or null for a box with no numbers. */
export function centreXY(boxes: Float64Array, e: number): [number, number] | null {
  const o = e * 6;
  const x = (boxes[o]! + boxes[o + 3]!) / 2, y = (boxes[o + 1]! + boxes[o + 4]!) / 2;
  return Number.isFinite(x) && Number.isFinite(y) ? [x, y] : null;
}

/** Grow `box` by element `e` of `boxes`. */
export function growBox(box: Box6 | undefined, boxes: Float64Array, e: number): Box6 {
  const o = e * 6;
  if (!box) return [boxes[o]!, boxes[o + 1]!, boxes[o + 2]!, boxes[o + 3]!, boxes[o + 4]!, boxes[o + 5]!];
  for (let k = 0; k < 3; k++) {
    if (boxes[o + k]! < box[k]!) box[k] = boxes[o + k]!;
    if (boxes[o + 3 + k]! > box[k + 3]!) box[k + 3] = boxes[o + 3 + k]!;
  }
  return box;
}

/** The `gridBay` scheme of an input (one scheme over all usable grids), or the reason there is none. */
export function gridBaySchemes(input: PartitionInput): SchemeResult {
  const sp = input.spatial;
  if (!sp || sp.grids.length === 0) return { schemes: [], skipped: [{ kind: 'gridBay', reason: 'the file has no IfcGrid' }] };
  const prep = prepareGrids(sp.grids);
  if (prep.grids.length === 0) return { schemes: [], skipped: [{ kind: 'gridBay', reason: prep.skipped.join('; ') || 'the file has no usable IfcGrid' }] };
  const n = input.globalIds.length;
  const s = newScheme('gridBay', n);
  const found = new Map<string, { hit: BayHit; members: number[] }>();
  for (let e = 0; e < n; e++) {
    const c = centreXY(input.boxes, e);
    if (!c) continue;
    const hit = bayOfPoint(prep.grids, c[0], c[1]);
    if (!hit) continue;
    const f = found.get(hit.key);
    if (f) f.members.push(e); else found.set(hit.key, { hit, members: [e] });
  }
  if (found.size === 0) return { schemes: [], skipped: [{ kind: 'gridBay', reason: 'no element lies inside a grid' }] };
  const list = [...found.values()].sort((a, b) => a.hit.grid - b.hit.grid || a.hit.order - b.hit.order || (a.hit.key < b.hit.key ? -1 : 1));
  let covered = 0;
  list.forEach((f, ci) => {
    let box: Box6 | undefined;
    for (const e of f.members) { s.cellOf[e] = ci; box = growBox(box, input.boxes, e); }
    covered += f.members.length;
    const cell: PartitionCell = { key: f.hit.key, name: f.hit.name, naming: 'grid', count: f.members.length };
    if (box) cell.box = box;
    s.cells.push(cell);
  });
  s.coverage = covered / Math.max(1, n);
  return { schemes: [s], skipped: [] };
}
