// The walking order of a dispatch sheet (overheadDispatch.ts): per task, a route through its "if time" issues (nearest neighbour, then 2-opt), and a
// clock over the whole sheet with the work time of each issue. Distances run along the building grid (dispatch/travel.ts), NOT around walls, stairs or
// doors. Pure and deterministic (ties go to the lower pin number); tested in tests/issues-route.test.ts.

import { LEVEL_CHANGE_METRES, manhattan } from '../dispatch/travel';
import { typesShownAs } from './typeWords';

/** Plan metres a change of one level counts as, in the choice of the order and in the walking time. */
export const LEVEL_STEP_PENALTY_M = LEVEL_CHANGE_METRES;
export const WALK_SPEED_DEFAULT = 1;
const TWO_OPT_PASSES = 40;

/**
 * Pro forma work minutes by issue type, used where the issue carries no estimate of its own. They are round planning figures, NOT measured: a crew lead
 * overrides them with `proforma=Punch:30,RFI:5,*:20`. `*` is every other type. Types match without regard to letter case.
 */
export const PROFORMA_MINUTES: Readonly<Record<string, number>> = { RFI: 10, Punch: 20, Inspection: 15, 'Work order': 45, Defect: 20, Clash: 15, '*': 15 };

/** Where the minutes of an issue come from. `rule`: the property read (issue) or the row of the pro forma table (proforma). */
export interface Estimate { minutes: number; basis: 'issue' | 'proforma'; rule?: string }

const MAX_MINUTES = 100000;

/** Minutes from a number, a number as text, or an ISO 8601 duration (`PT45M`, `PT1H30M`, `P1DT2H`). Null for anything else, negative or huge. */
export function parseMinutes(v: unknown): number | null {
  let m: number | null = null;
  if (typeof v === 'number') m = v;
  else if (typeof v === 'string') {
    const s = v.trim();
    if (/^\d+(?:[.,]\d+)?$/.test(s)) m = Number(s.replace(',', '.'));
    else {
      const d = /^P(?:(\d+)D)?(?:T(?:(\d+(?:\.\d+)?)H)?(?:(\d+(?:\.\d+)?)M)?(?:(\d+(?:\.\d+)?)S)?)?$/i.exec(s);
      if (d && d.slice(1).some((x) => x !== undefined)) m = Number(d[1] ?? 0) * 1440 + Number(d[2] ?? 0) * 60 + Number(d[3] ?? 0) + Number(d[4] ?? 0) / 60;
    }
  }
  return m !== null && Number.isFinite(m) && m >= 0 && m <= MAX_MINUTES ? m : null;
}

/** The pro forma table with the overrides of `proforma` (`Type:minutes`, comma or semicolon separated). Throws Error with what is wrong. */
export function proformaTable(text?: string): Record<string, number> {
  const out: Record<string, number> = { ...PROFORMA_MINUTES };
  for (const part of (text ?? '').split(/[,;]/)) {
    if (!part.trim()) continue;
    const i = part.lastIndexOf(':');
    const type = part.slice(0, Math.max(0, i)).trim();
    const min = i < 0 ? null : parseMinutes(part.slice(i + 1));
    if (!type || min === null) throw new Error(`proforma: "${part.trim()}" is not Type:minutes (for example proforma=Punch:30,RFI:5,*:20)`);
    const same = Object.keys(out).find((k) => k.toLowerCase() === type.toLowerCase()) ?? typesShownAs(type).find((k) => k in out);
    out[same ?? type] = min;
  }
  return out;
}

export function proformaFor(type: string, table: Readonly<Record<string, number>>): Estimate {
  const key = Object.keys(table).find((k) => k !== '*' && k.toLowerCase() === type.trim().toLowerCase()) ?? '*';
  return { minutes: table[key]!, basis: 'proforma', rule: key };
}

/** `x`, `y`: metres in the two directions of the building grid. */
export interface RoutePoint { key: string; n: number; x: number; y: number; /** The index of the level, 0 the lowest. */ level: number; /** Stops of a lower band all come before those of a higher one (the priority). */ band?: number }

