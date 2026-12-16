// Fixtures for the kernel tests of the script extensions: a compile host over a real model (FZK-Haus) and a plain one.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import type { CompileOptions } from '../src/anim/script/compiler';
import { modelTable, runQuery } from '../src/query';
import type { ElementRef } from '../src/anim/score';
import type { SceneModel } from '../src/types';
import { objectSourceOf } from '../src/anim/script/objects';

const file = (p: string): string => fileURLToPath(new URL(p, import.meta.url));

let fzk: SceneModel | null = null;
/** The FZK-Haus scene model (public/models/fzk-haus.json). */
export function fzkModel(): SceneModel {
  if (!fzk) {
    const raw = JSON.parse(readFileSync(file('../public/models/fzk-haus.json'), 'utf8')) as SceneModel & { elements: Array<{ globalId: string }> };
    fzk = { ...raw, byGlobalId: new Map(raw.elements.map((e, i) => [e.globalId, i])) } as unknown as SceneModel;
  }
  return fzk;
}

/** Compile options over a model, the way the script plugin builds them (resolve and elementField on the query table). */
export function modelOptions(model: SceneModel): CompileOptions {
  const gids = (ids: Iterable<number>): string[] => {
    const out: string[] = [];
    for (const i of ids) {
      const g = model.elements[i]?.globalId;
      if (g) out.push(g);
    }
    return out;
  };
  const resolve = (ref: ElementRef): string[] | null => {
    if ('globalIds' in ref) return ref.globalIds.filter((g) => model.byGlobalId.has(g));
    if ('all' in ref) return model.elements.map((e) => e.globalId).filter(Boolean);
    if ('query' in ref) {
      const r = runQuery(model, ref.query);
      return r.error ? null : gids(r.ids);
    }
    if ('allExcept' in ref) {
      const inner = resolve(ref.allExcept);
      if (!inner) return null;
      const out = new Set(inner);
      return model.elements.map((e) => e.globalId).filter((g) => g && !out.has(g));
    }
    if ('ghosts' in ref) return [];
    if ('selection' in ref) return [];
    return null;
  };
  return {
    resolve,
    setNames: () => [],
    fieldNames: () => modelTable(model).columns().map((c) => c.name),
    elementField: (gid, field) => {
      const id = model.byGlobalId.get(gid);
      if (id === undefined) return null;
      const acc = modelTable(model).accessor(field);
      return acc ? acc(id) : null;
    },
  };
}

// ---------------------------------------------------------------- a toy clash extension and the hosts of the golden cases

import { BUILTIN_EXTENSIONS } from '../src/anim/script/ext';
import { withRegistry } from '../src/anim/script/ext/registry';
import { isPending } from '../src/anim/script/ext/types';
import type { ScriptExtension } from '../src/anim/script/ext/types';
import { compileScript } from '../src/anim/script/compiler';
import { demoSource } from './issue-walk-helpers';
import type { CompileResult } from '../src/anim/script/compiler';

export interface ToyClash { title: string; check: string; severity: string; priority: string; status: string; gap: number }

