// An efficient walk round many issues, pure (tests/issue-walk-route.test.ts): the issues are grouped by level, the levels are visited one
// after the other starting at the level you are on (else the lowest), and inside a level the route is a nearest-neighbour path made shorter by
// 2-opt (a capped number of tries, so 200 issues take a few milliseconds). Between two levels the walker goes by the nearest stair, ramp or
// ladder when the model has one, else straight. Plan coordinates, metres.

import { WALK_SPEED, planDistance } from './walkMath';

export interface RouteItem {
  guid: string;
  number: number;
  x: number;
  y: number;
  /** The level name; empty for no level. */
  level: string;
  /** The level's elevation, metres, when known (orders the levels). */
  elevation: number | null;
}

export interface StairPoint {
  x: number;
  y: number;
  name?: string;
}

export interface RouteOptions {
  /** Where the walker stands; null: at the first issue. */
  start: readonly [number, number] | null;
  /** The elevation of the level the walker is on (the camera's), to start there; absent: start at the lowest level. */
  startElevation?: number | null;
  stairs?: readonly StairPoint[];
  /** Most distance evaluations of the 2-opt improvement (default 400 000). */
  budget?: number;
}

export interface RouteLeg {
  guid: string;
  from: [number, number];
  to: [number, number];
  /** A stair, ramp or ladder passed on the way to another level. */
  via?: [number, number];
  metres: number;
  levelChange: boolean;
  /** The level the leg ends on. */
  level: string;
}

export interface RoutePlan {
  order: RouteItem[];
  legs: RouteLeg[];
  /** Metres in all. */
  distance: number;
  /** Walking time at 1.4 m/s, seconds. */
  seconds: number;
  /** The levels in the order they are visited. */
  levels: string[];
}

const NO_LEVEL = '';
const d2 = (a: readonly [number, number], b: readonly [number, number]): number => planDistance(a, b);

/** The length of the path start, p0, p1, ... */
export function pathLength(start: readonly [number, number] | null, pts: ReadonlyArray<readonly [number, number]>): number {
  let s = 0;
  let prev = start;
  for (const p of pts) {
    if (prev) s += d2(prev, p);
    prev = p;
  }
  return s;
}

/** Nearest neighbour from `from` (ties: the lower index). Returns indices. */
export function nearestPath(from: readonly [number, number] | null, pts: ReadonlyArray<readonly [number, number]>): number[] {
  const left = pts.map((_, i) => i);
  const out: number[] = [];
  let at = from;
  while (left.length) {
    let best = 0;
    if (at) {
      let bd = Infinity;
      for (let k = 0; k < left.length; k++) {
        const d = d2(at, pts[left[k]!]!);
        if (d < bd - 1e-9) { bd = d; best = k; }
      }
    }
    const [i] = left.splice(best, 1);
    out.push(i!);
    at = pts[i!]!;
  }
  return out;
}

/** 2-opt on an open path that starts at a fixed point: reverse a stretch whenever that makes the path shorter. Never longer than the input. */
export function twoOpt(from: readonly [number, number] | null, pts: ReadonlyArray<readonly [number, number]>, order: number[], budget = 400_000): number[] {
  const n = order.length;
  if (n < 3) return order;
  const r = order.slice();
  const P = (k: number): readonly [number, number] => pts[r[k]!]!;
  let evals = 0;
  let improved = true;
  while (improved && evals < budget) {
    improved = false;
    for (let i = 0; i < n - 1 && evals < budget; i++) {
      for (let j = i + 1; j < n && evals < budget; j++) {
        evals++;
        // reverse r[i..j]: the edge into i and the edge out of j change
        const a = i > 0 ? P(i - 1) : from;
        const before = (a ? d2(a, P(i)) : 0) + (j < n - 1 ? d2(P(j), P(j + 1)) : 0);
        const after = (a ? d2(a, P(j)) : 0) + (j < n - 1 ? d2(P(i), P(j + 1)) : 0);
        if (after < before - 1e-9) {
          for (let lo = i, hi = j; lo < hi; lo++, hi--) { const t = r[lo]!; r[lo] = r[hi]!; r[hi] = t; }
          improved = true;
        }
      }
    }
  }
  return r;
}