const plan = (a: RoutePoint, b: RoutePoint): number => manhattan(a.x, a.y, b.x, b.y);
/** Walking distance in plan plus the penalty of the level steps: what the order minimises and the walking time is made of. */
export const walkCost = (a: RoutePoint, b: RoutePoint): number => plan(a, b) + LEVEL_STEP_PENALTY_M * Math.abs(a.level - b.level);

export function pathCost(start: RoutePoint, order: readonly RoutePoint[]): number {
  let sum = 0;
  let at = start;
  for (const p of order) { sum += walkCost(at, p); at = p; }
  return sum;
}

/** Nearest neighbour from `start`. `byLevel`: finish the level you are on, then the nearest level, before anything else. */
export function nearestNeighbour<T extends RoutePoint>(start: RoutePoint, stops: readonly T[], byLevel = false): T[] {
  const left = [...stops].sort((a, b) => a.n - b.n || a.key.localeCompare(b.key));
  const out: T[] = [];
  let at: RoutePoint = start;
  while (left.length) {
    let best = -1;
    let bestL = Infinity;
    let bestD = Infinity;
    for (let i = 0; i < left.length; i++) {
      const l = byLevel ? Math.abs(left[i]!.level - at.level) : 0;
      if (l > bestL) continue;
      const d = walkCost(at, left[i]!);
      if (l < bestL || d < bestD) { best = i; bestL = l; bestD = d; }
    }
    at = left[best]!;
    out.push(...left.splice(best, 1));
  }
  return out;
}

/** 2-opt on an open path that starts at `start`: reverse a run of stops while that shortens the walk. Never longer than the input. */
export function twoOpt<T extends RoutePoint>(start: RoutePoint, order: readonly T[]): T[] {
  const p: RoutePoint[] = [start, ...order];
  const n = p.length;
  for (let pass = 0; pass < TWO_OPT_PASSES; pass++) {
    let better = false;
    for (let i = 1; i < n - 1; i++) {
      for (let j = i + 1; j < n; j++) {
        const a = p[i - 1]!;
        const d = j + 1 < n ? p[j + 1] : undefined;
        const gain = walkCost(a, p[i]!) - walkCost(a, p[j]!) + (d ? walkCost(p[j]!, d) - walkCost(p[i]!, d) : 0);
        if (gain <= 1e-9) continue;
        for (let l = i, r = j; l < r; l++, r--) { const t = p[l]!; p[l] = p[r]!; p[r] = t; }
        better = true;
      }
    }
    if (!better) break;
  }
  return p.slice(1) as T[];
}

/** The order of the stops of one task: the cheaper of the plain and the level-by-level nearest neighbour, each improved by 2-opt. */
export function orderStops<T extends RoutePoint>(start: RoutePoint, stops: readonly T[]): T[] {
  const a = twoOpt(start, nearestNeighbour(start, stops));
  if (stops.every((s) => s.level === start.level)) return a;
  const b = twoOpt(start, nearestNeighbour(start, stops, true));
  return pathCost(start, b) < pathCost(start, a) - 1e-9 ? b : a;
}

/** The stops band by band (the lowest first), each band a shortest walk from where the band before it ended. Without bands: `orderStops`. */
export function orderBands<T extends RoutePoint>(start: RoutePoint, stops: readonly T[]): T[] {
  const out: T[] = [];
  for (const b of [...new Set(stops.map((s) => s.band ?? 0))].sort((a, c) => a - c)) out.push(...orderStops(out[out.length - 1] ?? start, stops.filter((s) => (s.band ?? 0) === b)));
  return out;
}

// ---------------------------------------------------------------- the clock of a sheet

export interface TimedPoint extends RoutePoint { estimate: Estimate }
export interface SheetRoute { task: TimedPoint; stops: TimedPoint[] }

export interface WalkResult {
  /** Opportunistic, on the route: 1, 2, ... from its task. In a given order: the place of every issue in it, the tasks too. */
  step?: number;
  /** Plan metres from the point before (for a later task: from the last point of the route before it). */
  leg?: number;
  walkMinutes?: number;
  /** The clock when work here starts, minutes from the start at the first task. */
  atMinute?: number;
  beyondBudget?: boolean;
}

export interface TimeTotals {
  taskMinutes: number; walkMinutes: number; ifTimeMinutes: number; totalMinutes: number;
  /** The work minutes (task and if time) by their basis. */
  proformaMinutes: number; issueMinutes: number;
  stopsFitted: number; stopsBeyond: number;
}

