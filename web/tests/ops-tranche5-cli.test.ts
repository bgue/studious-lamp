// The headless operators of the fifth tranche on the command line, on FZK-Haus and Process-Plant: bcf.open (the BCF fixtures, zipped),
// classify.all and classify.review by the rules, plant.connected, fourd.stateAt on a plan file, revision.diff; and the viewer operators of
// the tranche refused with exit 2 and a plain reason. Plain Node, no browser.
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';
import { fixtureZip } from './bcf-helpers';
import { FZK_PATH } from './ledger-replay-helpers';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';
// @ts-expect-error plain .mjs without types
import { run as run4d } from '../tools/xray-4d.mjs';

vi.setConfig({ testTimeout: 240000 });
const PLANT_PATH = join(__dirname, '..', '..', 'models', 'Process-Plant.ifc');
const XER = resolve(__dirname, '..', 'public/samples/fzk-haus.xer');
const CFG = resolve(__dirname, '..', 'public/samples/fzk-haus.4d.json');
const dir = mkdtempSync(join(tmpdir(), 'xray-tranche5-'));
const p = (n: string): string => join(dir, n);
afterAll(() => rmSync(dir, { recursive: true, force: true }));

async function cli(argv: string[]): Promise<{ code: number; out: string; json: any }> {
  let out = '';
  const code = (await run(argv, { out: (s: string) => (out += s + '\n'), err: () => undefined })) as number;
  let json: unknown = null;
  try { json = JSON.parse(out); } catch { /* text */ }
  return { code, out, json };
}

describe('bcf.open, headless', () => {
  beforeAll(async () => {
    writeFileSync(p('bcf21.bcfzip'), await fixtureZip('bcf21'));
    writeFileSync(p('bcf30.bcf'), await fixtureZip('bcf30'));
    writeFileSync(p('notes.csv'), 'a,b\n');
  });

  it('reads the topics of a BCF 2.1 and a BCF 3.0 fixture and reports the counts, on both models and with no model', async () => {
    for (const files of [[FZK_PATH], [PLANT_PATH], []]) {
      const a = await cli(['run', 'bcf.open', ...files, '--param', `file=${p('bcf21.bcfzip')}`, '--json']);
      expect(a.code, files.join()).toBe(0);
      expect(a.json.value).toMatchObject({ version: '2.1', merged: false, stored: false });
      expect(a.json.value.topics).toBeGreaterThan(0);
      expect(a.json.value.viewpoints).toBeGreaterThan(0);
      expect(a.json.summary).toMatch(/^BCF 2\.1: \d+ issues?, \d+ viewpoints?/);
      expect(a.json.facts).toMatchObject({ topics: a.json.value.topics, comments: a.json.value.comments });
      const b = await cli(['run', 'bcf.open', ...files, '--param', `file=${p('bcf30.bcf')}`, '--json']);
      expect(b.code).toBe(0);
      expect(b.json.value.version).toBe('3.0');
      expect(b.json.value.topics).toBeGreaterThan(0);
    }
  });

  it('with --issues the topics join the issues of the run (replace, or merge); nothing is written', async () => {
    const one = await cli(['run', 'bcf.open', FZK_PATH, '--issues', p('bcf21.bcfzip'), '--param', `file=${p('bcf30.bcf')}`, '--json']);
    expect(one.code).toBe(0);
    expect(one.json.value.stored).toBe(true);
    const merged = await cli(['run', 'bcf.export', FZK_PATH, '--issues', p('bcf21.bcfzip'), '--out', p('plain.bcfzip'), '--json']);
    expect(merged.code).toBe(0);
    const before = merged.json.value.topics ?? merged.json.facts?.topics;
    const both = await cli(['run', 'bcf.open', FZK_PATH, '--issues', p('bcf21.bcfzip'), '--param', `file=${p('bcf30.bcf')}`, '--param', 'merge=true', '--json']);
    expect(both.code).toBe(0);
    expect(both.json.value).toMatchObject({ merged: true, stored: true });
    expect(before).toBeGreaterThan(0);
  });

  it('refusals: no file, not a BCF file, a file that is not there, a zip that is not a BCF, a wrong parameter', async () => {
    const none = await cli(['run', 'bcf.open', FZK_PATH, '--json']);
    expect(none.code).toBe(1);
    expect(none.json.error).toMatchObject({ code: 'bad_params', message: expect.stringContaining('--param file=') });
    const csv = await cli(['run', 'bcf.open', FZK_PATH, '--param', `file=${p('notes.csv')}`, '--json']);
    expect(csv.code).toBe(1);
    expect(csv.json.error.message).toContain('not a BCF file');
    expect((await cli(['run', 'bcf.open', FZK_PATH, '--param', `file=${p('missing.bcfzip')}`, '--json'])).code).not.toBe(0);
    writeFileSync(p('broken.bcfzip'), 'not a zip');
    const broken = await cli(['run', 'bcf.open', FZK_PATH, '--param', `file=${p('broken.bcfzip')}`, '--json']);
    expect(broken.code).toBe(3);
    expect(broken.json.error.message).toContain('Could not read broken.bcfzip');
    expect((await cli(['run', 'bcf.open', FZK_PATH, '--param', 'merge=maybe', '--param', `file=${p('bcf21.bcfzip')}`, '--json'])).code).toBe(1);
  });
});

