// Overhead view: the background of the plan, the footprints of the model's elements. Pure (no DOM, no three.js); works on the element
// records, so the viewer and `xray run` (which keeps no meshes) draw the same thing. Tested in tests/issues-overhead.test.ts.
//
// What is drawn: the axis-aligned bounds of an element seen from above (an element record has nothing finer). Elements are sorted into
// four layers by class, drawn from light to dark so that a slab never hides a wall: slab (slabs, roofs, coverings, footings), wall (walls,
// columns, beams, stairs, doors, windows), equipment (everything else) and line (pipe, duct and cable segments, drawn as the centre
// line of the longer side: the bounds of a diagonal pipe would be a big box). Spaces, openings, annotations, grids and the site are left out.
//
// Staying small and fast (50,000 elements, a cap of `maxRects` rectangles in all, 6,000 by default):
//   1. an element is dropped when its longer side is under 1/2000 of the region (less than a pixel);
//   2. equal rectangles are drawn once (positions rounded to 1/4000 of the region);
//   3. over the cap, each layer is rasterised on a grid (up to 1024 cells a side, halved until the layer fits its share of the cap),
//      horizontal runs of covered cells are cut and runs of equal width in neighbouring rows are merged into one rectangle: the shapes
//      grow by at most one cell (a thousandth of the region) and small parts that touch fuse into one;
//   4. lines over their cap keep the longest.
// `FootStats` says what happened, so the export can print it.

import type { ElementRecord } from '../types';

export type FootKind = 'slab' | 'wall' | 'equip' | 'line';
export const FOOT_KINDS: readonly FootKind[] = ['slab', 'wall', 'equip', 'line'];
export const FOOT_LABEL: Record<FootKind, string> = { slab: 'Slabs and roofs', wall: 'Walls, columns, beams', equip: 'Equipment and other', line: 'Pipes, ducts, cables' };
/** Light greys, light to dark (the layers are drawn in this order). */
export const FOOT_FILL: Record<FootKind, string> = { slab: '#e6e8ec', wall: '#c4c9d1', equip: '#9aa1ad', line: '#8b929e' };

export const DEFAULT_MAX_RECTS = 6000;

const SKIP = /^ifc(space|opening|annotation|grid|site|geographic|virtual|project|zone|group|systemfurniture$|building$|buildingstorey|spatial|alignment|civil)/i;
const SLAB = /^ifc(slab|roof|covering|footing|pavement|course|earthworks|kerb|plate$)/i;
const WALL = /^ifc(wall|curtainwall|column|beam|member|stair|ramp|railing|door|window|reinforc|pile|chimney|shading|bearing|tendon)/i;
const LINE = /(segment|cablecarriersegment|distributionflow)/i;

/** The layer of an element class, or null for a class that is not drawn. */
export function footKind(ifcClass: string): FootKind | null {
  if (SKIP.test(ifcClass)) return null;
  if (LINE.test(ifcClass) && /^ifc(pipe|duct|cable|flowsegment|conduit)/i.test(ifcClass)) return 'line';
  if (SLAB.test(ifcClass)) return 'slab';
  if (WALL.test(ifcClass)) return 'wall';
  return 'equip';
}

/** [minx, miny, maxx, maxy], metres, IFC project frame (x east, y north). */
export type Rect = [number, number, number, number];

/** The elements of a model as plan rectangles: made once per scene (`prepareFootprints`), then selected by region. */
export interface PreparedPlan {
  n: number;
  /** minx, miny, maxx, maxy per element. */
  rect: Float64Array;
  /** IFC z (metres) of the bottom and top per element. */
  z: Float64Array;
  /** Index into FOOT_KINDS, 255 for an element that is not drawn. */
  kind: Uint8Array;
}

const prepared = new WeakMap<object, PreparedPlan>();

/**
 * Convert the bounds (viewer frame, Y up, IFC north is -Z, `shift` is the model's origin shift) of every element once. Elements without
 * finite bounds are not drawn. Cached on the `elements` array, so a second call is free.
 */
