// Field issues: the state behind the panel, the pins and the Sets view. No DOM, no three.js. One filter, one grouping, one colouring,
// the legend entries that are hidden, the saved issue sets. `compute()` is cached: it runs again only when the issues, the filter, the
// colouring or the hidden entries changed, so the list predicate and the pin layer read it for free on every render.
// Design sections 6 and 7.

import type { StorageLike } from '../selectionSets';
import type { SceneModel, ElementId } from '../types';
import { isPrivateProp } from './fieldModel';
import { anchoredElements, applyFilter, filterQuery, groupIssues } from './fieldFilter';
import type { FilterResult } from './fieldFilter';
import { loadIssueSets, saveIssueSets } from './fieldStore';
import { pinStyle } from './fieldStyle';
import { pinMask } from './pinRules';
import type { PinRule } from './pinRules';
import { issueTable } from './issueTable';
import { relationOf, relationView } from './relationQuery';
import type { RelationView } from './relationQuery';
import type { ColourBy, FieldHost, FieldTemplate, FieldTopic, FieldValue, GroupBy, IssueFilter, IssueGroup, IssueSet, IssueTable, PinStyle } from './fieldTypes';

export interface StateDeps {
  host: Pick<FieldHost, 'model' | 'topics' | 'templates' | 'select'>;
  /** A number that changes whenever an issue is added, removed or edited. */
  rev(): number | string;
  storage: StorageLike | null;
  modelName(): string;
}

export interface Computed {
  table: IssueTable;
  /** The issues in scope (all). */
  all: readonly FieldTopic[];
  /** The issues that pass the filter (before the legend). */
  filtered: FieldTopic[];
  result: FilterResult;
  style: PinStyle;
  /** Guids that pass the filter and whose legend entry is not hidden: the rows of the list and the pins at full strength. */
  visible: ReadonlySet<string>;
  /** The colours of the pins drawn: `style.colours` of the issues that have a pin, less the pins that the pin rules hide (the list is not touched by the rules). */
  pinColours: ReadonlyMap<string, string>;
  /** The compiled filter text. */
  query: string;
  /** The first relation function in the query (sameLevel, same, distance, planDistance) with what the list and the ring need; null without one. */
  relation: RelationView | null;
}

const EVAL_DELAY_MS = 200;

export class FieldState {
  filter: IssueFilter = { pick: {} };
  groupBy: GroupBy = 'none';
  colourBy: ColourBy = 'type';
  /** The user chose a colouring or hid a legend entry: the points layer shows even with few pins. */
  colourExplicit = false;
  /** Legend labels whose pins and rows are hidden. */
  readonly hidden = new Set<string>();
  /** Filtered-out pins are drawn faint instead of hidden. */
  dim = false;
  /** Rules that hide or show pins by a query (`issues.pinsHide` and the others), applied in order. The list is not touched. */
  rules: PinRule[] = [];
  /** Issues picked in the list (ctrl or shift click, "Select shown") for an edit of many at once. */
  readonly picked = new Set<string>();
  /** The issue set whose filter is applied, if any. */
  activeSet: string | null = null;
  sets: IssueSet[] = [];
  private readonly listeners = new Set<() => void>();
  private setListeners = new Set<() => void>();
  private cache: Computed | null = null;
  private stamp: number | string = -1;
  private dirty = true;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private lastSetsRev: number | string = -1;
  private loadedFor = '';

  constructor(readonly deps: StateDeps) {}

  onChange(cb: () => void): () => void {
    this.listeners.add(cb);
    return () => this.listeners.delete(cb);
  }
  onSets(cb: () => void): () => void {
    this.setListeners.add(cb);
    return () => this.setListeners.delete(cb);
  }
  emit(): void {
    this.dirty = true;
    for (const l of [...this.listeners]) l();
  }
  /** The issues changed (or the model): recompute on next read and re-evaluate the sets after a pause. */
  invalidate(): void {
    this.dirty = true;
    this.scheduleEval();
  }

  /** Load the issue sets of the current model. */
  loadSets(): void {
    const name = this.deps.modelName();
    this.loadedFor = name;
    this.sets = loadIssueSets(this.deps.storage, name) ?? [];
    this.activeSet = null;
    this.lastSetsRev = -1;
    for (const l of [...this.setListeners]) l();
    this.scheduleEval();
  }

  // ---------------------------------------------------------------- compute

