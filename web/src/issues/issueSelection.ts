// The multi-selection of issues, the pure part: what a Ctrl, Shift or plain click does to a set of issue guids, a range in list order, "select all
// (filtered)", the pins inside a dragged rectangle, the fields the selected issues share (for the compact Properties list), and "within N m of issue
// 12 on the same level" (the Nearby maths of the overhead export: issueSubset.ts). No DOM, no three.js. Tested in tests/issues-selection.test.ts.
//
// The set itself lives in FieldState.picked (the list, the pins and Properties read it); this file only computes the next set.

import type { SceneModel } from '../types';
import type { FieldTopic } from './fieldTypes';
import { subsetTopics } from './issueSubset';

export type PickMode = 'replace' | 'toggle' | 'range';

export interface ClickResult {
  /** The next selection, in list order. */
  guids: string[];
  /** The anchor of the next range (the last plain or Ctrl click). */
  anchor: string | null;
}

/** What a click on the row `guid` does. `order` is the list as shown (filtered, grouped, sorted); `anchor` the row of the last plain or Ctrl click. */
export function clickSelection(order: readonly string[], current: ReadonlySet<string>, anchor: string | null, guid: string, mode: PickMode): ClickResult {
  if (!order.includes(guid)) return { guids: orderOf(order, current), anchor };
  if (mode === 'toggle') {
    const next = new Set(current);
    if (!next.delete(guid)) next.add(guid);
    return { guids: orderOf(order, next), anchor: guid };
  }
  if (mode === 'range') {
    const a = anchor && order.includes(anchor) ? anchor : guid;
    return { guids: rangeBetween(order, a, guid), anchor: a };
  }
  return { guids: [guid], anchor: guid };
}

/** The guids of `set` in the order of `order`; guids that are not in `order` come last (an issue the filter hides stays selected). */
export function orderOf(order: readonly string[], set: ReadonlySet<string>): string[] {
  const out = order.filter((g) => set.has(g));
  const seen = new Set(out);
  for (const g of set) if (!seen.has(g)) out.push(g);
  return out;
}

/** Every row from `a` to `b` inclusive, whichever comes first. */
export function rangeBetween(order: readonly string[], a: string, b: string): string[] {
  const i = order.indexOf(a);
  const j = order.indexOf(b);
  if (i < 0 || j < 0) return j >= 0 ? [b] : i >= 0 ? [a] : [];
  return order.slice(Math.min(i, j), Math.max(i, j) + 1);
}

/** "Select all (filtered)": every row of the list as shown. */
export const selectAll = (order: readonly string[]): string[] => [...order];

/** Add the guids to the selection (a Ctrl or Shift click on a pin, "Add nearby"). */
export function addTo(order: readonly string[], current: ReadonlySet<string>, add: Iterable<string>): string[] {
  const next = new Set(current);
  for (const g of add) next.add(g);
  return orderOf(order, next);
}

// ---------------------------------------------------------------- a rectangle on the plan

export interface PlanPoint { guid: string; x: number; y: number }
export type PlanRect = readonly [number, number, number, number];

/** The pins inside a rectangle `[x0, y0, x1, y1]` (any corner order), in the order given. */
export function pinsInRect(pins: readonly PlanPoint[], rect: PlanRect): string[] {
  const x0 = Math.min(rect[0], rect[2]);
  const x1 = Math.max(rect[0], rect[2]);
  const y0 = Math.min(rect[1], rect[3]);
  const y1 = Math.max(rect[1], rect[3]);
  return pins.filter((p) => p.x >= x0 && p.x <= x1 && p.y >= y0 && p.y <= y1).map((p) => p.guid);
}

// ---------------------------------------------------------------- near an issue

export interface NearSpec {
  /** The reference: an issue (`#12`, `ABC-123`, a guid), an element tag or a point "x,y,z". */
  near: string;
  /** Metres in plan. */
  radius: number;
  /** Keep the level of the reference only. */
  sameLevel?: boolean;
  /** The pool is first cut with this query (the issue query language). */
  where?: string;
}

export interface NearResult {
  guids: string[];
  /** In words: "within 10 m of #12 Valve in plan, level Level 2". */
  text: string;
}

/** The issues within `radius` metres of the reference, optionally on its level: the same rule as `near` of `issues.overhead`. Throws SubsetError. */
export function selectNear(topics: readonly FieldTopic[], scene: SceneModel | null, spec: NearSpec): NearResult {
  const s = subsetTopics(topics, scene, { ...(spec.where ? { where: spec.where } : {}), near: spec.near, radius: spec.radius, ...(spec.sameLevel ? { sameLevel: true } : {}) });
  return { guids: s.topics.map((t) => t.guid), text: s.text };
}

/** The reference text of a pin number. */
export const nearRefOf = (n: number): string => `#${n}`;

// ---------------------------------------------------------------- what the selected issues share

export interface Common {
  count: number;
  /** A field that every selected issue has with the same value; absent when they differ (or none has one). */
  type?: string;
  status?: string;
  priority?: string;
  level?: string;
  /** The distinct values when they differ, most frequent first (at most 6). */
  mixed: { type: string[]; status: string[]; priority: string[]; level: string[] };
  /** Labels that every selected issue has. */
  labels: string[];
  withPin: number;
}

const levelOf = (t: FieldTopic): string => t.field?.level?.name ?? '';

function same<T>(vals: readonly T[]): T | undefined {
  return vals.length > 0 && vals.every((v) => v === vals[0]) ? vals[0] : undefined;
}
function distinct(vals: readonly string[]): string[] {
  const n = new Map<string, number>();
  for (const v of vals) if (v) n.set(v, (n.get(v) ?? 0) + 1);
  return [...n].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map((x) => x[0]).slice(0, 6);
}

/** The common fields of the selected issues, for the compact list of Properties. */
export function commonFields(topics: readonly FieldTopic[]): Common {
  const type = topics.map((t) => t.topicType ?? '');
  const status = topics.map((t) => t.topicStatus ?? '');
  const priority = topics.map((t) => t.priority ?? '');
  const level = topics.map(levelOf);
  const one = (v: readonly string[]): string | undefined => { const s = same(v); return s ? s : undefined; };
  const labels = topics.length ? (topics[0]!.labels ?? []).filter((l) => topics.every((t) => (t.labels ?? []).includes(l))) : [];
  const out: Common = {
    count: topics.length,
    mixed: { type: distinct(type), status: distinct(status), priority: distinct(priority), level: distinct(level) },
    labels,
    withPin: topics.filter((t) => !!t.pin).length,
  };
  const t = one(type), s = one(status), p = one(priority), l = one(level);
  if (t) out.type = t;
  if (s) out.status = s;
  if (p) out.priority = p;
  if (l) out.level = l;
  return out;
}

/** "3 issues selected", "1 issue selected". */
export const selectionLabel = (n: number): string => `${n} issue${n === 1 ? '' : 's'} selected`;
