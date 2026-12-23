// The Issues list as a tree (like the model tree): nested group rows (up to 3 levels) and one-line issue rows. Pure: no DOM, no
// three.js. `buildIssueTree` groups and sorts, `flattenIssueTree` gives the rows for the collapse state, the pin helpers decide what the
// eye of a group row does (the legend's hide for the colour key, pin rules otherwise).

import { equalsQuery } from '../query';
import type { SceneModel } from '../types';
import { issueTable } from './issueTable';
import type { PinRule } from './pinRules';
import type { FieldTopic, FieldValue, IssueTable, LegendEntry } from './fieldTypes';
import { typeLabel } from './typeWords';

export const MAX_GROUP_LEVELS = 3;
export const NONE_LABEL = 'None';
export const NO_LEVEL_LABEL = 'No level';

/** `none`: no value; sorts after every value. */
export type GroupValue = FieldValue | null;

export type SortKey = 'number' | 'title' | 'newest' | 'status';
export const SORT_LABEL: Record<SortKey, string> = { number: 'Pin number', title: 'Title', newest: 'Newest first', status: 'Status' };

export interface GroupNode {
  kind: 'group';
  key: string;
  label: string;
  /** The column this level groups by (`level`, `type`, `Field.Area`, `assignee`). */
  field: string;
  value: GroupValue;
  /** The values of the levels above and this one: `[['level', 'L1'], ['type', 'Punch']]`. */
  path: Array<[string, GroupValue]>;
  count: number;
  /** Every issue under the group, in tree order. */
  guids: string[];
  children: TreeNode[];
}
export interface IssueNode {
  kind: 'issue';
  key: string;
  guid: string;
  /** The title: what type-ahead matches. */
  label: string;
}
export type TreeNode = GroupNode | IssueNode;

export interface FlatIssueRow {
  node: TreeNode;
  depth: number;
  expanded: boolean;
  hasChildren: boolean;
}

export interface BuildOptions {
  /** Column names, top level first. Empty: a flat list. At most MAX_GROUP_LEVELS are used. */
  levels: readonly string[];
  sort?: SortKey;
  model?: SceneModel | null;
  /** Metres to the reference of an active distance relation: nearest first overrides `sort`; issues without a distance last. */
  distances?: ReadonlyMap<string, number> | null;
  /** A table built for the same topics (saves building it twice). */
  table?: IssueTable;
}

const missing = (field: string): string => (field === 'level' ? NO_LEVEL_LABEL : NONE_LABEL);

/** The value of an issue for a grouping column. `assignee` is not a column of the issue table: it reads the topic (the panel offers it only when opted in). */
function valueFn(table: IssueTable, field: string): ((r: number) => GroupValue) | null {
  if (field === 'assignee') return (r) => table.topics[r]?.assignedTo?.trim() || null;
  const acc = table.accessor(field);
  return acc ? (r) => (acc(r) as GroupValue) ?? null : null;
}

const valueKey = (v: GroupValue): string => (v === null ? '' : `${typeof v}:${String(v)}`);

function compareIssues(a: FieldTopic, b: FieldTopic, sort: SortKey): number {
  const num = (): number => (a.pinNumber ?? Infinity) - (b.pinNumber ?? Infinity);
  const title = (): number => a.title.localeCompare(b.title, undefined, { numeric: true });
  let c = 0;
  if (sort === 'title') c = title();
  else if (sort === 'newest') c = (b.creationDate || '').localeCompare(a.creationDate || '');
  else if (sort === 'status') c = (a.topicStatus || '').localeCompare(b.topicStatus || '');
  if (c) return c;
  const n = num();
  return Number.isNaN(n) ? title() : n || title();
}

