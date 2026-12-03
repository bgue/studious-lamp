// Stable keys for derived cells (design 4.7). Pure, deterministic, no DOM.
//
// A derived cell (xy cluster, elevation band, tag prefix) is described by a `CellDraft` (who is in it). `assignKeys` turns the drafts of one
// scheme into `PartitionCell`s with keys, member hashes and sketches, matched to the cells of the previous run:
//   0. a draft with a `fixedKey` (tag prefix value, `other`, `interconnecting`) keeps it;
//   1. equal member hash: same key at once (the "unchanged" shortcut);
//   2. bands only: same parent, level within 0.3 m;
//   3. overlap of the bottom-16 sketches (Jaccard estimate at least 0.5), greedy by descending overlap, ties by centroid distance, then key;
//   4. an unmatched draft takes `next` (which only counts up); an unmatched stored cell is kept as `retired`; a `user` name always survives.

import { sha256HexSync } from '../ledger/sha256';
import type { Box6, CellNaming, PartitionCell, StoredScheme } from './types';

export const SKETCH_SIZE = 16;
export const MATCH_MIN_JACCARD = 0.5;
export const LEVEL_MATCH_M = 0.3;

/** FNV-1a over the UTF-16 code units, 32 bit. */
export function fnv1a(s: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return h >>> 0;
}

const hex8 = (n: number): string => n.toString(16).padStart(8, '0');

/** FNV-1a of every GlobalId, computed once per run and shared by the sketches and the set hash. */
export function fnvTable(gids: readonly string[]): Uint32Array {
  const t = new Uint32Array(gids.length);
  for (let i = 0; i < gids.length; i++) t[i] = fnv1a(gids[i]!);
  return t;
}

/** The 16 smallest distinct FNV-1a values of the members, as 8 hex digits each, ascending. */
export function sketchOf(fnv: Uint32Array, members: ArrayLike<number>): string[] {
  const best: number[] = [];
  for (let k = 0; k < members.length; k++) {
    const v = fnv[members[k]!]!;
    if (best.length === SKETCH_SIZE && v >= best[SKETCH_SIZE - 1]!) continue;
    let p = best.length;
    while (p > 0 && best[p - 1]! > v) p--;
    if (best[p] === v || (p > 0 && best[p - 1] === v)) continue;
    best.splice(p, 0, v);
    if (best.length > SKETCH_SIZE) best.pop();
  }
  return best.map(hex8);
}

/** First 16 hex digits of the sha256 of the sorted member GlobalIds joined by a line feed. */
export function memberHashOf(gids: readonly string[], members: ArrayLike<number>): string {
  const ids: string[] = new Array(members.length);
  for (let k = 0; k < members.length; k++) ids[k] = gids[members[k]!]!;
  ids.sort();
  return sha256HexSync(ids.join('\n')).slice(0, 16);
}

/** Bottom-k estimate of the Jaccard index of two member sets from their sketches. */
export function jaccardEstimate(a: readonly string[], b: readonly string[]): number {
  if (a.length === 0 && b.length === 0) return 1;
  if (a.length === 0 || b.length === 0) return 0;
  // the SKETCH_SIZE smallest values of the union, and the share of them that are in both
  let i = 0;
  let j = 0;
  let taken = 0;
  let both = 0;
  while (taken < SKETCH_SIZE && (i < a.length || j < b.length)) {
    const x = i < a.length ? a[i]! : null;
    const y = j < b.length ? b[j]! : null;
    if (x !== null && y !== null && x === y) { both++; i++; j++; } else if (y === null || (x !== null && x < y)) i++; else j++;
    taken++;
  }
  return taken === 0 ? 0 : both / taken;
}

/** Natural order of cell keys: numbers by value first, then text. */
export function compareKeys(a: string, b: string): number {
  const na = /^\d+$/.test(a);
  const nb = /^\d+$/.test(b);
  if (na && nb) return Number(a) - Number(b);
  if (na) return -1;
  if (nb) return 1;
  return a < b ? -1 : a > b ? 1 : 0;
}

export interface CellDraft {
  name: string;
  naming: CellNaming;
  members: ArrayLike<number>;
  /** A key that is not a number (tag prefix value, `other`). */
  fixedKey?: string;
  parent?: { scheme: string; key: string };
  box?: Box6;
  elevation?: number;
  station?: [number, number];
}

export interface AssignOptions {
  /** Elevation bands: match first by level within 0.3 m under the same parent. */
  levelMatch?: boolean;
}

