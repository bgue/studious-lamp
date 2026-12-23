// Field issues: the filter (chips -> query text), evaluation, grouping and the anchored elements. Pure. Design section 6.

import { QueryError, compile, literal, parseQuery, quoteIdent } from '../query';
import type { Expr, Operand } from '../query';
import type { SceneModel, ElementId } from '../types';
import { STORED_TYPE, issueTable } from './issueTable';
import { storedTypesOf, typeWords } from './typeWords';
import type { FieldTopic, FieldValue, IssueFilter, IssueGroup, GroupBy, IssueTable } from './fieldTypes';

const escLike = (s: string): string => s.replace(/[\\%_]/g, (c) => `\\${c}`);

/** The query text of a filter: picks (OR inside a column, AND between), the free text, then the hand-written query, all ANDed. Empty string: no filter. */
export function filterQuery(f: IssueFilter): string {
  const parts: string[] = [];
  for (const [col, vals] of Object.entries(f.pick)) {
    const v = vals.filter((x: FieldValue) => x !== undefined && x !== null);
    if (!v.length) continue;
    parts.push(v.length === 1 ? `${quoteIdent(col)} = ${literal(v[0]!)}` : `${quoteIdent(col)} IN (${v.map((x) => literal(x)).join(', ')})`);
  }
  const t = f.text?.trim();
  if (t) {
    const p = `'%${escLike(t).replace(/'/g, "''")}%'`;
    parts.push(`(title LIKE ${p} OR tag LIKE ${p} OR externalId LIKE ${p} OR labels LIKE ${p})`);
  }
  const q = f.query?.trim();
  if (q) parts.push(parts.length ? `(${q})` : q);
  return parts.join(' AND ');
}

/** With renamed types (typeWords.ts) a filter may use the stored type or the word people see: comparisons of `type` go to the stored types either means. */
function eitherWord(x: Expr): Expr {
  if (!Object.keys(typeWords()).length) return x;
  const isType = (o: Operand): boolean => o.kind === 'col' && /^\s*(?:topic)?type\s*$/i.test(o.name);
  const stored = (o: Operand): Operand => ({ kind: 'col', name: STORED_TYPE, quoted: true, pos: o.pos });
  const mean = (o: Operand): Operand[] => (o.kind === 'lit' && typeof o.value === 'string' ? (storedTypesOf(o.value) ?? [o.value]).map((value) => ({ kind: 'lit', value, pos: o.pos })) : [o]);
  const go = (e: Expr): Expr => {
    switch (e.kind) {
      case 'and': case 'or': return { kind: e.kind, items: e.items.map(go) };
      case 'not': return { kind: 'not', expr: go(e.expr) };
      case 'cmp': return isType(e.left) && e.right.kind === 'lit' && (e.op === '=' || e.op === '!=') ? { kind: 'in', neg: e.op === '!=', left: stored(e.left), list: mean(e.right) } : e;
      case 'in': return isType(e.left) ? { ...e, left: stored(e.left), list: e.list.flatMap(mean) } : e;
      case 'like': return isType(e.left) ? { kind: e.neg ? 'and' : 'or', items: [e, { ...e, left: stored(e.left) }] } : e;
      default: return e;
    }
  };
  return go(x);
}

export interface FilterResult {
  /** Row indices of the table (also indices into `table.topics`). */
  rows: number[];
  guids: string[];
  /** Columns of the query that no issue has (they read as NULL). */
  unknown: string[];
  /** A syntax error: `rows` is then empty. */
  error: QueryError | null;
}

/** The issues that match a filter (or query text). Never throws: an error comes back in `error`. No filter matches everything. */
export function applyFilter(table: IssueTable, filter: IssueFilter | string): FilterResult {
  const text = typeof filter === 'string' ? filter.trim() : filterQuery(filter);
  const T = table.topics;
  if (!text) return { rows: T.map((_, i) => i), guids: T.map((t) => t.guid), unknown: [], error: null };
  try {
    const c = compile(eitherWord(parseQuery(text)), table);
    const rows: number[] = [];
    for (let r = 0; r < table.size; r++) if (c.test(r)) rows.push(r);
    return { rows, guids: rows.map((r) => T[r]!.guid), unknown: c.unknown, error: null };
  } catch (e) {
    if (e instanceof QueryError) return { rows: [], guids: [], unknown: [], error: e };
    throw e;
  }
}

const NO_LEVEL = 'No level';
const NONE = 'None';

/**
 * Group issues. `level`: by elevation ascending, then levels without an elevation, "No level" last. A column: values in natural order,
 * missing last. `none`: one group. Groups keep the order of `topics` inside.
 */
export function groupIssues(topics: readonly FieldTopic[], by: GroupBy, model: SceneModel | null = null): IssueGroup[] {
  if (by === 'none') return topics.length ? [{ key: 'all', label: 'All', guids: topics.map((t) => t.guid) }] : [];
  const column = by === 'type' || by === 'status' || by === 'level' ? by : by.column;
  const table = issueTable(topics, model);
  const acc = table.accessor(column);
  const map = new Map<string, { label: string; guids: string[]; elev: number | null; value: FieldValue | null }>();
  topics.forEach((t, r) => {
    const v = acc ? acc(r) : null;
    const key = v === null ? '' : `${typeof v}:${String(v)}`;
    let g = map.get(key);
    if (!g) {
      g = { label: v === null ? (column === 'level' ? NO_LEVEL : NONE) : String(v), guids: [], elev: column === 'level' ? (t.field?.level?.elevation ?? null) : null, value: v };
      map.set(key, g);
    }
    g.guids.push(t.guid);
  });
  const list = [...map.entries()];
  list.sort(([ka, a], [kb, b]) => {
    if (ka === '' || kb === '') return ka === '' ? (kb === '' ? 0 : 1) : -1;
    if (column === 'level') {
      if (a.elev !== null && b.elev !== null && a.elev !== b.elev) return a.elev - b.elev;
      if ((a.elev === null) !== (b.elev === null)) return a.elev === null ? 1 : -1;
    }
    return a.label.localeCompare(b.label, undefined, { numeric: true });
  });
  return list.map(([k, g]) => ({ key: k === '' ? '\u0000none' : k, label: g.label, guids: g.guids }));
}

/** Element ids anchored by the pins of these issues (unique, in order of first use). Pins on an unknown element are skipped. */
export function anchoredElements(topics: readonly FieldTopic[], model: Pick<SceneModel, 'byGlobalId'>): ElementId[] {
  const seen = new Set<ElementId>();
  const out: ElementId[] = [];
  for (const t of topics) {
    const g = t.pin?.elementGuid;
    if (!g) continue;
    const id = model.byGlobalId.get(g.replace(/~\d+$/, ''));
    if (id === undefined || seen.has(id)) continue;
    seen.add(id);
    out.push(id);
  }
  return out;
}
