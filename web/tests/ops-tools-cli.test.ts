// The third batch of operators on the command line, headless, on FZK-Haus and Process-Plant: the revision comparison and report against an
// earlier IFC file, the default configuration, classification of the --select elements by rules; and the viewer operators refused with exit 2.
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';
import { FZK_PATH } from './ledger-replay-helpers';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

vi.setConfig({ testTimeout: 240000 });
const PLANT_PATH = join(__dirname, '..', '..', 'models', 'Process-Plant.ifc');
const dir = mkdtempSync(join(tmpdir(), 'xray-tools-ops-'));
const p = (n: string): string => join(dir, n);
afterAll(() => rmSync(dir, { recursive: true, force: true }));

async function cli(argv: string[]): Promise<{ code: number; out: string; json: any }> {
  let out = '';
  const code = (await run(argv, { out: (s: string) => (out += s + '\n'), err: () => undefined })) as number;
  let json: unknown = null;
  try { json = JSON.parse(out); } catch { /* text */ }
  return { code, out, json };
}

/** A copy of an IFC text file in which the first `name` match is renamed: an "earlier" revision with one changed attribute. */
function earlierCopy(src: string, dest: string, pattern: RegExp): string {
  const text = readFileSync(src, 'latin1');
  const m = pattern.exec(text);
  if (!m) throw new Error('pattern not found');
  writeFileSync(dest, Uint8Array.from(text.replace(m[0], m[0].replace(m[1]!, `${m[1]} OLD`)), (c) => c.charCodeAt(0)));
  return m[1]!;
}

