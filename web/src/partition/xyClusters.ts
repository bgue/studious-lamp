// XY clusters (design 4.6): union-find on the footprints of ANCHORING elements only (equipment, structure, foundations, buildings).
// Linear connectors (pipes, fittings, valves, cable trays, roads, kerbs, paving, fences, ring mains) never seed: they are attached afterwards to
// the cluster they lie in, or go to `Interconnecting` (a run that spans clusters, the pipe rack itself) or `Site / utilities` (far from every anchor).
// A pipe rack is found as a long thin chain of touching steel (columns, beams, footings) and is never a seed either, so it cannot join the units.
// Pure, deterministic, no DOM. Generator: yields every few thousand elements so that the caller can slice the work.

import type { CellDraft } from './stableKeys';
import type { Box6, PartitionInput, PartitionParams } from './types';

export const OTHER_KEY = 'other';
export const INTERCONNECTING_KEY = 'interconnecting';
export const SITE_KEY = 'site';
export const MIN_SEEDS = 5;
export const MAX_CLUSTERS = 60;
const SLICE = 4096;
const OVERLAP_SHARE = 0.25;

/** Process and electrical equipment: always an anchor. */
const EQUIPMENT = /^ifc(pump|tank|heatexchanger|compressor|boiler|chiller|turbine|evaporator|condenser|coolingtower|filter|fan|electricmotor|electricgenerator|transformer|electricdistributionboard|unitaryequipment|engine|burner|furnace|vibrationisolator)$/i;
/** Structure, foundations and building fabric: anchors (a slab is checked further, see `isAnchor`). */
const STRUCTURE = /^ifc(column|beam|footing|pile|wall|wallstandardcase|curtainwall|roof|stair|stairflight|door|window|chimney|slab)$/i;
/** Steel and concrete that a rack is made of (seeds nothing here: a rack is looked for among them). */
const RACK_PARTS = /^ifc(column|beam|member|footing|plate|pile)$/i;
/** Classes that never seed in the loose fallback: runs of pipe, duct, cable and carrier, civil and geographic elements. */
const NOT_SEED = /^ifc(pipe|duct|cable|cablecarrier)(segment|fitting)|^ifc(civil|geographic)element|^ifc(valve|sensor|junctionbox|lightfixture|covering|mechanicalfastener|fire|sanitary)/i;
/** Names of site-wide linear things; a slab or proxy called so is never an anchor. */
const SITE_LINEAR = /\b(paving|pavement|road|kerb|curb|fence|trench|drain|gully|marking|ring main|cable tray)\b/i;
/** A slab over this footprint (m2) is a grade slab: it touches everything and anchors nothing. */
const GRADE_SLAB_AREA = 600;
/** A chain of touching steel is a rack when it is at least this many gaps long, this many times longer than wide, and has this many parts. */
const RACK_LENGTH_GAPS = 3;
const RACK_ASPECT = 4;
const RACK_MIN_PARTS = 6;
/** Lower gaps tried (shares of the set gap, never under MIN_GAP) when the seeds are one cluster, or one cluster with over DOMINANT of them. */
const LOWER_GAPS = [0.75, 0.5, 0.4, 0.3, 0.25];
const MIN_GAP = 1;
const DOMINANT = 0.5;
const ACCEPT_SHARE = 0.5;
const MAX_LOWERED = 12;

type Plan = [number, number, number, number];

export interface ClusterCounts { half: number; at: number; twice: number }

export interface XyResult {
  /** Per element: index into `drafts`, or -1. */
  assign: Int32Array;
  drafts: CellDraft[];
  confidence: number;
  skipped: string | null;
  /** Cluster counts at half, at and at twice the gap. Equal counts mean a stable result. */
  counts: ClusterCounts | null;
  seeds: number;
  interconnecting: number;
}

export interface XyHints {
  /** Per element: has a tag. */
  tagged?: Uint8Array;
  /** Per element: tag prefix value index, -1 for none, with the names. */
  tagUnit?: { assign: Int32Array; names: readonly string[] };
}

