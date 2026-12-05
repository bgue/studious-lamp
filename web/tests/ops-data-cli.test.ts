// The second batch of operators on the command line, headless, on FZK-Haus and Process-Plant: quantities (table and CSV), distance, model
// summary by partition, classification by rules (run and export), sets export, issues summary; and the viewer-only ones refused with exit 2.
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';
import { FZK_PATH } from './ledger-replay-helpers';
import { emptyProject } from '../src/bcf/model';
import { parseMarkup } from '../src/bcf/parse';
import { writeBcf } from '../src/bcf/write';
import { BUILTIN_OPS } from '../src/ops/builtin';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

vi.setConfig({ testTimeout: 240000 });
const PLANT_PATH = join(__dirname, '..', '..', 'models', 'Process-Plant.ifc');
const dir = mkdtempSync(join(tmpdir(), 'xray-data-ops-'));
const p = (n: string): string => join(dir, n);
afterAll(() => rmSync(dir, { recursive: true, force: true }));

async function cli(argv: string[]): Promise<{ code: number; out: string; json: any }> {
  let out = '';
  const code = (await run(argv, { out: (s: string) => (out += s + '\n'), err: () => undefined })) as number;
  let json: unknown = null;
  try { json = JSON.parse(out); } catch { /* text */ }
  return { code, out, json };
}

describe('manifests of the second batch', () => {
  it('every operator has a dotted unique id, params that are objects and a load', () => {
    const ids = BUILTIN_OPS.map((o) => o.id);
    expect(new Set(ids).size).toBe(ids.length);
    for (const id of ['mode.set', 'preset.apply', 'explode.set', 'sets.save', 'sets.apply', 'flythrough.play', 'fourd.seekDate', 'penetrations.run', 'ifc.saveCleaned', 'export.glb', 'quantities.table', 'measure.distance', 'model.summary', 'classify.run', 'classify.export', 'sets.export', 'issues.summary']) expect(ids, id).toContain(id);
    for (const o of BUILTIN_OPS) { expect(o.params.type).toBe('object'); expect(typeof o.load).toBe('function'); }
    expect(BUILTIN_OPS.length).toBeGreaterThanOrEqual(48);
  });
});

