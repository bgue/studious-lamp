// The revision extension (docs/design/script-extensions.md A.2, C.8, D.2): what changed between an earlier model and the open one.
//
//   use revision "Plant rev B.ifc"
//   select new                                   -- new, changed, changes (both), deleted
//   select where class = IfcWall and revision.changed
//   repeat for each change in changes where category = "new"
//   put the count of deleted into n
//
// The compare is transient and read only (src/revision/transient.ts): two snapshots and `diffModels` in memory. Nothing is written to the
// revision store or to the ledger, and no review walk opens. `deleted` elements are not in the open model: they can be counted, listed
// and looped over; `hide`, `isolate` and `label` of them are refused with their own message. Drawing them as ghosts is not built.

import { compareTransient } from '../../../../revision/transient';
import { once, natural, warnOnce } from '../clash/shared';
import { registerColumns } from '../host';
import type { CollectionDef, ColumnDef, CompileCtx, ExtData, ExtHost, ExtNeed, HelpEntry, ParseCtx, ScriptExtension, SetDef, Unavailable } from '../types';
import { isPending } from '../types';
import { dataFromDiff, emptyData } from './data';
import type { ChangeRow, RevisionData } from './data';
import { revisionPort } from './port';

// ---------------------------------------------------------------- the data a statement needs

/** The data when it can be used; null when it is pending, or when its cause was reported (the first use reports it, the later ones are silent). */
function usable(c: CompileCtx, word: string): RevisionData | null {
  const d = c.data<RevisionData>('revision');
  if (isPending(d)) return null;
  if (d.state === 'no-earlier') return once(c, 'no-earlier', () => c.err('revision.no-earlier', c.site(), { word }));
  if (d.state === 'not-found') {
    const list = d.stored.length ? `The stored earlier models are ${d.stored.map((n) => `"${n}"`).join(' and ')}.` : 'No earlier model is stored here.';
    return once(c, 'not-found', () => c.err('revision.earlier-not-found', c.site(), { name: d.earlier, list }));
  }
  return d;
}

// ---------------------------------------------------------------- sets

/** Statements that act on elements of the open model: `deleted` is not in it, so most of them have nothing to act on. */
const ACTING = new Set(['show', 'hide', 'isolate', 'select', 'focus', 'fly', 'tint', 'label', 'highlight', 'ghost', 'desaturate', 'explode', 'orbit']);
/** Of these, the ones a deleted element cannot be given at all (the message of catalogue case 19). */
const REFUSED = new Set(['hide', 'isolate', 'label']);

interface SetNode {
  /** The statement the set stands in, when it is one that acts on elements ('' in a count, a loop source or a condition). */
  stmt: string;
}

/** The nearest statement word before the set on this line (the parser hands a set no statement, only the line's tokens). */
function statementBefore(p: ParseCtx): string {
  for (let k = -2; ; k--) {
    const t = p.cursor.peek(k);
    if (!t) return '';
    if (t.type === 'word' && ACTING.has(t.text.toLowerCase())) return t.text.toLowerCase();
  }
}

const fixed = (ids: (d: RevisionData) => string[], word: string): SetDef['how'] => ({
  parse: () => null,
  resolve(_node, c) {
    const d = usable(c, word);
    return d ? ids(d) : [];
  },
});

const headOf = (cats: readonly string[]) => (d: RevisionData): string[] => d.rows.filter((r) => cats.includes(r.category)).map((r) => r.element);

const DELETED: SetDef['how'] = {
  parse(p: ParseCtx): SetNode {
    const stmt = statementBefore(p);
    if (REFUSED.has(stmt)) throw p.fail('revision.deleted-not-here', { stmt }, p.cursor.peek(-1));
    return { stmt };
  },
  resolve(node, c) {
    const d = usable(c, 'deleted');
    if (!d) return [];
    const stmt = (node as SetNode | null)?.stmt ?? '';
    if (stmt && !REFUSED.has(stmt) && d.deleted.length) warnOnce(c, `deleted-draws:${stmt}`, () => c.warn('revision.deleted-nothing', c.site(), { stmt }));
    return d.deleted;
  },
};

const SETS: SetDef[] = [
  { words: ['new'], how: fixed(headOf(['new']), 'new') },
  { words: ['changed'], how: fixed(headOf(['changed', 'rematched']), 'changed') },
  { words: ['changes'], how: fixed(headOf(['new', 'changed', 'rematched']), 'changes') },
  { words: ['deleted'], how: DELETED, refuse: { hide: 'revision.deleted-not-here', isolate: 'revision.deleted-not-here', label: 'revision.deleted-not-here', tintBy: 'revision.deleted-not-here' } },
];

