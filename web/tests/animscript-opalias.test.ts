// Operator short names and compile-time argument checks that an extension gives (docs/design/script-extensions.md A.9, kernel notes).
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import type { OpCatalog } from '../src/anim/script/compiler';
import { BUILTIN_EXTENSIONS } from '../src/anim/script/ext';
import { withRegistry } from '../src/anim/script/ext/registry';
import type { ScriptExtension } from '../src/anim/script/ext/types';

const OPS: OpCatalog = {
  get: (id) =>
    id === 'toyx.snap'
      ? { effect: 'export', surfaces: ['script'], params: { type: 'object', properties: { name: { type: 'string' } }, required: ['name'] } as never }
      : undefined,
  list: () => [{ id: 'toyx.snap' }],
};

const TOY: ScriptExtension = {
  ns: 'toyx',
  title: 'Toy X',
  summary: 'A toy with an operator alias.',
  opAliases: { snap: 'toyx.snap' },
  opChecks: {
    'toyx.snap': (p) => (/^[\w -]+$/.test(String(p.name)) ? null : { code: 'toyx.bad-name', args: { name: String(p.name) }, param: 'name' }),
  },
  diagnostics: { 'toyx.bad-name': { severity: 'error', message: 'The picture name "{name}" cannot be a file name.', hint: 'Use letters, digits, spaces, `-` and `_`.' } },
  help: [],
  grammar: { ebnf: '', keywords: [] },
};

const run = (text: string) => withRegistry([...BUILTIN_EXTENSIONS, TOY], () => compileScript(text, { ops: OPS }));

describe('operator aliases and argument checks of an extension', () => {
  it('a short name compiles to the full operator id', () => {
    const r = run('export snap(name = "pump room")');
    expect(r.errors.filter((e) => e.severity === 'error')).toEqual([]);
    const cue = r.score?.cues.find((c) => c.kind === 'op') as { op: string; export?: boolean } | undefined;
    expect(cue?.op).toBe('toyx.snap');
    expect(cue?.export).toBe(true);
  });
  it('the full id still works', () => {
    const r = run('export toyx.snap(name = "a")');
    expect(r.errors.filter((e) => e.severity === 'error')).toEqual([]);
  });
  it('a bad argument is an error at compile time, at the parameter', () => {
    const r = run('export snap(name = "a/b")');
    const e = r.errors.find((x) => x.severity === 'error');
    expect(e?.code).toBe('toyx.bad-name');
    expect(e?.message).toBe('The picture name "a/b" cannot be a file name.');
    expect([e?.line, e?.col]).toEqual([1, 13]);
  });
  it('an unknown short name is still "no operator"', () => {
    const r = run('export snapp(name = "a")');
    expect(r.errors.find((x) => x.severity === 'error')?.message).toContain('There is no operator "snapp"');
  });
});
