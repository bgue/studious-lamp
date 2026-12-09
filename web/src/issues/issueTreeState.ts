// Pure state of the Issues tree: the Group by levels (breadcrumb, presets, level edits), the sort, the collapse state remembered per
// grouping. No DOM; storage is passed in. The pattern is the one of the classification tree (ui/classTreeState.ts), with 3 levels.

import { readStoredFields, writeStoredFields } from '../settings/stored';
import type { StorageLike } from '../selectionSets';
import { MAX_GROUP_LEVELS } from './issueTree';
import type { SortKey } from './issueTree';
import type { IssueColumn } from './fieldTypes';

export interface GroupPreset {
  id: string;
  label: string;
  /** Column names; a bare property name (`Area`) is resolved by the issue table. */
  levels: string[];
}

export const GROUP_PRESETS: readonly GroupPreset[] = [
  { id: 'level-type', label: 'Level › Type', levels: ['level', 'type'] },
  { id: 'type-status', label: 'Type › Status', levels: ['type', 'status'] },
  { id: 'area-specialty', label: 'Area › Specialty', levels: ['Area', 'Specialty'] },
  { id: 'status-priority', label: 'Status › Priority', levels: ['status', 'priority'] },
  { id: 'none', label: 'No grouping', levels: [] },
];

export const DEFAULT_LEVELS: readonly string[] = ['level', 'type'];

export interface IssueTreeState {
  levels: string[];
  sort: SortKey;
  /** Assignee names are people: offered as a level only when the viewer opted in here. */
  assignee: boolean;
}

export const DEFAULT_STATE: IssueTreeState = { levels: [...DEFAULT_LEVELS], sort: 'number', assignee: false };

const SORTS: readonly SortKey[] = ['number', 'title', 'newest', 'status'];

/** Read a stored value (any older shape): bad parts fall back to the defaults. An empty level list is kept: it is "No grouping". */
export function normalizeState(v: unknown): IssueTreeState {
  const o = (v && typeof v === 'object' ? v : {}) as Partial<IssueTreeState>;
  const levels = Array.isArray(o.levels) ? [...new Set(o.levels.filter((x): x is string => typeof x === 'string' && x !== ''))].slice(0, MAX_GROUP_LEVELS) : [...DEFAULT_LEVELS];
  return {
    levels,
    sort: SORTS.includes(o.sort as SortKey) ? (o.sort as SortKey) : 'number',
    assignee: o.assignee === true,
  };
}

export const sameLevels = (a: readonly string[], b: readonly string[]): boolean => a.length === b.length && a.every((x, i) => x === b[i]);

/** The preset whose levels are these, else `custom`. */
export function presetFor(levels: readonly string[]): string {
  return GROUP_PRESETS.find((p) => sameLevels(p.levels, levels))?.id ?? 'custom';
}

const CORE_LABEL: Record<string, string> = { level: 'Level', type: 'Type', status: 'Status', priority: 'Priority', assignee: 'Assignee', unit: 'Unit', part: 'Part', cell: 'Cell', facility: 'Facility', zone: 'Zone', system: 'System' };

/** `level` is Level, `Field.Specialty` is Specialty (the full name only when `all` has another set with that property). */
export function levelLabel(id: string, all: readonly string[] = []): string {
  const core = CORE_LABEL[id.toLowerCase()];
  if (core) return core;
  const dot = id.indexOf('.');
  if (dot < 0) return id[0] ? id[0].toUpperCase() + id.slice(1) : id;
  const prop = id.slice(dot + 1);
  return all.filter((c) => c.toLowerCase().endsWith(`.${prop.toLowerCase()}`)).length > 1 ? id : prop;
}

/** "Level › Type"; "No grouping" for none. */
export const breadcrumb = (levels: readonly string[], all: readonly string[] = []): string => (levels.length ? levels.map((l) => levelLabel(l, all)).join(' › ') : 'No grouping');