class Dsu {
  readonly p: Int32Array;
  constructor(n: number) { this.p = new Int32Array(n); for (let i = 0; i < n; i++) this.p[i] = i; }
  find(x: number): number {
    let r = x;
    while (this.p[r] !== r) r = this.p[r]!;
    while (this.p[x] !== r) { const nx = this.p[x]!; this.p[x] = r; x = nx; }
    return r;
  }
  union(a: number, b: number): void {
    const ra = this.find(a);
    const rb = this.find(b);
    if (ra === rb) return;
    if (ra < rb) this.p[rb] = ra; else this.p[ra] = rb;
  }
}

const planDist = (a: Plan, b: Plan): number => Math.hypot(Math.max(0, a[0] - b[2], b[0] - a[2]), Math.max(0, a[1] - b[3], b[1] - a[3]));

const planArea = (b: Float64Array, o: number): number => Math.max(0, b[o + 3]! - b[o]!) * Math.max(0, b[o + 4]! - b[o + 1]!);

function isAnchor(input: PartitionInput, i: number): boolean {
  const c = input.classes[i] ?? '';
  if (EQUIPMENT.test(c)) return true;
  if (!STRUCTURE.test(c)) return false;
  if (/slab$/i.test(c)) {
    if (planArea(input.boxes, i * 6) > GRADE_SLAB_AREA) return false;
    if (SITE_LINEAR.test(input.names[i] ?? '')) return false;
  }
  return true;
}

/** Elements with a usable footprint no longer than `maxLen`. */
const compact = (input: PartitionInput, i: number, maxLen: number): boolean => {
  const o = i * 6;
  const b = input.boxes;
  const dx = b[o + 3]! - b[o]!;
  const dy = b[o + 4]! - b[o + 1]!;
  return Number.isFinite(dx + dy + b[o]! + b[o + 1]!) && Math.hypot(dx, dy) <= maxLen;
};

/** Anchors: compact, valid, equipment or structure. Falls back to every compact element that is not a linear connector when the model has too few. */
function* findSeeds(input: PartitionInput, maxLen: number): Generator<void, { seeds: number[]; loose: boolean }> {
  const out: number[] = [];
  const loose: number[] = [];
  for (let i = 0; i < input.globalIds.length; i++) {
    if (i > 0 && i % SLICE === 0) yield;
    if (!compact(input, i, maxLen)) continue;
    if (isAnchor(input, i)) out.push(i);
    else if (!NOT_SEED.test(input.classes[i] ?? '') && !SITE_LINEAR.test(input.names[i] ?? '')) loose.push(i);
  }
  if (out.length >= 2 * MIN_SEEDS) return { seeds: out, loose: false };
  return { seeds: [...out, ...loose].sort((x, y) => x - y), loose: true };
}

/** Principal-axis length and width of the boxes of `ids` (plan), metres. */
function orientedExtent(b: Float64Array, ids: readonly number[]): { length: number; width: number } {
  let sx = 0; let sy = 0;
  for (const i of ids) { sx += (b[i * 6]! + b[i * 6 + 3]!) / 2; sy += (b[i * 6 + 1]! + b[i * 6 + 4]!) / 2; }
  const mx = sx / ids.length; const my = sy / ids.length;
  let cxx = 0; let cxy = 0; let cyy = 0;
  for (const i of ids) { const x = (b[i * 6]! + b[i * 6 + 3]!) / 2 - mx; const y = (b[i * 6 + 1]! + b[i * 6 + 4]!) / 2 - my; cxx += x * x; cxy += x * y; cyy += y * y; }
  const th = 0.5 * Math.atan2(2 * cxy, cxx - cyy);
  const ux = Math.cos(th); const uy = Math.sin(th);
  let lo = Infinity; let hi = -Infinity; let wlo = Infinity; let whi = -Infinity;
  for (const i of ids) {
    const o = i * 6;
    for (const [x, y] of [[b[o]!, b[o + 1]!], [b[o + 3]!, b[o + 4]!], [b[o]!, b[o + 4]!], [b[o + 3]!, b[o + 1]!]] as const) {
      const p = x * ux + y * uy; const q = -x * uy + y * ux;
      if (p < lo) lo = p; if (p > hi) hi = p; if (q < wlo) wlo = q; if (q > whi) whi = q;
    }
  }
  return { length: hi - lo, width: whi - wlo };
}

/**
 * Pipe racks: connected chains (parts nearly touching) of columns, beams, members, footings and plates that are long and thin.
 * Returns the element indices of every rack, as one flag per element.
 */