describe('revision.compare and revision.report, headless', () => {
  let fzkEarlier = '';
  let plantEarlier = '';
  beforeAll(() => {
    fzkEarlier = p('fzk-earlier.ifc');
    earlierCopy(FZK_PATH, fzkEarlier, /IFCWALLSTANDARDCASE\('[^']+',#\d+,'([^']*)'/);
    plantEarlier = p('plant-earlier.ifc');
    earlierCopy(PLANT_PATH, plantEarlier, /IFCPUMP\('[^']+',#\d+,'([^']*)'/);
  });

  it('the same file twice: nothing new, nothing deleted, nothing changed', async () => {
    const r = await cli(['run', 'revision.compare', FZK_PATH, '--param', `earlier=${FZK_PATH}`, '--json']);
    expect(r.code).toBe(0);
    expect(r.json.value.counts).toEqual({ new: 0, deleted: 0, changed: 0, rematched: 0, unchanged: 82 });
    expect(r.json.value.entries).toEqual([]);
    expect(r.json.facts).toMatchObject({ new: 0, deleted: 0, changed: 0, unchanged: 82, geometryCompared: false });
  });

  it('FZK-Haus with one wall renamed in the earlier file: one changed element, flagged attributes', async () => {
    const r = await cli(['run', 'revision.compare', FZK_PATH, '--param', `earlier=${fzkEarlier}`, '--json']);
    expect(r.code).toBe(0);
    expect(r.json.value.counts).toMatchObject({ new: 0, deleted: 0, changed: 1, unchanged: 81 });
    expect(r.json.value.flags.attributes).toBe(1);
    expect(r.json.value.entries).toHaveLength(1);
    expect(r.json.value.entries[0]).toMatchObject({ category: 'changed', flags: ['attributes'], ifcClass: 'IfcWallStandardCase' });
    expect(r.json.value.base).toMatchObject({ name: 'fzk-earlier.ifc', elements: 82 });
    expect(r.json.value.head).toMatchObject({ name: 'AC20-FZK-Haus.ifc', elements: 82 });
    expect(r.json.summary).toContain('geometry is not compared');
  });

  it('Process-Plant against its edited copy, and against another building (everything new or deleted)', async () => {
    const r = await cli(['run', 'revision.compare', PLANT_PATH, '--param', `earlier=${plantEarlier}`, '--json']);
    expect(r.code).toBe(0);
    expect(r.json.value.counts.changed).toBe(1);
    expect(r.json.value.counts.new).toBe(0);
    expect(r.json.value.counts.unchanged).toBe(2956);
    const other = await cli(['run', 'revision.compare', PLANT_PATH, '--param', `earlier=${FZK_PATH}`, '--json']);
    expect(other.code).toBe(0);
    expect(other.json.value.counts.new).toBe(2957);
    expect(other.json.value.counts.deleted).toBe(82);
    expect(other.json.value.truncated).toBe(true);
    expect(other.json.value.entries).toHaveLength(500);
  });

  it('refusals: no earlier file, a missing file, no model, a wrong parameter', async () => {
    const none = await cli(['run', 'revision.compare', FZK_PATH, '--json']);
    expect(none.code).toBe(1);
    expect(none.json.error).toMatchObject({ code: 'bad_params', message: expect.stringContaining('earlier') });
    expect((await cli(['run', 'revision.compare', FZK_PATH, '--param', `earlier=${p('nope.ifc')}`, '--json'])).code).not.toBe(0);
    const noModel = await cli(['run', 'revision.compare', '--param', `earlier=${FZK_PATH}`, '--json']);
    expect(noModel.code).toBe(2);
    expect(noModel.json.error.code).toBe('no_model');
    expect((await cli(['run', 'revision.compare', FZK_PATH, '--param', 'later=x', '--json'])).code).toBe(1);
  });

  it('revision.report writes the CSV and the summary under --out, one row per change', async () => {
    const out = p('report') + '/';
    const r = await cli(['run', 'revision.report', FZK_PATH, '--param', `earlier=${fzkEarlier}`, '--out', out, '--json']);
    expect(r.code).toBe(0);
    expect(r.json.value).toMatchObject({ csv: 'revision-fzk-earlier-to-AC20-FZK-Haus.csv', summary: 'revision-fzk-earlier-to-AC20-FZK-Haus-summary.md', changes: 1 });
    const csv = readFileSync(join(out, r.json.value.csv), 'utf8').trim().split('\r\n');
    expect(csv).toHaveLength(2);
    expect(csv[0]!.startsWith('Category,Flags,BaseGlobalId,HeadGlobalId,IfcClass')).toBe(true);
    expect(csv[1]!.startsWith('changed,attributes,')).toBe(true);
    const md = readFileSync(join(out, r.json.value.summary), 'utf8');
    expect(md).toContain('# Revision report: fzk-earlier.ifc to AC20-FZK-Haus.ifc');
    expect(md).toMatch(/undecided \| 1/);
    // two files, so --out must be a folder
    expect((await cli(['run', 'revision.report', FZK_PATH, '--param', `earlier=${fzkEarlier}`, '--out', p('one.csv'), '--json'])).code).toBe(1);
    expect((await cli(['run', 'revision.report', FZK_PATH, '--json'])).code).toBe(1);
  });
});

describe('config.save, headless', () => {
  it('writes the default configuration as YAML or JSON, with no model needed', async () => {
    const out = p('cfg') + '/';
    const y = await cli(['run', 'config.save', '--out', out, '--json']);
    expect(y.code).toBe(0);
    expect(y.json.value).toMatchObject({ file: 'xray-config.xray.yaml', format: 'yaml' });
    expect(y.json.value.sections).toEqual(expect.arrayContaining(['classify', 'cleanup', 'viewer']));
    expect(readFileSync(join(out, 'xray-config.xray.yaml'), 'utf8').startsWith('schema: xray-config/2')).toBe(true);
    const j = await cli(['run', 'config.save', FZK_PATH, '--param', 'format=json', '--param', 'sections=["cleanup"]', '--param', 'name=Office set', '--out', out, '--json']);
    expect(j.code).toBe(0);
    const doc = JSON.parse(readFileSync(join(out, 'office-set.xray.json'), 'utf8'));
    expect(doc.schema).toBe('xray-config/2');
    expect(Object.keys(doc)).toContain('cleanup');
    expect(Object.keys(doc)).not.toContain('classify');
    expect(doc.meta.name).toBe('Office set');
    // the file is named after the name; the facts (what the ledger would keep) hold numbers and the format only
    expect(j.json.value.file).toBe('office-set.xray.json');
    expect(j.json.facts).toEqual({ bytes: expect.any(Number), format: 'json', sections: 1 });
    expect((await cli(['run', 'config.save', '--param', 'format=toml', '--json'])).code).toBe(1);
    expect((await cli(['run', 'config.save', '--json'])).code).toBe(1); // writes a file: needs --out
  });
});

describe('classify.selection, headless', () => {
  it('classifies the --select elements of Process-Plant by rules; nothing selected is refused', async () => {
    const r = await cli(['run', 'classify.selection', PLANT_PATH, '--select', "class = 'IfcPump'", '--json']);
    expect(r.code).toBe(0);
    expect(r.json.value.elements).toBeGreaterThan(0);
    expect(r.json.value.elements).toBeLessThan(50);
    const none = await cli(['run', 'classify.selection', FZK_PATH, '--json']);
    expect(none.code).toBe(2);
    expect(none.json.error).toMatchObject({ code: 'poll_refused', message: 'Nothing is selected.' });
  });
});

describe('the viewer operators of the batch are refused on the command line', () => {
  it('exit 2 with needs_viewer, on both models, before any code loads', async () => {
    const ids = ['cleanup.preview', 'cleanup.hide', 'cleanup.restore', 'config.load', 'config.restore', 'identity.export', 'identity.import', 'markup.new', 'markup.json', 'markup.pdf', 'pointcloud.deviation', 'pointcloud.refine',
      'section.toggleBox', 'section.togglePlane', 'clearance.toggle', 'mode.peel', 'mode.behind', 'mode.peel.grow', 'mode.peel.shrink', 'mode.behind.cycleTreatment', 'xray.toggle', 'imaging.cycle', 'nav.storeyUp', 'nav.storeyDown',
      'classify.colour', 'classify.decisions.export'];
    for (const file of [FZK_PATH, PLANT_PATH]) {
      for (const id of ids) {
        const r = await cli(['run', id, file, '--json']);
        expect(r.code, `${id} on ${file}`).toBe(2);
        expect(r.json.error, id).toMatchObject({ code: 'needs_viewer', message: 'This operator needs the viewer; it cannot run from the command line.' });
      }
    }
    expect(existsSync(p('never'))).toBe(false);
  });

  it('ops list shows them with the headless ones marked', async () => {
    const r = await cli(['ops', 'list', '--json']);
    expect(r.code).toBe(0);
    const ids: string[] = (r.json.ops ?? r.json).map((o: { id: string }) => o.id);
    for (const id of ['revision.compare', 'revision.report', 'config.save', 'classify.selection', 'xray.toggle']) expect(ids).toContain(id);
  });
});
