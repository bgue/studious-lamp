// The issues extension: declared by the kernel (docs/design/script-extensions.md A.2). The issue-round statements and the loop over
// issues stay in the parser and the compiler; the collection `issues` is wired to that code (the generic loop hands `issue` loops to it).

import type { IssueRef } from '../../../../issues/walkMath';
import type { CollectionDef, DiagnosticTemplate, Length, Num, ParseCtx, ScriptExtension, StatementDef, Str } from '../types';

type IssueRow = IssueRef;

const issues: CollectionDef<IssueRow> = {
  item: 'issue',
  plural: 'issues',
  filter: 'text',
  fields: [
    { name: 'title', kind: 'text', describe: 'the title', get: (r) => r.title },
    { name: 'status', kind: 'text', describe: 'the status', get: (r) => r.status },
    { name: 'number', kind: 'number', describe: 'the number on the pin', get: (r) => r.number },
    { name: 'priority', kind: 'text', describe: 'the priority', get: (r) => r.priority },
    { name: 'level', kind: 'text', describe: 'the level', get: (r) => r.level },
    { name: 'type', kind: 'text', describe: 'the type', get: (r) => r.type },
  ],
  orders: { number: (r) => r, nearest: (r) => r, priority: (r) => r, route: (r) => r },
  defaultOrder: 'number',
  // the rows are read by the compiler's own issue code (compiler.ts forEachIssue); this collection only declares the names
  rows: () => [],
  key: (r) => `issues:${r.guid}`,
  label: (r) => r.guid,
};

// ---------------------------------------------------------------- select issues, export field
// Both start with a core word (`select`, `export`); the core parser hands the line over when the next word says issues (`select issues ...`,
// `select all issues`) or field (`export field ...`). They compile to the operators issues.select and issues.exportField.

export const ISSUES_DIAGNOSTICS: Record<string, DiagnosticTemplate> = {
  'issues.select-what': { severity: 'error', message: 'Say which issues to select: found {found}.', hint: 'Write `select all issues`, `select issues 3, 5, 9`, `select issues within 10 m of issue 12 on the same level` or `select issues where "Status = \'Open\'"`.' },
  'issues.export-what': { severity: 'error', message: 'Expected {expected} in the export statement, found {found}.', hint: 'For example: export field "Level 2 walk" as html with gps, compass, nearby.' },
};

type Which = { k: 'selection' | 'filter' | 'open' | 'all' } | { k: 'near'; issue: Num; radius: Length; same: boolean };
interface SelectNode { mode: 'all' | 'ids' | 'near' | 'where'; ids: Num[]; near?: Num; radius?: Length; same: boolean; where?: Str; at: Str | Num }
interface ExportNode { name: Str; format: 'html' | 'pdf' | 'both'; which: Which | null; items: string[] | null; captions: Str | null }

const sameLevel = (p: ParseCtx): boolean => {
  const c = p.cursor;
  if (c.word() === 'on' && c.word(1) === 'the' && c.word(2) === 'same' && c.word(3) === 'level') { c.next(); c.next(); c.next(); c.next(); return true; }
  if (c.word() === 'on' && c.word(1) === 'same' && c.word(2) === 'level') { c.next(); c.next(); c.next(); return true; }
  return false;
};
/** `within 10 m of issue 12 [on the same level]`, after `within`. */
const nearTail = (p: ParseCtx): { issue: Num; radius: Length; same: boolean } => {
  const radius = p.length();
  if (!p.cursor.eatWord('of')) throw p.fail('issues.select-what', { found: 'no `of issue N` after the distance' });
  p.cursor.eatWord('issue');
  const issue = p.expr();
  return { issue, radius, same: sameLevel(p) };
};

