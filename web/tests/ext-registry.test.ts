// The extension registry (docs/design/script-extensions.md A.9): a toy extension contributes a statement, a set, a relation, a
// collection, a column, a diagnostic and a help entry; each is reachable short and qualified. A second toy extension with the same
// short name gives `name.ambiguous`; a handler of the same name wins with `name.shadows-statement`.
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import type { CompileOptions } from '../src/anim/script/compiler';
import { BUILTIN_EXTENSIONS } from '../src/anim/script/ext';
import { extension, findColumn, findCollection, findSet, findStatement, isAmbiguous, registerExtension, template, withRegistry } from '../src/anim/script/ext/registry';
import type { ScriptExtension } from '../src/anim/script/ext/types';
import { extensionHelp } from '../src/anim/script/scriptHelp';

const TOY_A: ScriptExtension = {
  ns: 'toya',
  title: 'Toy A',
  summary: 'A toy.',
  statements: [
    {
      word: 'zap',
      kind: 'toya.zap',
      usage: 'zap',
      parse: (p) => {
        if (p.cursor.word() === 'oops') throw p.fail('toya.oops', { what: 'zap' });
        p.end([], 'zap');
        return null;
      },
      compile: (_n, _c, t) => t + 2,
    },
  ],
  sets: [{ words: ['fresh'], how: { parse: () => null, resolve: () => ['GA'] } }],
  relations: [{ words: ['beside'], parse: (p) => p.elementBase(), resolve: () => new Set(['GA']) }],
  collections: [
    {
      item: 'widget',
      plural: 'widgets',
      filter: 'criteria',
      fields: [{ name: 'size', kind: 'number', describe: 'size', get: (r) => (r as { size: number }).size }],
      orders: {},
      defaultOrder: '',
      rows: () => [{ size: 1 }, { size: 2 }],
      key: (r) => `toya:${(r as { size: number }).size}`,
      label: (r) => `W${(r as { size: number }).size}`,
    },
  ],
  columns: [{ name: 'size', kind: 'number', describe: 'The size.', get: () => 1 }],
  diagnostics: { 'toya.oops': { severity: 'error', message: 'The {what} cannot do that.', hint: 'Write: zap.' } },
  help: [{ id: 'toya.zap', group: 'Toy A', syntax: 'zap', summary: 'Zap.', example: 'zap' }],
  grammar: { ebnf: '', keywords: ['zap', 'fresh', 'beside'] },
};

const TOY_B: ScriptExtension = {
  ns: 'toyb',
  title: 'Toy B',
  summary: 'Another toy.',
  statements: [{ word: 'zap', kind: 'toyb.zap', usage: 'zap', parse: () => null, compile: (_n, _c, t) => t }],
  diagnostics: {},
  help: [],
  grammar: { ebnf: '', keywords: [] },
};

const OPTS: CompileOptions = { resolve: () => ['GA', 'GB'], elementField: () => 'x' };
const run = (list: ScriptExtension[], text: string) => withRegistry([...BUILTIN_EXTENSIONS, ...list], () => compileScript(text, OPTS));
const errorsOf = (r: ReturnType<typeof compileScript>) => r.errors.filter((e) => e.severity === 'error').map((e) => `${e.code ?? ''} ${e.message}`);