/** Group, order and number the tree. A level whose column no issue has is skipped. */
export function buildIssueTree(topics: readonly FieldTopic[], o: BuildOptions): TreeNode[] {
  const table = o.table ?? issueTable(topics, o.model ?? null);
  const sort = o.sort ?? 'number';
  const dist = o.distances && o.distances.size ? o.distances : null;
  const levels: Array<{ field: string; val: (r: number) => GroupValue }> = [];
  for (const f of o.levels.slice(0, MAX_GROUP_LEVELS)) {
    const val = valueFn(table, f);
    if (val) levels.push({ field: f, val });
  }
  const T = table.topics;
  const issueOrder = (rows: number[]): number[] => {
    const out = rows.slice();
    out.sort((x, y) => {
      if (dist) {
        const d = (dist.get(T[x]!.guid) ?? Infinity) - (dist.get(T[y]!.guid) ?? Infinity);
        if (d && !Number.isNaN(d)) return d;
      }
      return compareIssues(T[x]!, T[y]!, sort);
    });
    return out;
  };
  const build = (rows: number[], depth: number, parent: string, path: Array<[string, GroupValue]>): TreeNode[] => {
    if (depth >= levels.length) return issueOrder(rows).map((r) => ({ kind: 'issue' as const, key: `i:${T[r]!.guid}`, guid: T[r]!.guid, label: T[r]!.title }));
    const lv = levels[depth]!;
    const map = new Map<string, { value: GroupValue; rows: number[]; elev: number | null }>();
    for (const r of rows) {
      const v = lv.val(r);
      const k = valueKey(v);
      let g = map.get(k);
      if (!g) map.set(k, (g = { value: v, rows: [], elev: lv.field === 'level' ? (T[r]!.field?.level?.elevation ?? null) : null }));
      g.rows.push(r);
    }
    const list = [...map.entries()];
    list.sort(([ka, a], [kb, b]) => {
      if (ka === '' || kb === '') return ka === '' ? (kb === '' ? 0 : 1) : -1;
      if (lv.field === 'level') {
        if (a.elev !== null && b.elev !== null && a.elev !== b.elev) return a.elev - b.elev;
        if ((a.elev === null) !== (b.elev === null)) return a.elev === null ? 1 : -1;
      }
      return String(a.value).localeCompare(String(b.value), undefined, { numeric: true });
    });
    return list.map(([k, g]): GroupNode => {
      const key = `${parent}/${lv.field}=${k}`;
      const p: Array<[string, GroupValue]> = [...path, [lv.field, g.value]];
      const children = build(g.rows, depth + 1, key, p);
      const guids: string[] = [];
      for (const c of children) {
        if (c.kind === 'issue') guids.push(c.guid);
        else guids.push(...c.guids);
      }
      return { kind: 'group', key, label: g.value === null ? missing(lv.field) : String(g.value), field: lv.field, value: g.value, path: p, count: guids.length, guids, children };
    });
  };
  // The rows of `topics` in the table: a shared table may hold more topics than the ones to show.
  let start: number[];
  if (T === topics || T.length === topics.length) start = T.map((_, i) => i);
  else {
    const at = new Map<string, number>();
    T.forEach((t, i) => at.set(t.guid, i));
    start = [];
    for (const t of topics) {
      const r = at.get(t.guid);
      if (r !== undefined) start.push(r);
    }
  }
  return build(start, 0, 'g', []);
}

/** The rows on screen: expanded groups only. `collapsed` holds the keys of the closed groups (a group is open unless listed). */
export function flattenIssueTree(roots: readonly TreeNode[], collapsed: ReadonlySet<string>): FlatIssueRow[] {
  const rows: FlatIssueRow[] = [];
  const walk = (n: TreeNode, depth: number): void => {
    if (n.kind === 'issue') {
      rows.push({ node: n, depth, expanded: false, hasChildren: false });
      return;
    }
    const expanded = n.children.length > 0 && !collapsed.has(n.key);
    rows.push({ node: n, depth, expanded, hasChildren: n.children.length > 0 });
    if (expanded) for (const c of n.children) walk(c, depth + 1);
  };
  for (const r of roots) walk(r, 0);
  return rows;
}

/** Keys of every group that has children: "Collapse all" is this set, "Expand all" the empty set. */
export function groupKeys(roots: readonly TreeNode[]): Set<string> {
  const out = new Set<string>();
  const walk = (n: TreeNode): void => {
    if (n.kind !== 'group') return;
    if (n.children.length) out.add(n.key);
    n.children.forEach(walk);
  };
  roots.forEach(walk);
  return out;
}

/** The collapsed keys that still name a group of this tree (a stored set outlives the issues it was made for). */
export function pruneCollapsed(collapsed: ReadonlySet<string>, roots: readonly TreeNode[]): Set<string> {
  const have = groupKeys(roots);
  return new Set([...collapsed].filter((k) => have.has(k)));
}

