// The export dialog of the plan view goes through the operator: its choices become the parameters of `issues.overhead` (the same pages as the
// command line), the files the operator writes are kept for the dialog, and the issues-state.json of an earlier export the dialog is handed
// makes the pages mark what is new (`since`). The dialog (overheadUi.ts) itself is DOM; what it decides is in overheadExportParams.ts.
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { plainIssueSet } from '../src/issues/overheadModel';
import type { OverheadSource } from '../src/issues/overheadModel';
import { issuesOverhead } from '../src/issues/overheadOpImpl';
import { captureIo, exportParamsOf, mainFile } from '../src/issues/overheadExportParams';
import type { ExportChoices, ExportContext, WrittenFile } from '../src/issues/overheadExportParams';
import { readZip } from '../src/bcf/zip';
import type { FieldTopic } from '../src/issues/fieldTypes';
import type { ElementRecord, SceneModel } from '../src/types';
import { topic } from './field-helpers-a';

const el = (id: number): ElementRecord => ({ id, globalId: `G${String(id).padStart(21, '0')}`, ifcClass: 'IfcSlab', name: `E${id}`, storey: null, color: [1, 1, 1, 1], bounds: [0, 0, -30, 40, 0.3, 0] } as unknown as ElementRecord);
function sceneOf(): SceneModel {
  const els = [el(0)];
  return { schema: 'xray-model/1', units: 'm', originShift: [20, 15, 0], storeys: [{ id: 0, name: 'Grade', elevation: 0 }], elements: els, relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map(els.map((e) => [e.globalId, e.id])) } as unknown as SceneModel;
}
function pinTopic(n: number, x: number, y: number, status = 'Open'): FieldTopic {
  return topic({ pinNumber: n, title: `Issue ${n} <b>`, topicType: 'Punch', topicStatus: status, pin: { position: [x, y, 1] } });
}

const choices = (o: Partial<ExportChoices> = {}): ExportChoices => ({ region: 'model', rect: null, filter: true, grid: true, units: false, cells: false, props: [], look: 'current', gps: false, nearby: 25, nearPin: null, panes: 'both', panel: 'closed', photos: false, progress: false, area: true, areaCam: 'frame', shots: false, ...o });
const context = (o: Partial<ExportContext> = {}): ExportContext => ({ captions: [], geo: true, render: true, plan: true, where: '', splitBy: '', since: null, ...o });

