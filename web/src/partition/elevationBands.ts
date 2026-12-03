// Elevation bands (design 4.5): deck levels found as peaks of the deck-area histogram over top z, per unit cell when the unit has at least
// 30 deck candidates, else for the whole model. Pure, deterministic, no DOM.

import type { CellDraft } from './stableKeys';
import type { Box6, PartitionInput, PartitionParams } from './types';

export const BAND_MIN_UNIT_CANDIDATES = 30;
const BIN = 0.05;
const HALF = 3; // +-0.15 m
const MIN_PEAK_AREA = 10;
const MIN_PEAK_SHARE = 0.02;
const MAX_THICK = 0.6;
const MIN_AREA = 2;
const LEVEL_TOL = 0.3;

const DECK_CLASS = /^ifc(slab|plate|roof|covering)/i;
const DECK_NAME = /deck|grating|platform|floor/i;

export interface UnitGrouping { schemeId: string; cellOf: Int32Array; keys: readonly string[] }

export interface BandsResult {
  /** Per element: index into `drafts`, or -1. */
  assign: Int32Array;
  drafts: CellDraft[];
  confidence: number;
  candidates: number;
  skipped: string | null;
}

export interface Peak { z: number; weight: number }

/** Deck candidate test on one element. */
export function isDeckCandidate(input: PartitionInput, i: number): boolean {
  const b = input.boxes;
  const o = i * 6;
  const dx = b[o + 3]! - b[o]!;
  const dy = b[o + 4]! - b[o + 1]!;
  const dz = b[o + 5]! - b[o + 2]!;
  if (!(dz <= MAX_THICK) || !(dx * dy >= MIN_AREA)) return false;
  if (DECK_CLASS.test(input.classes[i] ?? '')) return true;
  const n = input.names[i];
  return n !== undefined && DECK_NAME.test(n);
}

/** Peaks of the area-weighted histogram of top z (bins of 5 cm, smoothed over +-15 cm), merged by `minGap`. */
export function findPeaks(tops: ArrayLike<number>, areas: ArrayLike<number>, minGap: number): { peaks: Peak[]; confidence: number } {
  const n = tops.length;
  if (n === 0) return { peaks: [], confidence: 0 };
  let zmin = Infinity;
  let total = 0;
  for (let k = 0; k < n; k++) { if (tops[k]! < zmin) zmin = tops[k]!; total += areas[k]!; }
  let zmax = -Infinity;
  for (let k = 0; k < n; k++) if (tops[k]! > zmax) zmax = tops[k]!;
  const nb = Math.min(2_000_000, Math.floor((zmax - zmin) / BIN) + 1);
  const h = new Float64Array(nb);
  const hz = new Float64Array(nb);
  for (let k = 0; k < n; k++) {
    const b = Math.min(nb - 1, Math.floor((tops[k]! - zmin) / BIN));
    h[b] = h[b]! + areas[k]!;
    hz[b] = hz[b]! + areas[k]! * tops[k]!;
  }
  const ph = new Float64Array(nb + 1);
  const pz = new Float64Array(nb + 1);
  for (let b = 0; b < nb; b++) { ph[b + 1] = ph[b]! + h[b]!; pz[b + 1] = pz[b]! + hz[b]!; }
  const win = (b: number): [number, number] => { const lo = Math.max(0, b - HALF); const hi = Math.min(nb, b + HALF + 1); return [ph[hi]! - ph[lo]!, pz[hi]! - pz[lo]!]; };
  const sm = new Float64Array(nb);
  for (let b = 0; b < nb; b++) sm[b] = win(b)[0];
  const found: Peak[] = [];
  const need = Math.max(MIN_PEAK_AREA, MIN_PEAK_SHARE * total);
  for (let b = 0; b < nb; b++) {
    const v = sm[b]!;
    if (v < need) continue;
    if (b > 0 && !(v > sm[b - 1]!)) continue;
    if (b < nb - 1 && !(v >= sm[b + 1]!)) continue;
    const [w, wz] = win(b);
    found.push({ z: wz / w, weight: w });
  }
  found.sort((a, b) => b.weight - a.weight || a.z - b.z);
  const peaks: Peak[] = [];
  for (const p of found) if (peaks.every((q) => Math.abs(q.z - p.z) >= minGap)) peaks.push(p);
  peaks.sort((a, b) => a.z - b.z);
  let inside = 0;
  for (const p of peaks) inside += p.weight;
  return { peaks, confidence: total > 0 ? Math.min(1, inside / total) : 0 };
}

/** The highest deck at or below `zLow + 0.3`; below the lowest deck gives the lowest. `peaks` ascending. */
export function bandOfZ(peaks: readonly Peak[], zLow: number): number {
  let r = 0;
  for (let k = 0; k < peaks.length; k++) if (peaks[k]!.z <= zLow + LEVEL_TOL) r = k;
  return r;
}

export const bandName = (z: number): string => `EL ${z < 0 ? '-' : '+'}${Math.abs(z).toFixed(1)}`;

/** Elements handled between two yields of `elevationBandsSteps`. */
export const BAND_SLICE = 4000;

export function elevationBands(input: PartitionInput, params: PartitionParams, units: UnitGrouping | null): BandsResult {
  const g = elevationBandsSteps(input, params, units);
  for (;;) { const r = g.next(); if (r.done) return r.value; }
}