function* findRacks(input: PartitionInput, gap: number): Generator<void, Uint8Array> {
  const n = input.globalIds.length;
  const rack = new Uint8Array(n);
  const parts: number[] = [];
  for (let i = 0; i < n; i++) {
    if (i > 0 && i % SLICE === 0) yield;
    if (RACK_PARTS.test(input.classes[i] ?? '') && compact(input, i, 4 * gap)) parts.push(i);
  }
  if (parts.length < RACK_MIN_PARTS) return rack;
  const root = yield* unionSeeds(input, parts, Math.min(0.5, gap / 4));
  const byRoot = new Map<number, number[]>();
  for (let s = 0; s < parts.length; s++) { const l = byRoot.get(root[s]!); if (l) l.push(parts[s]!); else byRoot.set(root[s]!, [parts[s]!]); }
  for (const ids of byRoot.values()) {
    if (ids.length < RACK_MIN_PARTS) continue;
    const e = orientedExtent(input.boxes, ids);
    if (e.length >= RACK_LENGTH_GAPS * gap && e.length >= RACK_ASPECT * Math.max(e.width, 1e-6)) for (const i of ids) rack[i] = 1;
  }
  return rack;
}

/** Union seeds whose footprints, inflated by gap/2, overlap. Returns the component root per seed position. */
function* unionSeeds(input: PartitionInput, seeds: number[], gap: number): Generator<void, Int32Array> {
  const b = input.boxes;
  const m = seeds.length;
  const d = new Dsu(m);
  const sizes = seeds.map((i) => Math.max(b[i * 6 + 3]! - b[i * 6]!, b[i * 6 + 4]! - b[i * 6 + 1]!)).sort((x, y) => x - y);
  const cell = Math.max(gap, sizes[m >> 1] ?? gap, 0.5);
  const h = gap / 2;
  const K = 4194304;
  // a cell remembers whether all its members are one component: then a newcomer needs to touch just one of them
  interface Cell { l: number[]; uni: boolean }
  const grid = new Map<number, Cell>();
  const x0 = new Float64Array(m);
  const y0 = new Float64Array(m);
  const x1 = new Float64Array(m);
  const y1 = new Float64Array(m);
  for (let s = 0; s < m; s++) {
    const o = seeds[s]! * 6;
    x0[s] = b[o]! - h; y0[s] = b[o + 1]! - h; x1[s] = b[o + 3]! + h; y1[s] = b[o + 4]! + h;
  }
  const touches = (s: number, t: number): boolean => x0[s]! <= x1[t]! && x0[t]! <= x1[s]! && y0[s]! <= y1[t]! && y0[t]! <= y1[s]!;
  for (let s = 0; s < m; s++) {
    if (s > 0 && s % SLICE === 0) yield;
    const ia = Math.floor(x0[s]! / cell);
    const ib = Math.floor(x1[s]! / cell);
    const ja = Math.floor(y0[s]! / cell);
    const jb = Math.floor(y1[s]! / cell);
    for (let ix = ia; ix <= ib; ix++) {
      for (let iy = ja; iy <= jb; iy++) {
        const key = ix * K + iy;
        const c = grid.get(key);
        if (!c) { grid.set(key, { l: [s], uni: true }); continue; }
        const list = c.l;
        if (c.uni) {
          for (let q = list.length - 1; q >= 0; q--) { const t = list[q]!; if (touches(s, t)) { d.union(s, t); break; } }
        } else {
          for (let q = 0; q < list.length; q++) {
            const t = list[q]!;
            if (touches(s, t) && d.find(s) !== d.find(t)) d.union(s, t);
          }
        }
        const rs = d.find(s);
        if (c.uni) c.uni = d.find(list[0]!) === rs;
        else {
          let uni = true;
          for (let q = 0; q < list.length; q++) if (d.find(list[q]!) !== rs) { uni = false; break; }
          c.uni = uni;
        }
        list.push(s);
      }
    }
  }
  const root = new Int32Array(m);
  for (let s = 0; s < m; s++) root[s] = d.find(s);
  return root;
}

interface Comp { seeds: number[]; box: Plan }