const selectStatement: StatementDef<SelectNode> = {
  word: 'select',
  kind: 'issues.select',
  usage: 'select (all issues | issues 3, 5 | issues within 10 m of issue 12 [on the same level] | issues where "query")',
  parse(p): SelectNode {
    const c = p.cursor;
    if (c.eatWord('all')) { const at = c.eatWord('issues') ?? c.last(); p.end([], 'A select statement is `select all issues`.'); return { mode: 'all', ids: [], same: false, at: at as never }; }
    c.eatWord('issues', 'issue');
    if (c.eatWord('within')) {
      const n = nearTail(p);
      p.end([], 'Nothing follows `on the same level`.');
      return { mode: 'near', ids: [], near: n.issue, radius: n.radius, same: n.same, at: n.issue };
    }
    if (c.eatWord('where')) {
      const where = p.str('the query');
      p.end([], 'A select statement with `where` ends with the query.');
      return { mode: 'where', ids: [], same: false, where, at: where };
    }
    const ids: Num[] = [p.expr()];
    while (c.eatPunct(',')) ids.push(p.expr());
    p.end([], 'Separate the issue numbers with commas.');
    return { mode: 'ids', ids, same: false, at: ids[0]! };
  },
  compile(node, c, t) {
    const n = node as SelectNode;
    const params: Record<string, unknown> = {};
    if (n.mode === 'all') params['all'] = true;
    else if (n.mode === 'ids') params['ids'] = n.ids.map((x) => String(Math.round(c.num(x))));
    else if (n.mode === 'near') { params['near'] = `#${Math.round(c.num(n.near!))}`; params['radius'] = c.metres(n.radius!); if (n.same) params['sameLevel'] = true; }
    else params['where'] = c.text(n.where!);
    c.emit({ kind: 'op', at: t, dur: 0, op: 'issues.select', params: params as never }, n.at);
    return t;
  },
};

const FORMATS = ['html', 'pdf', 'both'] as const;
const ITEM_WORDS: Array<[string[], string]> = [
  [['gps'], 'gps'], [['compass'], 'compass'], [['heading', 'up'], 'headingUp'], [['nearby'], 'nearby'], [['photos'], 'photos'], [['progress'], 'progress'],
  [['site', 'plan'], 'sitePlan'], [['summary'], 'summary'], [['per', 'level'], 'perLevel'], [['one', 'file', 'per', 'level'], 'perLevel'],
  [['no', '3d'], 'no3d'], [['3d'], 'pics3d'],
];

