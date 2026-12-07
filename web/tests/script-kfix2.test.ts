// Kernel follow-ups after pieces A, B and C: extensions turn on at first use (also from query text and relations), the prepare cache
// follows the model, checkRefused covers every element statement, `the count of <collection>`, dates on every schedule set, and the
// look errors with their fix (item 3, checkRefused, is tested in scriptb-revision.test.ts) and did-you-mean (docs/design/script-extensions.md A.4, A.8, D.4).
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { buildDemoPlan } from '../src/anim/fourd/demoPlan';
import { clearPlans, registerPlan } from '../src/anim/fourd/plans';
import { compileScript } from '../src/anim/script/compiler';
import { setClashEngine } from '../src/anim/script/ext/clash/engine';
import { setRevisionPort } from '../src/anim/script/ext/revision/port';
import { parseScript } from '../src/anim/script/parser';
import { clearPrepared, collectNeeds, prepareScript } from '../src/anim/script/prepare';
import type { Penetration } from '../src/penetrations/analysis';
import type { SceneModel } from '../src/types';
import { codesOf, compileWithData, errorsOf, fakeHost } from './scriptb-helpers';
import { fzkModel, modelOptions } from './scriptk-helpers';

const scene = fzkModel();
const needs = (text: string): string[] => collectNeeds(parseScript(text).program).map((n) => n.ns).sort();
const caption = (r: Awaited<ReturnType<typeof compileWithData>>): string => (r.score!.cues.find((c) => c.kind === 'caption') as unknown as { title: string }).title;

function pens(n: number): Penetration[] {
  const meps = scene.elements.filter((e) => /beam|member|stair/i.test(e.ifcClass));
  const hosts = scene.elements.filter((e) => /wall|slab/i.test(e.ifcClass));
  return Array.from({ length: n }, (_, i) => ({
    id: i + 1, mep: meps[i % meps.length]!.id, host: hosts[i % hosts.length]!.id, storey: meps[i % meps.length]!.storey, location: [i, 1, -i], orientation: 'x' as never,
    sizeMm: [100 + i, 100], hostThicknessMm: 200, status: 'none' as const, gapMm: null, openingExpressId: null,
  }));
}

let offEngine: (() => void) | null = null;
beforeEach(() => clearPlans());
afterEach(() => { clearPlans(); offEngine?.(); offEngine = null; });

describe('1. an extension turns on at first use', () => {
  it('collectNeeds sees columns in query text, relations, and the places a field is written', () => {
    expect(needs('select where class = IfcWall and revision.new')).toEqual(['revision']);
    expect(needs('select where fourd.percent < 50 and not fourd.critical')).toEqual(['fourd']);
    expect(needs('select class IfcPipeSegment connected to where name contains "P-101A"')).toEqual(['plant']);
    expect(needs('select class IfcWall clashing with class IfcBeam')).toEqual(['clash']);
    expect(needs('tint everything by fourd.percent ramp traffic')).toEqual(['fourd']);
    expect(needs('caption the name of it & property "clash.count" of it')).toEqual(['clash']);
    expect(needs('repeat for each element in where class = IfcWall in order of plant.connections\nend repeat')).toEqual(['plant']);
  });
  it('a quoted value or a plain column is not a use', () => {
    expect(needs('select where name = "revision.new"')).toEqual([]);
    expect(needs('select where class = IfcWall and storey = "fourd.percent"')).toEqual([]);
  });

  it('a script without `use fourd` prepares the plan and the column works', async () => {
    registerPlan('Demo', buildDemoPlan(scene));
    const r = await compileWithData('put the count of (where fourd.percent < 50) into n\ncaption n for 1 seconds', scene);
    expect(errorsOf(r)).toEqual([]);
    expect(codesOf(r)).not.toContain('fourd.pending');
    expect(Number(caption(r))).toBeGreaterThan(0);
  });

  it('a script without `use clash` prepares the clashes: the column and the relation work', async () => {
    offEngine = setClashEngine({ penetrations: () => pens(8), clearance: () => null });
    const r = await compileWithData('put the count of (where clash.count > 0) into n\ncaption n for 1 seconds\nselect class IfcWall clashing with class IfcBeam', scene);
    expect(errorsOf(r)).toEqual([]);
    expect(Number(caption(r))).toBeGreaterThan(0);
    expect(codesOf(r)).not.toContain('clash.pending');
  });

  it('a script that names revision.new without a `use` line gets the revision message, not silence', async () => {
    const off = setRevisionPort({ stored: async () => ({ snap: null, names: [] }), pick: async () => null, head: async () => null as never });
    try {
      const r = await compileWithData('select new', scene);
      expect(codesOf(r)).not.toContain('ext.pending');
      expect(codesOf(r)).toContain('revision.no-earlier');
    } finally {
      off();
    }
  });
});

