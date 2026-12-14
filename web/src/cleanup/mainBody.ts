// The "main body" of a model: the box of everything except a few distant strays (a Revit origin marker 190 m from the building, a lone survey
// point). Pure (no DOM, no three.js): the studio's Home framing, the field page's plan and its 3D start view all use it, so that one stray does not make
// the building a speck. The rule mirrors the distant-stray rule of analysis.ts (centre further than `factor` times the median distance from the
// median centre), with two guards so that real parts of a site stay in: a candidate group of `MAX_STRAY_GROUP` or more elements that lie together
// (a detached annex, a fence line) is part of the model, and when more than `MAX_STRAY_SHARE` of the elements are candidates nothing is trimmed.

/** The distance, in multiples of the robust radius, beyond which an element is a candidate stray (the factor of analysis.ts). */
export const STRAY_FACTOR = 6;
/** Candidates that touch within this many metres count as one group. */
const GROUP_GAP = 10;
/** A group of this many elements or more is a real part of the site, not a stray. */
export const MAX_STRAY_GROUP = 12;
/** More candidates than this share of the elements: no clear main body, keep everything. */
export const MAX_STRAY_SHARE = 0.05;

/** [minx, miny, minz, maxx, maxy, maxz]. */
export type Box6 = [number, number, number, number, number, number];

export interface MainBody {
  /** The box of the main body; null when no element has a usable box. */
  box: Box6 | null;
  /** The box of every usable element, strays included. */
  all: Box6 | null;
  /** Elements left out as strays. */
  strays: number;
  /** Per element: 1 when it counts (usable and not a stray). */
  keep: Uint8Array;
}

function median(a: number[]): number {
  if (!a.length) return 0;
  const s = Float64Array.from(a).sort();
  const m = s.length >> 1;
  return s.length % 2 ? s[m]! : (s[m - 1]! + s[m]!) / 2;
}

/**
 * The main body of `n` boxes, `b` flat, six numbers per box (minx, miny, minz, maxx, maxy, maxz in any one frame with a common unit). A box with a
 * non-finite number or min > max is ignored. The z axis takes part in the distances; pass the plan's own z, or all zeros for a plan-only measure.
 */
export function mainBody(b: ArrayLike<number>, n: number, o: { factor?: number } = {}): MainBody {
  const keep = new Uint8Array(n);
  const valid: number[] = [];
  const all: Box6 = [Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity];
  const ok = (i: number): boolean => {
    for (let k = 0; k < 6; k++) if (!Number.isFinite(b[i * 6 + k]!)) return false;
    return b[i * 6]! <= b[i * 6 + 3]! && b[i * 6 + 1]! <= b[i * 6 + 4]! && b[i * 6 + 2]! <= b[i * 6 + 5]!;
  };
  for (let i = 0; i < n; i++) {
    if (!ok(i)) continue;
    valid.push(i);
    keep[i] = 1;
    for (let k = 0; k < 3; k++) {
      if (b[i * 6 + k]! < all[k]!) all[k] = b[i * 6 + k]!;
      if (b[i * 6 + 3 + k]! > all[3 + k]!) all[3 + k] = b[i * 6 + 3 + k]!;
    }
  }
  if (!valid.length) return { box: null, all: null, strays: 0, keep };
  const whole = (): MainBody => ({ box: [...all] as Box6, all, strays: 0, keep });
  if (valid.length < 8) return whole();

  const ctr = (i: number, k: number): number => (b[i * 6 + k]! + b[i * 6 + 3 + k]!) / 2;
  const med = [0, 1, 2].map((k) => median(valid.map((i) => ctr(i, k))));
  const dist = valid.map((i) => Math.hypot(ctr(i, 0) - med[0]!, ctr(i, 1) - med[1]!, ctr(i, 2) - med[2]!));
  const radius = median(dist);
  if (!(radius > 1e-6)) return whole();
  const limit = (o.factor ?? STRAY_FACTOR) * radius;
  const cand: number[] = [];
  for (let j = 0; j < valid.length; j++) if (dist[j]! > limit) cand.push(valid[j]!);
  if (!cand.length || cand.length > valid.length * MAX_STRAY_SHARE) return whole();

  // candidates that lie together are one group; a big group is a real part of the site
  const parent = cand.map((_, k) => k);
  const find = (k: number): number => { while (parent[k] !== k) { parent[k] = parent[parent[k]!]!; k = parent[k]!; } return k; };
  const gap = (i: number, j: number): number => {
    let s = 0;
    for (let k = 0; k < 3; k++) {
      const d = Math.max(0, b[i * 6 + k]! - b[j * 6 + 3 + k]!, b[j * 6 + k]! - b[i * 6 + 3 + k]!);
      s += d * d;
    }
    return Math.sqrt(s);
  };
  if (cand.length > 2000) return whole();
  for (let p = 0; p < cand.length; p++) for (let q = p + 1; q < cand.length; q++) if (gap(cand[p]!, cand[q]!) <= GROUP_GAP) parent[find(p)] = find(q);
  const size = new Map<number, number>();
  for (let k = 0; k < cand.length; k++) size.set(find(k), (size.get(find(k)) ?? 0) + 1);
  let strays = 0;
  for (let k = 0; k < cand.length; k++) if ((size.get(find(k)) ?? 0) < MAX_STRAY_GROUP) { keep[cand[k]!] = 0; strays++; }
  if (!strays) return whole();

  const box: Box6 = [Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity];
  for (const i of valid) {
    if (!keep[i]) continue;
    for (let k = 0; k < 3; k++) {
      if (b[i * 6 + k]! < box[k]!) box[k] = b[i * 6 + k]!;
      if (b[i * 6 + 3 + k]! > box[3 + k]!) box[3 + k] = b[i * 6 + 3 + k]!;
    }
  }
  return { box, all, strays, keep };
}