/** The order of the levels: the start level first, then always the level nearest in elevation to the one before (ties: the lower); levels of unknown height last. */
export function levelOrder(levels: ReadonlyArray<{ name: string; elevation: number | null }>, startElevation: number | null | undefined): string[] {
  const known = levels.filter((l) => l.elevation !== null).sort((a, b) => a.elevation! - b.elevation! || a.name.localeCompare(b.name, undefined, { numeric: true }));
  const unknown = levels.filter((l) => l.elevation === null).sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
  const out: string[] = [];
  const left = known.slice();
  let cur: number | null = null;
  while (left.length) {
    let bi = 0;
    if (cur === null) {
      if (startElevation !== null && startElevation !== undefined) {
        let bd = Infinity;
        left.forEach((l, i) => { const d = Math.abs(l.elevation! - startElevation); if (d < bd - 1e-9) { bd = d; bi = i; } });
      }
    } else {
      let bd = Infinity;
      left.forEach((l, i) => { const d = Math.abs(l.elevation! - cur!); if (d < bd - 1e-9) { bd = d; bi = i; } });
    }
    const [l] = left.splice(bi, 1);
    out.push(l!.name);
    cur = l!.elevation;
  }
  return [...out, ...unknown.map((l) => l.name)];
}

export function planRoute(items: readonly RouteItem[], o: RouteOptions): RoutePlan {
  const stairs = o.stairs ?? [];
  const byLevel = new Map<string, RouteItem[]>();
  for (const i of items.slice().sort((a, b) => a.number - b.number)) {
    const k = i.level || NO_LEVEL;
    (byLevel.get(k) ?? byLevel.set(k, []).get(k)!).push(i);
  }
  const levelInfo = [...byLevel.entries()].map(([name, xs]) => {
    const e = xs.map((x) => x.elevation).filter((v): v is number => v !== null);
    return { name, elevation: e.length ? Math.min(...e) : null };
  });
  const levels = levelOrder(levelInfo, o.startElevation);
  const order: RouteItem[] = [];
  const legs: RouteLeg[] = [];
  let at: [number, number] | null = o.start ? [o.start[0], o.start[1]] : null;
  let prevLevel: string | null = null;
  for (const lv of levels) {
    const xs = byLevel.get(lv)!;
    const pts = xs.map((x): [number, number] => [x.x, x.y]);
    let entry: [number, number] | null = at;
    let via: [number, number] | undefined;
    const changing = prevLevel !== null && prevLevel !== lv;
    if (changing && at && stairs.length) {
      // the stair that makes the way from here to this level shortest
      let best = stairs[0]!;
      let bd = Infinity;
      for (const s of stairs) {
        const near = Math.min(...pts.map((p) => d2([s.x, s.y], p)));
        const d = d2(at, [s.x, s.y]) + near;
        if (d < bd - 1e-9) { bd = d; best = s; }
      }
      via = [best.x, best.y];
      entry = via;
    }
    const idx = twoOpt(entry, pts, nearestPath(entry, pts), o.budget);
    idx.forEach((k, n) => {
      const to = pts[k]!;
      const from: [number, number] = at ?? to;
      const v = n === 0 ? via : undefined;
      const metres = v ? d2(from, v) + d2(v, to) : d2(from, to);
      legs.push({ guid: xs[k]!.guid, from, to, ...(v ? { via: v } : {}), metres, levelChange: n === 0 && changing, level: lv });
      order.push(xs[k]!);
      at = to;
    });
    prevLevel = lv;
  }
  const distance = legs.reduce((s, l) => s + l.metres, 0);
  return { order, legs, distance, seconds: distance / WALK_SPEED, levels };
}