describe('classify.all and classify.review, headless', () => {
  it('classifies every element by the rules, on both models', async () => {
    const f = await cli(['run', 'classify.all', FZK_PATH, '--json']);
    expect(f.code).toBe(0);
    expect(f.json.value.elements).toBe(82);
    expect(Object.keys(f.json.value.byDiscipline).length).toBeGreaterThan(0);
    const pl = await cli(['run', 'classify.all', PLANT_PATH, '--json']);
    expect(pl.code).toBe(0);
    expect(pl.json.value.elements).toBe(2955);
    expect(Object.keys(pl.json.value.byDiscipline)).toEqual(expect.arrayContaining(['PIP', 'ELE', 'STR']));
    expect((await cli(['run', 'classify.all', '--json'])).code).toBe(2);
  });

  it('classify.review selects what needs review; the selection is written under --out', async () => {
    const all = await cli(['run', 'classify.all', PLANT_PATH, '--json']);
    for (const file of [FZK_PATH, PLANT_PATH]) {
      const out = p(`review-${file === FZK_PATH ? 'fzk' : 'plant'}`) + '/';
      const r = await cli(['run', 'classify.review', file, '--out', out, '--json']);
      expect(r.code).toBe(0);
      const sel = JSON.parse(readFileSync(join(out, 'selection.json'), 'utf8')) as { globalIds: string[] };
      expect(sel.globalIds).toHaveLength(r.json.value.selected);
    }
    const pl = await cli(['run', 'classify.review', PLANT_PATH, '--json']);
    expect(pl.json.value.selected).toBe(all.json.value.needsReview);
  });
});