export interface AssignResult {
  cells: PartitionCell[];
  /** Draft index to index in `cells`. */
  draftIndex: Int32Array;
  next: number;
  matched: number;
  added: number;
  retired: number;
}

/** The first unused number for a scheme: the stored counter, or one more than the largest number key in use. */
export function nextNumberFor(stored: StoredScheme | undefined, counter: number | undefined): number {
  let m = 0;
  for (const c of stored?.cells ?? []) if (/^\d+$/.test(c.key)) m = Math.max(m, Number(c.key));
  return Math.max(counter ?? 1, m + 1, 1);
}

const centre = (b: Box6 | undefined): [number, number] | null => (b ? [(b[0] + b[3]) / 2, (b[1] + b[4]) / 2] : null);

/** Members hashed between two yields of `assignKeysSteps`. */
export const KEYS_SLICE = 4000;

/** `assignKeys` for the sliced core: yields between drafts once about `KEYS_SLICE` members have been hashed. */
export function* assignKeysSteps(
  gids: readonly string[],
  fnv: Uint32Array,
  drafts: readonly CellDraft[],
  stored: StoredScheme | undefined,
  next: number,
  opts: AssignOptions = {},
): Generator<void, AssignResult> {
  const old = stored?.cells ?? [];
  const oldUsed = new Array<boolean>(old.length).fill(false);
  const keyOf = new Array<string | null>(drafts.length).fill(null);
  const memberHash: string[] = [];
  const sketch: string[][] = [];
  const minGid: string[] = [];
  let work = 0;
  for (const d of drafts) {
    memberHash.push(memberHashOf(gids, d.members));
    sketch.push(sketchOf(fnv, d.members));
    let m = '￿';
    for (let k = 0; k < d.members.length; k++) { const g = gids[d.members[k]!]!; if (g < m) m = g; }
    minGid.push(m);
    work += d.members.length + 1;
    if (work >= KEYS_SLICE) { work = 0; yield; }
  }
  const oldByKey = new Map<string, number>();
  old.forEach((c, i) => oldByKey.set(c.key, i));
  let matched = 0;
  const take = (d: number, o: number): void => { keyOf[d] = old[o]!.key; oldUsed[o] = true; matched++; };

  // 0. fixed keys
  drafts.forEach((d, di) => {
    if (d.fixedKey === undefined) return;
    keyOf[di] = d.fixedKey;
    const o = oldByKey.get(d.fixedKey);
    if (o !== undefined && !oldUsed[o]) { oldUsed[o] = true; matched++; }
  });

  // 1. equal member hash
  const byHash = new Map<string, number[]>();
  old.forEach((c, i) => { if (c.memberHash && !oldUsed[i] && !/^[^\d]/.test(c.key)) (byHash.get(c.memberHash) ?? byHash.set(c.memberHash, []).get(c.memberHash)!).push(i); });
  drafts.forEach((_d, di) => {
    if (keyOf[di] !== null) return;
    const list = byHash.get(memberHash[di]!);
    const o = list?.find((x) => !oldUsed[x]);
    if (o !== undefined) take(di, o);
  });

  // 2. level and parent (bands)
  if (opts.levelMatch) {
    const pairs: Array<{ d: number; o: number; diff: number }> = [];
    drafts.forEach((d, di) => {
      if (keyOf[di] !== null || d.elevation === undefined) return;
      old.forEach((c, oi) => {
        if (oldUsed[oi] || c.elevation === undefined || /^[^\d]/.test(c.key)) return;
        if ((c.parent?.key ?? '') !== (d.parent?.key ?? '')) return;
        const diff = Math.abs(c.elevation - d.elevation!);
        if (diff <= LEVEL_MATCH_M) pairs.push({ d: di, o: oi, diff });
      });
    });
    pairs.sort((a, b) => a.diff - b.diff || compareKeys(old[a.o]!.key, old[b.o]!.key) || a.d - b.d);
    for (const p of pairs) if (keyOf[p.d] === null && !oldUsed[p.o]) take(p.d, p.o);
  }

  // 3. sketch overlap
  const index = new Map<string, number[]>();
  old.forEach((c, oi) => {
    if (oldUsed[oi] || !c.sketch || /^[^\d]/.test(c.key)) return;
    for (const v of c.sketch) (index.get(v) ?? index.set(v, []).get(v)!).push(oi);
  });
  const cand: Array<{ d: number; o: number; j: number; dist: number }> = [];
  drafts.forEach((d, di) => {
    if (keyOf[di] !== null) return;
    const seen = new Set<number>();
    for (const v of sketch[di]!) for (const oi of index.get(v) ?? []) seen.add(oi);
    const cd = centre(d.box);
    for (const oi of seen) {
      if (oldUsed[oi]) continue;
      const j = jaccardEstimate(sketch[di]!, old[oi]!.sketch!);
      if (j < MATCH_MIN_JACCARD) continue;
      const co = centre(old[oi]!.box);
      const dist = cd && co ? Math.hypot(cd[0] - co[0], cd[1] - co[1]) : 0;
      cand.push({ d: di, o: oi, j, dist });
    }
  });
  cand.sort((a, b) => b.j - a.j || a.dist - b.dist || compareKeys(old[a.o]!.key, old[b.o]!.key) || (minGid[a.d]! < minGid[b.d]! ? -1 : 1));
  for (const c of cand) if (keyOf[c.d] === null && !oldUsed[c.o]) take(c.d, c.o);

  // 4. new numbers: the larger cell first, then the smaller GlobalId, so that the numbering does not depend on the element order
  const fresh = drafts.map((_d, di) => di).filter((di) => keyOf[di] === null);
  fresh.sort((a, b) => drafts[b]!.members.length - drafts[a]!.members.length || (minGid[a]! < minGid[b]! ? -1 : minGid[a]! > minGid[b]! ? 1 : 0));
  for (const di of fresh) keyOf[di] = String(next++);

  const cells: PartitionCell[] = drafts.map((d, di) => {
    const key = keyOf[di]!;
    const o = oldByKey.get(key);
    const prev = o !== undefined ? old[o]! : undefined;
    const keepName = prev?.naming === 'user';
    const c: PartitionCell = {
      key,
      name: keepName ? prev!.name : d.name,
      naming: keepName ? 'user' : d.naming,
      count: d.members.length,
      memberHash: memberHash[di],
      sketch: sketch[di],
    };
    if (d.parent) c.parent = d.parent;
    if (d.box) c.box = d.box;
    if (d.elevation !== undefined) c.elevation = d.elevation;
    if (d.station) c.station = d.station;
    return c;
  });
  const order = cells.map((_c, i) => i).sort((a, b) => compareKeys(cells[a]!.key, cells[b]!.key));
  const draftIndex = new Int32Array(drafts.length);
  const sorted: PartitionCell[] = [];
  order.forEach((di, pos) => { sorted.push(cells[di]!); draftIndex[di] = pos; });

  // unmatched stored cells stay, retired
  let retired = 0;
  const used = new Set(sorted.map((c) => c.key));
  const rest = old.map((c, i) => ({ c, i })).filter(({ c, i }) => !oldUsed[i] && !used.has(c.key));
  rest.sort((a, b) => compareKeys(a.c.key, b.c.key));
  for (const { c } of rest) {
    if (!c.retired) retired++;
    sorted.push({ ...c, count: 0, retired: true });
  }
  return { cells: sorted, draftIndex, next, matched, added: fresh.length, retired };
}

