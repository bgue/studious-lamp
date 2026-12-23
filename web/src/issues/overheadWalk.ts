// The walking order on the pins of a dispatch page: the level of each pin, its work estimate and its basis, the routes and the clock
// (overheadRoute.ts), written onto the pins, which are re-ordered into table order.

import type { OverheadPin, OverheadSource } from './overheadModel';
import type { FieldTopic } from './fieldTypes';
import { levelOfZ } from './fieldLevel';
import { LEVEL_STEP_PENALTY_M, orderStops, parseMinutes, proformaFor, scheduleSheet } from './overheadRoute';
import { gridAngle } from '../dispatch/travel';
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
  /** The order somebody else worked out (the dispatch planner): the guids, first to last. Nothing is ordered here then. */
  given?: readonly string[];
}

export interface DispatchData {
  tasks: number; opportunistic: number; radius: number; levels: 'same' | 'all';
  /** Walking order only. */
  order?: 'walk' | 'given';
  /** A given order in which nothing is more urgent than the rest: a plain numbered list, without Do now and If time. */
  plain?: boolean;
  walk?: SheetWalk['walk'];
  time?: SheetWalk['time'];
  params?: Omit<WalkSettings, 'given'> & { levelStepPenaltyM: number };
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

export interface LevelLadder {
  levels: Array<{ id: string; label: string; index: number; elevation?: number }>;
  indexOf(t: FieldTopic): number;
  idOf(t: FieldTopic): string;
  idAt(z: number | undefined): string;
  elevationOf(name: string): number | undefined;
}

/** The levels, lowest first: the storeys of the model and the levels the issues name at another height. The planner (src/dispatch) uses the same ones. */
export function levelLadder(storeys: ReadonlyArray<{ name: string; elevation: number }>, topics: readonly FieldTopic[]): LevelLadder {
  const known: Array<{ name: string; z: number }> = [];
  const add = (name: string, z: number | undefined): void => { if (typeof z === 'number' && Number.isFinite(z) && !known.some((k) => Math.abs(k.z - z) < 0.5)) known.push({ name: name.trim(), z }); };
  for (const s of storeys) add(s.name, s.elevation);
  for (const t of topics) add(t.field?.level?.name ?? '', t.field?.level?.elevation);
  if (!known.length) known.push({ name: 'Level', z: 0 });
  known.sort((a, b) => a.z - b.z);
  const at = (z: number | undefined): number => {
    if (z === undefined) return 0;
    let best = 0;
    known.forEach((k, i) => { if (Math.abs(k.z - z) < Math.abs(known[best]!.z - z)) best = i; });
    return best;
  };
  const heightOf = (t: FieldTopic): number | undefined => t.field?.level?.elevation ?? (typeof t.pin?.position[2] === 'number' ? levelOfZ(storeys as never, t.pin.position[2])?.elevation ?? t.pin.position[2] : undefined);
  const id = (i: number): string => `level-${i + 1}`;
  return {
    levels: known.map((k, i) => ({ id: id(i), label: k.name || `Level ${i + 1}`, index: i, elevation: Math.round(k.z * 1000) / 1000 })),
    indexOf: (t) => at(heightOf(t)),
    idOf: (t) => id(at(heightOf(t))),
    idAt: (z) => id(at(z)),
    elevationOf: (name) => known.find((k) => k.name.toLowerCase() === name.trim().toLowerCase())?.z,
  };
}

export function applyWalk(pins: OverheadPin[], topics: readonly FieldTopic[], src: OverheadSource, s: WalkSettings, tasksFirst = false): Pick<DispatchData, 'order' | 'plain' | 'walk' | 'time' | 'params' | 'unreadable'> {
  const byGuid = new Map(topics.map((t) => [t.guid, t]));
  const storeys = src.scene.storeys ?? [];
  const ladder = levelLadder(storeys, topics);
  const unreadable: number[] = [];
  // the walk goes along the building grid, so the points are measured in its two directions
  const turn = (-gridAngle((src.scene.spatial?.grids ?? []).flatMap((g) => [...g.u, ...g.v])) * Math.PI) / 180;
  const cos = Math.cos(turn), sin = Math.sin(turn);
  const place = new Map((s.given ?? []).map((g, i) => [g, i]));
  const inOrder = (a: { key: string }, b: { key: string }): number => (place.get(a.key) ?? Infinity) - (place.get(b.key) ?? Infinity);
  const points = new Map<string, TimedPoint>();
  for (const p of pins) {
    if (!p.role) continue;
    const t = byGuid.get(p.guid)!;
    const e = estimateOf(t, s, src.isPrivate);
    if (e.unreadable) unreadable.push(p.n);
    p.estimate = e.estimate;
    points.set(p.guid, { key: p.guid, n: p.n, x: p.x * cos - p.y * sin, y: p.x * sin + p.y * cos, level: ladder.indexOf(t), estimate: e.estimate, ...(tasksFirst ? { band: /closed|resolved|done/i.test(p.status) ? Infinity : priorityRank(p.priority) } : {}) });
  }
  const tasks = pins.filter((p) => p.role === 'task').sort((a, b) => a.n - b.n);
  if (!tasks.length) return {};
  let routes = tasks.map((k) => ({ task: points.get(k.guid)!, stops: [] as TimedPoint[] }));
  // every task before anything else (dispatchAll): a walk through the tasks from the first one, then one route through all the rest from the last task,
  // the higher priority first (the band of a point), the closed ones last
  if (s.given) routes.sort((a, b) => inOrder(a.task, b.task));
  else if (tasksFirst) { const [a, ...more] = routes.map((r) => r.task); routes = [a!, ...orderStops(a!, more)].map((task) => ({ task, stops: [] })); }
  for (const p of pins) {
    if (p.role !== 'opportunistic') continue;
    const k = tasksFirst || s.given ? routes.length - 1 : Math.max(0, tasks.findIndex((x) => x.n === p.nearTask));
    routes[k]!.stops.push(points.get(p.guid)!);
  }
  if (s.given) for (const r of routes) r.stops.sort(inOrder);
  const { given, ...settings } = s;
  const sheet = scheduleSheet(routes, { walkSpeed: s.walkSpeed, ...(given ? { given: true } : {}), ...(s.timeBudget !== undefined ? { budget: s.timeBudget } : {}) });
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
  const plain = !!given && pins.every((p) => p.role !== 'opportunistic') && !tasks.every((p) => priorityRank(p.priority) === 1);
  if (plain) for (const p of pins) delete p.role;
  return { order: given ? 'given' : 'walk', ...(plain ? { plain } : {}), walk: sheet.walk, time: sheet.time, params: { ...settings, levelStepPenaltyM: LEVEL_STEP_PENALTY_M }, ...(unreadable.length ? { unreadable } : {}) };
}
