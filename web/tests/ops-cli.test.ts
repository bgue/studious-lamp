// The `xray` CLI end to end on FZK-Haus: ops list, ops show, model.info, select.where (with --out), a viewer-only operator (exit 2), usage
// errors (exit 1), a destructive operator, bcf.export through --issues and --out. Plain Node, no browser.
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';
import { FZK_PATH } from './ledger-replay-helpers';
import { parseCli, coerceParams, exitFor } from '../src/ops/cliArgs';
import { emptyProject } from '../src/bcf/model';
import { parseMarkup } from '../src/bcf/parse';
import { writeBcf } from '../src/bcf/write';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

vi.setConfig({ testTimeout: 240000 });
const dir = mkdtempSync(join(tmpdir(), 'xray-ops-'));
const p = (n: string): string => join(dir, n);
afterAll(() => rmSync(dir, { recursive: true, force: true }));

async function cli(argv: string[]): Promise<{ code: number; out: string; err: string; json: any }> {
  let out = '';
  let err = '';
  const code = (await run(argv, { out: (s: string) => (out += s + '\n'), err: (s: string) => (err += s + '\n') })) as number;
  let json: unknown = null;
  try { json = JSON.parse(out); } catch { /* text output */ }
  return { code, out, err, json };
}

describe('xray CLI argument parsing', () => {
  it('ops list, ops show, run with params, files and flags', () => {
    expect(parseCli(['ops', 'list', '--json'])).toEqual({ cmd: 'list', json: true });
    expect(parseCli(['ops', 'show', 'select.where'])).toMatchObject({ cmd: 'show', id: 'select.where' });
    const c = parseCli(['run', 'select.where', '--param', 'criteria=class = \'IfcWall\'', '--param=mode=add', '--select', 'x', '-o', 'o.json', '--yes', 'a.ifc', 'b.ifc']);
    expect(c).toMatchObject({ cmd: 'run', op: 'select.where', params: [['criteria', "class = 'IfcWall'"], ['mode', 'add']], select: 'x', out: 'o.json', yes: true, files: ['a.ifc', 'b.ifc'] });
  });
  it('usage errors throw', () => {
    expect(() => parseCli(['run'])).toThrow(/operator id/);
    expect(() => parseCli(['run', 'a', '--param', 'novalue'])).toThrow(/name=value/);
    expect(() => parseCli(['run', 'a', '--nope'])).toThrow(/unknown option/);
    expect(() => parseCli(['ops'])).toThrow(/list or show/);
    expect(() => parseCli(['frobnicate'])).toThrow(/unknown command/);
    expect(parseCli(['--help'])).toEqual({ cmd: 'help' });
  });
  it('--issues repeats for CSV and JSON lists, one per system; a bcfzip stays alone and a shared source is refused', () => {
    expect(parseCli(['run', 'issues.summary', '--issues', 'rfi.json', '--issues', 'wo.csv', 'm.ifc'])).toMatchObject({ issues: 'rfi.json', moreIssues: ['wo.csv'] });
    expect(parseCli(['batch', 'jobs.json', '--issues', 'a.json', '--issues', 'b.json', '--issues', 'c.csv', 'm.ifc'])).toMatchObject({ issues: 'a.json', moreIssues: ['b.json', 'c.csv'] });
    const single = parseCli(['run', 'issues.summary', '--issues', 'one.bcfzip', 'm.ifc']);
    expect(single).toMatchObject({ issues: 'one.bcfzip' });
    expect('moreIssues' in single).toBe(false);
    expect(() => parseCli(['run', 'issues.summary', '--issues', 'a.bcfzip', '--issues', 'b.csv', 'm.ifc'])).toThrow(/more than once.*a\.bcfzip/);
    expect(() => parseCli(['run', 'issues.summary', '--issues', 'a.json', '--issues', 'b.csv', '--issues-param', 'source=x', 'm.ifc'])).toThrow(/source/);
  });
  it('values are JSON when they parse, else text; a string property keeps its text; a file property takes a path', () => {
    const schema = { type: 'object', properties: { n: { type: 'integer' }, s: { type: 'string' }, f: { type: 'object', format: 'file' }, flag: { type: 'boolean' } } } as never;
    expect(coerceParams(schema, [['n', '3'], ['s', '12'], ['f', 'a.csv'], ['flag', 'true']])).toEqual({ n: 3, s: '12', f: { $file: 'a.csv' }, flag: true });
  });
  it('exit codes by error code', () => {
    expect([exitFor('bad_params'), exitFor('unknown_op'), exitFor('needs_viewer'), exitFor('poll_refused'), exitFor('confirm_required'), exitFor('failed'), exitFor('internal')]).toEqual([1, 1, 2, 2, 2, 3, 3]);
  });
});

