// XY clusters (design 4.6): union-find on the footprints of compact SEED elements only; long elements (pipes, trays, paving) are attached
// afterwards or put in `Interconnecting`, so that a pipe rack does not merge a plant into one cluster. Pure, deterministic, no DOM.
// Generator: yields every 10,000 elements so that the caller can slice the work.

import type { CellDraft } from './stableKeys';
import type { Box6, PartitionInput, PartitionParams } from './types';

export const OTHER_KEY = 'other';
export const INTERCONNECTING_KEY = 'interconnecting';
export const MIN_SEEDS = 5;
export const MAX_CLUSTERS = 60;
const SLICE = 4096;
const OVERLAP_SHARE = 0.25;

/** Classes that never seed a cluster: runs of pipe, duct, cable and carrier, civil and geographic elements. */
const NOT_SEED = /^ifc(pipe|duct|cable|cablecarrier)(segment|fitting)|^ifc(civil|geographic)element/i;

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

/** Seeds: compact, valid, and not a run-type class. Returns element indices in order. */
function* findSeeds(input: PartitionInput, maxLen: number): Generator<void, number[]> {
  const b = input.boxes;
  const out: number[] = [];
  for (let i = 0; i < input.globalIds.length; i++) {
    if (i > 0 && i % SLICE === 0) yield;
    const o = i * 6;
    const dx = b[o + 3]! - b[o]!;
    const dy = b[o + 4]! - b[o + 1]!;
    if (!Number.isFinite(dx + dy + b[o]! + b[o + 1]!)) continue;
    if (Math.hypot(dx, dy) > maxLen) continue;
    if (NOT_SEED.test(input.classes[i] ?? '')) continue;
    out.push(i);
  }
  return out;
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
  const gap = Math.max(0.5, params.clusterGap);
  const assign = new Int32Array(n).fill(-1);
  const fail = (why: string, counts: ClusterCounts | null, seedsN: number): XyResult => ({ assign, drafts: [], confidence: 0, skipped: why, counts, seeds: seedsN, interconnecting: 0 });

  const seeds = yield* findSeeds(input, params.seedMaxLength);
  yield;
  if (seeds.length === 0) return fail('no compact elements to seed clusters', null, 0);
  const comps = yield* components(input, seeds, yield* unionSeeds(input, seeds, gap));
  yield;
  const total = seeds.length;
  comps.sort((x, y) => y.seeds.length - x.seeds.length || x.box[0] - y.box[0] || x.box[1] - y.box[1]);
  const big = comps.filter((c) => isBig(c, total));
  const small = comps.filter((c) => !isBig(c, total));
  const half = yield* clusterCount(input, seeds, gap / 2);
  const twice = yield* clusterCount(input, seeds, gap * 2);
  const counts: ClusterCounts = { half, at: big.length, twice };
  yield;
  if (big.length < 2) return fail(big.length === 0 ? 'no cluster of at least 5 seeds' : `one cluster only at a gap of ${gap} m: the plant is connected`, counts, total);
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
  const memberOf = new Int32Array(n).fill(-2); // -2: not yet placed, -1: Other, -3: Interconnecting
  for (let k = 0; k < K; k++) for (const i of members[k]!) memberOf[i] = k;
  for (const i of other) memberOf[i] = -1;
  const cb = big.map((c) => c.box);

  // every non-seed: Interconnecting when it overlaps two or more clusters by over 25 % each, else the cluster that holds its centre
  const inter: number[] = [];
  const isSeed = new Uint8Array(n);
  for (const i of seeds) isSeed[i] = 1;
  const nearGap = gap;
  for (let i = 0; i < n; i++) {
    if (i > 0 && i % SLICE === 0) yield;
    if (isSeed[i]) continue;
    const o = i * 6;
    const ex0 = b[o]!; const ey0 = b[o + 1]!; const ex1 = b[o + 3]!; const ey1 = b[o + 4]!;
    if (!Number.isFinite(ex0 + ey0 + ex1 + ey1)) continue;
    const dx = ex1 - ex0;
    const dy = ey1 - ey0;
    let hits = 0;
    let holder = -1;
    const cx = (ex0 + ex1) / 2;
    const cy = (ey0 + ey1) / 2;
    let nearest = -1;
    let nd = nearGap;
    for (let k = 0; k < K; k++) {
      const c = cb[k]!;
      const ox = Math.min(ex1, c[2]) - Math.max(ex0, c[0]);
      const oy = Math.min(ey1, c[3]) - Math.max(ey0, c[1]);
      if (ox >= 0 && oy >= 0) {
        const fx = dx > 1e-6 ? ox / dx : 1;
        const fy = dy > 1e-6 ? oy / dy : 1;
        if (fx * fy > OVERLAP_SHARE) hits++;
      }
      if (holder < 0 && cx >= c[0] && cx <= c[2] && cy >= c[1] && cy <= c[3]) holder = k;
      else if (holder < 0) { const dd = Math.hypot(Math.max(0, c[0] - cx, cx - c[2]), Math.max(0, c[1] - cy, cy - c[3])); if (dd < nd) { nd = dd; nearest = k; } }
    }
    if (hits >= 2) { memberOf[i] = -3; inter.push(i); } else if (holder >= 0) { memberOf[i] = holder; members[holder]!.push(i); } else if (nearest >= 0) { memberOf[i] = nearest; members[nearest]!.push(i); }
  }
  yield;

  // drafts: clusters by position first (the numbering is decided by stableKeys), then Other and Interconnecting
  const names = nameClusters(input, K, members, cb, hints);
  const drafts: CellDraft[] = [];
  const draftOf = new Int32Array(K + 2);
  for (let k = 0; k < K; k++) {
    draftOf[k] = drafts.length;
    let z0 = Infinity;
    let z1 = -Infinity;
    for (const i of members[k]!) { const lo = b[i * 6 + 2]!; const hi = b[i * 6 + 5]!; if (lo < z0) z0 = lo; if (hi > z1) z1 = hi; }
    if (!Number.isFinite(z0 + z1)) { z0 = 0; z1 = 0; }
    const box: Box6 = [cb[k]![0], cb[k]![1], z0, cb[k]![2], cb[k]![3], z1];
    drafts.push({ name: names[k]!.name, naming: names[k]!.naming, members: members[k]!, box });
  }
  const otherAll = other;
  if (otherAll.length > 0) { draftOf[K] = drafts.length; drafts.push({ name: 'Other', naming: 'auto', members: otherAll, fixedKey: OTHER_KEY }); }
  if (inter.length > 0) { draftOf[K + 1] = drafts.length; drafts.push({ name: 'Interconnecting', naming: 'auto', members: inter, fixedKey: INTERCONNECTING_KEY }); }
  yield;
  for (let i = 0; i < n; i++) {
    if (i > 0 && i % SLICE === 0) yield;
    const m = memberOf[i]!;
    if (m >= 0) assign[i] = draftOf[m]!;
    else if (m === -1) assign[i] = draftOf[K]!;
    else if (m === -3) assign[i] = draftOf[K + 1]!;
  }
  const stable = counts.half === counts.at && counts.twice === counts.at;
  const partly = counts.half === counts.at || counts.twice === counts.at;
  return { assign, drafts, confidence: stable ? 1 : partly ? 0.6 : 0.3, skipped: null, counts, seeds: total, interconnecting: inter.length };
}

function nameClusters(input: PartitionInput, K: number, members: number[][], cb: Plan[], hints: XyHints): Array<{ name: string; naming: 'tag' | 'grid' | 'auto' }> {
  const out: Array<{ name: string; naming: 'tag' | 'grid' | 'auto' }> = [];
  const crossings = gridCrossings(input);
  for (let k = 0; k < K; k++) {
    // 1. tag prefix shared by at least 60 % of the tagged members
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
    // 2. nearest grid crossing of the centroid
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
  // 3. Area N: the number is the key, decided by stableKeys; the empty name is filled by compute from the key
  return out;
}

/** Cluster cells that got no name from a tag or a grid are called `Area <key>`, once the key is known. A user name is never touched. */
export function fillAreaNames<T extends { key: string; name: string; naming: string }>(cells: T[]): void {
  for (const c of cells) if (c.naming === 'auto' && c.name === '') c.name = `Area ${c.key}`;
}