describe('extension registry', () => {
  it('registers every stub the kernel lists, hidden ones apart from `use`', () => {
    const ns = BUILTIN_EXTENSIONS.map((e) => e.ns);
    expect(ns).toEqual(expect.arrayContaining(['core', 'look', 'fourd', 'issues', 'clash', 'revision', 'scan', 'plant', 'zones', 'film']));
    for (const n of ['clash', 'film', 'fourd', 'issues', 'plant', 'revision', 'scan', 'zones']) expect(extension(n), n).toBeTruthy();
  });

  it('registerExtension adds and the returned function removes', () => {
    const off = registerExtension(TOY_A);
    try {
      expect(extension('toya')).toBe(TOY_A);
    } finally {
      off();
    }
    expect(extension('toya')).toBeUndefined();
  });

  it('a statement is reachable short and qualified', () => {
    expect(run([TOY_A], 'zap').score?.duration).toBe(2);
    expect(run([TOY_A], 'toya.zap').score?.duration).toBe(2);
  });

  it('a set is reachable short and qualified', () => {
    for (const w of ['fresh', 'toya.fresh']) {
      const r = run([TOY_A], `select ${w}`);
      expect(errorsOf(r), w).toEqual([]);
      expect(JSON.stringify(r.score?.cues), w).toContain('GA');
      expect(JSON.stringify(r.score?.cues), w).not.toContain('GB');
    }
    withRegistry([...BUILTIN_EXTENSIONS, TOY_A], () => {
      expect(findSet(['fresh'])).toBeTruthy();
      expect(findSet(['toya.fresh'])).toBeTruthy();
    });
  });

  it('a relation is reachable short and qualified', () => {
    for (const w of ['beside', 'toya.beside']) {
      const r = run([TOY_A], `select everything ${w} everything`);
      expect(errorsOf(r), w).toEqual([]);
      expect(JSON.stringify(r.score?.cues), w).toContain('GA');
      expect(JSON.stringify(r.score?.cues), w).not.toContain('GB');
    }
  });

  it('a collection is reachable short and qualified', () => {
    for (const w of ['widgets', 'toya.widgets']) {
      const item = w.startsWith('toya.') ? 'toya.widget' : 'widget';
      const r = run([TOY_A], `repeat for each ${item} in ${w}\n  wait 1\nend repeat`);
      expect(errorsOf(r), w).toEqual([]);
      expect(r.score?.duration, w).toBe(2);
    }
    withRegistry([...BUILTIN_EXTENSIONS, TOY_A], () => expect(findCollection('widgets')?.plural).toBe(true));
  });

  it('a column is reachable short and qualified', () => {
    withRegistry([...BUILTIN_EXTENSIONS, TOY_A], () => {
      for (const n of ['size', 'toya.size']) {
        const hit = findColumn(n);
        expect(hit && !isAmbiguous(hit) && hit.def.name, n).toBe('size');
      }
    });
  });

  it('a diagnostic of the extension is found by its code and raised with its own text', () => {
    withRegistry([...BUILTIN_EXTENSIONS, TOY_A], () => expect(template('toya.oops')?.message).toBe('The {what} cannot do that.'));
    const r = run([TOY_A], 'zap oops');
    expect(r.errors.map((e) => [e.code, e.message, e.hint, e.extension])).toEqual([['toya.oops', 'The zap cannot do that.', 'Write: zap.', 'toya']]);
  });

  it('a help entry is listed with the group of its extension', () => {
    withRegistry([...BUILTIN_EXTENSIONS, TOY_A], () => expect(extensionHelp().map((h) => [h.id, h.group])).toContainEqual(['toya.zap', 'Toy A']));
  });

  it('the same short name in two extensions is ambiguous; the full name and `use` choose', () => {
    const r = run([TOY_A, TOY_B], 'zap');
    expect(r.errors.map((e) => e.code)).toEqual(['name.ambiguous']);
    expect(r.errors[0]!.message).toBe('`zap` could be `toya.zap` or `toyb.zap` here.');
    expect(errorsOf(run([TOY_A, TOY_B], 'toya.zap'))).toEqual([]);
    withRegistry([...BUILTIN_EXTENSIONS, TOY_A, TOY_B], () => expect(isAmbiguous(findStatement('zap'))).toBe(true));
  });

  it('a handler of the same name wins, with a warning', () => {
    const r = run([TOY_A], 'on zap\n  wait 5\nend zap\nzap');
    expect(r.errors.filter((e) => e.severity === 'error')).toEqual([]);
    expect(r.errors.map((e) => e.code)).toContain('name.shadows-statement');
    expect(r.score?.duration).toBe(5);
  });
});