describe('the parameters the dialog hands the operator', () => {
  it('say the plain choices: region, the dragged rectangle, filter, layers, look, columns, captions', () => {
    const { params, notes } = exportParamsOf(choices({ region: 'level:Grade', rect: [1.5, 2, 30.25, 40], filter: false, grid: false, units: true, cells: true, props: ['Pset_X.Fire'], look: 'xray' }), context({ captions: ['number', 'title'] }), 'svg');
    expect(notes).toEqual([]);
    expect(params).toEqual({ region: 'level:Grade', bbox: '1.5,2,30.25,40', filter: false, format: 'svg', look: 'xray', gridLines: false, units: true, cells: true, props: ['Pset_X.Fire'], captions: ['number', 'title'] });
  });
  it('leave the HTML choices out of an SVG, and say them for an HTML', () => {
    const c = choices({ gps: true, nearby: 40, nearPin: 7, panes: 'plan', panel: 'open', photos: true, progress: true, area: true, areaCam: 'current', shots: true });
    const svg = exportParamsOf(c, context(), 'svg').params;
    for (const k of ['gps', 'nearby', 'nearPin', 'panes', 'panel', 'photos', 'progress', 'render', 'area', 'shots', 'areaCamera']) expect(svg).not.toHaveProperty(k);
    const html = exportParamsOf(c, context(), 'html').params;
    expect(html).toMatchObject({ format: 'html', gps: true, nearby: 40, nearPin: 7, panes: 'plan', panel: 'open', photos: true, progress: true, render: true, area: true, shots: true, shotLimit: 500, areaCamera: 'current' });
  });
  it('ask for gps only when the model has a location, for pictures only when there is a renderer, and for progress only with a plan', () => {
    const c = choices({ gps: true, progress: true, shots: true });
    const r = exportParamsOf(c, context({ geo: false, render: false, plan: false }), 'html');
    expect(r.params).not.toHaveProperty('gps');
    expect(r.params).not.toHaveProperty('render');
    expect(r.params).not.toHaveProperty('progress');
    expect(r.notes.join(' ')).toMatch(/Field progress left out/);
  });
  it('carry the subset, the split and the earlier export to compare with', () => {
    const { params } = exportParamsOf(choices(), context({ where: "Status = 'Open'", splitBy: 'level', since: 'issues-state.json' }), 'html');
    expect(params).toMatchObject({ where: "Status = 'Open'", splitBy: 'level', since: { $file: 'issues-state.json' } });
  });
  it('carry dispatch: the tasks, the radius and any level; nothing of it without tasks', () => {
    const on = exportParamsOf(choices(), context({ dispatch: '1, 2', dispatchRadius: 20, dispatchLevels: 'all', splitBy: 'task' }), 'html').params;
    expect(on).toMatchObject({ dispatch: '1, 2', dispatchRadius: 20, dispatchLevels: 'all', splitBy: 'task' });
    const same = exportParamsOf(choices(), context({ dispatch: '1', dispatchRadius: 15, dispatchLevels: 'same' }), 'svg').params;
    expect(same['dispatchLevels']).toBeUndefined();
    const off = exportParamsOf(choices(), context({ dispatch: '', dispatchRadius: 20, dispatchLevels: 'all' }), 'html').params;
    for (const k of ['dispatch', 'dispatchRadius', 'dispatchLevels']) expect(off[k]).toBeUndefined();
  });
  it('are accepted by the operator schema and the job fields (no key the operator does not know)', async () => {
    const ops = readFileSync(new URL('../src/issues/ops.ts', import.meta.url).pathname, 'utf8');
    const block = ops.slice(ops.indexOf("id: 'issues.overhead'"), ops.indexOf("id: 'issues.overheadBatch'"));
    const { params } = exportParamsOf(choices({ rect: [0, 0, 1, 1], props: ['A.B'], gps: true, photos: true, progress: true, shots: true }), context({ captions: ['id'], where: 'x', splitBy: 'level', since: 'a.json' }), 'html');
    for (const k of Object.keys(params)) expect(block, `schema has ${k}`).toContain(`        ${k}: {`);
  });
});

describe('the files of an export run', () => {
  it('are kept for the dialog and saved only when it says so; the zip is the main file of a split', () => {
    const files: WrittenFile[] = [];
    const saved: string[] = [];
    const io = captureIo(files, { save: (f) => saved.push(f.name) });
    void io.write('a.html', '<p>x</p>', 'text/html');
    void io.write('p.zip', new Uint8Array([1, 2]), 'application/zip');
    expect(files.map((f) => f.name)).toEqual(['a.html', 'p.zip']);
    expect(saved).toEqual(['a.html', 'p.zip']);
    expect(mainFile(files)).toEqual({ name: 'a.html', text: '<p>x</p>' });
    expect(mainFile([files[1]!])).toEqual({ name: 'p.zip', text: '' });
    const quiet: WrittenFile[] = [];
    void captureIo(quiet, {}).write('b.svg', '<svg/>');
    expect(quiet).toHaveLength(1);
  });
  it('give the operator the earlier export the dialog was handed, and refuse a read when it has none', async () => {
    const bytes = new TextEncoder().encode('{}');
    expect(await captureIo([], { since: { name: 's.json', bytes } }).read({ $file: 's.json' })).toEqual({ name: 's.json', bytes });
    await expect(captureIo([], {}).read({ $file: 'x' })).rejects.toThrow(/No earlier export/);
  });
});

// ---- the operator, with the viewer's context, writing through the dialog's port
const TOPICS = [pinTopic(1, 5, 5), pinTopic(2, 30, 20), pinTopic(3, 38, 10, 'Closed')];
const src = (): OverheadSource => {
  const sc = sceneOf();
  const topics = TOPICS;
  return { modelName: 'Haus.ifc', scene: sc, partition: null, box: null, issues: () => plainIssueSet(topics, sc), isPrivate: () => false, people: false, numberOf: (t) => t.pinNumber ?? 0 };
};
const viewerCtx = (s: OverheadSource, io: ReturnType<typeof captureIo>) => ({
  host: 'viewer', via: 'ui', model: { scene: s.scene, files: [{ name: 'Haus.ifc' }] }, issues: null, io, signal: new AbortController().signal, progress: () => undefined,
  viewer: { app: {}, say: () => undefined }, services: new Map([['field', { overhead: { source: () => s } }]]),
}) as never;