describe('2. the prepare cache follows the model', () => {
  it('the same key and the same model prepares once; another model object with the same key prepares again', async () => {
    let calls = 0;
    offEngine = setClashEngine({ penetrations: () => { calls++; return pens(2); }, clearance: () => null });
    clearPrepared();
    const program = parseScript('select clashing').program;
    const other: SceneModel = { ...scene };
    await prepareScript(program, fakeHost(scene, { modelKey: 'same' }));
    await prepareScript(program, fakeHost(scene, { modelKey: 'same' }));
    expect(calls).toBe(1);
    await prepareScript(program, fakeHost(other, { modelKey: 'same' }));
    expect(calls).toBe(2);
    await prepareScript(program, fakeHost(other, { modelKey: 'same' }));
    expect(calls).toBe(2);
  });
});

describe('4. the count of a collection', () => {
  it('clashes, storeys, activities and issues are row counts; a set in parentheses still counts elements', async () => {
    offEngine = setClashEngine({ penetrations: () => pens(8), clearance: () => null });
    registerPlan('Demo', buildDemoPlan(scene));
    const text = 'put the count of clashes into a\nput the count of (clashing) into b\nput the count of storeys into c\nput the count of activities into d\ncaption a & "/" & c & "/" & d for 1 seconds\ncaption b for 1 seconds';
    const r = await compileWithData(text, scene, { issues: { list: () => [{ guid: 'a' }, { guid: 'b' }] as never } });
    expect(errorsOf(r)).toEqual([]);
    const caps = r.score!.cues.filter((c) => c.kind === 'caption').map((c) => (c as unknown as { title: string }).title);
    const [a, c, d] = caps[0]!.split('/').map(Number);
    expect(a).toBe(8);
    expect(c).toBe(scene.storeys.length);
    expect(d).toBeGreaterThan(0);
    expect(Number(caps[1])).toBeGreaterThan(0);
    expect(Number(caps[1])).toBeLessThanOrEqual(16);
  });
  it('the count of issues reads the issue list', () => {
    const r = compileScript('put the count of issues into n\ncaption n for 1 seconds', { ...modelOptions(scene), issues: { list: () => [{ guid: 'a' }, { guid: 'b' }, { guid: 'c' }] as never } });
    expect(r.errors.filter((e) => e.severity === 'error')).toEqual([]);
    expect((r.score!.cues.find((c) => c.kind === 'caption') as unknown as { title: string }).title).toBe('3');
  });
  it('the count of changes is the rows of the revision collection (a pending count runs silently)', () => {
    const r = compileScript('put the count of changes into n', modelOptions(scene));
    expect(r.errors.map((e) => `${e.severity} ${e.code}`)).toEqual(['info revision.pending']);
  });
});

describe('5. a date on every schedule set', () => {
  it('active, completed and critical at date are countable and add up with not started', async () => {
    registerPlan('Demo', buildDemoPlan(scene));
    const d = '"2027-01-14"';
    const r = await compileWithData(`caption (the count of (active at date ${d})) & "/" & (the count of (completed at date ${d})) & "/" & (the count of (critical at date ${d})) & "/" & (the count of (not started at date ${d})) for 1 seconds`, scene);
    expect(errorsOf(r)).toEqual([]);
    const [a, c, k, f] = caption(r).split('/').map(Number) as [number, number, number, number];
    expect(a).toBeGreaterThan(0);
    expect(c).toBeGreaterThan(0);
    expect(k).toBeGreaterThan(0);
    expect(k).toBeLessThanOrEqual(a);
    const total = scene.elements.filter((e) => e.globalId).length;
    expect(a + c + f).toBeLessThanOrEqual(total);
  });
  it('the live forms are unchanged and `active at date` takes `of plan`', async () => {
    registerPlan('Demo', buildDemoPlan(scene));
    const r = await compileWithData('schedule "Demo" over 5 seconds\ntint active red\nputs\n'.replace('puts\n', '') + 'caption the count of (completed at date "2027-02-01" of plan "Demo") for 1 seconds', scene);
    expect(errorsOf(r)).toEqual([]);
    expect(r.score!.cues.filter((c) => c.kind === 'tint').map((c) => JSON.stringify((c as unknown as { elements: unknown }).elements))).toEqual(['{"schedule":"active"}']);
  });
});

describe('6. the look errors offer their fix and real names', () => {
  it('ramp-needs-numbers carries a fix that removes the ramp', () => {
    const r = compileScript('tint everything by storey ramp heat reversed fading over 1 seconds', modelOptions(scene));
    const e = r.errors.find((x) => x.code === 'look.ramp-needs-numbers')!;
    expect(e.fix!.title).toBe('Leave out `ramp heat`');
    expect(e.fix!.edits).toEqual([{ line: 1, col: 26, end: 45, text: '' }]);
  });
  it('tint-field-empty suggests a column and a property of the model', () => {
    const col = compileScript('tint everything by storay', modelOptions(scene)).errors[0]!;
    expect(col.hint).toContain('Did you mean `storey`?');
    const prop = compileScript('tint class IfcWallStandardCase by Pset_WallCommon.ThermalTransmitance', modelOptions(scene)).errors[0]!;
    expect(prop.hint).toContain('`Pset_WallCommon.ThermalTransmittance`');
  });
});