  compute(): Computed {
    const rev = this.deps.rev();
    if (this.cache && !this.dirty && this.stamp === rev) return this.cache;
    const all = this.deps.host.topics();
    const model = this.deps.host.model();
    const table = issueTable(all, model);
    const query = filterQuery(this.filter);
    const result = applyFilter(table, query);
    const filtered = result.rows.length === all.length ? [...all] : result.rows.map((r) => all[r]!);
    const style = pinStyle(filtered, this.colourBy, this.hidden, model);
    const visible = new Set(style.colours.keys());
    const mask = pinMask(table, this.rules);
    const index = new Map(all.map((t, i) => [t.guid, i]));
    const pinned = new Set(all.filter((t) => t.pin).map((t) => t.guid));
    const kept = new Map<string, string>();
    for (const [g, col] of style.colours) if (pinned.has(g) && (!mask || mask[index.get(g) ?? -1] === 1)) kept.set(g, col);
    const pinColours: ReadonlyMap<string, string> = kept;
    const rel = result.error ? null : relationOf(query);
    const relation = rel ? relationView(rel, table, model) : null;
    this.cache = { table, all, filtered, result, style, visible, pinColours, query, relation };
    this.stamp = rev;
    this.dirty = false;
    return this.cache;
  }

  /** Any filter, hidden legend entry or query is in force. */
  active(): boolean {
    return filterQuery(this.filter) !== '' || this.hidden.size > 0 || this.rules.length > 0;
  }

  /** The list predicate: a row shows when it passes the filter and its legend entry is not hidden. */
  isVisible(t: { guid: string }): boolean {
    return this.compute().visible.has(t.guid);
  }

  // ---------------------------------------------------------------- filter

  setPick(column: string, values: readonly FieldValue[]): void {
    if (values.length) this.filter.pick[column] = [...values];
    else delete this.filter.pick[column];
    this.activeSet = null;
    this.emit();
  }
  togglePick(column: string, value: FieldValue): void {
    const cur = this.filter.pick[column] ?? [];
    const has = cur.some((v) => v === value);
    this.setPick(column, has ? cur.filter((v) => v !== value) : [...cur, value]);
  }
  setQuery(q: string): void {
    this.filter.query = q;
    this.activeSet = null;
    this.emit();
  }
  /** Replace the filter by a relation query ("Find related", the top-bar phrase): the list, the pins and saved sets use it. */
  applyRelated(query: string): void {
    this.filter = { pick: {}, query };
    this.hidden.clear();
    this.activeSet = null;
    this.emit();
  }
  /** The distance of an issue to the reference of an active distance relation, metres; null when there is none or the issue has no pin. */
  distanceOf(guid: string): number | null {
    return this.compute().relation?.distances.get(guid) ?? null;
  }
  /** Nearest first when a distance relation is active (issues without a pin last, the rest keeps its order); else the list as it is. */
  order<T extends { guid: string }>(list: T[]): T[] {
    const d = this.compute().relation?.distances;
    if (!d || !d.size) return list;
    return list.map((t, i) => ({ t, i, d: d.get(t.guid) ?? Infinity })).sort((a, b) => a.d - b.d || a.i - b.i).map((x) => x.t);
  }
  clearFilter(): void {
    this.filter = { pick: {} };
    this.hidden.clear();
    this.rules = [];
    this.activeSet = null;
    this.emit();
  }
  setGroup(g: GroupBy): void {
    this.groupBy = g;
    this.emit();
  }
  setColour(c: ColourBy): void {
    this.colourBy = c;
    this.colourExplicit = true;
    this.hidden.clear();
    this.emit();
  }
  toggleHidden(label: string): void {
    if (this.hidden.has(label)) this.hidden.delete(label);
    else this.hidden.add(label);
    this.colourExplicit = true;
    this.emit();
  }
  /** Show only one legend group: every other entry of `all` is hidden. Shift-click on a legend entry. */
  showOnly(label: string, all: readonly string[]): void {
    this.hidden.clear();
    for (const l of all) if (l !== label) this.hidden.add(l);
    this.colourExplicit = true;
    this.emit();
  }
  /** Add a pin rule (`only` replaces the rules before it: it says what shows). */
  addRule(rule: PinRule): void {
    this.rules = rule.op === 'only' ? [rule] : [...this.rules, rule];
    this.colourExplicit = true;
    this.emit();
  }
  /** Back to the plain pins: no rules, no hidden legend entry, coloured by type. The list filter stays. */
  resetPins(): void {
    this.rules = [];
    this.hidden.clear();
    this.colourBy = 'type';
    this.emit();
  }
  /** Take an issue in or out of the picked set (many-issue edits). */
  togglePicked(guid: string): boolean {
    if (!this.picked.delete(guid)) this.picked.add(guid);
    this.emit();
    return this.picked.has(guid);
  }
  setPicked(guids: Iterable<string>): void {
    this.picked.clear();
    for (const g of guids) this.picked.add(g);
    this.emit();
  }
  setDim(on: boolean): void {
    this.dim = on;
    this.emit();
  }

  groups(topics: readonly FieldTopic[]): IssueGroup[] {
    return groupIssues(topics, this.groupBy, this.deps.host.model());
  }

  // ---------------------------------------------------------------- elements