function* components(input: PartitionInput, seeds: number[], root: Int32Array): Generator<void, Comp[]> {
  const b = input.boxes;
  const byRoot = new Map<number, Comp>();
  for (let s = 0; s < seeds.length; s++) {
    if (s > 0 && s % SLICE === 0) yield;
    let c = byRoot.get(root[s]!);
    if (!c) { c = { seeds: [], box: [Infinity, Infinity, -Infinity, -Infinity] }; byRoot.set(root[s]!, c); }
    const i = seeds[s]!;
    c.seeds.push(i);
    const o = i * 6;
    if (b[o]! < c.box[0]) c.box[0] = b[o]!;
    if (b[o + 1]! < c.box[1]) c.box[1] = b[o + 1]!;
    if (b[o + 3]! > c.box[2]) c.box[2] = b[o + 3]!;
    if (b[o + 4]! > c.box[3]) c.box[3] = b[o + 4]!;
  }
  return [...byRoot.values()];
}

const isBig = (c: Comp, total: number): boolean => c.seeds.length >= MIN_SEEDS && c.seeds.length >= 0.01 * total;

/** Number of clusters at a gap, small ones not counted (they join or become `Other`). */
function* clusterCount(input: PartitionInput, seeds: number[], gap: number): Generator<void, number> {
  if (seeds.length === 0) return 0;
  return (yield* components(input, seeds, yield* unionSeeds(input, seeds, gap))).filter((c) => isBig(c, seeds.length)).length;
}

/** Crossings of the first-family U and V axes of every straight grid, for `near C / 3` names. */
function gridCrossings(input: PartitionInput): Array<{ x: number; y: number; u: string; v: string }> {
  const out: Array<{ x: number; y: number; u: string; v: string }> = [];
  for (const g of input.spatial?.grids ?? []) {
    if (g.curved) continue;
    for (const u of g.u) {
      for (const v of g.v) {
        const r1x = u.b[0] - u.a[0]; const r1y = u.b[1] - u.a[1];
        const r2x = v.b[0] - v.a[0]; const r2y = v.b[1] - v.a[1];
        const den = r1x * r2y - r1y * r2x;
        if (Math.abs(den) < 1e-9) continue;
        const t = ((v.a[0] - u.a[0]) * r2y - (v.a[1] - u.a[1]) * r2x) / den;
        out.push({ x: u.a[0] + t * r1x, y: u.a[1] + t * r1y, u: u.tag, v: v.tag });
      }
    }
  }
  return out;
}