describe('the dialog export, run by the operator', () => {
  it('writes one page for one file, and a zip with the index and issues-state.json for a split', async () => {
    const s = src();
    const one: WrittenFile[] = [];
    const r1 = await issuesOverhead.execute(viewerCtx(s, captureIo(one, {})), exportParamsOf(choices(), context({ render: false }), 'html').params as never);
    expect(r1.ok ? '' : JSON.stringify(r1)).toBe('');
    expect(one.map((f) => f.name)).toEqual(['Haus-issues-model.html']);
    expect(mainFile(one)!.text).toContain('id="xray-issues"');
    // the page honours the choices: no panel with panel=none
    const none: WrittenFile[] = [];
    await issuesOverhead.execute(viewerCtx(s, captureIo(none, {})), exportParamsOf(choices({ panel: 'none', grid: false }), context({ render: false }), 'html').params as never);
    expect(mainFile(none)!.text).not.toContain('id="xo-pp"');
    const many: WrittenFile[] = [];
    const r2 = await issuesOverhead.execute(viewerCtx(s, captureIo(many, {})), exportParamsOf(choices(), context({ render: false, splitBy: 'status' }), 'html').params as never);
    expect(r2.ok).toBe(true);
    expect(many).toHaveLength(1);
    const names = readZip(many[0]!.data as Uint8Array).map((e) => e.name);
    expect(names).toContain('index.html');
    expect(names).toContain('issues-state.json');
    expect(names.filter((n) => n.endsWith('.html')).length).toBeGreaterThan(2);
  });
  it('marks what is new since the earlier export the dialog was handed, and keeps the new baseline in the zip', async () => {
    const s = src();
    // the earlier export: a split run's issues-state.json
    const first: WrittenFile[] = [];
    await issuesOverhead.execute(viewerCtx(s, captureIo(first, {})), exportParamsOf(choices(), context({ render: false, splitBy: 'status' }), 'html').params as never);
    const state = readZip(first[0]!.data as Uint8Array).find((e) => e.name === 'issues-state.json')!;
    // one issue more now
    const sc = s.scene;
    const topics = [...TOPICS, pinTopic(4, 12, 12)];
    const s2: OverheadSource = { ...s, issues: () => plainIssueSet(topics, sc) };
    const out: WrittenFile[] = [];
    const r = await issuesOverhead.execute(viewerCtx(s2, captureIo(out, { since: { name: 'issues-state.json', bytes: await state.read() } })), exportParamsOf(choices(), context({ render: false, since: 'issues-state.json' }), 'html').params as never);
    expect(r.ok ? '' : JSON.stringify(r)).toBe('');
    const page = mainFile(out)!.text;
    expect(page).toMatch(/id="xo-newonly"/);
    expect(r.ok && JSON.stringify(r.value)).toContain('"new":1');
    // without the file: no marks
    const plain: WrittenFile[] = [];
    await issuesOverhead.execute(viewerCtx(s2, captureIo(plain, {})), exportParamsOf(choices(), context({ render: false }), 'html').params as never);
    expect(mainFile(plain)!.text).not.toMatch(/id="xo-newonly"/);
  });
  it('makes a dispatch sheet, and one sheet per task with split by task', async () => {
    const s = src();
    const one: WrittenFile[] = [];
    const r = await issuesOverhead.execute(viewerCtx(s, captureIo(one, {})), exportParamsOf(choices(), context({ render: false, dispatch: '1', dispatchRadius: 1000, dispatchLevels: 'all' }), 'html').params as never);
    expect(r.ok ? '' : JSON.stringify(r)).toBe('');
    const block = JSON.parse(/id="xray-issues"[^>]*>([\s\S]*?)<\/script>/.exec(mainFile(one)!.text)![1]!);
    expect(block.issues.filter((i: { role?: string }) => i.role === 'task').map((i: { n: number }) => i.n)).toEqual([1]);
    const split: WrittenFile[] = [];
    const r2 = await issuesOverhead.execute(viewerCtx(s, captureIo(split, {})), exportParamsOf(choices(), context({ render: false, dispatch: '1, 2', dispatchRadius: 1000, dispatchLevels: 'all', splitBy: 'task' }), 'html').params as never);
    expect(r2.ok ? '' : JSON.stringify(r2)).toBe('');
    const names = readZip(split[0]!.data as Uint8Array).map((e) => e.name);
    expect(names.filter((n) => /-task-\d+-/.test(n))).toHaveLength(2);
    const bad: WrittenFile[] = [];
    const r3 = await issuesOverhead.execute(viewerCtx(s, captureIo(bad, {})), exportParamsOf(choices(), context({ render: false, dispatch: "Status = 'No such status'" }), 'html').params as never);
    expect(r3.ok).toBe(false);
  });
  it('hands the pictures the dialog asks for to the renderer of the viewer: the camera, every issue, the overview', async () => {
    const s = src();
    const jobs: Array<Record<string, unknown>> = [];
    const render = { async pack(job: Record<string, unknown>) { jobs.push(job); return { shots: {}, pictures: {}, shotPngs: {}, report: { areaBytes: 1, shotBytes: 2, shots: 3 } }; }, screenshot: async () => new Uint8Array(), thumbnail: async () => '' };
    const out: WrittenFile[] = [];
    const ctx = { ...(viewerCtx(s, captureIo(out, {})) as object), render } as never;
    const { params } = exportParamsOf(choices({ area: true, areaCam: 'current', shots: true }), context(), 'html');
    const r = await issuesOverhead.execute(ctx, params as never);
    expect(r.ok).toBe(true);
    expect(jobs).toHaveLength(1);
    expect(jobs[0]).toMatchObject({ area: true, shots: true, shotLimit: 500, areaCamera: 'current', lookCurrent: true });
    expect(r.ok && (r.value as Record<string, unknown>)['rendered']).toEqual({ areaBytes: 1, shotBytes: 2, shots: 3 });
    // the camera is the viewer's: the command line refuses it
    const cli = await issuesOverhead.execute({ ...(ctx as object), host: 'cli' } as never, params as never);
    expect(cli).toMatchObject({ ok: false, error: { message: expect.stringMatching(/areaCamera/) } });
  });
  it('refuses a since the dialog has no file for, with the operator\'s own words', async () => {
    const s = src();
    const r = await issuesOverhead.execute(viewerCtx(s, captureIo([], {})), { format: 'html', since: { $file: 'x.json' } } as never);
    expect(r).toMatchObject({ ok: false, error: { code: 'bad_params', message: expect.stringMatching(/No earlier export/) } });
  });
});