describe('headless data operators', () => {
  beforeAll(async () => {
    const markup = readFileSync(join(__dirname, 'fixtures/bcf/bcf21/8e5f1d52-0a6e-4b88-a6a3-0f9b7d2c4e22/markup.bcf'), 'utf8');
    writeFileSync(p('in.bcfzip'), await writeBcf({ ...emptyProject('2.1'), topics: [parseMarkup(markup)] }, '2.1'));
  });

  it('quantities.table on FZK-Haus: by storey with a bounding-box sum, by class, with a where filter', async () => {
    const s = await cli(['run', 'quantities.table', FZK_PATH, '--param', 'by=storey', '--param', 'sum=bounds.volume', '--json']);
    expect(s.code).toBe(0);
    expect(s.json.value.rows.map((r: { group: string }) => r.group)).toEqual(['Dachgeschoss', 'Erdgeschoss']);
    expect(s.json.value.total.count).toBe(82);
    expect(s.json.value.rows[0].sum).toBeGreaterThan(0);
    const c = await cli(['run', 'quantities.table', FZK_PATH, '--param', 'where=class = \'IfcDoor\'', '--json']);
    expect(c.json.value.rows).toEqual([{ group: 'IfcDoor', count: 5 }]);
    expect((await cli(['run', 'quantities.table', FZK_PATH, '--param', 'by=nope', '--json'])).code).toBe(1);
  });

  it('quantities.table and quantities.export on Process-Plant: by storey and by partition, CSV under --out', async () => {
    const t = await cli(['run', 'quantities.table', PLANT_PATH, '--param', 'by=storey', '--json']);
    expect(t.json.value.rows.length).toBeGreaterThanOrEqual(4);
    expect(t.json.value.total.count).toBe(2462);
    const part = await cli(['run', 'quantities.table', PLANT_PATH, '--param', 'by=partition', '--json']);
    expect(part.code).toBe(0);
    expect(part.json.value.total.count).toBe(2462);
    const out = p('q') + '/';
    const e = await cli(['run', 'quantities.export', PLANT_PATH, '--param', 'by=class', '--out', out, '--json']);
    expect(e.code).toBe(0);
    const csv = readFileSync(join(out, 'quantities.csv'), 'utf8').split('\r\n');
    expect(csv[0]).toBe('class,count');
    expect(csv.length).toBeGreaterThan(5);
  });

  it('measure.distance: an element to itself, and two doors apart', async () => {
    const ids = (await cli(['run', 'select.where', FZK_PATH, '--param', 'criteria=class = \'IfcDoor\'', '--out', p('doors') + '/', '--json'])).code;
    expect(ids).toBe(0);
    const g: string[] = JSON.parse(readFileSync(join(p('doors'), 'selection.json'), 'utf8')).globalIds;
    const same = await cli(['run', 'measure.distance', FZK_PATH, '--param', `a=${g[0]}`, '--param', `b=${g[0]}`, '--json']);
    expect(same.json.value).toMatchObject({ gap: 0, centres: 0 });
    const d = await cli(['run', 'measure.distance', FZK_PATH, '--param', `a=${g[0]}`, '--param', `b=${g[1]}`, '--json']);
    expect(d.code).toBe(0);
    expect(d.json.value.centres).toBeGreaterThan(0);
    expect(d.json.value.centres).toBeGreaterThanOrEqual(d.json.value.gap);
    expect((await cli(['run', 'measure.distance', FZK_PATH, '--param', 'a=nope', '--param', `b=${g[1]}`, '--json'])).json.error.code).toBe('bad_params');
  });

  it('model.summary on Process-Plant lists the schemes with their cells; one scheme gives the top classes', async () => {
    const r = await cli(['run', 'model.summary', PLANT_PATH, '--json']);
    expect(r.code).toBe(0);
    const storey = r.json.value.schemes.find((s: { id: string }) => s.id === 'storey');
    expect(storey.cells.map((c: { name: string }) => c.name)).toContain('Rack tier 1 +5.0');
    const one = await cli(['run', 'model.summary', PLANT_PATH, '--param', 'scheme=storey', '--json']);
    expect(one.json.value.schemes).toHaveLength(1);
    expect(one.json.value.schemes[0].cells[0].classes.length).toBeGreaterThan(0);
    expect((await cli(['run', 'model.summary', PLANT_PATH, '--param', 'scheme=nope', '--json'])).code).toBe(1);
  });

  it('classify.run by rules on Process-Plant counts the disciplines; on the selection only', async () => {
    const r = await cli(['run', 'classify.run', PLANT_PATH, '--json']);
    expect(r.code).toBe(0);
    expect(r.json.value.elements).toBeGreaterThan(1200);
    expect(Object.keys(r.json.value.byDiscipline)).toEqual(expect.arrayContaining(['PIP', 'STR', 'ELE']));
    const sel = await cli(['run', 'classify.run', PLANT_PATH, '--select', "class = 'IfcPump'", '--param', 'scope=selection', '--json']);
    expect(sel.json.value.elements).toBeGreaterThan(0);
    expect(sel.json.value.elements).toBeLessThan(50);
    expect((await cli(['run', 'classify.run', PLANT_PATH, '--param', 'scope=selection', '--json'])).code).toBe(2);
  });

  it('classify.export writes classification.csv with one row per element', async () => {
    const out = p('c') + '/';
    const r = await cli(['run', 'classify.export', FZK_PATH, '--out', out, '--json']);
    expect(r.code).toBe(0);
    const lines = readFileSync(join(out, 'classification.csv'), 'utf8').trim().split('\r\n');
    expect(lines[0]!.startsWith('GlobalId,Discipline')).toBe(true);
    expect(lines.length).toBe(83);
    const j = await cli(['run', 'classify.export', FZK_PATH, '--param', 'format=json', '--out', out, '--json']);
    expect(JSON.parse(readFileSync(join(out, 'classification.json'), 'utf8')).schema).toBe('xray-classification/1');
    expect(j.code).toBe(0);
  });

  it('sets.export writes an xray-sets file with the criteria and its members', async () => {
    const out = p('s') + '/';
    const r = await cli(['run', 'sets.export', FZK_PATH, '--param', 'name=Doors', '--param', "criteria=class = 'IfcDoor'", '--param', 'model=fzk-haus', '--out', out, '--json']);
    expect(r.code).toBe(0);
    const doc = JSON.parse(readFileSync(join(out, 'sets.json'), 'utf8'));
    expect(doc).toMatchObject({ schema: 'xray-sets/1', model: 'fzk-haus' });
    expect(doc.sets[0]).toMatchObject({ name: 'Doors', kind: 'criteria', query: "class = 'IfcDoor'" });
    expect(doc.sets[0].globalIds).toHaveLength(5);
    expect(existsSync(join(out, 'sets.json'))).toBe(true);
  });

  it('issues.summary counts a bcfzip; without --issues it is refused', async () => {
    const r = await cli(['run', 'issues.summary', '--issues', p('in.bcfzip'), '--json']);
    expect(r.code).toBe(0);
    expect(r.json.value.total).toBe(1);
    expect(r.json.facts.total).toBe(1);
    expect((await cli(['run', 'issues.summary', FZK_PATH, '--json'])).code).toBe(2);
  });

  it('viewer-only operators of the batch are refused before any code loads (exit 2)', async () => {
    const need: Record<string, string[]> = { 'mode.set': ['mode=solid'], 'preset.apply': ['preset=x'], 'sets.save': ['name=x'], 'sets.apply': ['name=x'], 'fourd.seekDate': ['date=2026-01-01'], 'views.go': ['view=1'] };
    for (const id of ['mode.set', 'preset.apply', 'explode.set', 'sets.save', 'sets.apply', 'sets.list', 'flythrough.play', 'fourd.seekDate', 'penetrations.run', 'ifc.save', 'export.glb', 'views.go']) {
      const r = await cli(['run', id, FZK_PATH, ...(need[id] ?? []).flatMap((x) => ['--param', x]), '--json']);
      expect(r.code, id).toBe(2);
      expect(r.json.error.code, id).toBe('needs_viewer');
    }
  });
});
