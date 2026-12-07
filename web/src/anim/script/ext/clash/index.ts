// The clash extension (docs/design/script-extensions.md A.2, C.7, D.2): the penetrations (and the clearance results) of the open model
// as a collection and as sets of elements.
//
//   use clash check penetration, clearance
//   repeat for each clash in clashes where priority = "High" in order of nearest
//   select clashes                       -- every element that is in a clash
//   hide class IfcWall clashing with class IfcPipeSegment
//   where clash.count > 1                -- a column of every element
//
// `prepare` asks the viewer's engine (engine.ts) once per run; the rows are keyed `clash:<check>|<a>|<b>`.

import { extHostOf, registerColumns } from '../host';
import type { CollectionDef, ColumnDef, CompileCtx, ExtData, ExtHost, ExtNeed, HelpEntry, ParseCtx, RelationDef, ScriptExtension, SetDef, Unavailable } from '../types';
import { isPending, isUnavailable } from '../types';
import type { OpImpl, OpOutcome } from '../../../../ops/types';
import type { ClashCheck } from '../../../../issues/clash';
import type { Elements } from '../../ast';
import { clashEngine } from './engine';
import { bySeverity, clashingElements, clearanceRows, dataOf, nearestChain, partnersOf, penetrationRows } from './rows';
import type { ClashData, ClashRow } from './rows';

const CHECKS: readonly ClashCheck[] = ['penetration', 'clearance'];
const natural = (a: string, b: string): number => a.localeCompare(b, 'en', { numeric: true, sensitivity: 'base' });
const PRIORITY_RANK: Record<string, number> = { High: 0, Normal: 1, Low: 2 };

// ---------------------------------------------------------------- the collection

const dataOrPending = (c: CompileCtx): ClashData | { pending: true } => c.data<ClashData>('clash');

const clashes: CollectionDef<ClashRow> = {
  item: 'clash',
  plural: 'clashes',
  filter: 'criteria',
  fields: [
    { name: 'title', kind: 'text', describe: 'what clashes with what', get: (r) => r.title },
    { name: 'check', kind: 'text', describe: 'the check that found it: penetration or clearance', get: (r) => r.check },
    { name: 'severity', kind: 'number', describe: 'how bad it is; larger is worse', get: (r) => r.severity },
    { name: 'priority', kind: 'text', describe: 'High, Normal or Low', get: (r) => r.priority },
    { name: 'status', kind: 'text', describe: 'opening, no opening or unknown (a penetration)', get: (r) => r.status || null },
    { name: 'gap', kind: 'number', describe: 'the clearance to the opening in millimetres; below 0 the opening is too small', get: (r) => r.gap },
    { name: 'storey', kind: 'text', describe: 'the storey', get: (r) => r.storey },
    { name: 'first', kind: 'element', describe: 'the GlobalId of the pipe, duct or focus element', get: (r) => r.first },
    { name: 'second', kind: 'element', describe: 'the GlobalId of the wall, slab or other element it meets', get: (r) => r.second },
    { name: 'x', kind: 'number', describe: 'where they meet, east, in metres', get: (r) => r.x },
    { name: 'y', kind: 'number', describe: 'where they meet, north, in metres', get: (r) => r.y },
    { name: 'z', kind: 'number', describe: 'where they meet, up, in metres', get: (r) => r.z },
  ],
  orders: {
    severity: (rows) => bySeverity(rows as ClashRow[]),
    nearest: (rows) => nearestChain(rows as ClashRow[]),
    route: (rows) => {
      const groups = new Map<string, ClashRow[]>();
      for (const r of rows as ClashRow[]) {
        const k = r.elevation === null ? 'x' : String(r.elevation);
        (groups.get(k) ?? groups.set(k, []).get(k)!).push(r);
      }
      return [...groups.values()].sort((a, b) => (a[0]!.elevation ?? Infinity) - (b[0]!.elevation ?? Infinity)).flatMap((g) => nearestChain(g));
    },
    storey: (rows) => [...(rows as ClashRow[])].sort((a, b) => (a.elevation ?? Infinity) - (b.elevation ?? Infinity) || natural(a.storey, b.storey) || b.severity - a.severity || natural(a.title, b.title)),
    priority: (rows) => [...(rows as ClashRow[])].sort((a, b) => (PRIORITY_RANK[a.priority] ?? 9) - (PRIORITY_RANK[b.priority] ?? 9) || b.severity - a.severity || natural(a.title, b.title)),
  },
  defaultOrder: 'severity',
  rows(c) {
    const d = dataOrPending(c);
    return isPending(d) ? d : d.rows;
  },
  key: (r) => r.key,
  elements: (r) => [r.first, r.second],
  label: (r) => r.title,
};

// ---------------------------------------------------------------- sets, relation, columns