describe('the dialog builds no page of its own for an export', () => {
  const ui = readFileSync(new URL('../src/issues/overheadUi.ts', import.meta.url).pathname, 'utf8');
  it('exportFile calls the host\'s runExport (the operator) and nothing else builds the file', () => {
    const body = ui.slice(ui.indexOf('async exportFile('), ui.indexOf('dock(rect) {'));
    expect(body).toContain('host.runExport(');
    expect(body).not.toMatch(/buildOverheadHtml|buildOverheadSvg|attachPhotos|renderShots|downloadData/);
    // the two buttons run exportFile
    expect(ui).toMatch(/svgBtn\.addEventListener\('click', \(\) => \{ void api\.exportFile\('svg', true\)/);
    expect(ui).toMatch(/api\.exportFile\('html', true\)/);
  });
  it('the viewer\'s host runs issues.overhead for it', () => {
    const f = readFileSync(new URL('../src/plugins/fieldIssues.ts', import.meta.url).pathname, 'utf8');
    expect(f).toMatch(/runExport: async \(params, o = \{\}\) =>[\s\S]{0,900}runOp\(app, 'issues\.overhead'/);
  });
  it('has the dispatch inputs, and task in the split choices', () => {
    for (const f of ['overhead-dispatch', 'overhead-dispatch-radius', 'overhead-dispatch-all']) expect(ui).toContain(`'data-field': '${f}'`);
    expect(ui).toContain("'status', 'task']");
    expect(ui).toMatch(/since: sinceFile\?\.name \?\? null, \.\.\.subsetDispatch\(\) \}/);
  });
  it('has the file input for the earlier export, with a plain label', () => {
    expect(ui).toContain("'data-field': 'overhead-since'");
    expect(ui).toContain('Compare with an earlier export (issues-state.json)');
  });
});