/** The groups to open so that the issue shows (its ancestors), by key. */
export function ancestorsOf(roots: readonly TreeNode[], guid: string): string[] {
  const walk = (n: TreeNode, trail: string[]): string[] | null => {
    if (n.kind === 'issue') return n.guid === guid ? trail : null;
    for (const c of n.children) {
      const r = walk(c, [...trail, n.key]);
      if (r) return r;
    }
    return null;
  };
  for (const r of roots) {
    const x = walk(r, []);
    if (x) return x;
  }
  return [];
}

// ---------------------------------------------------------------- the eye of a group row

/** The query text for the issues of a group (its path ANDed). Assignee is not a column: those groups name their issues. */
export function groupWhere(g: GroupNode): string {
  if (g.path.some(([f]) => f === 'assignee')) return `guid IN (${g.guids.map((x) => `'${x.replace(/'/g, "''")}'`).join(', ')})`;
  return g.path.map(([f, v]) => equalsQuery(f, v)).join(' AND ');
}

/** The legend label of a group when its level is the pin colour key (the legend's hide is then the eye), else null. */
export function legendLabelOf(g: GroupNode, colourColumn: string, legend: readonly LegendEntry[]): string | null {
  if (g.path.length !== 1 || g.field.toLowerCase() !== colourColumn.toLowerCase()) return null;
  const label = g.value === null ? NONE_LABEL : String(g.value);
  return legend.some((e) => e.label === label) ? label : null;
}

export type EyeState = 'shown' | 'hidden' | 'some' | 'none';

/** What the pins of a group show: `drawn` is the set of guids whose pin is drawn (filter, legend and rules applied); `pinned` the guids that have a pin at all. */
export function eyeState(g: GroupNode, pinned: { has(k: string): boolean }, drawn: { has(k: string): boolean }): EyeState {
  let n = 0;
  let on = 0;
  for (const id of g.guids) {
    if (!pinned.has(id)) continue;
    n++;
    if (drawn.has(id)) on++;
  }
  if (!n) return 'none';
  return on === 0 ? 'hidden' : on === n ? 'shown' : 'some';
}

/**
 * The rules after the eye of a group was pressed. The rules of the same query are replaced; a `show` is only added while some other
 * rule can still hide the pins (else it would be noise).
 */
export function groupPinRules(rules: readonly PinRule[], where: string, show: boolean): PinRule[] {
  const rest = rules.filter((r) => !(r.where === where && (r.op === 'hide' || r.op === 'show')));
  if (show) return rest.some((r) => r.op === 'hide' || r.op === 'only') ? [...rest, { op: 'show', where }] : rest;
  return [...rest, { op: 'hide', where }];
}

// ---------------------------------------------------------------- one-line row bits

/** `Open` O, `In progress` IP, `Resolved`/`Closed`/`Done` a tick, `Draft` D; any other status its first two letters. Empty for none. */
export function statusAbbr(s: string): string {
  const t = s.trim();
  if (!t) return '';
  if (/^(closed|resolved|done|complete|completed|fixed|verified)$/i.test(t)) return '✓';
  if (/progress|active|review/i.test(t)) return 'IP';
  if (/^open$/i.test(t)) return 'O';
  if (/^draft$/i.test(t)) return 'D';
  if (/^(new|todo|to do)$/i.test(t)) return 'N';
  return t.slice(0, 2);
}

/** `!!` critical or urgent, `!` high, `↓` low, nothing for the rest. */
export function priorityMark(p: string | undefined): string {
  const t = (p ?? '').trim();
  if (!t) return '';
  if (/critical|urgent|blocker/i.test(t)) return '!!';
  if (/high|major/i.test(t)) return '!';
  if (/low|minor/i.test(t)) return '↓';
  return '';
}

/** Everything the row knows, for its tooltip. */
export function issueTitleTip(t: FieldTopic, distance?: string): string {
  const lines = [`${t.pinNumber !== undefined ? `${t.pinNumber}. ` : ''}${t.title}`];
  const bits = [typeLabel(t.topicType), t.topicStatus, t.priority, t.field?.level?.name, t.assignedTo].filter(Boolean);
  if (bits.length) lines.push(bits.join(' · '));
  if (distance) lines.push(`Distance ${distance}`);
  if (t.description) lines.push(t.description.length > 140 ? `${t.description.slice(0, 140)}...` : t.description);
  return lines.join('\n');
}