/** Columns the issues can be grouped by, in menu order. `assignee` only when asked for. Core columns every list has; the others when some issue has a value. */
export function groupFields(columns: readonly IssueColumn[], allowAssignee: boolean): Array<{ id: string; label: string }> {
  const have = new Set(columns.filter((c) => c.count > 0).map((c) => c.name));
  const names = columns.map((c) => c.name);
  const out: Array<{ id: string; label: string }> = ['level', 'type', 'status', 'priority'].map((id) => ({ id, label: levelLabel(id) }));
  if (allowAssignee) out.push({ id: 'assignee', label: 'Assignee' });
  for (const id of ['unit', 'part', 'cell', 'facility', 'zone', 'system']) if (have.has(id)) out.push({ id, label: levelLabel(id) });
  const rank = (n: string): number => (/\.Specialty$/i.test(n) ? 0 : /\.Area$/i.test(n) ? 1 : 2);
  const psets = columns.filter((c) => c.source === 'pset' && c.count > 0).map((c) => c.name).sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));
  for (const id of psets) out.push({ id, label: levelLabel(id, names) });
  return out;
}

/** Fields not yet used as a level; none once MAX_GROUP_LEVELS are used. */
export function unusedFields(levels: readonly string[], fields: ReadonlyArray<{ id: string; label: string }>): Array<{ id: string; label: string }> {
  if (levels.length >= MAX_GROUP_LEVELS) return [];
  return fields.filter((f) => !levels.includes(f.id));
}

/** The presets whose levels all resolve to a column (Area › Specialty only when the issues have those properties). `has` asks the issue table for the column. */
export function usablePresets(has: (name: string) => boolean): GroupPreset[] {
  return GROUP_PRESETS.filter((p) => p.levels.every((l) => has(l)));
}

export function moveLevel(levels: readonly string[], i: number, dir: -1 | 1): string[] {
  const out = levels.slice();
  const j = i + dir;
  if (i < 0 || i >= out.length || j < 0 || j >= out.length) return out;
  [out[i], out[j]] = [out[j]!, out[i]!];
  return out;
}

export function reorderLevel(levels: readonly string[], from: number, to: number): string[] {
  const out = levels.slice();
  if (from < 0 || from >= out.length || to < 0 || to >= out.length || from === to) return out;
  out.splice(to, 0, out.splice(from, 1)[0]!);
  return out;
}

/** Remove level i. Unlike the classification tree the last level can go: no levels is the flat list. */
export function removeLevel(levels: readonly string[], i: number): string[] {
  return i < 0 || i >= levels.length ? levels.slice() : levels.filter((_, k) => k !== i);
}

export function addLevel(levels: readonly string[], id: string): string[] {
  if (levels.length >= MAX_GROUP_LEVELS || levels.includes(id)) return levels.slice();
  return [...levels, id];
}

// ---------------------------------------------------------------- storage

export const STATE_FIELDS = { levels: 'issues.tree.levels', sort: 'issues.tree.sort', assignee: 'issues.tree.assignee' } as const;
export const COLLAPSE_KEY = 'xray.issuetree.collapsed.v1';

export function loadState(storage: StorageLike | null): IssueTreeState {
  try {
    const o = storage ? readStoredFields(STATE_FIELDS, storage) : {};
    if (Object.keys(o).length) return normalizeState(o);
  } catch {
    /* a broken value is no value */
  }
  return { ...DEFAULT_STATE, levels: [...DEFAULT_LEVELS] };
}

export function saveState(storage: StorageLike | null, s: IssueTreeState): void {
  if (storage) writeStoredFields(STATE_FIELDS, { levels: s.levels, sort: s.sort, assignee: s.assignee }, storage);
}

/** The name the collapse state is kept under: one per grouping. */
export const groupingSig = (levels: readonly string[]): string => (levels.length ? levels.join('>') : 'flat');

export function loadCollapsed(storage: StorageLike | null, sig: string): Set<string> {
  try {
    const raw = storage?.getItem(COLLAPSE_KEY);
    const all = raw ? (JSON.parse(raw) as Record<string, unknown>) : {};
    const v = all[sig];
    return new Set(Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : []);
  } catch {
    return new Set();
  }
}

/** Keep the collapsed keys of one grouping; the others stay. An empty set removes the entry. */
export function saveCollapsed(storage: StorageLike | null, sig: string, keys: ReadonlySet<string>): void {
  if (!storage) return;
  try {
    const raw = storage.getItem(COLLAPSE_KEY);
    const all = (raw ? JSON.parse(raw) : {}) as Record<string, string[]>;
    if (keys.size) all[sig] = [...keys].slice(0, 2000);
    else delete all[sig];
    storage.setItem(COLLAPSE_KEY, JSON.stringify(all));
  } catch {
    /* not stored */
  }
}