const elementsOfAll = (_node: unknown, c: CompileCtx): string[] => {
  const d = dataOrPending(c);
  return isPending(d) ? [] : clashingElements(d);
};

const SETS: SetDef[] = [
  { words: ['clashes'], how: { parse: () => null, resolve: elementsOfAll } },
  { words: ['clashing'], how: { parse: () => null, resolve: elementsOfAll } },
];

const clashingWith: RelationDef = {
  words: ['clashing', 'with'],
  parse: (p: ParseCtx): Elements => p.elementBase(),
  resolve: (node, c) => {
    const d = dataOrPending(c);
    if (isPending(d)) return new Set<string>();
    return partnersOf(d, new Set(c.ids(node as Elements, 'listed')));
  },
};

const COLUMNS: ColumnDef[] = [
  { name: 'count', kind: 'number', short: false, describe: 'How many clashes the element is in (0 when none).', get: (g, data) => (data as ClashData).byElement.get(g)?.count ?? 0 },
  { name: 'clashing', kind: 'yesno', short: false, describe: 'Is the element in a clash?', get: (g, data) => (data as ClashData).byElement.has(g) },
  { name: 'worst', kind: 'number', short: false, describe: 'The severity of the worst clash the element is in (empty when none).', get: (g, data) => (data as ClashData).byElement.get(g)?.worst ?? null },
];

// ---------------------------------------------------------------- prepare

const NO_MODEL: Unavailable = { unavailable: 'no model is open', hint: 'Open a model, then run the script again.' };
const NO_ENGINE: Unavailable = { unavailable: 'the clash checks run in the viewer, with the model open', hint: 'Run the script in the viewer.' };

/** The clash rows of the checks, from the viewer's engine; no column is registered (the read operator `clash.list` uses this alone). */
export function clashData(checks: readonly ClashCheck[], host: ExtHost): ClashData | Unavailable {
  const model = host.model;
  if (!model) return NO_MODEL;
  const engine = clashEngine();
  if (!engine) return NO_ENGINE;
  const rows: ClashRow[] = [];
  if (checks.includes('penetration')) {
    host.progress(0, 1, 'Looking for penetrations');
    const pen = engine.penetrations();
    if (!pen) return { unavailable: 'the Penetrations tool is not here', hint: 'Run the script in the viewer, with a model that has geometry.' };
    rows.push(...penetrationRows(pen, model.scene));
  }
  if (checks.includes('clearance')) rows.push(...clearanceRows(engine.clearance() ?? [], model.scene));
  const seen = new Set<string>();
  const unique = rows.filter((r) => (seen.has(r.key) ? false : (seen.add(r.key), true)));
  host.progress(1, 1, 'Clashes');
  return dataOf(unique, [...checks]);
}

export function prepareClash(need: ExtNeed, host: ExtHost): ExtData | Unavailable {
  const checks = (Array.isArray(need.options.check) && need.options.check.length ? (need.options.check as ClashCheck[]) : ['penetration']) as ClashCheck[];
  const data = clashData(checks, host);
  if (!isUnavailable(data) && host.model) registerColumns(host.model.scene, 'clash', COLUMNS, data);
  return data;
}

// ---------------------------------------------------------------- the read operator clash.list (manifest: ext/ops.ts)

type ClashListParams = { checks?: ClashCheck[]; priority?: string; status?: string; limit?: number };
const cap = (s: string): string => s.charAt(0).toUpperCase() + s.slice(1);

/** `clash.list`: the rows of the clash collection (worst first), as data. Needs the viewer's checks, so it refuses headless with the reason of `prepare`. */
export const clashListImpl: OpImpl<ClashListParams> = {
  execute(ctx, p): OpOutcome {
    const checks = p.checks?.length ? p.checks : (['penetration'] as ClashCheck[]);
    const d = clashData(checks, extHostOf(ctx));
    if (isUnavailable(d)) return { ok: false, error: { code: 'poll_refused', message: `${cap(d.unavailable)}.${d.hint ? ` ${d.hint}` : ''}` } };
    const all = bySeverity(d.rows).filter((r) => (!p.priority || r.priority === p.priority) && (!p.status || r.status === p.status));
    const limit = Math.max(1, Math.min(2000, Math.floor(p.limit ?? 200)));
    const rows = all.slice(0, limit).map((r) => ({ key: r.key, title: r.title, check: r.check, severity: r.severity, priority: r.priority, status: r.status, gap: r.gap, storey: r.storey, first: r.first, second: r.second, x: r.x, y: r.y, z: r.z }));
    const by: Record<string, number> = {};
    for (const r of all) by[r.priority] = (by[r.priority] ?? 0) + 1;
    return {
      ok: true,
      value: { checks, count: all.length, byPriority: by, truncated: all.length > rows.length, rows },
      summary: `${all.length} clash${all.length === 1 ? '' : 'es'} (${checks.join(', ')})`,
      facts: { count: all.length, high: by['High'] ?? 0, truncated: all.length > rows.length },
    };
  },
};