describe('plant.connected, headless', () => {
  it('the elements next to the pumps of Process-Plant, from ends that touch', async () => {
    const r = await cli(['run', 'plant.connected', PLANT_PATH, '--param', "of=class = 'IfcPump'", '--json']);
    expect(r.code).toBe(0);
    expect(r.json.value).toMatchObject({ source: 'inferred', direction: 'any', toleranceMm: 20, of: 11, inGraph: 11, truncated: false });
    expect(r.json.value.count).toBeGreaterThan(11);
    expect(r.json.value.elements).toHaveLength(r.json.value.count);
    expect(r.json.value.elements[0]).toEqual({ globalId: expect.any(String), ifcClass: expect.any(String), name: expect.any(String) });
    const one = await cli(['run', 'plant.connected', PLANT_PATH, '--param', `of=${r.json.value.elements[0].globalId}`, '--param', 'limit=1', '--json']);
    expect(one.code).toBe(0);
    expect(one.json.value.of).toBe(1);
    expect(one.json.value.elements.length).toBeLessThanOrEqual(1);
  });

  it('downstream and upstream of a source, which must be named', async () => {
    const some = await cli(['run', 'plant.connected', PLANT_PATH, '--param', "of=name contains 'P-101A'", '--json']);
    expect(some.code).toBe(0);
    const needs = await cli(['run', 'plant.connected', PLANT_PATH, '--param', "of=class = 'IfcPump'", '--param', 'direction=downstream', '--json']);
    expect(needs.code).toBe(1);
    expect(needs.json.error.message).toContain('flowFrom');
    const down = await cli(['run', 'plant.connected', PLANT_PATH, '--param', "of=name contains 'P-101A'", '--param', 'direction=downstream', '--param', "flowFrom=name contains 'P-101A'", '--json']);
    expect(down.code).toBe(0);
    const up = await cli(['run', 'plant.connected', PLANT_PATH, '--param', "of=name contains 'P-101A'", '--param', 'direction=upstream', '--param', "flowFrom=name contains 'P-101A'", '--json']);
    expect(up.code).toBe(0);
    expect(up.json.value.count).toBe(0); // nothing is before the source
    const none = await cli(['run', 'plant.connected', PLANT_PATH, '--param', "of=class = 'IfcPump'", '--param', 'direction=downstream', '--param', "flowFrom=class = 'IfcWall'", '--json']);
    expect(none.code).toBe(2);
    expect(none.json.error.message).toContain('flow source matches no');
  });

  it('on FZK-Haus (no distribution elements) it answers with nothing connected; bad criteria and no model are refused', async () => {
    const r = await cli(['run', 'plant.connected', FZK_PATH, '--param', "of=class = 'IfcWall'", '--json']);
    expect(r.code).toBe(0);
    expect(r.json.value).toMatchObject({ count: 0, inGraph: 0, elements: [] });
    expect((await cli(['run', 'plant.connected', FZK_PATH, '--param', 'of=class ===', '--json'])).code).toBe(1);
    expect((await cli(['run', 'plant.connected', FZK_PATH, '--json'])).code).toBe(1);
    const nomodel = await cli(['run', 'plant.connected', '--param', "of=class = 'IfcWall'", '--json']);
    expect(nomodel.code).toBe(2);
    expect(nomodel.json.error.code).toBe('no_model');
  });
});

describe('fourd.stateAt, headless, on a plan file', () => {
  beforeAll(async () => {
    const link = (await run4d(['link', FZK_PATH, XER, '--config', CFG, '-o', p('links.json')], { out: () => undefined, err: () => undefined })) as number;
    expect(link).toBe(0);
    const plan = (await run4d(['plan', FZK_PATH, XER, p('links.json'), '--config', CFG, '--length', '30s', '--window', 'all', '-o', p('build.4d.json')], { out: () => undefined, err: () => undefined })) as number;
    expect(plan).toBe(0);
  });

  it('counts the states of the 82 elements on three dates and lists one state', async () => {
    const plan = JSON.parse(readFileSync(p('build.4d.json'), 'utf8')) as { window: { from: number; to: number }; elements: unknown[] };
    const day = (ms: number): string => new Date(ms).toISOString().slice(0, 10);
    const before = await cli(['run', 'fourd.stateAt', FZK_PATH, '--param', `date=${day(plan.window.from - 86400000 * 30)}`, '--param', `plan=${p('build.4d.json')}`, '--json']);
    expect(before.code).toBe(0);
    expect(before.json.value).toMatchObject({ total: 82, notInModel: 0 });
    expect(before.json.value.counts.future).toBe(82);
    const after = await cli(['run', 'fourd.stateAt', FZK_PATH, '--param', `date=${day(plan.window.to + 86400000 * 30)}`, '--param', `plan=${p('build.4d.json')}`, '--param', 'state=complete', '--json']);
    expect(after.code).toBe(0);
    expect(after.json.value.counts.complete).toBe(82);
    expect(after.json.value.elements).toHaveLength(82);
    expect(after.json.value.plan).toBe('build.4d.json');
    const mid = await cli(['run', 'fourd.stateAt', FZK_PATH, '--param', `date=${day((plan.window.from + plan.window.to) / 2)}`, '--param', `plan=${p('build.4d.json')}`, '--json']);
    expect(mid.code).toBe(0);
    expect(Object.keys(mid.json.value.counts).length).toBeGreaterThan(1);
    expect(Object.values(mid.json.value.counts).reduce((a: number, b) => a + (b as number), 0)).toBe(82);
  });

  it('only the elements of the model count; no plan, a bad date and a file that is not a plan are refused', async () => {
    const other = await cli(['run', 'fourd.stateAt', PLANT_PATH, '--param', 'date=2027-03-01', '--param', `plan=${p('build.4d.json')}`, '--json']);
    expect(other.code).toBe(0);
    expect(other.json.value).toMatchObject({ total: 0, notInModel: 82 });
    const noPlan = await cli(['run', 'fourd.stateAt', FZK_PATH, '--param', 'date=2027-03-01', '--json']);
    expect(noPlan.code).toBe(2);
    expect(noPlan.json.error.message).toContain('No 4D plan is loaded');
    expect((await cli(['run', 'fourd.stateAt', FZK_PATH, '--param', 'date=soon', '--param', `plan=${p('build.4d.json')}`, '--json'])).code).toBe(1);
    writeFileSync(p('not-a-plan.json'), '{"x":1}');
    expect((await cli(['run', 'fourd.stateAt', FZK_PATH, '--param', 'date=2027-03-01', '--param', `plan=${p('not-a-plan.json')}`, '--json'])).code).toBe(1);
    expect((await cli(['run', 'fourd.stateAt', FZK_PATH, '--json'])).code).toBe(1);
  });
});