export function* xyClustersSteps(input: PartitionInput, params: PartitionParams, hints: XyHints = {}): Generator<void, XyResult> {
  const n = input.globalIds.length;
  const b = input.boxes;
  const gap0 = Math.max(0.5, params.clusterGap);
  const assign = new Int32Array(n).fill(-1);
  const fail = (why: string, counts: ClusterCounts | null, seedsN: number): XyResult => ({ assign, drafts: [], confidence: 0, skipped: why, counts, seeds: seedsN, interconnecting: 0 });

  const found = yield* findSeeds(input, params.seedMaxLength);
  yield;
  if (found.seeds.length === 0) return fail('no compact elements to seed clusters', null, 0);
  // 1. the anchors at the set gap. 2. when they are one cluster (or one holds most), look for pipe racks among the steel and leave those out.
  // 3. when it is still so, lower the gap step by step: a plant is often packed tighter than the default (units 3 to 6 m apart, joined by their foundations).
  let rack: Uint8Array = new Uint8Array(n);
  let seeds = found.seeds;
  let gap = gap0;
  let comps = yield* components(input, seeds, yield* unionSeeds(input, seeds, gap));
  yield;
  const sorted = (c: Comp[]): void => { c.sort((x, y) => y.seeds.length - x.seeds.length || x.box[0] - y.box[0] || x.box[1] - y.box[1]); };
  sorted(comps);
  let total = seeds.length;
  const degenerate = (c: Comp[]): boolean => { const bg = c.filter((x) => isBig(x, total)); return bg.length < 2 || bg[0]!.seeds.length > DOMINANT * total; };
  if (degenerate(comps)) {
    const r = yield* findRacks(input, gap0);
    yield;
    if (r.some((v) => v === 1)) {
      rack = r;
      seeds = found.seeds.filter((i) => !rack[i]);
      total = seeds.length;
      if (seeds.length === 0) return fail('no compact elements to seed clusters', null, 0);
      comps = yield* components(input, seeds, yield* unionSeeds(input, seeds, gap));
      yield;
      sorted(comps);
    }
  }
  if (degenerate(comps)) {
    for (const f of LOWER_GAPS) {
      const g = Math.max(MIN_GAP, gap0 * f);
      if (g >= gap) continue;
      const c = yield* components(input, seeds, yield* unionSeeds(input, seeds, g));
      yield;
      sorted(c);
      const bg = c.filter((x) => isBig(x, total));
      if (bg.length >= 2 && bg.length <= MAX_LOWERED && bg[0]!.seeds.length <= ACCEPT_SHARE * total) { gap = g; comps = c; break; }
    }
  }
  const big = comps.filter((c) => isBig(c, total));
  const small = comps.filter((c) => !isBig(c, total));
  const half = yield* clusterCount(input, seeds, gap / 2);
  const twice = yield* clusterCount(input, seeds, gap * 2);
  const counts: ClusterCounts = { half, at: big.length, twice };
  yield;
  const lowest = Math.max(MIN_GAP, gap0 * LOWER_GAPS[LOWER_GAPS.length - 1]!);
  if (big.length < 2) return fail(big.length === 0 ? 'no cluster of at least 5 seeds' : `one cluster only at a gap of ${gap0} m${lowest < gap0 ? ` or any gap down to ${lowest} m` : ''}: the plant is connected`, counts, total);
  if (big.length > MAX_CLUSTERS) return fail(`more than ${MAX_CLUSTERS} clusters at a gap of ${gap} m`, counts, total);

  // small clusters join the nearest big one within 3 gaps, else Other. Distances use the bounds before any joining.
  const fixedBox = big.map((c) => [...c.box] as Plan);
  const members: number[][] = big.map((c) => [...c.seeds]);
  const other: number[] = [];
  for (const sc of small) {
    let best = -1;
    let bd = 3 * gap;
    for (let k = 0; k < big.length; k++) { const dd = planDist(sc.box, fixedBox[k]!); if (dd <= bd && (best < 0 || dd < bd)) { best = k; bd = dd; } }
    if (best >= 0) {
      members[best]!.push(...sc.seeds);
      const bx = big[best]!.box;
      bx[0] = Math.min(bx[0], sc.box[0]); bx[1] = Math.min(bx[1], sc.box[1]); bx[2] = Math.max(bx[2], sc.box[2]); bx[3] = Math.max(bx[3], sc.box[3]);
    } else other.push(...sc.seeds);
  }
  const K = big.length;
  const memberOf = new Int32Array(n).fill(-2); // -2: not yet placed, -1: Other, -3: Interconnecting, -4: Site / utilities
  for (let k = 0; k < K; k++) for (const i of members[k]!) memberOf[i] = k;
  for (const i of other) memberOf[i] = -1;
  const cb = big.map((c) => c.box);

  // anchors by owner, in a hash grid: the connectors look up their neighbours there
  const inter: number[] = [];
  const site: number[] = [];
  const isSeed = new Uint8Array(n);
  for (const i of seeds) isSeed[i] = 1;
  const reach = gap / 2;
  const cellSize = Math.max(reach, 1);
  const GK = 4194304;
  const grid = new Map<number, number[]>();
  // anchors in compact arrays: box and owner (a cluster, or -3 for the rack); `Other` anchors attract nothing and are left out
  const ax0: number[] = []; const ay0: number[] = []; const ax1: number[] = []; const ay1: number[] = []; const aow: number[] = [];
  const put = (i: number, owner: number): void => {
    const o = i * 6;
    if (!Number.isFinite(b[o]! + b[o + 1]! + b[o + 3]! + b[o + 4]!)) return;
    const id = aow.length;
    ax0.push(b[o]!); ay0.push(b[o + 1]!); ax1.push(b[o + 3]!); ay1.push(b[o + 4]!); aow.push(owner);
    const ia = Math.floor(b[o]! / cellSize); const ib = Math.floor(b[o + 3]! / cellSize);
    const ja = Math.floor(b[o + 1]! / cellSize); const jb = Math.floor(b[o + 4]! / cellSize);
    for (let ix = ia; ix <= ib; ix++) for (let iy = ja; iy <= jb; iy++) { const key = ix * GK + iy; const l = grid.get(key); if (l) l.push(id); else grid.set(key, [id]); }
  };
  for (const i of seeds) if (memberOf[i]! >= 0) put(i, memberOf[i]!);
  for (let i = 0; i < n; i++) if (rack[i]) { memberOf[i] = -3; inter.push(i); put(i, -3); }
  yield;

  // every other element: Interconnecting when it overlaps two or more clusters by over 25 % each, or when it reaches the anchors of two owners
  // (clusters or the rack); else the owner of the nearest anchor within `reach`; else Site / utilities
  const seen = new Int32Array(aow.length).fill(-1);
  for (let i = 0; i < n; i++) {
    if (i > 0 && i % SLICE === 0) yield;
    if (isSeed[i] || rack[i]) continue;
    const o = i * 6;
    const ex0 = b[o]!; const ey0 = b[o + 1]!; const ex1 = b[o + 3]!; const ey1 = b[o + 4]!;
    if (!Number.isFinite(ex0 + ey0 + ex1 + ey1)) continue;
    const dx = ex1 - ex0;
    const dy = ey1 - ey0;
    let hits = 0;
    for (let k = 0; k < K; k++) {
      const c = cb[k]!;
      const ox = Math.min(ex1, c[2]) - Math.max(ex0, c[0]);
      const oy = Math.min(ey1, c[3]) - Math.max(ey0, c[1]);
      if (ox >= 0 && oy >= 0) {
        const fx = dx > 1e-6 ? ox / dx : 1;
        const fy = dy > 1e-6 ? oy / dy : 1;
        if (fx * fy > OVERLAP_SHARE) hits++;
      }
    }
    if (hits >= 2 && Math.hypot(dx, dy) >= reach) { memberOf[i] = -3; inter.push(i); continue; }
    // the two nearest owners among the anchors within reach
    let bestOwner = -9;
    let bestD = Infinity;
    let second = -9;
    let secondD = Infinity;
    const ia = Math.floor((ex0 - reach) / cellSize); const ib = Math.floor((ex1 + reach) / cellSize);
    const ja = Math.floor((ey0 - reach) / cellSize); const jb = Math.floor((ey1 + reach) / cellSize);
    for (let ix = ia; ix <= ib; ix++) {
      for (let iy = ja; iy <= jb; iy++) {
        const l = grid.get(ix * GK + iy);
        if (!l) continue;
        for (let q = 0; q < l.length; q++) {
          const a = l[q]!;
          if (seen[a] === i) continue;
          seen[a] = i;
          const ddx = Math.max(0, ex0 - ax1[a]!, ax0[a]! - ex1);
          if (ddx > reach) continue;
          const ddy = Math.max(0, ey0 - ay1[a]!, ay0[a]! - ey1);
          if (ddy > reach) continue;
          const d = Math.hypot(ddx, ddy);
          if (d > reach) continue;
          const ow = aow[a]!;
          if (ow === bestOwner) { if (d < bestD) bestD = d; } else if (ow === second) { if (d < secondD) secondD = d; if (secondD < bestD) { second = bestOwner; secondD = bestD; bestOwner = ow; bestD = d; } } else if (d < bestD) { second = bestOwner; secondD = bestD; bestOwner = ow; bestD = d; } else if (d < secondD) { second = ow; secondD = d; }
        }
      }
    }
    if (bestOwner === -9) { memberOf[i] = -4; site.push(i); continue; }
    if (second !== -9 && Math.hypot(dx, dy) >= reach / 2 && bestD > 0) { memberOf[i] = -3; inter.push(i); continue; }
    if (bestOwner === -3) { memberOf[i] = -3; inter.push(i); } else { memberOf[i] = bestOwner; members[bestOwner]!.push(i); }
  }
  yield;

  // drafts: clusters by position first (the numbering is decided by stableKeys), then Other, Interconnecting and Site / utilities
  const names = nameClusters(input, K, members, cb, hints);
  const drafts: CellDraft[] = [];
  const draftOf = new Int32Array(K + 3);
  for (let k = 0; k < K; k++) {
    draftOf[k] = drafts.length;
    let z0 = Infinity;
    let z1 = -Infinity;
    for (const i of members[k]!) { const lo = b[i * 6 + 2]!; const hi = b[i * 6 + 5]!; if (lo < z0) z0 = lo; if (hi > z1) z1 = hi; }
    if (!Number.isFinite(z0 + z1)) { z0 = 0; z1 = 0; }
    const box: Box6 = [cb[k]![0], cb[k]![1], z0, cb[k]![2], cb[k]![3], z1];
    drafts.push({ name: names[k]!.name, naming: names[k]!.naming, members: members[k]!, box });
  }
  if (other.length > 0) { draftOf[K] = drafts.length; drafts.push({ name: 'Other', naming: 'auto', members: other, fixedKey: OTHER_KEY }); }
  if (inter.length > 0) { draftOf[K + 1] = drafts.length; drafts.push({ name: 'Interconnecting', naming: 'auto', members: inter, fixedKey: INTERCONNECTING_KEY }); }
  if (site.length > 0) { draftOf[K + 2] = drafts.length; drafts.push({ name: 'Site / utilities', naming: 'auto', members: site, fixedKey: SITE_KEY }); }
  yield;
  for (let i = 0; i < n; i++) {
    if (i > 0 && i % SLICE === 0) yield;
    const m = memberOf[i]!;
    if (m >= 0) assign[i] = draftOf[m]!;
    else if (m === -1) assign[i] = draftOf[K]!;
    else if (m === -3) assign[i] = draftOf[K + 1]!;
    else if (m === -4) assign[i] = draftOf[K + 2]!;
  }
  const stable = counts.half === counts.at && counts.twice === counts.at;
  const partly = counts.half === counts.at || counts.twice === counts.at;
  return { assign, drafts, confidence: stable ? 1 : partly ? 0.6 : 0.3, skipped: null, counts, seeds: total, interconnecting: inter.length };
}