// ---------------------------------------------------------------- help, grammar, messages

const HELP: HelpEntry[] = [
  { id: 'clash.loop', group: 'Clashes', syntax: 'repeat for each clash in clashes [where <filter>] [in order of severity|nearest|route|storey]', summary: 'Visit each penetration of the model, worst first. `it` is the pair of elements; `the title of it` and the other fields (severity, priority, status, gap, storey, x, y, z) are read with `the <field> of it`.', example: 'repeat for each clash in clashes where priority = "High" in order of nearest\n  fly to it over 1.5 seconds margin 3\n  caption the title of it for 2 seconds\nend repeat' },
  { id: 'clash.set', group: 'Clashes', syntax: 'clashes | clashing', summary: 'Every element that is in a clash. `the count of clashes` is the number of clashes (rows), not of elements; count the elements with `the count of (clashing)`.', example: 'select clashes' },
  { id: 'clash.with', group: 'Clashes', syntax: '<elements> clashing with <elements>', summary: 'The elements that clash with the ones named after `with`.', example: 'select class IfcWall clashing with class IfcPipeSegment' },
  { id: 'clash.use', group: 'Clashes', syntax: 'use clash check penetration, clearance', summary: 'Choose the checks: penetration (the default) is the Penetrations tool; clearance reads what the Clearance tool found.', example: 'use clash check penetration' },
  { id: 'clash.columns', group: 'Clashes', syntax: 'clash.count | clash.clashing | clash.worst', summary: 'Columns of every element for criteria: how many clashes it is in, whether it is in one, the worst severity.', example: 'select where clash.count > 1' },
];

const EBNF = `ClashSet      ::= "clashes" | "clashing"                           /* the elements of every clash */
ClashWith     ::= "clashing" "with" ElemBase
ClashOption   ::= "check" ClashCheck ( "," ClashCheck )*
ClashCheck    ::= "penetration" | "clearance"
ClashLoop     ::= "repeat" "for" "each" "clash" "in" "clashes" ( "where" Criteria )? ( "in" "order" "of" ClashOrder ( "descending" )? )?
ClashOrder    ::= "severity" | "nearest" | "route" | "storey" | "priority" | ClashField
ClashField    ::= "title" | "check" | "severity" | "priority" | "status" | "gap" | "storey" | "first" | "second" | "x" | "y" | "z"
ClashColumn   ::= "clash.count" | "clash.clashing" | "clash.worst"`;

export const CLASH_EXTENSION: ScriptExtension = {
  ns: 'clash',
  title: 'Clashes',
  summary: 'Penetrations and clearance clashes of the model, as a collection and a set.',
  options: [
    {
      name: 'check',
      plural: 'checks',
      once: 'runs one list of checks',
      usage: 'use clash check penetration, clearance',
      parse(p: ParseCtx): ClashCheck[] {
        const out: ClashCheck[] = [];
        do {
          const t = p.cursor.peek();
          const w = t?.type === 'word' ? t.text.toLowerCase() : '';
          if (!t || !(CHECKS as readonly string[]).includes(w)) throw p.fail('clash.check-unknown', { name: t?.text ?? 'nothing' }, t);
          p.cursor.next();
          if (!out.includes(w as ClashCheck)) out.push(w as ClashCheck);
        } while (p.cursor.eatPunct(','));
        return out;
      },
    },
  ],
  sets: SETS,
  relations: [clashingWith],
  collections: [clashes as CollectionDef<unknown>],
  columns: COLUMNS,
  prepare: prepareClash,
  diagnostics: {
    'clash.pending': { severity: 'info', message: 'The clash check runs when the script runs, so `{what}` is not checked yet.', hint: 'Press Run, or Check with data, to work it out now.' },
    'clash.check-unknown': { severity: 'error', message: 'I do not know the clash check `{name}`.', hint: 'The checks are penetration and clearance. Write: use clash check penetration, clearance.' },
  },
  help: HELP,
  // The editor check has no clash data: the loop runs zero times there and the check says "worked out when the script runs". Run prepares first.
  examples: [
    {
      name: 'Plant clash round',
      model: 'Process-Plant',
      text: [
        '-- The worst penetrations first, each one flown to and marked.',
        'put the count of clashes into n',
        'caption n & " penetrations" for 2 seconds',
        'repeat for each clash in clashes where priority = "High" in order of nearest',
        '  fly to it over 1.5 seconds margin 3',
        '  highlight it red for 2 seconds',
        '  caption the title of it for 2 seconds',
        '  if index >= 5 then exit repeat',
        'end repeat',
        'clear look',
      ].join('\n'),
    },
  ],
  grammar: { ebnf: EBNF, keywords: ['clash', 'clashes', 'clashing', 'penetration', 'clearance', 'check'] },
};