/** Generator form for the sliced core: yields about every `BAND_SLICE` elements. */
export function* elevationBandsSteps(input: PartitionInput, params: PartitionParams, units: UnitGrouping | null): Generator<void, BandsResult> {
  const n = input.globalIds.length;
  const b = input.boxes;
  const cand: number[] = [];
  for (let i = 0; i < n; i++) { if (i > 0 && i % BAND_SLICE === 0) yield; if (isDeckCandidate(input, i)) cand.push(i); }
  const none = (why: string): BandsResult => ({ assign: new Int32Array(n).fill(-1), drafts: [], confidence: 0, candidates: cand.length, skipped: why });
  if (cand.length === 0) return none('the model has no deck candidates (slabs, plates, roofs, gratings or platforms up to 0.6 m thick)');

  const tops = (list: number[]): Float64Array => Float64Array.from(list, (i) => b[i * 6 + 5]!);
  const areas = (list: number[]): Float64Array => Float64Array.from(list, (i) => (b[i * 6 + 3]! - b[i * 6]!) * (b[i * 6 + 4]! - b[i * 6 + 1]!));

  // groups: units with enough candidates get their own peaks; everything else shares the whole-model peaks
  yield;
  const whole = findPeaks(tops(cand), areas(cand), params.bandMinGap);
  yield;
  const perUnit = new Map<number, { peaks: Peak[]; confidence: number; weight: number }>();
  if (units) {
    const byUnit = new Map<number, number[]>();
    for (const i of cand) { const u = units.cellOf[i]!; if (u >= 0) (byUnit.get(u) ?? byUnit.set(u, []).get(u)!).push(i); }
    for (const [u, list] of [...byUnit.entries()].sort((x, y) => x[0] - y[0])) {
      if (list.length < BAND_MIN_UNIT_CANDIDATES) continue;
      yield;
      const r = findPeaks(tops(list), areas(list), params.bandMinGap);
      if (r.peaks.length > 0) perUnit.set(u, { ...r, weight: areas(list).reduce((s, v) => s + v, 0) });
    }
  }
  let bandCount = whole.peaks.length;
  for (const v of perUnit.values()) bandCount = Math.max(bandCount, v.peaks.length);
  if (bandCount < 2) return none('fewer than two deck levels found');

  // draft slots: [group][peak]; group -1 is the whole model
  const slotOf = new Map<string, number>();
  const members: number[][] = [];
  const meta: Array<{ group: number; z: number }> = [];
  const slot = (group: number, k: number, z: number): number => {
    const key = `${group}:${k}`;
    let s = slotOf.get(key);
    if (s === undefined) { s = members.length; slotOf.set(key, s); members.push([]); meta.push({ group, z }); }
    return s;
  };
  const slotOfElement = new Int32Array(n).fill(-1);
  for (let i = 0; i < n; i++) {
    if (i > 0 && i % BAND_SLICE === 0) yield;
    const o = i * 6;
    if (!Number.isFinite(b[o + 2]!)) continue;
    const u = units ? units.cellOf[i]! : -1;
    const own = u >= 0 ? perUnit.get(u) : undefined;
    const peaks = own ? own.peaks : whole.peaks;
    if (peaks.length === 0) continue;
    const k = bandOfZ(peaks, b[o + 2]!);
    const s = slot(own ? u : -1, k, peaks[k]!.z);
    members[s]!.push(i);
    slotOfElement[i] = s;
  }
  // draft order: whole model first, then by unit index, then by level
  const order = meta.map((_m, s) => s).sort((x, y) => meta[x]!.group - meta[y]!.group || meta[x]!.z - meta[y]!.z);
  const draftOfSlot = new Int32Array(members.length);
  const drafts: CellDraft[] = [];
  let work = 0;
  for (const s of order) {
    work += members[s]!.length + 1;
    if (work >= BAND_SLICE) { work = 0; yield; }
    draftOfSlot[s] = drafts.length;
    const box: Box6 = [Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity];
    for (const i of members[s]!) for (let a = 0; a < 3; a++) { box[a] = Math.min(box[a]!, b[i * 6 + a]!); box[a + 3] = Math.max(box[a + 3]!, b[i * 6 + a + 3]!); }
    const d: CellDraft = { name: bandName(meta[s]!.z), naming: 'auto', members: members[s]!, elevation: meta[s]!.z, box };
    const g = meta[s]!.group;
    if (units && g >= 0) d.parent = { scheme: units.schemeId, key: units.keys[g]! };
    drafts.push(d);
  }
  yield;
  const assign = new Int32Array(n).fill(-1);
  for (let i = 0; i < n; i++) if (slotOfElement[i]! >= 0) assign[i] = draftOfSlot[slotOfElement[i]!]!;
  // confidence: share of the candidate area inside the peaks, weighted by the area of each group
  let conf = whole.confidence;
  if (perUnit.size > 0) {
    let wsum = 0;
    let csum = 0;
    for (const v of perUnit.values()) { wsum += v.weight; csum += v.weight * v.confidence; }
    const rest = Math.max(0, areas(cand).reduce((s, v) => s + v, 0) - wsum);
    conf = (csum + rest * whole.confidence) / Math.max(1e-9, wsum + rest);
  }
  return { assign, drafts, confidence: conf, candidates: cand.length, skipped: null };
}