export function prepareFootprints(elements: readonly ElementRecord[], shift: readonly [number, number, number]): PreparedPlan {
  const hit = prepared.get(elements);
  if (hit) return hit;
  const n = elements.length;
  const rect = new Float64Array(n * 4);
  const z = new Float64Array(n * 2);
  const kind = new Uint8Array(n).fill(255);
  const memo = new Map<string, number>();
  for (let i = 0; i < n; i++) {
    const e = elements[i]!;
    const b = e.bounds;
    if (!b || (b[0] === 0 && b[1] === 0 && b[2] === 0 && b[3] === 0 && b[4] === 0 && b[5] === 0) || !(b[0]! <= b[3]!) || !Number.isFinite(b[0]! + b[1]! + b[2]! + b[3]! + b[4]! + b[5]!)) continue;
    let k = memo.get(e.ifcClass);
    if (k === undefined) {
      const fk = footKind(e.ifcClass);
      k = fk === null ? 255 : FOOT_KINDS.indexOf(fk);
      memo.set(e.ifcClass, k);
    }
    if (k === 255) continue;
    kind[i] = k;
    rect[i * 4] = b[0]! + shift[0];
    rect[i * 4 + 1] = -b[5]! + shift[1];
    rect[i * 4 + 2] = b[3]! + shift[0];
    rect[i * 4 + 3] = -b[2]! + shift[1];
    z[i * 2] = b[1]! + shift[2];
    z[i * 2 + 1] = b[4]! + shift[2];
  }
  const out = { n, rect, z, kind };
  prepared.set(elements, out);
  return out;
}

export interface FootLayer {
  kind: FootKind;
  /** x, y, w, h per rectangle (plan frame); for `line`: x1, y1, x2, y2 per segment. */
  data: number[];
  count: number;
}

export interface FootStats {
  /** Elements offered (inside the region, a drawn class). */
  input: number;
  /** Dropped because they are under a pixel. */
  tiny: number;
  /** Dropped as equal to a rectangle already there. */
  duplicate: number;
  /** Rectangles or segments drawn. */
  drawn: number;
  /** Layers merged on a grid, with the grid size of each (cells a side). */
  merged: Partial<Record<FootKind, number>>;
  /** Segments dropped for the cap (the shortest go first). */
  linesDropped: number;
  cap: number;
  ms: number;
}

export interface FootResult {
  layers: FootLayer[];
  stats: FootStats;
}

/** One line for the export: what was simplified, in plain words. */
export function footNote(s: FootStats): string {
  const parts = [`${s.input.toLocaleString('en-US')} elements drawn as ${s.drawn.toLocaleString('en-US')} shapes (cap ${s.cap.toLocaleString('en-US')})`];
  if (s.tiny) parts.push(`${s.tiny.toLocaleString('en-US')} under a pixel left out`);
  if (s.duplicate) parts.push(`${s.duplicate.toLocaleString('en-US')} equal shapes drawn once`);
  const m = Object.entries(s.merged);
  if (m.length) parts.push(`touching shapes merged on a ${m.map(([k, g]) => `${g} cell grid (${k})`).join(', ')}`);
  if (s.linesDropped) parts.push(`${s.linesDropped.toLocaleString('en-US')} short pipe segments left out`);
  return `Footprints are element bounds seen from above. ${parts.join('; ')}.`;
}

/** The rectangles of one layer over `cap` merged on a grid; the grid is halved until they fit. Returns the rectangles and the grid used. */
function mergeOnGrid(rects: number[], region: Rect, cap: number): { data: number[]; grid: number } {
  const W = Math.max(region[2] - region[0], 1e-6);
  const H = Math.max(region[3] - region[1], 1e-6);
  const side = Math.max(W, H);
  let data: number[] = rects;
  let grid = 1024;
  for (; grid >= 32; grid >>= 1) {
    const cell = side / grid;
    const gx = Math.max(1, Math.ceil(W / cell));
    const gy = Math.max(1, Math.ceil(H / cell));
    const stride = gx + 1;
    const diff = new Int32Array(gy * stride);
    for (let i = 0; i < rects.length; i += 4) {
      const c0 = Math.max(0, Math.min(gx - 1, Math.floor((rects[i]! - region[0]) / cell)));
      const c1 = Math.max(0, Math.min(gx - 1, Math.ceil((rects[i]! + rects[i + 2]! - region[0]) / cell) - 1));
      const r0 = Math.max(0, Math.min(gy - 1, Math.floor((rects[i + 1]! - region[1]) / cell)));
      const r1 = Math.max(0, Math.min(gy - 1, Math.ceil((rects[i + 1]! + rects[i + 3]! - region[1]) / cell) - 1));
      for (let r = r0; r <= r1; r++) {
        diff[r * stride + c0]!++;
        diff[r * stride + Math.max(c0, c1) + 1]!--;
      }
    }
    // runs per row, merged downwards when the same columns are covered in the next row
    const out: number[] = [];
    let open = new Map<number, number>(); // key c0 * 65536 + c1 -> index in `out` of the open rectangle
    for (let r = 0; r < gy; r++) {
      const next = new Map<number, number>();
      let acc = 0;
      let start = -1;
      const base = r * stride;
      for (let c = 0; c <= gx; c++) {
        acc += diff[base + c]!;
        const on = c < gx && acc > 0;
        if (on && start < 0) start = c;
        if (!on && start >= 0) {
          const key = start * 65536 + (c - 1);
          const at = open.get(key);
          if (at !== undefined) {
            out[at + 3] = out[at + 3]! + cell;
            next.set(key, at);
          } else {
            next.set(key, out.length);
            out.push(region[0] + start * cell, region[1] + r * cell, (c - start) * cell, cell);
          }
          start = -1;
        }
      }
      open = next;
    }
    data = out;
    if (out.length / 4 <= cap) return { data, grid };
  }
  // still over: keep the biggest
  const idx = Array.from({ length: data.length / 4 }, (_, i) => i).sort((a, b) => data[b * 4 + 2]! * data[b * 4 + 3]! - data[a * 4 + 2]! * data[a * 4 + 3]!).slice(0, cap);
  const kept: number[] = [];
  for (const i of idx.sort((a, b) => a - b)) kept.push(data[i * 4]!, data[i * 4 + 1]!, data[i * 4 + 2]!, data[i * 4 + 3]!);
  return { data: kept, grid: grid << 1 };
}