type Naming = { name: string; naming: 'tag' | 'grid' | 'auto' };

const TAG_IN_TEXT = /\b[A-Z]{1,4}-?[0-9]{2,4}[A-Z]?\b/;
const PART_WORDS = new Set(['wall', 'walls', 'door', 'doors', 'window', 'windows', 'roof', 'slab', 'floor', 'north', 'south', 'east', 'west', 'n', 's', 'e', 'w', 'i', 'internal', 'external', 'partition']);
const COLUMN_NAME = /\b(column|tower|stripper|absorber|fractionator|splitter|distillation)\b/i;
const CLS = {
  pump: /^ifcpump$/i, exchanger: /^ifc(heatexchanger|boiler|condenser|evaporator|chiller|coolingtower)$/i, tank: /^ifctank$/i, compressor: /^ifc(compressor|turbine)$/i,
  building: /^ifc(wall|wallstandardcase|curtainwall|roof|door|window|stair|stairflight)$/i,
};

/** The engineering tag of an element: the stored tag, else a tag-like text inside its name. */
function tagFor(input: PartitionInput, i: number): string | undefined {
  const t = input.tags[i];
  if (t) return t;
  return TAG_IN_TEXT.exec(input.names[i] ?? '')?.[0];
}

/** "Control building wall S" gives "Control building": the name of the walls without the words for a part. */
function buildingName(input: PartitionInput, ids: readonly number[]): string {
  const tally = new Map<string, number>();
  for (const i of ids) {
    if (!/^ifc(wall|wallstandardcase|roof|curtainwall)$/i.test(input.classes[i] ?? '')) continue;
    const words = (input.names[i] ?? '').trim().split(/\s+/).filter(Boolean);
    while (words.length > 1 && PART_WORDS.has(words[words.length - 1]!.toLowerCase())) words.pop();
    const t = words.join(' ');
    if (t) tally.set(t, (tally.get(t) ?? 0) + 1);
  }
  let best = '';
  let bn = 0;
  for (const [t, c] of [...tally.entries()].sort((a, c2) => (a[0] < c2[0] ? -1 : 1))) if (c > bn) { bn = c; best = t; }
  if (!best || /^(wall|walls|roof)$/i.test(best)) return 'Building';
  return best.charAt(0).toUpperCase() + best.slice(1);
}

