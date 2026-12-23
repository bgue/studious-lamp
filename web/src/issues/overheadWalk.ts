// The walking order on the pins of a dispatch page: the level of each pin, its work estimate and its basis, the routes and the clock
// (overheadRoute.ts), written onto the pins, which are re-ordered into table order.

import type { OverheadPin, OverheadSource } from './overheadModel';
import type { FieldTopic } from './fieldTypes';
import { levelOfZ } from './fieldLevel';
import { LEVEL_STEP_PENALTY_M, orderStops, parseMinutes, proformaFor, scheduleSheet } from './overheadRoute';
import { priorityRank } from './priorityRank';
import type { Estimate, SheetWalk, TimedPoint } from './overheadRoute';

/** The property an issue's own estimate is stored in (the top-level `estimate` of xray-issue-import/2, the CSV header `issue.estimate`). */
export const ESTIMATE_SET = 'Issue';
export const ESTIMATE_PROP = 'Estimate';

export interface WalkSettings {
  walkSpeed: number;
  /** Minutes. */
  timeBudget?: number;
  /** The pro forma table that applies (proformaTable). */
  proforma: Record<string, number>;
  /** `Set.Prop` read for the estimate of an issue before `Issue.Estimate`. */
  estimateFrom?: string;
}

export interface DispatchData {
  tasks: number; opportunistic: number; radius: number; levels: 'same' | 'all';
  /** Walking order only. */
  order?: 'walk';
  walk?: SheetWalk['walk'];
  time?: SheetWalk['time'];
  params?: WalkSettings & { levelStepPenaltyM: number };
  /** Pin numbers whose estimate could not be read (pro forma used): for the log, never on a page. */
  unreadable?: number[];
}

/** The estimate of one issue: the property of `estimateFrom`, else `Issue.Estimate`, else pro forma by type. A private property is never read. */
export function estimateOf(t: FieldTopic, s: Pick<WalkSettings, 'proforma' | 'estimateFrom'>, isPrivate: (set: string, prop: string) => boolean): { estimate: Estimate; unreadable: boolean } {
  let unreadable = false;
  const names: Array<[string, string, string]> = [];
  const from = s.estimateFrom?.trim();
  if (from) { const dot = from.indexOf('.'); names.push([from.slice(0, dot), from.slice(dot + 1), from]); }
  names.push([ESTIMATE_SET, ESTIMATE_PROP, 'estimate']);
  for (const [set, prop, rule] of names) {
    const v = t.field?.psets?.[set]?.[prop];
    if (v === undefined || v === '' || isPrivate(set, prop)) continue;
    const minutes = parseMinutes(v);
    if (minutes !== null) return { estimate: { minutes: Math.round(minutes * 10) / 10, basis: 'issue', rule }, unreadable };
    unreadable = true;
  }
  return { estimate: proformaFor(t.topicType, s.proforma), unreadable };
}

export function applyWalk(pins: OverheadPin[], topics: readonly FieldTopic[], src: OverheadSource, s: WalkSettings, tasksFirst = false): Pick<DispatchData, 'order' | 'walk' | 'time' | 'params' | 'unreadable'> {
  const byGuid = new Map(topics.map((t) => [t.guid, t]));
  const storeys = src.scene.storeys ?? [];
  const elevationOf = (t: FieldTopic): number | undefined => t.field?.level?.elevation ?? (typeof t.pin?.position[2] === 'number' ? levelOfZ(storeys, t.pin.position[2])?.elevation : undefined);
  // the levels, lowest first: the storeys of the model, else the elevations the issues name
  const heights = [...new Set((storeys.length ? storeys.map((x) => x.elevation) : topics.map(elevationOf)).filter((z): z is number => typeof z === 'number'))].sort((a, b) => a - b);
  const levelIndex = (t: FieldTopic): number => {
    const z = elevationOf(t);
    if (z === undefined || !heights.length) return 0;
    let best = 0;
    heights.forEach((h, i) => { if (Math.abs(h - z) < Math.abs(heights[best]! - z)) best = i; });
    return best;
  };
  const unreadable: number[] = [];
  const points = new Map<string, TimedPoint>();
  for (const p of pins) {
    if (!p.role) continue;
    const t = byGuid.get(p.guid)!;
    const e = estimateOf(t, s, src.isPrivate);
    if (e.unreadable) unreadable.push(p.n);
    p.estimate = e.estimate;
    points.set(p.guid, { key: p.guid, n: p.n, x: p.x, y: p.y, level: levelIndex(t), estimate: e.estimate, ...(tasksFirst ? { band: /closed|resolved|done/i.test(p.status) ? Infinity : priorityRank(p.priority) } : {}) });
  }
  const tasks = pins.filter((p) => p.role === 'task').sort((a, b) => a.n - b.n);
  if (!tasks.length) return {};
  let routes = tasks.map((k) => ({ task: points.get(k.guid)!, stops: [] as TimedPoint[] }));
  // every task before anything else (dispatchAll): a walk through the tasks from the first one, then one route through all the rest from the last task,
  // the higher priority first (the band of a point), the closed ones last
  if (tasksFirst) { const [a, ...more] = routes.map((r) => r.task); routes = [a!, ...orderStops(a!, more)].map((task) => ({ task, stops: [] })); }
  for (const p of pins) {
    if (p.role !== 'opportunistic') continue;
    const k = tasksFirst ? routes.length - 1 : Math.max(0, tasks.findIndex((x) => x.n === p.nearTask));
    routes[k]!.stops.push(points.get(p.guid)!);
  }
  const sheet = scheduleSheet(routes, { walkSpeed: s.walkSpeed, ...(s.timeBudget !== undefined ? { budget: s.timeBudget } : {}) });
  for (const p of pins) {
    const r = sheet.results.get(p.guid);
    if (!r) continue;
    if (r.step !== undefined) p.walkStep = r.step;
    if (r.leg !== undefined) p.walkLeg = r.leg;
    if (r.walkMinutes !== undefined) p.walkMinutes = r.walkMinutes;
    if (r.atMinute !== undefined) p.atMinute = r.atMinute;
    if (r.beyondBudget) p.beyondBudget = true;
  }
  const at = new Map(sheet.order.map((k, i) => [k, i]));
  pins.sort((a, b) => (at.get(a.guid) ?? Infinity) - (at.get(b.guid) ?? Infinity) || a.n - b.n);
  return { order: 'walk', walk: sheet.walk, time: sheet.time, params: { ...s, levelStepPenaltyM: LEVEL_STEP_PENALTY_M }, ...(unreadable.length ? { unreadable } : {}) };
}