/** The clash extension, reduced to what the kernel tests need: a collection, an option, a statement and a pending message. */
export const TOY_CLASH: ScriptExtension = {
  ns: 'clash',
  title: 'Clash',
  summary: 'Toy clash extension for the kernel tests.',
  options: [
    {
      name: 'check',
      plural: 'checks',
      once: 'runs one list of checks',
      usage: 'use clash check penetration, clearance',
      parse: (p) => {
        const out: string[] = [];
        do out.push(p.cursor.next().text.toLowerCase());
        while (p.cursor.eatPunct(','));
        return out;
      },
    },
  ],
  statements: [
    {
      word: 'inspect',
      kind: 'clash.inspect',
      usage: 'inspect <elements>',
      parse: (p) => {
        const e = p.elements();
        p.end([], 'inspect <elements>');
        return e;
      },
      compile: (_n, _c, t) => t + 1,
    },
  ],
  collections: [
    {
      item: 'clash',
      plural: 'clashes',
      filter: 'criteria',
      fields: [
        { name: 'title', kind: 'text', describe: 'title', get: (r) => (r as ToyClash).title },
        { name: 'check', kind: 'text', describe: 'check', get: (r) => (r as ToyClash).check },
        { name: 'severity', kind: 'text', describe: 'severity', get: (r) => (r as ToyClash).severity },
        { name: 'priority', kind: 'text', describe: 'priority', get: (r) => (r as ToyClash).priority },
        { name: 'status', kind: 'text', describe: 'status', get: (r) => (r as ToyClash).status },
        { name: 'gap', kind: 'number', describe: 'gap', get: (r) => (r as ToyClash).gap },
      ],
      orders: { severity: (rows) => rows, nearest: (rows) => [...(rows as ToyClash[])].sort((a, b) => a.gap - b.gap) },
      defaultOrder: 'severity',
      rows: (c) => {
        const d = c.data<{ rows: ToyClash[] }>('clash');
        return isPending(d) ? d : d.rows;
      },
      key: (r) => `clash:${(r as ToyClash).title}`,
      label: (r) => (r as ToyClash).title,
    },
  ],
  prepare: () => ({ rows: [] }),
  diagnostics: {},
  help: [{ id: 'clash.loop', group: 'Clash', syntax: 'repeat for each clash in clashes', summary: 'Visit each clash.', example: 'repeat for each clash in clashes\n  wait 1\nend repeat' }],
  grammar: { ebnf: '', keywords: ['clash', 'clashes'] },
};

/** An extension that throws: `explode2` fails in compile, `parseboom` fails in parse. For the internal-error tests and its golden case. */
export const TOY_BOOM: ScriptExtension = {
  ns: 'boom',
  title: 'Boom',
  summary: 'A test extension whose statements throw.',
  statements: [
    { word: 'explode2', kind: 'boom.compile', usage: 'explode2', parse: () => ({}), compile: () => { throw new TypeError('compile boom'); } },
    { word: 'parseboom', kind: 'boom.parse', usage: 'parseboom', parse: () => { throw new RangeError('parse boom'); }, compile: (_n, _c, t) => t + 1 },
  ],
  diagnostics: {},
  help: [],
  grammar: { ebnf: '', keywords: ['explode2', 'parseboom'] },
};

/** A second extension with a statement of the same word as the toy clash one: `inspect` is then ambiguous. */
export const TOY_PLANT: ScriptExtension = {
  ns: 'plant',
  title: 'Plant',
  summary: 'Toy plant extension for the kernel tests.',
  statements: [{ word: 'inspect', kind: 'plant.inspect', usage: 'inspect <elements>', parse: (p) => { const e = p.elements(); p.end([], 'inspect <elements>'); return e; }, compile: (_n, _c, t) => t + 1 }],
  diagnostics: {},
  help: [],
  grammar: { ebnf: '', keywords: [] },
};

export const toyRows = (n: number): ToyClash[] => Array.from({ length: n }, (_, i) => ({ title: `Clash ${i + 1}`, check: 'penetration', severity: i % 2 ? 'High' : 'Low', priority: i % 2 ? 'High' : 'Low', status: 'New', gap: i / 10 }));

/** A small operator catalog for the cases of `run`: `select.where` takes a required `criteria` text and a whole number `n`, and nothing else. */
export const FAKE_OPS: import('../src/anim/script/compiler').OpCatalog = (() => {
  const table: Record<string, { effect: string; surfaces: string[]; params: import('../src/ops/types').OpSchema }> = {
    'select.where': { effect: 'view', surfaces: ['script', 'mcp'], params: { type: 'object', properties: { criteria: { type: 'string' }, n: { type: 'integer', default: 2 }, mode: { type: 'string', enum: ['replace', 'add', 'remove'], default: 'replace' } }, required: ['criteria'], additionalProperties: false } },
    'model.info': { effect: 'read', surfaces: ['script'], params: { type: 'object', properties: {}, additionalProperties: false } },
  };
  return { get: (id) => table[id], list: () => Object.keys(table).map((id) => ({ id })) };
})();