export function assignKeys(gids: readonly string[], fnv: Uint32Array, drafts: readonly CellDraft[], stored: StoredScheme | undefined, next: number, opts: AssignOptions = {}): AssignResult {
  const g = assignKeysSteps(gids, fnv, drafts, stored, next, opts);
  for (;;) { const r = g.next(); if (r.done) return r.value; }
}

/** Build drafts from a per-element value index (-1 for none): one draft per value in `names`. */
export function draftsFromAssign(assign: ArrayLike<number>, names: readonly string[], naming: CellNaming, fixed?: (v: number) => string | undefined): { drafts: CellDraft[]; draftOfValue: Int32Array } {
  const buckets: number[][] = names.map(() => []);
  for (let i = 0; i < assign.length; i++) { const v = assign[i]!; if (v >= 0) buckets[v]!.push(i); }
  const drafts: CellDraft[] = [];
  const draftOfValue = new Int32Array(names.length).fill(-1);
  names.forEach((name, v) => {
    if (buckets[v]!.length === 0) return;
    draftOfValue[v] = drafts.length;
    const d: CellDraft = { name, naming, members: buckets[v]! };
    const f = fixed?.(v);
    if (f !== undefined) d.fixedKey = f;
    drafts.push(d);
  });
  return { drafts, draftOfValue };
}
