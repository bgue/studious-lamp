// Check blocks: rules over elements with results, the `the results of` / `the checks` / `failures of check` values, report.write.
import { readFileSync } from 'node:fs';
import { beforeEach, describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import { parseBcf } from '../src/bcf/parse';
import { exitCodeOf, reportFileName } from '../src/checks/results';
import { lastCheckRun, setLastCheckRun } from '../src/checks/store';
import { reportWrite } from '../src/ops/checkOpsImpl';
import type { OpContext } from '../src/ops/types';
import { opRegistry } from '../src/ops/default';
import { registerBuiltinOps } from '../src/ops/builtin';
import { G, checkSetup, runChecks } from './checks-helpers';

registerBuiltinOps(opRegistry);
const withOps = () => checkSetup({ ops: opRegistry as never }).opts;

const DOORS = (body: string, head = 'check "R" for each door in class IfcDoor'): string => `${head}\n${body}\nend check\n`;
const codes = (text: string, o = checkSetup().opts): string[] => compileScript(`script task\n${text}`, o).errors.map((e) => e.code ?? '');
const rowsOf = async (text: string, o = checkSetup().opts) => (await runChecks(text, o)).r.results ?? [];
const resultOf = (rows: Array<{ globalid: string; result: string }>, g: string): string | undefined => rows.find((r) => r.globalid === g)?.result;

beforeEach(() => setLastCheckRun(null));

describe('check blocks: syntax and check-time errors', () => {
  it('parses a block with where, put and expect lines', () => {
    expect(codes(DOORS('  where the name of it matches "D-###"\n  put the host of it into wall\n  expect the name of it is not empty')).filter((c) => c !== 'check.no-expect')).toEqual([]);
  });
  it('refuses a film', () => {
    const r = compileScript(DOORS('  expect the name of it is not empty'), checkSetup().opts);
    expect(r.errors.map((e) => e.code)).toContain('check.film');
    expect(r.errors.find((e) => e.code === 'check.film')?.hint).toMatch(/script task/);
  });
  it('refuses where and expect outside a check', () => {
    expect(codes('expect 1 = 1')).toContain('check.outside');
    expect(codes('where 1 = 1')).toContain('check.outside');
  });
  it('refuses a check inside another block', () => {
    expect(codes('repeat 2 times\n' + DOORS('  expect 1 = 1') + 'end repeat')).toContain('check.not-top-level');
  });
  it('refuses a duplicate rule name', () => {
    expect(codes(DOORS('  expect 1 = 1') + DOORS('  expect 1 = 1'))).toContain('check.duplicate');
  });
  it('warns about a rule without expect', () => {
    const r = compileScript(`script task\n${DOORS('  where 1 = 1')}`, checkSetup().opts);
    expect(r.errors.find((e) => e.code === 'check.no-expect')?.severity).toBe('warning');
  });
  it('knows which rule a reference names', () => {
    expect(codes('log the results of check "Nope"')).toContain('check.unknown');
    expect(codes(DOORS('  expect 1 = 1') + 'log the results of check "R"')).toEqual([]);
    expect(codes('log the results of check "R"\n' + DOORS('  expect 1 = 1'))).toContain('check.not-run');
  });
  it('keeps check and expect usable as names', () => {
    expect(codes('put 3 into check\nput check + 1 into expect\nlog expect')).toEqual([]);
  });
});

describe('check blocks: results', () => {
  it('gives pass, fail and the reason of the first failing expect', async () => {
    const rows = await rowsOf(DOORS('  expect property "Pset_DoorCommon.FireRating" of it is not empty else "No rating"\n  expect property "Qto_DoorBaseQuantities.Width" of it >= 0.85 else "Too narrow"'));
    expect(resultOf(rows, G.door1)).toBe('pass');
    expect(rows.find((r) => r.globalid === G.door2)).toMatchObject({ result: 'fail', reason: 'No rating', name: 'Door 2', class: 'IfcDoor', rule: 'R' });
    expect(rows).toHaveLength(4);
  });
  it('uses the condition as written when there is no else', async () => {
    const rows = await rowsOf(DOORS('  expect the name of it matches "D-###"'));
    expect(rows.find((r) => r.globalid === G.door2)?.reason).toBe('the name of it matches "D-###"');
  });
  it('does not count an element where a where line is false', async () => {
    const out = await runChecks(DOORS('  where the name of it matches "D-###"\n  expect property "Pset_DoorCommon.FireRating" of it = "EI 30" else "Not EI 30"'));
    const s = out.r.checks![0]!;
    expect(s).toMatchObject({ rule: 'R', pass: 2, fail: 1, total: 3 });
    expect(resultOf(out.r.results!, G.door2)).toBeUndefined();
  });
  it('compares a door with its host wall (fixture)', async () => {
    const out = await runChecks(readFileSync('tests/fixtures/checks/basic.xrayanim', 'utf8').replace(/^script task\n/, ''));
    expect(out.r.ok).toBe(true);
    const by = Object.fromEntries(out.r.checks!.map((c) => [c.rule, c]));
    expect(by['Doors in fire walls are rated']).toMatchObject({ pass: 1, fail: 2, total: 3 });
    expect(by['Doors are named D-###']).toMatchObject({ pass: 3, warning: 1, fail: 0, severity: 'warning' });
    expect(by['Doors are wide enough']).toMatchObject({ pass: 3, fail: 1 });
    expect(by['Walls have a fire rating']).toMatchObject({ pass: 2, total: 2 });
    const rows = out.r.results!.filter((r) => r.rule === 'Doors in fire walls are rated');
    expect(rows.map((r) => r.reason).filter(Boolean).sort()).toEqual(['Rated lower than its wall', 'The door has no fire rating']);
    expect(out.r.log.at(-1)).toBe('Failed: 2');
  });
  it('gives a warning with as warning', async () => {
    const out = await runChecks(DOORS('  expect the name of it matches "D-###"', 'check "R" for each door in class IfcDoor as warning'));
    expect(out.r.checks![0]).toMatchObject({ severity: 'warning', warning: 1, fail: 0, pass: 3 });
    expect(resultOf(out.r.results!, G.door2)).toBe('warning');
  });
  it('allows ordinary statements between expects', async () => {
    const out = await runChecks(DOORS('  put the host of it into wall\n  expect wall is not empty else "No host"\n  put the name of wall into n\n  expect n = "Wall A" else "Other wall"'));
    expect(resultOf(out.r.results!, G.door3)).toBe('fail');
    expect(out.r.results!.find((r) => r.globalid === G.door3)?.reason).toBe('No host');
    expect(out.r.results!.find((r) => r.globalid === G.door4)?.reason).toBe('Other wall');
    expect(resultOf(out.r.results!, G.door1)).toBe('pass');
  });
  it('marks an unknown value as not checked, and `is unknown` as checkable', async () => {
    const s = checkSetup();
    s.unknownFor.add(G.door2);
    const out = await runChecks(DOORS('  expect property "Pset_DoorCommon.FireRating" of it is not empty else "No rating"'), s.opts);
    expect(resultOf(out.r.results!, G.door2)).toBe('not checked');
    expect(out.r.checks![0]).toMatchObject({ notChecked: 1, pass: 3 });
    const out2 = await runChecks(DOORS('  expect property "Pset_DoorCommon.FireRating" of it is not unknown else "Missing"'), s.opts);
    expect(resultOf(out2.r.results!, G.door2)).toBe('fail');
    expect(resultOf(out2.r.results!, G.door1)).toBe('pass');
  });
  it('isolates a run-time error to its element', async () => {
    const out = await runChecks(DOORS('  expect (the name of it) + 1 > 0'));
    const s = out.r.checks![0]!;
    expect(out.r.ok).toBe(true);
    expect(s.error).toBeGreaterThan(0);
    expect(out.r.results!.filter((r) => r.result === 'error').every((r) => r.reason.length > 0)).toBe(true);
  });
  it('goes on to the lines after a check block', async () => {
    const out = await runChecks(DOORS('  expect 1 = 2') + 'log "after"');
    expect(out.log.at(-1)).toBe('after');
  });
  it('publishes the run', async () => {
    const out = await runChecks(DOORS('  expect 1 = 1'));
    expect(out.published).toHaveLength(1);
    expect(out.published[0]!.results).toHaveLength(4);
  });
  it('refuses a duplicate rule at run time when built by hand', async () => {
    const out = await runChecks(DOORS('  expect 1 = 1') + DOORS('  expect 1 = 1'));
    expect(out.r.ok).toBe(false);
  });
  it('counts each element and line toward the step limit', async () => {
    const out = await runChecks(DOORS('  expect 1 = 1\n  expect 2 = 2'), checkSetup().opts, 5);
    expect(out.r.stopped).toBe('steps');
  });
});

describe('check blocks: reading the results', () => {
  it('has the results of a check', async () => {
    const out = await runChecks(DOORS('  expect 1 = 2') + 'put the results of check "R" into rs\nlog the count of rs\nlog the result of item 1 of rs');
    expect(out.log.slice(-2)).toEqual(['4', 'fail']);
  });
  it('has the checks', async () => {
    const out = await runChecks(DOORS('  expect 1 = 2') + 'put the checks into cs\nlog the count of cs\nput item 1 of cs into c\nlog the fail of c');
    expect(out.log.slice(-2)).toEqual(['1', '4']);
  });
  it('has the failures of a check as elements', async () => {
    const out = await runChecks(DOORS('  expect the name of it matches "D-###"') + 'log the count of failures of check "R"\nselect failures of check "R"\ntint failures of check "R" red\nhide failures of check "R"', withOps());
    expect(out.r.message).toMatch(/finished/);
    expect(out.log.at(-1)).toBe('1');
    const refs = JSON.stringify(out.played);
    expect(refs).toContain(G.door2);
    expect(refs).not.toContain(G.door1);
  });
  it('passes failures of check to an operator `from`', async () => {
    const out = await runChecks(DOORS('  expect the name of it matches "D-###"') + 'run sets.save(name = "Bad doors", from = failures of check "R")', withOps());
    const op = out.ops.find((o) => o.id === 'sets.save')!;
    expect(op.params).toMatchObject({ name: 'Bad doors', from: [G.door2] });
  });
});

describe('classes a rule leaves out', () => {
  const withSub = () => {
    const o = checkSetup().opts;
    const base = o.resolve!;
    o.resolve = (ref) => ('query' in ref && /IfcWallStandardCase/.test(ref.query) && !/IN/.test(ref.query) ? ['S1', 'S2'] : base(ref));
    return o;
  };
  const warnings = (text: string) => compileScript(`script task\n${text}`, withSub()).errors.filter((e) => e.severity === 'warning').map((e) => e.message);
  it('class IfcWall takes the IfcWallStandardCase walls of the model; a criteria written out warns that it leaves them out', async () => {
    expect(warnings('check "W" for each wall in class IfcWall\n  expect 1 = 1\nend check\n').join()).not.toMatch(/leaves out/);
    // a model that has two IfcWallStandardCase: `class IfcWall` becomes the query of both classes
    const o = withSub();
    const resolve = o.resolve!;
    const field = o.elementField!;
    o.resolve = (ref) => ('all' in ref ? [...resolve(ref)!, 'S1', 'S2'] : resolve(ref));
    o.elementField = (g, f) => (/^S\d$/.test(g) && f === 'class' ? 'IfcWallStandardCase' : field(g, f));
    const film = compileScript('show class IfcWall', o);
    expect(film.errors).toEqual([]);
    expect(film.score!.cues[0]).toMatchObject({ show: { query: "class IN ('IfcWall', 'IfcWallStandardCase')" } });
    expect(warnings('check "W" for each wall in where class = "IfcWall"\n  expect 1 = 1\nend check\n')).toContain('The model also has 2 IfcWallStandardCase, which `where class` leaves out.');
  });
  it('is quiet when the rule names both, or the model has none', () => {
    expect(warnings('check "W" for each wall in where class = "IfcWall" or class = "IfcWallStandardCase"\n  expect 1 = 1\nend check\n').join()).not.toMatch(/leaves out/);
    expect(warnings(DOORS('  expect 1 = 1')).join()).not.toMatch(/leaves out/);
  });
});

describe('a missing value in a check', () => {
  it('fails an expect that compares it with a number, with (no value) in the reason', async () => {
    const out = await runChecks(DOORS('  expect property "Qto_Missing.Width" of it >= 0.85 m else "Too narrow"'));
    expect(out.r.checks![0]).toMatchObject({ fail: 4, error: 0 });
    expect(out.r.results![0]!.reason).toBe('Too narrow (no value)');
  });
  it('makes a where false, so the element is left out', async () => {
    const out = await runChecks(DOORS('  where property "Qto_Missing.Width" of it > 0\n  expect 1 = 2'));
    expect(out.r.checks![0]).toMatchObject({ pass: 0, fail: 0, total: 0 });
  });
  it('is still an error outside a check line', async () => {
    const out = await runChecks(DOORS('  if property "Qto_Missing.Width" of it > 0 then\n    log "wide"\n  end if\n  expect 1 = 1'));
    expect(out.r.checks![0]).toMatchObject({ error: 4 });
  });
});

describe('summary helpers', () => {
  it('exits 4 when any rule failed, 0 for warnings only', async () => {
    const bad = await runChecks(DOORS('  expect 1 = 2'));
    expect(exitCodeOf({ checks: bad.r.checks!, results: bad.r.results! })).toBe(4);
    const warn = await runChecks(DOORS('  expect 1 = 2', 'check "R" for each door in class IfcDoor as warning'));
    expect(exitCodeOf({ checks: warn.r.checks!, results: warn.r.results! })).toBe(0);
  });
  it('exits 4 when an error rule could not be worked out for an element, 0 when the rule is a warning', async () => {
    const bad = await runChecks(DOORS('  expect "abc" > 3'));
    expect(bad.r.checks![0]!.error).toBe(4);
    expect(exitCodeOf({ checks: bad.r.checks!, results: bad.r.results! })).toBe(4);
    const warn = await runChecks(DOORS('  expect "abc" > 3', 'check "R" for each door in class IfcDoor as warning'));
    expect(exitCodeOf({ checks: warn.r.checks!, results: warn.r.results! })).toBe(0);
  });
  it('makes file-safe names', () => {
    expect(reportFileName('My report/../x', 'csv')).toMatch(/^[\w .-]+\.csv$/);
    expect(reportFileName('a.json', 'json')).toBe('a.json');
  });
});

describe('report.write', () => {
  const writes: Array<{ name: string; data: string | Uint8Array; mime: string }> = [];
  const ctx = (): OpContext => ({ host: 'viewer', via: 'script', model: null, selection: { get: () => [], set: () => undefined }, issues: null, partitions: null, services: {}, io: { read: async () => { throw new Error('no'); }, write: async (name: string, data: string | Uint8Array, mime: string) => { writes.push({ name, data, mime }); } }, viewer: null, signal: new AbortController().signal, progress: () => undefined } as unknown as OpContext);
  beforeEach(() => { writes.length = 0; });
  const run = async () => {
    const out = await runChecks(DOORS('  expect the name of it matches "D-###" else "Name, odd"'));
    setLastCheckRun({ checks: out.r.checks!, results: out.r.results! });
  };

  it('refuses before any check ran', async () => {
    const r = await reportWrite.execute(ctx(), { name: 'x', format: 'csv' });
    expect(r.ok).toBe(false);
    expect(lastCheckRun()).toBeNull();
  });
  it('writes a csv with the columns', async () => {
    await run();
    const r = await reportWrite.execute(ctx(), { name: 'doors', format: 'csv' });
    expect(r.ok).toBe(true);
    const text = String(writes[0]!.data);
    expect(writes[0]!.name).toBe('doors.csv');
    expect(text.split(/\r?\n/)[0]).toBe('rule,severity,result,reason,globalid,name,class,line');
    expect(text).toContain('"Name, odd"');
    expect(text).toContain(G.door2);
  });
  it('writes json with checks and results', async () => {
    await run();
    await reportWrite.execute(ctx(), { name: 'doors', format: 'json' });
    const j = JSON.parse(String(writes[0]!.data));
    expect(Object.keys(j).sort()).toEqual(['checks', 'results']);
    expect(j.checks[0]).toMatchObject({ rule: 'R', fail: 1, pass: 3, total: 4 });
    expect(j.results).toHaveLength(4);
  });
  it('writes one bcf topic per failure, with no person names', async () => {
    await run();
    const r = await reportWrite.execute(ctx(), { name: 'doors', format: 'bcf' });
    expect(r.ok).toBe(true);
    expect(writes[0]!.name).toBe('doors.bcf');
    const p = await parseBcf(writes[0]!.data as Uint8Array);
    expect(p.topics).toHaveLength(1);
    const t = p.topics[0]!;
    expect(t.title).toBe('R: Name, odd');
    expect(t.creationAuthor).toBe('unknown');
    expect(t.viewpoints[0]!.data!.selection).toEqual([{ ifcGuid: G.door2 }]);
  });
});
