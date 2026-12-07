// "Nearby": flip through the issues near an anchor, pure maths. The anchor is the device (GPS page) or an issue (GPS page and the viewer's plan).
// The same functions are written as plain JavaScript in GPS_MATH_JS (overheadGps.ts), which the exported page runs; tests/issues-overhead-nearby.test.ts
// evaluates that text and holds it to these, so the page and the viewer cannot drift. Distances are metres; the device position is only ever an
// input here (the page computes the distance from it and keeps nothing).

export const NEARBY_MIN = 5;
export const NEARBY_MAX = 500;
export const NEARBY_DEFAULT = 25;
/** The radius chips (metres). A different default (`nearby`) joins them. */
export const NEARBY_CHIPS: readonly number[] = [10, 25, 50, 100];
/** Metres the order of the list may be off before it is sorted again (and a listed issue stays in until it is this far past the radius). */
export const NEARBY_HYST = 3;

/** One issue as the list sees it: `d` the distance from the anchor in metres (negative or NaN: unknown, left out), `p` the priority rank (lower first), `lv` the level. */
export interface NearbyItem { n: number; d: number; p?: number; lv?: string }
export interface NearbyOptions {
  /** Radius in metres. */
  r: number;
  /** Only the issues on the level `lv` (ignored when `lv` is empty). */
  same?: boolean;
  lv?: string;
  /** The anchor issue itself is not in its own list. */
  ex?: number | null;
  /** The list as it was shown: its order is kept while it is still right within `hyst`. */
  prev?: readonly number[] | null;
  hyst?: number;
}

/** The priority rank of a name: critical and the like first, then high, medium, low, anything else last. */
export function priorityRank(s: string): number {
  const t = s.trim().toLowerCase();
  if (/^(critical|blocker|urgent|emergency|p0|1)$/.test(t)) return 0;
  if (/^(high|major|p1|2)$/.test(t)) return 1;
  if (/^(medium|normal|moderate|minor|p2|3)$/.test(t)) return 2;
  if (/^(low|trivial|p3|4)$/.test(t)) return 3;
  return 9;
}

/** A pin number from a parameter (`nearPin`): a whole number from 1, or null. */
export function parseNearPin(v: unknown): number | null {
  return typeof v === 'number' && Number.isInteger(v) && v >= 1 && v <= 1e9 ? v : null;
}

/** The radius chips, the default one included, ascending. */
export function nearbyRadii(def: number): number[] {
  const l = NEARBY_CHIPS.slice();
  if (!l.includes(def)) l.push(def);
  return l.sort((a, b) => a - b);
}

/** A radius from a parameter: a number from 5 to 500 m (rounded to 0.1 m), or null. */
export function parseNearby(v: unknown): number | null {
  if (typeof v !== 'number' || !Number.isFinite(v) || v < NEARBY_MIN || v > NEARBY_MAX) return null;
  return Math.round(v * 10) / 10;
}

const cmp = (a: NearbyItem, b: NearbyItem): number => a.d - b.d || (a.p ?? 9) - (b.p ?? 9) || a.n - b.n;

/** The issues within the radius, nearest first (ties by priority, then number); a list that is already in order within the hysteresis keeps its order. */
export function nearbyList(items: readonly NearbyItem[], o: NearbyOptions): NearbyItem[] {
  const h = o.hyst ?? 0;
  const was = new Set(o.prev ?? []);
  const out: NearbyItem[] = [];
  for (const it of items) {
    if (it.n === o.ex || !(it.d >= 0)) continue;
    if (o.same && o.lv && it.lv !== o.lv) continue;
    if (it.d > o.r + (was.has(it.n) ? h : 0)) continue;
    out.push(it);
  }
  out.sort(cmp);
  if (!o.prev || !o.prev.length || !h) return out;
  const by = new Map(out.map((x) => [x.n, x]));
  const keep: NearbyItem[] = [];
  for (const n of o.prev) { const x = by.get(n); if (x) keep.push(x); }
  if (keep.length !== out.length) return out; // somebody came in: a real change
  let mx = -1;
  for (const x of keep) {
    if (mx - x.d > h) return out;
    if (x.d > mx) mx = x.d;
  }
  return keep;
}

/** The index after a step of `dir` (1 or -1) from index `at` (-1: not in the list), wrapping at the ends; -1 for an empty list. */
export function nearbyStep(len: number, at: number, dir: number): number {
  if (len < 1) return -1;
  if (at < 0) return dir > 0 ? 0 : len - 1;
  return (((at + dir) % len) + len) % len;
}

const C8 = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
export const compass8 = (b: number): string => C8[Math.round(b / 45) % 8]!;
export const fmtMetres = (m: number): string => (m < 1000 ? `${Math.round(m)} m` : `${m < 10000 ? (m / 1000).toFixed(1) : String(Math.round(m / 1000))} km`);

/** "18 m NE": the distance and the compass direction (bearing in degrees from north, clockwise). */
export const nearbyDir = (d: number, b: number): string => `${fmtMetres(d)} ${compass8(b)}`;
/** "7 within 25 m". */
export const nearbyCount = (n: number, r: number): string => `${n} within ${r} m`;

/** East, north in metres of a plan vector (x, y in the IFC frame) for a plan turned `rot` degrees from true north (clockwise) at `sc` metres per unit. */
export function planEnu(rot: number, sc: number, vx: number, vy: number): [number, number] {
  const p = (-rot * Math.PI) / 180, c = Math.cos(p), s = Math.sin(p);
  return [sc * (vx * c - vy * s), sc * (vx * s + vy * c)];
}
/** Bearing in degrees from north, clockwise, of an east, north vector. */
export const bearingOf = (e: number, n: number): number => ((Math.atan2(e, n) * 180) / Math.PI + 360) % 360;

export type NearbyMode = 'me' | 'this' | null;
/** Which anchor is active. `pref` is what the user chose ("Near me", "Near this" or nothing yet): the device when there is a fix, else the issue. */
export function nearbyAnchor(pref: 'me' | 'this' | null, fix: boolean, issue: boolean): NearbyMode {
  if (pref === 'me' && fix) return 'me';
  if (pref === 'this' && issue) return 'this';
  return fix ? 'me' : issue ? 'this' : null;
}
/** The same-level toggle starts on when the anchor is an issue that has a level. */
export const nearbySameDefault = (mode: NearbyMode, level: string): boolean => mode === 'this' && !!level;

export { centreOn } from './splitMath';