  /** The elements anchored by the issues that are visible now. */
  anchored(): ElementId[] {
    const c = this.compute();
    const model = this.deps.host.model();
    if (!model) return [];
    return anchoredElements(c.filtered.filter((t) => c.visible.has(t.guid)), model);
  }
  selectAnchored(): number {
    const ids = this.anchored();
    if (ids.length) this.deps.host.select(ids, { frame: true });
    return ids.length;
  }

  // ---------------------------------------------------------------- issue sets

  private persist(): void {
    saveIssueSets(this.deps.storage, this.loadedFor || this.deps.modelName(), this.sets);
  }

  /** Save the current filter as an issue set (same name: replaced). Returns null when there is no filter to save. */
  saveSet(name: string): IssueSet | null {
    const n = name.trim().slice(0, 120);
    const query = filterQuery(this.filter);
    if (!n || !query) return null;
    const c = this.compute();
    const set: IssueSet = { name: n, kind: 'issue-criteria', query, guids: [...c.result.guids] };
    const i = this.sets.findIndex((s) => s.name === n);
    if (i >= 0) this.sets[i] = set;
    else this.sets.push(set);
    this.activeSet = n;
    this.persist();
    for (const l of [...this.setListeners]) l();
    this.emit();
    return set;
  }

  /** Make the filter of a set the current one. */
  applySet(i: number): boolean {
    const s = this.sets[i];
    if (!s) return false;
    this.filter = { pick: {}, query: s.query };
    this.hidden.clear();
    this.activeSet = s.name;
    this.emit();
    return true;
  }

  removeSet(i: number): boolean {
    const s = this.sets[i];
    if (!s) return false;
    this.sets.splice(i, 1);
    if (this.activeSet === s.name) this.activeSet = null;
    this.persist();
    for (const l of [...this.setListeners]) l();
    this.emit();
    return true;
  }

  /** Re-run the queries of all sets now; true when a set changed. */
  evaluateSets(): boolean {
    if (!this.sets.length) return false;
    const c = this.compute();
    let changed = false;
    this.sets = this.sets.map((s) => {
      const r = applyFilter(c.table, s.query);
      if (r.error) return s;
      const same = r.guids.length === s.guids.length && r.guids.every((g, i) => g === s.guids[i]);
      if (same) return s;
      changed = true;
      return { ...s, guids: r.guids };
    });
    this.lastSetsRev = this.deps.rev();
    if (changed) {
      this.persist();
      for (const l of [...this.setListeners]) l();
    }
    return changed;
  }

  private scheduleEval(): void {
    if (!this.sets.length || this.timer) return;
    this.timer = setTimeout(() => {
      this.timer = null;
      if (this.lastSetsRev !== this.deps.rev()) this.evaluateSets();
    }, EVAL_DELAY_MS);
  }

  /** Cancel the pending re-evaluation (tests, dispose). */
  dispose(): void {
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
  }
}

// ---------------------------------------------------------------- CSV

const CSV_CORE: ReadonlyArray<readonly [string, string]> = [
  ['number', 'number'], ['title', 'title'], ['type', 'type'], ['status', 'status'], ['priority', 'priority'], ['level', 'level'], ['due', 'due'],
  ['created', 'created'], ['source', 'source'], ['externalId', 'externalId'], ['tag', 'tag'], ['placed', 'placed'], ['x', 'x'], ['y', 'y'], ['z', 'z'],
];

/** A cell of CSV text: quoted when needed; a leading `=`, `+`, `-`, `@` or tab gets an apostrophe so a spreadsheet does not run it. */
export function csvCell(v: FieldValue | null | undefined): string {
  if (v === null || v === undefined) return '';
  let s = typeof v === 'number' ? String(v) : String(v);
  if (typeof v === 'string' && /^[=+\-@\t\r]/.test(s) && !/^[-+]?\d+(\.\d+)?$/.test(s)) s = `'${s}`;
  return /[",\r\n;]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

/**
 * The issues as CSV (comma, header row, `\r\n`): the core columns, then every property column `<Set>.<Prop>` that some issue has.
 * Private properties (and `person` ones) are left out. No assignee, no author, no comments.
 */
export function issuesCsv(topics: readonly FieldTopic[], templates: readonly FieldTemplate[], model: SceneModel | null = null): string {
  const table = issueTable(topics, model);
  const psetCols = table.columns().filter((c) => c.source === 'pset' && !isPrivateProp(templates, c.name.slice(0, c.name.indexOf('.')), c.name.slice(c.name.indexOf('.') + 1)));
  const cols = [...CSV_CORE.map(([h, c]) => [h, c] as const), ...psetCols.map((c) => [c.name, c.name] as const)];
  const acc = cols.map(([, c]) => table.accessor(c));
  const lines = [cols.map(([h]) => csvCell(h)).join(',')];
  for (let r = 0; r < topics.length; r++) lines.push(acc.map((a) => csvCell(a ? a(r) : null)).join(','));
  return `${lines.join('\r\n')}\r\n`;
}