// ---------------------------------------------------------------- the collection

const changes: CollectionDef<ChangeRow> = {
  item: 'change',
  plural: 'changes',
  filter: 'criteria',
  fields: [
    { name: 'category', kind: 'text', describe: 'new, changed, deleted or rematched (the same element under a new GlobalId)', get: (r) => r.category },
    { name: 'flags', kind: 'text', describe: 'the kinds of change, comma separated: geometry, placement, class, type, attributes, storey, material, properties, systems', get: (r) => r.flags },
    { name: 'move', kind: 'number', describe: 'how far the element moved, in metres (empty when it did not, or the shapes were not compared)', get: (r) => r.move },
    { name: 'class', kind: 'text', describe: 'the IFC class', get: (r) => r.class },
    { name: 'name', kind: 'text', describe: 'the name', get: (r) => r.name },
    { name: 'storey', kind: 'text', describe: 'the storey', get: (r) => r.storey },
    { name: 'element', kind: 'element', describe: 'the GlobalId (of the earlier model for a deleted element)', get: (r) => r.element },
  ],
  orders: {
    category: (rows) => rows as ChangeRow[],
    storey: (rows) => [...(rows as ChangeRow[])].sort((a, b) => natural(a.storey, b.storey) || natural(a.class, b.class) || natural(a.name, b.name)),
    class: (rows) => [...(rows as ChangeRow[])].sort((a, b) => natural(a.class, b.class) || natural(a.name, b.name)),
  },
  defaultOrder: 'category',
  rows(c) {
    const d = c.data<RevisionData>('revision');
    if (isPending(d)) return d;
    const u = usable(c, 'repeat for each change');
    return u ? u.rows : [];
  },
  key: (r) => `revision:${r.key}`,
  elements: (r) => [r.element],
  label: (r) => `${r.category} ${r.class} ${r.name}`.trim(),
};

// ---------------------------------------------------------------- columns

const rowOf = (g: string, data: unknown): ChangeRow | undefined => (data as RevisionData).byHead.get(g);
const known = (g: string, data: unknown): boolean => (data as RevisionData).state === 'ok' && (data as RevisionData).headIds.has(g);

const COLUMNS: ColumnDef[] = ([
  { name: 'new', kind: 'yesno', describe: 'Is the element new since the earlier model?', get: (g, d) => (known(g, d) ? rowOf(g, d)?.category === 'new' : null) },
  { name: 'changed', kind: 'yesno', describe: 'Has the element changed since the earlier model?', get: (g, d) => (known(g, d) ? ['changed', 'rematched'].includes(rowOf(g, d)?.category ?? '') : null) },
  { name: 'category', kind: 'text', describe: 'new, changed, rematched or unchanged.', get: (g, d) => (known(g, d) ? rowOf(g, d)?.category ?? 'unchanged' : null) },
  { name: 'flags', kind: 'text', describe: 'The kinds of change, comma separated (empty when none).', get: (g, d) => (known(g, d) ? rowOf(g, d)?.flags ?? '' : null) },
  { name: 'move', kind: 'number', describe: 'How far the element moved, in metres.', get: (g, d) => (known(g, d) ? rowOf(g, d)?.move ?? null : null) },
] as ColumnDef[]).map((c) => ({ ...c, short: false }));

// ---------------------------------------------------------------- prepare

export async function prepareRevision(need: ExtNeed, host: ExtHost): Promise<ExtData | Unavailable> {
  if (!host.model) return { unavailable: 'no model is open', hint: 'Open a model, then run the script again.' };
  const port = revisionPort();
  if (!port) return { unavailable: 'comparing with an earlier model runs in the viewer', hint: 'Run the script in the viewer, with the model open.' };
  const name = typeof need.options[''] === 'string' ? (need.options[''] as string) : '';
  let data: RevisionData;
  if (!name) data = emptyData('no-earlier', '', []);
  else {
    host.progress(0, 3, 'Reading the earlier model');
    let { snap: base, names } = await port.stored(name);
    if (!base) base = await port.pick(host);
    if (!base) data = emptyData('not-found', name, names);
    else {
      host.progress(1, 3, 'Reading the open model');
      const head = await port.head(host);
      if (!head) return { unavailable: 'the open model could not be read', hint: 'Open it again, then run the script again.' };
      host.progress(2, 3, 'Comparing the two models');
      data = dataFromDiff(base, head, compareTransient(base, head), name, names);
    }
  }
  registerColumns(host.model.scene, 'revision', COLUMNS, data);
  return data;
}