const exportStatement: StatementDef<ExportNode> = {
  word: 'export',
  kind: 'issues.exportField',
  usage: 'export field "name" [as html|pdf|both] [for the selection | shown issues | open issues | all issues | issues within 10 m of issue 12] [with gps, compass, heading up, nearby, photos, progress, site plan, summary, per level, 3d, no 3d, captions]',
  parse(p): ExportNode {
    const c = p.cursor;
    c.eatWord('field');
    const name = p.str('the title of the export');
    let format: ExportNode['format'] = 'html';
    let which: Which | null = null;
    let items: string[] | null = null;
    let captions: Str | null = null;
    for (;;) {
      if (c.eatWord('as')) {
        const f = c.word();
        if (!(FORMATS as readonly string[]).includes(f)) throw p.fail('issues.export-what', { expected: '`html`, `pdf` or `both` after `as`', found: c.peek() ? `\`${c.peek()!.text}\`` : 'the end of the line' });
        format = f as ExportNode['format'];
        c.next();
      } else if (c.eatWord('for')) {
        c.eatWord('the');
        const w = c.word();
        if (w === 'selection') { c.next(); which = { k: 'selection' }; }
        else if (w === 'shown' || w === 'filtered') { c.next(); c.eatWord('issues'); which = { k: 'filter' }; }
        else if (w === 'open') { c.next(); c.eatWord('issues'); which = { k: 'open' }; }
        else if (w === 'all') { c.next(); c.eatWord('issues'); which = { k: 'all' }; }
        else if (w === 'issues' || w === 'issue') { c.next(); if (!c.eatWord('within')) throw p.fail('issues.export-what', { expected: '`within 10 m of issue 12`', found: c.peek() ? `\`${c.peek()!.text}\`` : 'the end of the line' }); const n = nearTail(p); which = { k: 'near', issue: n.issue, radius: n.radius, same: n.same }; }
        else throw p.fail('issues.export-what', { expected: '`the selection`, `shown issues`, `open issues`, `all issues` or `issues within 10 m of issue 12`', found: c.peek() ? `\`${c.peek()!.text}\`` : 'the end of the line' });
      } else if (c.eatWord('with')) {
        items = items ?? [];
        for (;;) {
          if (c.eatWord('captions') || c.eatWord('caption')) { const n = c.peek(); captions = n && n.type === 'string' ? p.str('the caption words') : { ...name, parts: [{ k: 'text', v: 'number, title' }] } as Str; if (!c.eatPunct(',')) break; c.eatWord('and'); continue; }
          const hit = ITEM_WORDS.sort((a, b) => b[0].length - a[0].length).find(([ws]) => ws.every((w, i) => c.word(i) === w));
          if (!hit) throw p.fail('issues.export-what', { expected: '`gps`, `compass`, `heading up`, `nearby`, `photos`, `progress`, `site plan`, `summary`, `per level`, `3d`, `no 3d` or `captions`', found: c.peek() ? `\`${c.peek()!.text}\`` : 'the end of the line' });
          for (let i = 0; i < hit[0].length; i++) c.next();
          items.push(hit[1]);
          if (!c.eatPunct(',')) break;
          c.eatWord('and');
        }
      } else break;
    }
    p.end(['as', 'for', 'with'], 'An export field statement is `export field "name" [as html|pdf|both] [for ...] [with ...]`.');
    return { name, format, which, items, captions };
  },
  compile(node, c, t) {
    const n = node as ExportNode;
    const name = c.text(n.name).trim();
    const params: Record<string, unknown> = { format: n.format };
    if (name) params['name'] = name;
    const w = n.which;
    if (w) {
      if (w.k === 'near') { params['near'] = `#${Math.round(c.num(w.issue))}`; params['radius'] = c.metres(w.radius); if (w.same) params['sameLevel'] = true; }
      else params['which'] = w.k;
    }
    if (n.items) {
      const on = new Set(n.items);
      // when a `with` list is given, what it does not name is off
      for (const [k, key] of [['gps', 'gps'], ['compass', 'compass'], ['headingUp', 'headingUp'], ['nearby', 'nearbyMode'], ['photos', 'photos'], ['progress', 'progress']] as const) params[key] = on.has(k);
      if (n.format !== 'html') { params['summary'] = on.has('summary') || !on.size ? true : on.has('summary'); params['sitePlan'] = on.has('sitePlan'); params['pdfPhotos'] = on.has('photos'); }
      if (on.has('perLevel')) params['perLevel'] = true;
      // the 3D pictures are on unless `no 3d` says otherwise (the page and the PDF are poorer without them): `3d` is only the explicit form
      if (on.has('no3d')) { params['pictures'] = 'none'; params['modelViews'] = false; }
    }
    if (n.captions) params['captions'] = c.text(n.captions).split(/[,;]/).map((x) => x.trim()).filter(Boolean);
    c.emit({ kind: 'op', at: t, dur: 0, op: 'issues.exportField', params: params as never, export: true }, n.name);
    return t;
  },
};

export const ISSUES_EXTENSION: ScriptExtension = {
  ns: 'issues',
  implicit: true,
  title: 'Issue rounds',
  summary: 'Walk to, fly to and examine issues; the loop over issues.',
  collections: [issues as CollectionDef<unknown>],
  statements: [selectStatement as StatementDef, exportStatement as StatementDef],
  diagnostics: ISSUES_DIAGNOSTICS,
  help: [
    { id: 'issues.select', group: 'Issue rounds', syntax: 'select (all issues | issues 3, 5 | issues within 10 m of issue 12 [on the same level] | issues where "query")', summary: 'Select issues in the Issues list (the multi-selection). The selection is what `export field` starts from. Runs the operator issues.select.', example: 'select issues within 10 m of issue 12 on the same level' },
    { id: 'issues.exportField', group: 'Issue rounds', syntax: 'export field "name" [as html|pdf|both] [for the selection | shown issues | open issues | all issues | issues within 10 m of issue N] [with gps, compass, heading up, nearby, photos, progress, site plan, summary, per level, 3d, no 3d, captions]', summary: 'Hand out an interactive page and/or PDF sheets for people on site: the selected issues unless `for` says otherwise. Runs the operator issues.exportField; the browser downloads the file (one zip when there are several). With `with`, what is not named is off, except the 3D pictures: they are on unless `no 3d`.', example: 'export field "Level 2 walk" as html with gps, compass, nearby' },
  ],
  grammar: { ebnf: '', keywords: ['issue', 'issues', 'walk', 'examine', 'complete', 'speed', 'cut', 'field', 'within', 'level', 'same'] },
};