/** A sensible name for what a cluster holds: its dominant equipment, else the tag prefix or grid it shares. '' when nothing fits. */
function nameByContent(input: PartitionInput, ids: readonly number[], b: Float64Array): string {
  let pumps = 0; let exch = 0; let tanks = 0; let comps = 0; let bld = 0;
  let column: number | undefined;
  for (const i of ids) {
    const c = input.classes[i] ?? '';
    if (CLS.pump.test(c)) pumps++;
    else if (CLS.exchanger.test(c)) exch++;
    else if (CLS.tank.test(c)) {
      tanks++;
      const h = b[i * 6 + 5]! - b[i * 6 + 2]!;
      const foot = Math.max(b[i * 6 + 3]! - b[i * 6]!, b[i * 6 + 4]! - b[i * 6 + 1]!);
      if (column === undefined && (COLUMN_NAME.test(input.names[i] ?? '') || (h >= 10 && h >= 3 * foot))) column = i;
    } else if (CLS.compressor.test(c)) comps++;
    else if (CLS.building.test(c)) bld++;
  }
  const equipment = pumps + exch + tanks + comps;
  if (column !== undefined) { const t = tagFor(input, column); return t ? `Column area (${t})` : 'Column area'; }
  if (tanks >= 2 && tanks >= pumps + exch) return 'Tank farm';
  if (comps > 0 && comps >= pumps) return 'Compressor';
  if (bld >= 3 && bld >= equipment) return buildingName(input, ids);
  if (pumps + exch > 0) return pumps > 0 && exch > 0 ? 'Pump and exchanger area' : pumps > 0 ? 'Pump area' : 'Exchanger area';
  if (tanks > 0) return 'Vessel area';
  return '';
}