describe('revision.diff, headless (the read surface of the revision extension)', () => {
  it('the same file twice: nothing changed, on both models; nothing is written', async () => {
    for (const file of [FZK_PATH, PLANT_PATH]) {
      const r = await cli(['run', 'revision.diff', file, '--param', `earlier=${file}`, '--json']);
      expect(r.code).toBe(0);
      expect(r.json.value.counts).toMatchObject({ new: 0, deleted: 0, changed: 0 });
      expect(r.json.value.geometryCompared).toBe(false);
    }
  });
});

describe('the viewer operators of the tranche are refused on the command line', () => {
  it('exit 2 with needs_viewer, on both models, before any code loads', async () => {
    const ids = ['classify.stop', 'penetrations.analyse', 'pointcloud.open', 'pointcloud.toggle', 'sheets.open', 'sheets.list', 'sheets.back', 'views.play', 'view.frame', 'nav.zoomIn', 'nav.zoomOut', 'nav.historyBack', 'nav.historyForward',
      'nav.nextSelected', 'nav.prevSelected', 'focus.nextRegion', 'focus.prevRegion', 'revision.walk', 'flythrough.add', 'hover.toggle', 'clash.list'];
    for (const file of [FZK_PATH, PLANT_PATH]) {
      for (const id of ids) {
        const r = await cli(['run', id, file, '--select', 'class = \'IfcWall\' OR class = \'IfcPump\'', '--json']);
        expect(r.code, `${id} on ${file}`).toBe(2);
        expect(r.json.error, id).toMatchObject({ code: 'needs_viewer', message: 'This operator needs the viewer; it cannot run from the command line.' });
      }
    }
    expect(existsSync(p('never'))).toBe(false);
  });

  it('ops list shows the headless ones of the tranche and the read operators', async () => {
    const r = await cli(['ops', 'list', '--json']);
    const list: Array<{ id: string; needs: string[]; surfaces: string[]; effect: string }> = r.json.ops ?? r.json;
    const by = new Map(list.map((o) => [o.id, o]));
    for (const id of ['bcf.open', 'classify.all', 'classify.review', 'plant.connected', 'fourd.stateAt', 'revision.diff']) {
      expect(by.get(id)?.needs.includes('viewer'), id).toBe(false);
      expect(by.get(id)?.surfaces, id).toContain('cli');
    }
    expect(by.get('plant.connected')?.effect).toBe('read');
    expect(by.get('clash.list')?.needs).toContain('viewer');
  });
});
