// Script statements of the field export: `select issues ...` and `export field ...` compile to the operators issues.select and
// issues.exportField (golden cases), and say what is wrong in plain words.
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import { parseScript } from '../src/anim/script/parser';

const compile = (t: string) => compileScript(t, {});
const ops = (t: string) => compile(t).score!.cues.filter((c) => c.kind === 'op') as Array<{ op: string; params: Record<string, unknown>; export?: boolean; at: number }>;
const errs = (t: string): string[] => compile(t).errors.filter((e) => e.severity === 'error').map((e) => e.message);

describe('select issues', () => {
  it('within 10 m of issue 12 on the same level', () => {
    expect(ops('select issues within 10 m of issue 12 on the same level')).toEqual([expect.objectContaining({ op: 'issues.select', params: { near: '#12', radius: 10, sameLevel: true } })]);
  });
  it('without the level, with a number of metres in other units', () => {
    expect(ops('select issues within 250 cm of issue 3')[0]!.params).toEqual({ near: '#3', radius: 2.5 });
  });
  it('numbers, all, and a query', () => {
    expect(ops('select issues 3, 5, 9')[0]!.params).toEqual({ ids: ['3', '5', '9'] });
    expect(ops('select issue 7')[0]!.params).toEqual({ ids: ['7'] });
    expect(ops('select all issues')[0]!.params).toEqual({ all: true });
    expect(ops('select issues where "Status = \'Open\'"')[0]!.params).toEqual({ where: "Status = 'Open'" });
  });
  it('the core select is unchanged', () => {
    expect(parseScript('select nothing').errors).toEqual([]);
    expect(parseScript('select class IfcWall').program.body[0]).toMatchObject({ kind: 'select' });
  });
  it('says what is wrong', () => {
    expect(errs('select issues within 10 m')[0]).toMatch(/of issue/);
    expect(errs('select issues within 10 m of issue 4 on the roof').length).toBeGreaterThan(0);
  });
});

describe('export field, the 3D pictures', () => {
  it('are on unless the with list says no 3d; 3d is accepted as the explicit form', () => {
    expect(ops('export field "A" as html with gps, 3d')[0]!.params['pictures']).toBeUndefined();
    expect(ops('export field "A" as html with gps, 3d')[0]!.params).toMatchObject({ gps: true });
    expect(ops('export field "A" as both with gps, no 3d')[0]!.params).toMatchObject({ pictures: 'none', modelViews: false });
    expect(ops('export field "A" as html')[0]!.params['pictures']).toBeUndefined();
  });
  it('the words of the with list are named in the error', () => {
    expect(errs('export field "A" with sparkle')[0]).toMatch(/no 3d/);
  });
});

describe('export field', () => {
  it('the example: html with gps, compass, nearby (the rest off)', () => {
    const o = ops('export field "Level 2 walk" as html with gps, compass, nearby');
    expect(o).toEqual([expect.objectContaining({ op: 'issues.exportField', export: true })]);
    expect(o[0]!.params).toEqual({ name: 'Level 2 walk', format: 'html', gps: true, compass: true, headingUp: false, nearbyMode: true, photos: false, progress: false });
  });
  it('without a with clause the operator defaults stand', () => {
    expect(ops('export field "Walk"')[0]!.params).toEqual({ name: 'Walk', format: 'html' });
  });
  it('which issues: near an issue, shown, open', () => {
    expect(ops('export field "A" for issues within 15 m of issue 12 on the same level')[0]!.params).toMatchObject({ near: '#12', radius: 15, sameLevel: true });
    expect(ops('export field "A" for shown issues')[0]!.params).toMatchObject({ which: 'filter' });
    expect(ops('export field "A" for open issues as pdf')[0]!.params).toMatchObject({ which: 'open', format: 'pdf' });
  });
  it('heading up, captions, one file per level, both formats', () => {
    const p = ops('export field "A" as both with heading up, site plan, summary, per level, captions "number, id"')[0]!.params;
    expect(p).toMatchObject({ format: 'both', headingUp: true, sitePlan: true, summary: true, perLevel: true, captions: ['number', 'id'], gps: false });
  });
  it('the core export is unchanged', () => {
    expect(parseScript('export issues.overhead(format = "html")').program.body[0]).toMatchObject({ kind: 'run', export: true });
  });
  it('says what is wrong', () => {
    expect(errs('export field "A" as docx')[0]).toMatch(/html.*pdf.*both/);
    expect(errs('export field "A" with fireworks')[0]).toMatch(/gps/);
    expect(errs('export field "A" for nobody')[0]).toMatch(/the selection/);
  });
});