function nameClusters(input: PartitionInput, K: number, members: number[][], cb: Plan[], hints: XyHints): Naming[] {
  const out: Naming[] = [];
  const crossings = gridCrossings(input);
  for (let k = 0; k < K; k++) {
    // 1. the unit tag prefix that at least 60 % of the tagged members share
    if (hints.tagUnit && hints.tagged) {
      const tally = new Map<number, number>();
      let tagged = 0;
      for (const i of members[k]!) {
        if (!hints.tagged[i]) continue;
        tagged++;
        const v = hints.tagUnit.assign[i]!;
        if (v >= 0) tally.set(v, (tally.get(v) ?? 0) + 1);
      }
      let bestV = -1;
      let bestN = 0;
      for (const [v, c] of [...tally.entries()].sort((a, c2) => a[0] - c2[0])) if (c > bestN) { bestN = c; bestV = v; }
      if (tagged > 0 && bestV >= 0 && bestN >= 0.6 * tagged) { out.push({ name: hints.tagUnit.names[bestV]!, naming: 'tag' }); continue; }
    }
    // 2. what the cluster holds: its dominant equipment or building
    const byContent = nameByContent(input, members[k]!, input.boxes);
    if (byContent) { out.push({ name: byContent, naming: 'auto' }); continue; }
    // 3. nearest grid crossing of the centroid
    if (crossings.length > 0) {
      const cx = (cb[k]![0] + cb[k]![2]) / 2;
      const cy = (cb[k]![1] + cb[k]![3]) / 2;
      let best = crossings[0]!;
      let bd = Infinity;
      for (const c of crossings) { const dd = Math.hypot(c.x - cx, c.y - cy); if (dd < bd) { bd = dd; best = c; } }
      out.push({ name: `near ${best.u} / ${best.v}`, naming: 'grid' });
      continue;
    }
    out.push({ name: '', naming: 'auto' });
  }
  // two clusters with one name get the tag of their first equipment in brackets, else a number
  const seen = new Map<string, number[]>();
  out.forEach((o, k) => { if (o.name) { const l = seen.get(o.name); if (l) l.push(k); else seen.set(o.name, [k]); } });
  for (const [name, ks] of seen) {
    if (ks.length < 2) continue;
    ks.forEach((k, j) => {
      const lead = members[k]!.find((i) => EQUIPMENT.test(input.classes[i] ?? '') && tagFor(input, i));
      const t = lead !== undefined ? tagFor(input, lead) : undefined;
      out[k]!.name = t && !seen.get(`${name} (${t})`) ? `${name} (${t})` : `${name} ${j + 1}`;
    });
  }
  // 4. Area N: the number is the key, decided by stableKeys; the empty name is filled by compute from the key
  return out;
}

/** Cluster cells that got no name from a tag or a grid are called `Area <key>`, once the key is known. A user name is never touched. */
export function fillAreaNames<T extends { key: string; name: string; naming: string }>(cells: T[]): void {
  for (const c of cells) if (c.naming === 'auto' && c.name === '') c.name = `Area ${c.key}`;
}
