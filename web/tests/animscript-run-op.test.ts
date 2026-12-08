// The script statement `run <operator>(name = value, ...)` (docs/design/operators.md section 3, join J3): parsing, the checks against the
// operator catalog, the `op` cue, and the limits it shares with every statement.
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import type { OpCatalog } from '../src/anim/script/compiler';
import { parseScript } from '../src/anim/script/parser';
import type { OpSchema } from '../src/ops/types';

const PARAMS: OpSchema = { type: 'object', properties: { criteria: { type: 'string' }, n: { type: 'integer', default: 2 } }, required: ['criteria'], additionalProperties: false };
const NONE: OpSchema = { type: 'object', properties: {}, additionalProperties: false };
const OPS: Record<string, { effect: string; surfaces: string[]; params: OpSchema }> = {
  'select.where': { effect: 'view', surfaces: ['script', 'mcp'], params: PARAMS },
  'model.info': { effect: 'read', surfaces: ['script'], params: NONE },
  'issues.delete': { effect: 'destructive', surfaces: ['mcp'], params: NONE },
  'issues.add': { effect: 'write', surfaces: ['script'], params: NONE }, // a manifest that breaks the registration rule
  'palette.only': { effect: 'read', surfaces: ['palette'], params: NONE },
};
const catalog: OpCatalog = { get: (id) => OPS[id], list: () => Object.keys(OPS).map((id) => ({ id })) };

const compile = (text: string, ops: OpCatalog | null | undefined = catalog) => compileScript(text, ops === undefined ? {} : { ops });
const errors = (text: string): string[] => compile(text).errors.filter((e) => e.severity === 'error').map((e) => e.message);

describe('run statement: parsing', () => {
  it('reads the id and the arguments; the brackets are optional', () => {
    const { program, errors: e } = parseScript('run model.info\nrun select.where(criteria = "class = IfcWall", n = 3)\nrun model.info()');
    expect(e).toEqual([]);
    expect(program.body.map((s) => (s.kind === 'run' ? [s.op, s.args.map((a) => a.name)] : null))).toEqual([['model.info', []], ['select.where', ['criteria', 'n']], ['model.info', []]]);
  });
  it('explains a missing id, equals sign, comma or bracket', () => {
    for (const bad of ['run', 'run 3', 'run a.b(x)', 'run a.b(x = 1 y = 2)', 'run a.b(x = 1', 'run a.b extra', 'run a.b(= 1)']) {
      expect(parseScript(bad).errors.length, bad).toBeGreaterThan(0);
    }
  });
  it('`run` is a statement word now, so a handler cannot be named run', () => {
    expect(errors('on run\n  wait 1\nend run')).not.toEqual([]);
  });
});

describe('run statement: compiling', () => {
  it('emits one instant op cue at the time it stands, with the params after defaults', () => {
    const r = compile('wait 2 seconds\nrun select.where(criteria = "class = IfcWall")\nwait 1 second');
    expect(r.errors).toEqual([]);
    expect(r.score!.cues.filter((c) => c.kind === 'op')).toEqual([{ kind: 'op', at: 2, dur: 0, op: 'select.where', params: { criteria: 'class = IfcWall', n: 2 }, line: 2 }]);
    expect(r.score!.duration).toBe(3);
  });
  it('works the expressions out when it compiles', () => {
    const r = compile('put 4 into k\nrepeat with i from 1 to 2\n  run select.where(criteria = "a" & i, n = k + i)\nend repeat');
    expect(r.errors).toEqual([]);
    expect(r.score!.cues.map((c) => (c.kind === 'op' ? c.params : null))).toEqual([{ criteria: 'a1', n: 5 }, { criteria: 'a2', n: 6 }]);
  });
  it('works as the one-line body of an if', () => {
    expect(compile('if 1 = 1 then run model.info').score!.cues).toHaveLength(1);
  });
  it('refuses an unknown operator with a suggestion', () => {
    const e = errors('run select.were(criteria = "x")');
    expect(e).toEqual(['There is no operator "select.were".']);
    expect(compile('run select.were(criteria = "x")').errors[0]!.hint).toMatch(/select\.where/);
  });
  it('allows read and view operators with the script surface only', () => {
    expect(errors('run model.info')).toEqual([]);
    for (const id of ['issues.delete', 'issues.add', 'palette.only']) expect(errors(`run ${id}`), id).toEqual([`The operator "${id}" cannot run from a script.`]);
  });
  it('checks the parameters against the schema and reports on the line', () => {
    expect(errors('run select.where(n = 1)')).toEqual(['`select.where` needs the parameter `criteria`.']);
    expect(errors('run select.where(criteria = 3)')[0]).toMatch(/criteria/);
    expect(errors('run select.where(criteria = "x", zz = 1)')[0]).toMatch(/zz/);
    expect(errors('run select.where(criteria = "x", criteria = "y")')).toEqual(['The parameter `criteria` is given twice.']);
    expect(compile('wait 1 second\nrun select.where(n = 1)').errors[0]!.line).toBe(2);
  });
  it('without a catalog the statement compiles unchecked (the run checks it)', () => {
    expect(compile('run anything.at.all(x = 1)', null).score!.cues).toHaveLength(1);
    expect(compileScript('run anything.at.all(x = 1)').score!.cues).toHaveLength(1);
  });
  it('counts as a step of the cue limit', () => {
    const r = compileScript('repeat 5 times\n  run model.info\nend repeat', { ops: catalog, limits: { maxCues: 3 } });
    expect(r.score).toBeNull();
    expect(r.errors.some((d) => /more than 3 steps/.test(d.message))).toBe(true);
  });
  it('cannot stand in a function', () => {
    expect(errors('function f\n  run model.info\n  return 1\nend f')).not.toEqual([]);
  });
});