/** The hosts a golden case may name. */
export const HOSTS: Record<string, () => { opts: () => import('../src/anim/script/compiler').CompileOptions; list: readonly ScriptExtension[] }> = {
  none: () => ({ opts: () => ({}), list: BUILTIN_EXTENSIONS }),
  fzk: () => ({ opts: () => modelOptions(fzkModel()), list: BUILTIN_EXTENSIONS }),
  /** The FZK-Haus model with the objects you can name (storeys, elements, relations). */
  'fzk-objects': () => ({ opts: () => { const m = fzkModel(); return { ...modelOptions(m), objects: objectSourceOf(m, { modelName: 'FZK-Haus', table: modelTable(m) }) }; }, list: BUILTIN_EXTENSIONS }),
  /** A model in which no element matches anything (every query resolves to no element), with an operator catalog and the demo issues. */
  empty: () => ({ opts: () => ({ resolve: () => [], setNames: () => [], fieldNames: () => ['name', 'class', 'storey'], elementField: () => null }), list: BUILTIN_EXTENSIONS }),
  /** The FZK-Haus model with a small operator catalog (`run select.where(...)`). */
  'fzk-ops': () => ({ opts: () => ({ ...modelOptions(fzkModel()), ops: FAKE_OPS }), list: BUILTIN_EXTENSIONS }),
  /** The FZK-Haus model with the demo issues (Open, In progress, Closed; Inspection, Punch, RFI). */
  'fzk-issues': () => ({ opts: () => ({ ...modelOptions(fzkModel()), issues: demoSource().source }), list: BUILTIN_EXTENSIONS }),
  /** Without the look extension: `ghost` and its like give `ext.not-built`. */
  'no-look': () => ({ opts: () => ({}), list: BUILTIN_EXTENSIONS.filter((e) => e.ns !== 'look') }),
  boom: () => ({ opts: () => ({}), list: [...BUILTIN_EXTENSIONS, TOY_BOOM] }),
  toy: () => ({ opts: () => ({ resolve: () => ['g1'], library: () => null, prepared: { clash: { rows: toyRows(3) } } }), list: [...BUILTIN_EXTENSIONS.filter((e) => e.ns !== 'clash'), TOY_CLASH] }),
  'toy-ambiguous': () => ({ opts: () => ({ resolve: () => ['g1'] }), list: [...BUILTIN_EXTENSIONS.filter((e) => e.ns !== 'clash' && e.ns !== 'plant'), TOY_CLASH, TOY_PLANT] }),
  'toy-many': () => ({ opts: () => ({ resolve: () => ['g1'], prepared: { clash: { rows: toyRows(600) } } }), list: [...BUILTIN_EXTENSIONS.filter((e) => e.ns !== 'clash'), TOY_CLASH] }),
  'toy-pending': () => ({ opts: () => ({ resolve: () => ['g1'] }), list: [...BUILTIN_EXTENSIONS.filter((e) => e.ns !== 'clash'), TOY_CLASH] }),
  'toy-unavailable': () => ({ opts: () => ({ resolve: () => ['g1'], prepared: { clash: { unavailable: 'no model is open', hint: 'Open a model, then run the script again.' } } }), list: [...BUILTIN_EXTENSIONS.filter((e) => e.ns !== 'clash'), TOY_CLASH] }),
  'toy-library': () => ({ opts: () => ({ resolve: () => ['g1'], library: (n) => (n === 'clash' ? 'wait 1' : null), libraryNames: () => ['clash'] }), list: [...BUILTIN_EXTENSIONS.filter((e) => e.ns !== 'clash'), TOY_CLASH] }),
};

/** Compile a script on a named host; the registry is replaced for the call. */
export function compileOn(host: string, text: string): CompileResult {
  const h = HOSTS[host];
  if (!h) throw new Error(`no host fixture "${host}"`);
  const { opts, list } = h();
  return withRegistry(list, () => compileScript(text, opts()));
}