/**
 * The layers for the elements `pass` lets through (`pass(i)` for the element index), clipped to `region` (elements outside it are not
 * offered). `region` is the plan rectangle that will be shown; the size of "tiny" and of the merge grid follow it.
 */
export function buildFootprints(plan: PreparedPlan, region: Rect, pass: (i: number) => boolean, o: { maxRects?: number } = {}): FootResult {
  const t0 = performance.now();
  const cap = o.maxRects ?? DEFAULT_MAX_RECTS;
  const side = Math.max(region[2] - region[0], region[3] - region[1], 1e-6);
  const tiny = side / 2000;
  const q = side / 4000;
  const stats: FootStats = { input: 0, tiny: 0, duplicate: 0, drawn: 0, merged: {}, linesDropped: 0, cap, ms: 0 };
  const rects: number[][] = [[], [], [], []];
  const seen: Array<Set<string>> = [new Set(), new Set(), new Set(), new Set()];
  const { rect, kind } = plan;
  for (let i = 0; i < plan.n; i++) {
    const k = kind[i]!;
    if (k === 255) continue;
    const x0 = rect[i * 4]!;
    const y0 = rect[i * 4 + 1]!;
    const x1 = rect[i * 4 + 2]!;
    const y1 = rect[i * 4 + 3]!;
    if (x1 < region[0] || x0 > region[2] || y1 < region[1] || y0 > region[3]) continue;
    if (!pass(i)) continue;
    stats.input++;
    const w = x1 - x0;
    const h = y1 - y0;
    if (Math.max(w, h) < tiny) { stats.tiny++; continue; }
    const key = `${Math.round(x0 / q)},${Math.round(y0 / q)},${Math.round(x1 / q)},${Math.round(y1 / q)}`;
    const set = seen[k]!;
    if (set.has(key)) { stats.duplicate++; continue; }
    set.add(key);
    const out = rects[k]!;
    if (k === 3) {
      if (w >= h) out.push(x0, (y0 + y1) / 2, x1, (y0 + y1) / 2);
      else out.push((x0 + x1) / 2, y0, (x0 + x1) / 2, y1);
    } else out.push(x0, y0, w, h);
  }
  const counts = rects.map((r) => r.length / 4);
  const total = counts.reduce((a, b) => a + b, 0) || 1;
  const layers: FootLayer[] = [];
  for (let k = 0; k < 4; k++) {
    let data = rects[k]!;
    if (!data.length) continue;
    const share = Math.max(300, Math.floor((cap * counts[k]!) / total));
    if (counts[k]! > share) {
      if (k === 3) {
        const idx = Array.from({ length: counts[k]! }, (_, i) => i).sort((a, b) => Math.hypot(data[b * 4 + 2]! - data[b * 4]!, data[b * 4 + 3]! - data[b * 4 + 1]!) - Math.hypot(data[a * 4 + 2]! - data[a * 4]!, data[a * 4 + 3]! - data[a * 4 + 1]!)).slice(0, share).sort((a, b) => a - b);
        const kept: number[] = [];
        for (const i of idx) kept.push(data[i * 4]!, data[i * 4 + 1]!, data[i * 4 + 2]!, data[i * 4 + 3]!);
        stats.linesDropped += counts[k]! - share;
        data = kept;
      } else {
        const m = mergeOnGrid(data, region, share);
        stats.merged[FOOT_KINDS[k]!] = m.grid;
        data = m.data;
      }
    }
    layers.push({ kind: FOOT_KINDS[k]!, data, count: data.length / 4 });
    stats.drawn += data.length / 4;
  }
  stats.ms = Math.round((performance.now() - t0) * 10) / 10;
  return { layers, stats };
}