describe('xray CLI on FZK-Haus', () => {
  beforeAll(async () => {
    const markup = readFileSync(join(__dirname, 'fixtures/bcf/bcf21/8e5f1d52-0a6e-4b88-a6a3-0f9b7d2c4e22/markup.bcf'), 'utf8');
    const topic = parseMarkup(markup);
    writeFileSync(p('in.bcfzip'), await writeBcf({ ...emptyProject('2.1'), topics: [topic] }, '2.1'));
  });

  it('--help and no arguments', async () => {
    const h = await cli(['--help']);
    expect(h.code).toBe(0);
    expect(h.out).toMatch(/Exit codes/);
    expect((await cli([])).code).toBe(1);
  });

  it('ops list --json prints OpListEntry[] with the manifests of the registry and no functions', async () => {
    const r = await cli(['ops', 'list', '--json']);
    expect(r.code).toBe(0);
    const ids = (r.json as Array<{ id: string }>).map((e) => e.id);
    for (const id of ['select.where', 'model.info', 'select.all', 'bcf.export', 'view.frameAll', 'config.reset']) expect(ids).toContain(id);
    expect(r.json.length).toBeGreaterThanOrEqual(22);
    const where = r.json.find((e: { id: string }) => e.id === 'select.where');
    expect(where).toMatchObject({ effect: 'view', needs: ['model'], version: 1 });
    for (const e of r.json) expect(Object.keys(e)).not.toContain('load');
  });

  it('ops list as a table, with the surface filter; ops show', async () => {
    const t = await cli(['ops', 'list']);
    expect(t.code).toBe(0);
    expect(t.out).toMatch(/select\.where\s+view\s+yes/);
    expect(t.out).toMatch(/view\.frameAll\s+view\s+no/);
    expect((await cli(['ops', 'list', '--surface', 'nope'])).code).toBe(1);
    const s = await cli(['ops', 'show', 'select.where']);
    expect(s.out).toMatch(/criteria: string \(required\)/);
    expect((await cli(['ops', 'show', 'nope'])).code).toBe(1);
  });

  it('model.info: elements, classes, storeys, files with their hash', async () => {
    const r = await cli(['run', 'model.info', FZK_PATH, '--json']);
    expect(r.code).toBe(0);
    expect(r.json).toMatchObject({ schema: 'xray-run/1', op: 'model.info', ok: true, value: { elements: 82 } });
    expect(r.json.value.files[0].name).toBe('AC20-FZK-Haus.ifc');
    expect(r.json.value.classes['IfcDoor']).toBe(5);
    expect(r.json.facts).toMatchObject({ elements: 82, storeys: 2 });
  });

  it('select.where selects by criteria and writes result.json and selection.json under a --out directory', async () => {
    const out = p('o1') + '/';
    const r = await cli(['run', 'select.where', '--param', "criteria=class = 'IfcDoor'", FZK_PATH, '--out', out, '--json']);
    expect(r.code).toBe(0);
    expect(r.json.value).toMatchObject({ matched: 5, selected: 5 });
    const sel = JSON.parse(readFileSync(join(out, 'selection.json'), 'utf8'));
    expect(sel).toMatchObject({ schema: 'xray-selection/1' });
    expect(sel.globalIds).toHaveLength(5);
    expect(JSON.parse(readFileSync(join(out, 'result.json'), 'utf8')).op).toBe('select.where');
  });

  it('--select starts the selection, add and remove modes combine with it; --out FILE writes the result', async () => {
    const f = p('res.json');
    const r = await cli(['run', 'select.where', '--select', "class = 'IfcDoor'", '--param', "criteria=class = 'IfcWindow'", '--param', 'mode=add', FZK_PATH, '--out', f, '--json']);
    expect(r.code).toBe(0);
    expect(r.json.value).toMatchObject({ matched: 11, selected: 16 });
    expect(JSON.parse(readFileSync(f, 'utf8')).value.selected).toBe(16);
    const rm = await cli(['run', 'select.where', '--select', "class = 'IfcDoor'", '--param', "criteria=class = 'IfcDoor'", '--param', 'mode=remove', FZK_PATH, '--json']);
    expect(rm.json.value.selected).toBe(0);
  });

  it('select.invert and select.sameClass work on the headless selection', async () => {
    const inv = await cli(['run', 'select.invert', FZK_PATH, '--select', "class = 'IfcDoor'", '--json']);
    expect(inv.json.value.selected).toBe(77);
    const same = await cli(['run', 'select.sameClass', FZK_PATH, '--select', "class LIKE 'Ifc%'", '--json']);
    expect(same.code).toBe(0);
    expect(same.json.value.selected).toBe(82);
  });

  it('a viewer-only operator is refused with a reason and exit 2, before any code loads', async () => {
    const r = await cli(['run', 'view.frameAll', FZK_PATH, '--json']);
    expect(r.code).toBe(2);
    expect(r.json).toMatchObject({ ok: false, error: { code: 'needs_viewer' } });
    expect(r.json.error.message).toMatch(/viewer/);
    const d = await cli(['run', 'config.reset', '--json']);
    expect(d.code).toBe(2);
  });

  it('refusals by needs: no model, nothing selected, no issues; bad parameters exit 1; a bad --select exits 1', async () => {
    expect((await cli(['run', 'model.info', '--json'])).json.error.code).toBe('no_model');
    const none = await cli(['run', 'select.sameClass', FZK_PATH, '--json']);
    expect([none.code, none.json.error.message]).toEqual([2, 'Nothing is selected.']);
    expect((await cli(['run', 'bcf.export', FZK_PATH, '--json'])).code).toBe(2);
    expect((await cli(['run', 'select.where', FZK_PATH, '--json'])).code).toBe(1);
    expect((await cli(['run', 'select.where', '--param', 'criteria=class ===', FZK_PATH, '--json'])).code).toBe(1);
    expect((await cli(['run', 'select.where', '--param', 'criteria=x', '--param', 'mode=nope', FZK_PATH, '--json'])).json.error.code).toBe('bad_params');
    const sel = await cli(['run', 'model.info', FZK_PATH, '--select', 'class ===', '--json']);
    expect(sel.code).toBe(1);
    expect((await cli(['run', 'model.info', p('missing.ifc')])).code).toBe(1);
    expect((await cli(['run', 'nope.op'])).code).toBe(1);
  });

  it('bcf.export reads --issues and writes the bcfzip to --out FILE; without --out it asks for one', async () => {
    const outFile = p('back.bcfzip');
    const r = await cli(['run', 'bcf.export', '--issues', p('in.bcfzip'), '--out', outFile, '--param', 'version=2.1', '--json']);
    expect(r.code).toBe(0);
    expect(r.json.facts).toMatchObject({ topics: 1, version: '2.1' });
    expect(existsSync(outFile)).toBe(true);
    expect(readFileSync(outFile).subarray(0, 2).toString()).toBe('PK');
    const noOut = await cli(['run', 'bcf.export', '--issues', p('in.bcfzip'), '--json']);
    expect(noOut.code).toBe(1);
    expect(noOut.err).toMatch(/--out/);
  });

  it('two lists from separate systems import into one run, each under its own source; --json output stays pure JSON', async () => {
    const samples = join(__dirname, '../public/samples');
    const r = await cli(['run', 'issues.summary', '--issues', join(samples, 'fzk-rfi.json'), '--issues', join(samples, 'fzk-workorders.csv'), FZK_PATH, '--json']);
    expect(r.code).toBe(0);
    expect(r.json.value).toMatchObject({ total: 8, byType: { RFI: 4, 'Work order': 4 } });
    const t = await cli(['run', 'issues.summary', '--issues', join(samples, 'fzk-rfi.json'), '--issues', join(samples, 'fzk-workorders.csv'), FZK_PATH]);
    expect(t.code).toBe(0);
    expect(t.err).toMatch(/\[issues\] fzk-rfi\.json/);
    expect(t.err).toMatch(/\[issues\] fzk-workorders\.csv/);
  });

  it('the result holds no private fields and no paths', async () => {
    const r = await cli(['run', 'model.info', FZK_PATH, '--json']);
    expect(r.out).not.toContain(dir);
    expect(r.out).not.toMatch(/"(apiKey|token|password)"/i);
  });
});