export interface SheetWalk {
  results: Map<string, WalkResult>;
  /** The keys in the order of the table: each task and its stops on the route, then the stops beyond the budget. */
  order: string[];
  walk: Array<{ task: number; stops: number; metres: number }>;
  time: TimeTotals;
}

const r1 = (v: number): number => Math.round(v * 10) / 10;

/**
 * Order every route and run the clock over the sheet: the tasks one after the other as given, each followed by its stops. With a `budget` (minutes) a
 * stop is taken only when its walk and work, the walk on to the next task and everything the later tasks need still fit (greedy, along the route: a
 * stop that does not fit is skipped and a later one may still be taken). The tasks are always kept, also when they alone exceed the budget. `given`: the
 * stops are already in their order, and every point is numbered.
 */
export function scheduleSheet(routes: readonly SheetRoute[], o: { walkSpeed: number; budget?: number; given?: boolean }): SheetWalk {
  const minutes = (a: RoutePoint, b: RoutePoint): number => walkCost(a, b) / o.walkSpeed / 60;
  // what the tasks after task k need once the walker stands at task k + 1
  const reserve = new Array<number>(routes.length + 1).fill(0);
  for (let k = routes.length - 1; k >= 1; k--) reserve[k] = routes[k]!.task.estimate.minutes + (k + 1 < routes.length ? minutes(routes[k]!.task, routes[k + 1]!.task) + reserve[k + 1]! : 0);
  const results = new Map<string, WalkResult>();
  const order: string[] = [];
  const beyond: string[] = [];
  const walk: SheetWalk['walk'] = [];
  const time: TimeTotals = { taskMinutes: 0, walkMinutes: 0, ifTimeMinutes: 0, totalMinutes: 0, proformaMinutes: 0, issueMinutes: 0, stopsFitted: 0, stopsBeyond: 0 };
  const work = (e: Estimate): void => { if (e.basis === 'issue') time.issueMinutes += e.minutes; else time.proformaMinutes += e.minutes; };
  let clock = 0;
  let at: RoutePoint | null = null;
  let place = 0;
  routes.forEach((r, k) => {
    const t = r.task;
    const w = at ? minutes(at, t) : 0;
    clock += w;
    time.walkMinutes += w;
    results.set(t.key, { ...(o.given ? { step: ++place } : {}), ...(at ? { leg: r1(plan(at, t)), walkMinutes: r1(w) } : {}), atMinute: r1(clock) });
    order.push(t.key);
    clock += t.estimate.minutes;
    time.taskMinutes += t.estimate.minutes;
    work(t.estimate);
    at = t;
    const next = routes[k + 1]?.task;
    let step = 0;
    let metres = 0;
    for (const s of o.given ? r.stops : orderBands(t, r.stops)) {
      const ws = minutes(at, s);
      if (o.budget !== undefined && clock + ws + s.estimate.minutes + (next ? minutes(s, next) + reserve[k + 1]! : 0) > o.budget + 1e-9) {
        results.set(s.key, { beyondBudget: true });
        beyond.push(s.key);
        time.stopsBeyond++;
        continue;
      }
      clock += ws;
      time.walkMinutes += ws;
      step++;
      results.set(s.key, { step: o.given ? ++place : step, leg: r1(plan(at, s)), walkMinutes: r1(ws), atMinute: r1(clock) });
      order.push(s.key);
      metres += plan(at, s);
      clock += s.estimate.minutes;
      time.ifTimeMinutes += s.estimate.minutes;
      work(s.estimate);
      time.stopsFitted++;
      at = s;
    }
    walk.push({ task: t.n, stops: step, metres: r1(metres) });
  });
  time.totalMinutes = clock;
  for (const k of ['taskMinutes', 'walkMinutes', 'ifTimeMinutes', 'totalMinutes', 'proformaMinutes', 'issueMinutes'] as const) time[k] = r1(time[k]);
  return { results, order: [...order, ...beyond], walk, time };
}

/** `0:41`, `2:05`. */
export const clockText = (minutes: number): string => { const m = Math.round(minutes); return `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}`; };