// ---------------------------------------------------------------- help, grammar, messages

const HELP: HelpEntry[] = [
  { id: 'revision.use', group: 'Revisions', syntax: 'use revision "<earlier model>"', summary: 'Name the earlier model to compare with: a stored one by name, or an IFC file (the viewer asks for it when it is not stored). Nothing is stored by the comparison.', example: 'use revision "Plant rev A.ifc"' },
  { id: 'revision.sets', group: 'Revisions', syntax: 'new | changed | changes | deleted', summary: 'The elements that are new, changed (also an element that kept its look but got a new GlobalId), new or changed, or gone since the earlier model. `deleted` is not in the open model: count it and list it; it cannot be hidden or labelled.', example: 'use revision "Plant rev A.ifc"\nselect new' },
  { id: 'revision.loop', group: 'Revisions', syntax: 'repeat for each change in changes [where <filter>] [in order of category|storey|class]', summary: 'Visit each change. `it` is the element; read category, flags, move, class, name, storey and element with `the <field> of it`.', example: 'use revision "Plant rev A.ifc"\nrepeat for each change in changes where category = "new"\n  fly to it over 1 seconds\nend repeat' },
  { id: 'revision.columns', group: 'Revisions', syntax: 'revision.new | revision.changed | revision.category | revision.flags | revision.move', summary: 'Columns of every element for criteria and `tint ... by`.', example: 'use revision "Plant rev A.ifc"\nselect where class = IfcWall and revision.changed' },
];

const EBNF = `RevisionSet   ::= "new" | "changed" | "deleted" | "changes"       /* changes: new and changed together */
RevisionOption ::= String                                          /* the earlier model: a stored one by name, or an IFC file */
RevisionLoop  ::= "repeat" "for" "each" "change" "in" "changes" ( "where" Criteria )? ( "in" "order" "of" ( "category" | "storey" | "class" ) ( "descending" )? )?
RevisionColumn ::= "revision.new" | "revision.changed" | "revision.category" | "revision.flags" | "revision.move"`;

export const REVISION_EXTENSION: ScriptExtension = {
  ns: 'revision',
  title: 'Revisions',
  summary: 'What is new, changed or deleted since an earlier model, compared in memory.',
  options: [
    {
      name: '',
      plural: 'earlier models',
      once: 'compares with one earlier model',
      usage: 'use revision "earlier.ifc"',
      parse(p: ParseCtx): string {
        const t = p.cursor.next();
        if (t.type !== 'string') throw p.fail('syntax.expected-word', { word: '"the earlier model"', after: '`use revision`' }, t);
        return t.text;
      },
    },
  ],
  sets: SETS,
  collections: [changes as CollectionDef<unknown>],
  columns: COLUMNS,
  prepare: prepareRevision,
  diagnostics: {
    'revision.pending': { severity: 'info', message: 'The comparison with the earlier model runs when the script runs, so `{what}` is not checked yet.', hint: 'Press Run, or Check with data, to work it out now.' },
    'revision.no-earlier': { severity: 'error', message: '`{word}` needs an earlier model to compare with, and none is named.', hint: 'Add a line at the top: use revision "earlier.ifc".', fix: 'Add the line.' },
    'revision.earlier-not-found': { severity: 'error', message: 'I cannot find the earlier model "{name}".', hint: '{list} On the command line give the file with --earlier.' },
    'revision.deleted-not-here': { severity: 'error', message: '`{stmt} deleted` cannot work: deleted elements are not in this model.', hint: 'They can be counted and listed: the count of deleted, repeat for each change in changes where category = "deleted".' },
    'revision.deleted-nothing': { severity: 'warning', message: '`{stmt} deleted` has nothing to act on: deleted elements are not in this model, and drawing them as ghosts is not built.', hint: 'Count them or list them: the count of deleted, repeat for each change in changes where category = "deleted".' },
  },
  help: HELP,
  // No `examples`: the Script tab lists them in its example menu and compiles each one without a model, where these scripts can only say "worked out when the script runs". The help entries carry the examples.
  grammar: { ebnf: EBNF, keywords: ['revision', 'new', 'changed', 'deleted', 'changes', 'change'] },
};
