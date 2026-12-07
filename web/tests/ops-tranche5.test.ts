// The fifth tranche of operators (the plain viewer actions that moved onto the registry): manifests, safety classes, private parameters,
// the key actions that keep their id, label, group and keys, and each implementation against stubs of the features it reaches. The
// headless runs on FZK-Haus and Process-Plant are in ops-tranche5-cli.test.ts.
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { actionFromOp } from '../src/input/actions';
import { BUILTIN_OPS, registerBuiltinOps } from '../src/ops/builtin';
import { recordParams } from '../src/ops/record';
import { createRegistry } from '../src/ops/registry';
import { createServices } from '../src/ops/services';
import type { AnyOp, OpContext, OpOutcome, OpParams } from '../src/ops/types';
import { clashEngine, setClashEngine } from '../src/anim/script/ext/clash/engine';
import { registerPlan, clearPlans } from '../src/anim/fourd/plans';
import { fixtureZip } from './bcf-helpers';

const nav = vi.hoisted(() => ({
  zoomStep: vi.fn(), cycleSelection: vi.fn(), stepHistory: vi.fn(() => true), frameSelectionOrAll: vi.fn(() => 'selection'),
}));
vi.mock('../src/input/navigation', () => ({ ...nav, boxOfIds: vi.fn(), frameBox: vi.fn(), frameAllNow: vi.fn(), toggleProjection: vi.fn() }));
const regions = vi.hoisted(() => ({ cycleRegion: vi.fn(() => 'left') }));
vi.mock('../src/input/regions', () => regions);

/** [id, label, group, effect, needs, headless, keys] of the converted actions, as the palette showed them before. */
const BATCH: Array<[string, string, string, AnyOp['effect'], string[], boolean, string[]]> = [
  ['bcf.open', 'BCF: open file', 'BCF', 'write', [], true, []],
  ['classify.all', 'Classify: all elements', 'Tools', 'write', ['model'], true, []],
  ['classify.review', 'Classify: select elements that need review', 'Tools', 'view', ['model'], true, []],
  ['classify.stop', 'Classify: stop', 'Tools', 'view', ['viewer'], false, []],
  ['penetrations.analyse', 'Penetrations: analyse', 'Tools', 'view', ['viewer', 'model', 'geometry'], false, []],
  ['pointcloud.open', 'Point cloud: open file', 'Point cloud', 'view', ['viewer'], false, []],
  ['pointcloud.toggle', 'Point cloud: show / hide', 'Point cloud', 'view', ['viewer'], false, []],
  ['sheets.open', 'Sheets: open a PDF', 'Markup', 'write', ['viewer', 'model'], false, []],
  ['sheets.list', 'Views: show the sheet pages', 'Panels', 'view', ['viewer'], false, []],
  ['sheets.back', 'Sheets: back to the model', 'Markup', 'view', ['viewer'], false, []],
  ['views.play', 'Play saved views', 'Views', 'view', ['viewer'], false, []],
  ['view.frame', 'Frame selection (or all)', 'Views', 'view', ['viewer', 'model'], false, ['f']],
  ['nav.zoomIn', 'Zoom in', 'Navigation', 'view', ['viewer', 'model'], false, ['=', '+', 'code:NumpadAdd']],
  ['nav.zoomOut', 'Zoom out', 'Navigation', 'view', ['viewer', 'model'], false, ['-', 'code:NumpadSubtract']],
  ['nav.historyBack', 'Previous view', 'Navigation', 'view', ['viewer', 'model'], false, ['Alt+ArrowLeft']],
  ['nav.historyForward', 'Next view', 'Navigation', 'view', ['viewer', 'model'], false, ['Alt+ArrowRight']],
  ['nav.nextSelected', 'Next selected element', 'Navigation', 'view', ['viewer', 'model', 'selection'], false, ['Tab']],
  ['nav.prevSelected', 'Previous selected element', 'Navigation', 'view', ['viewer', 'model', 'selection'], false, ['Shift+Tab']],
  ['focus.nextRegion', 'Focus next region', 'Panels', 'view', ['viewer'], false, ['F6']],
  ['focus.prevRegion', 'Focus previous region', 'Panels', 'view', ['viewer'], false, ['Shift+F6']],
  ['revision.walk', 'Revision: review changes (walk)', 'Tools', 'write', ['viewer', 'model'], false, ['Shift+v']],
  ['flythrough.add', 'Add fly-through keyframe', 'Views', 'write', ['viewer', 'model'], false, []],
  ['hover.toggle', 'Toggle hover info', 'Modes', 'view', ['viewer'], false, ['i']],
];
/** The read operators of the script extensions: [id, label, group, needs, headless]. */
const READS: Array<[string, string, string, string[], boolean]> = [
  ['clash.list', 'Clashes: list the rows', 'Clashes', ['viewer', 'model', 'geometry'], false],
  ['plant.connected', 'Plant: connected elements', 'Plant', ['model'], true],
  ['fourd.stateAt', '4D: state of the elements on a date', '4D', ['model'], true],
];
const op = (id: string): AnyOp => BUILTIN_OPS.find((o) => o.id === id)!;

describe('manifests of the fifth tranche', () => {
  it('23 converted actions with the labels, groups, safety classes and needs of the table', () => {
    expect(BATCH).toHaveLength(23);
    for (const [id, label, group, effect, needs] of BATCH) {
      const o = op(id);
      expect(o, id).toBeDefined();
      expect([o.label, o.group, o.effect, o.needs], id).toEqual([label, group, effect, needs]);
      expect(o.params.type, id).toBe('object');
      expect(o.params.additionalProperties, id).toBe(false);
      expect(o.description, id).toBeTruthy();
    }
  });

  it('three read operators of the script extensions, all effect read', () => {
    for (const [id, label, group, needs, headless] of READS) {
      const o = op(id);
      expect([o.label, o.group, o.effect, o.needs, o.surfaces.includes('cli')], id).toEqual([label, group, 'read', needs, headless]);
      expect(o.ledger, id).toBe('never');
      expect(o.surfaces, id).toContain('script');
      expect(o.description, id).toBeTruthy();
    }
    expect(op('revision.diff')).toMatchObject({ effect: 'read', needs: ['model'] });
    expect(op('revision.diff').surfaces).toEqual(expect.arrayContaining(['cli', 'script']));
  });

  it('only the data operators are offered on the command line; the rest need the viewer', () => {
    for (const [id, , , , needs, headless] of BATCH) {
      expect(op(id).surfaces.includes('cli'), id).toBe(headless);
      expect(needs.includes('viewer'), id).toBe(!headless);
    }
  });

  it('everything that stores data is kept off the script surface; the focus steps are palette only', () => {
    for (const [id, , , effect] of BATCH) if (effect === 'write') expect(op(id).surfaces, id).not.toContain('script');
    expect(op('focus.nextRegion').surfaces).toEqual(['palette']);
    expect(op('focus.prevRegion').surfaces).toEqual(['palette']);
  });

  it('toggles take on, off or toggle; the zoom takes steps; the plan and the clash list are typed', () => {
    for (const id of ['pointcloud.toggle', 'hover.toggle', 'views.play']) expect(op(id).params.properties!['state'], id).toMatchObject({ type: 'string', enum: ['on', 'off', 'toggle'], default: 'toggle' });
    for (const id of ['nav.zoomIn', 'nav.zoomOut']) expect(op(id).params.properties!['steps'], id).toMatchObject({ type: 'integer', minimum: 1, maximum: 20, default: 1 });
    expect(op('bcf.open').params.properties!['file']).toMatchObject({ type: 'object', format: 'file' });
    expect(op('plant.connected').params.required).toEqual(['of']);
    expect(op('plant.connected').params.properties!['direction']!.enum).toEqual(['any', 'downstream', 'upstream']);
    expect(op('fourd.stateAt').params.required).toEqual(['date']);
    expect(op('clash.list').params.properties!['checks']!.items!.enum).toEqual(['penetration', 'clearance']);
  });

  it('user-typed names never reach the ledger: they are private; files reach it as a hash and a size', () => {
    expect(op('flythrough.add').params.properties!['name']!['x-private']).toBe(true);
    expect(op('fourd.stateAt').params.properties!['planName']!['x-private']).toBe(true);
    expect(recordParams(op('flythrough.add').params, { name: 'Maria Schmidt office' })).toEqual({});
    expect(JSON.stringify(recordParams(op('fourd.stateAt').params, { date: '2027-03-01', planName: 'Tower for Jan' }))).not.toMatch(/Jan/);
    const f = recordParams(op('bcf.open').params, { file: { $file: '/home/me/issues.bcfzip' }, merge: true }, () => ({ sha256: 'ab', bytes: 9 }));
    expect(f).toEqual({ file: { sha256: 'ab', bytes: 9 }, merge: true });
    expect(JSON.stringify(recordParams(op('sheets.open').params, { file: { $file: '/home/me/plans.pdf' } }, () => ({ sha256: 'cd', bytes: 3 })))).not.toMatch(/home/);
  });

  it('no parameter holds a token, a picture or a person', () => {
    const bad = /key|token|secret|password|credential|snapshot|image|picture|author|reviewer|person/i;
    for (const id of [...BATCH.map((b) => b[0]), ...READS.map((r) => r[0])]) for (const k of Object.keys(op(id).params.properties ?? {})) expect(bad.test(k), `${id}.${k}`).toBe(false);
  });

  it('what stores data is recorded, view and read operators are not; classify.all keeps its own event', () => {
    for (const [id, , , effect] of BATCH) if (effect === 'view') expect(op(id).ledger, id).toBe('never');
    for (const id of ['bcf.open', 'sheets.open', 'revision.walk', 'flythrough.add']) expect(op(id).ledger, id).toBe('run');
    expect(op('classify.all').ledger).toBe('domain');
  });

  it('the registry takes all of them', () => {
    const reg = createRegistry();
    registerBuiltinOps(reg);
    for (const [id] of [...BATCH, ...READS]) expect(reg.get(id), id).toBeDefined();
  });
});

const text = (f: string): string => readFileSync(join(__dirname, '..', 'src', f), 'utf8');

describe('key actions made from the operators', () => {
  it('keep id, label, group and default keys; the zoom keys keep repeating', () => {
    for (const [id, , , , , , keys] of BATCH) {
      const o = op(id);
      const a = actionFromOp({ op: id, keys, ...(id.startsWith('nav.zoom') ? { repeat: true } : {}) }, { describe: (x) => op(x), poll: () => null, run: () => undefined });
      expect([a.id, a.label, a.group, a.keys], id).toEqual([id, o.label, o.group, keys]);
      expect(a.hold, id).toBeUndefined();
      expect(a.repeat, id).toBe(id.startsWith('nav.zoom') ? true : undefined);
    }
  });
  it('the plugins bind them with bindOp; the plain registerAction of each is gone', () => {
    const where: Record<string, string> = {
      'bcf.open': 'plugins/bcf.ts', 'classify.all': 'plugins/classify.ts', 'classify.review': 'plugins/classify.ts', 'classify.stop': 'plugins/classify.ts', 'penetrations.analyse': 'plugins/penetrations.ts',
      'pointcloud.open': 'plugins/pointcloud.ts', 'pointcloud.toggle': 'plugins/pointcloud.ts', 'sheets.open': 'plugins/sheets.ts', 'sheets.list': 'plugins/sheets.ts', 'sheets.back': 'plugins/sheets.ts',
      'views.play': 'plugins/views.ts', 'view.frame': 'input/navigation.ts', 'nav.zoomIn': 'input/navigation.ts', 'nav.zoomOut': 'input/navigation.ts', 'nav.historyBack': 'input/navigation.ts',
      'nav.historyForward': 'input/navigation.ts', 'nav.nextSelected': 'input/navigation.ts', 'nav.prevSelected': 'input/navigation.ts', 'focus.nextRegion': 'plugins/keymap.ts', 'focus.prevRegion': 'plugins/keymap.ts',
      'revision.walk': 'plugins/revision.ts', 'flythrough.add': 'plugins/flythrough.ts', 'hover.toggle': 'plugins/hoverInfo.ts',
    };
    for (const [id, file] of Object.entries(where)) {
      const t = text(file);
      expect(t.includes(`bindOp({ op: '${id}'`), id).toBe(true);
      expect(new RegExp(`registerAction\\(\\{\\s*id: '${id.replace(/\./g, '\\.')}'`).test(t), id).toBe(false);
    }
    // the first binding of the frame key (app.ts) is the operator too, until the navigation plugin binds it with its switch
    expect(text('app.ts')).toContain("bindOp({ op: 'view.frame', keys: ['f'] })");
    expect(text('input/navigation.ts')).toContain("bindOp({ op: 'nav.zoomIn', keys: ['=', '+', 'code:NumpadAdd'], repeat: true }");
  });
  it('hold keys stay plain actions', () => {
    const t = text('input/navigation.ts');
    for (const id of ['nav.orbitLeft', 'nav.panLeft', 'nav.left', 'nav.forward']) expect(t).toContain(`holdAction('${id}'`);
  });
});

// ---------------------------------------------------------------- implementations against stubs

type Fake = { [k: string]: unknown };
function viewerCtx(app: Fake = {}, over: Partial<OpContext> = {}): OpContext & { written: Array<{ name: string; data: unknown }> } {
  const written: Array<{ name: string; data: unknown }> = [];
  let sel: string[] = [];
  const ctx = {
    host: 'viewer', via: 'palette', model: { modelSetId: 'm', scene: { elements: [], storeys: [], byGlobalId: new Map() } as never, files: [], query: () => [] },
    selection: { get: () => sel, set: (g: readonly string[]) => { sel = [...g]; } }, issues: null, partitions: null, services: createServices(),
    io: { read: async () => ({ name: 'x', bytes: new Uint8Array() }), write: async (name: string, data: unknown) => { written.push({ name, data }); } },
    viewer: { app: { loaded: {}, geometry: {}, canvas: { id: 'canvas' }, ...app }, say: () => undefined }, signal: new AbortController().signal, progress: () => undefined, ...over,
  } as unknown as OpContext & { written: typeof written };
  ctx.written = written;
  return ctx;
}
const reg = createRegistry();
registerBuiltinOps(reg);
const run = (id: string, params: OpParams, ctx: OpContext): Promise<OpOutcome> => reg.run(id, params, ctx);
const win = (o: Fake): void => { vi.stubGlobal('window', o); };
afterEach(() => { vi.unstubAllGlobals(); vi.clearAllMocks(); clearPlans(); });

describe('camera steps and focus regions', () => {
  it('zoom runs the step once or `steps` times, in the right direction', async () => {
    const ctx = viewerCtx();
    expect(await run('nav.zoomIn', {}, ctx)).toMatchObject({ ok: true, facts: { steps: 1 } });
    expect(nav.zoomStep).toHaveBeenLastCalledWith(ctx.viewer!.app, 1);
    expect(await run('nav.zoomOut', { steps: 3 }, ctx)).toMatchObject({ ok: true, facts: { steps: 3 } });
    expect(nav.zoomStep.mock.calls.filter((c) => c[1] === -1)).toHaveLength(3);
    expect(await run('nav.zoomIn', { steps: 0 }, ctx)).toMatchObject({ ok: false, error: { code: 'bad_params' } });
    expect(await run('nav.zoomIn', { steps: 21 }, ctx)).toMatchObject({ ok: false, error: { code: 'bad_params' } });
  });
  it('the view history steps back and forward and say whether a pose was there', async () => {
    const ctx = viewerCtx();
    expect(await run('nav.historyBack', {}, ctx)).toMatchObject({ ok: true, facts: { moved: true } });
    expect(nav.stepHistory).toHaveBeenLastCalledWith(ctx.viewer!.app, -1);
    nav.stepHistory.mockReturnValueOnce(false);
    expect(await run('nav.historyForward', {}, ctx)).toMatchObject({ ok: true, facts: { moved: false } });
    expect(nav.stepHistory).toHaveBeenLastCalledWith(ctx.viewer!.app, 1);
  });
  it('next and previous selected element need a selection', async () => {
    const ctx = viewerCtx();
    expect(await run('nav.nextSelected', {}, ctx)).toMatchObject({ ok: false, error: { code: 'poll_refused' } });
    ctx.selection.set(['a']);
    expect((await run('nav.nextSelected', {}, ctx)).ok).toBe(true);
    expect(nav.cycleSelection).toHaveBeenLastCalledWith(ctx.viewer!.app, 1);
    await run('nav.prevSelected', {}, ctx);
    expect(nav.cycleSelection).toHaveBeenLastCalledWith(ctx.viewer!.app, -1);
  });
  it('view.frame says what it framed; without a model it is refused', async () => {
    expect(await run('view.frame', {}, viewerCtx())).toMatchObject({ ok: true, facts: { framed: 'selection' } });
    expect(await run('view.frame', {}, viewerCtx({}, { model: null }))).toMatchObject({ ok: false, error: { code: 'no_model' } });
  });
  it('focus.nextRegion and focus.prevRegion move the focus of the canvas region', async () => {
    const ctx = viewerCtx();
    expect(await run('focus.nextRegion', {}, ctx)).toMatchObject({ ok: true, facts: { region: 'left' } });
    expect(regions.cycleRegion).toHaveBeenLastCalledWith({ id: 'canvas' }, 1);
    await run('focus.prevRegion', {}, ctx);
    expect(regions.cycleRegion).toHaveBeenLastCalledWith({ id: 'canvas' }, -1);
  });
  it('they are refused headless before any code loads', async () => {
    const cli = viewerCtx({}, { host: 'cli', viewer: null });
    for (const id of ['nav.zoomIn', 'nav.historyBack', 'view.frame', 'focus.nextRegion']) expect(await run(id, {}, cli), id).toMatchObject({ ok: false, error: { code: 'needs_viewer' } });
  });
});

describe('bcf.open', () => {
  it('in the viewer without a file it opens the drawer and the picker; with a file it loads the topics, replacing or merging', async () => {
    const bcf = { pick: vi.fn(), load: vi.fn(async () => ({})) };
    const issues = { open: vi.fn() };
    const ctx = viewerCtx();
    expect(await run('bcf.open', {}, ctx)).toMatchObject({ ok: false, error: { code: 'poll_refused' } });
    ctx.services.provide('bcf', bcf as never);
    ctx.services.provide('issues', issues as never);
    expect(await run('bcf.open', {}, ctx)).toMatchObject({ ok: true, facts: { dialog: true } });
    expect(issues.open).toHaveBeenCalledWith('issues');
    expect(bcf.pick).toHaveBeenCalledTimes(1);
    const bytes = await fixtureZip('bcf21');
    const withFile = viewerCtx({}, { io: { read: async () => ({ name: 'issues.bcfzip', bytes }), write: async () => undefined } });
    withFile.services.provide('bcf', bcf as never);
    withFile.services.provide('issues', issues as never);
    const r = await run('bcf.open', { file: { $file: 'issues.bcfzip' }, merge: true }, withFile);
    expect(r).toMatchObject({ ok: true, facts: { stored: true, merged: true } });
    expect((r as unknown as { facts: { topics: number } }).facts.topics).toBeGreaterThan(0);
    expect(bcf.load).toHaveBeenLastCalledWith(bytes, { merge: true });
    await run('bcf.open', { file: { $file: 'issues.bcfzip' } }, withFile);
    expect(bcf.load).toHaveBeenLastCalledWith(bytes, { merge: false });
  });
  it('a file that is not a BCF file, or not a zip, is refused with the reason', async () => {
    const mk = (name: string, bytes: Uint8Array): OpContext => viewerCtx({}, { host: 'cli', viewer: null, io: { read: async () => ({ name, bytes }), write: async () => undefined } });
    expect(await run('bcf.open', { file: { $file: 'a.csv' } }, mk('a.csv', new Uint8Array([1])))).toMatchObject({ ok: false, error: { code: 'bad_params', message: expect.stringContaining('not a BCF file') } });
    expect(await run('bcf.open', { file: { $file: 'a.bcfzip' } }, mk('a.bcfzip', new Uint8Array([1, 2, 3])))).toMatchObject({ ok: false, error: { message: expect.stringContaining('Could not read a.bcfzip') } });
    expect(await run('bcf.open', {}, mk('a.bcf', new Uint8Array()))).toMatchObject({ ok: false, error: { code: 'bad_params', message: expect.stringContaining('--param file=') } });
  });
  it('headless it reads the topics and counts them; with a list of issues the topics join it (replace unless merge)', async () => {
    const bytes = await fixtureZip('bcf30');
    const topics: Array<{ guid: string }> = [{ guid: 'old' }];
    const issues = { topics: () => topics, adopt: (t: Array<{ guid: string }>) => { for (const x of t) { const i = topics.findIndex((y) => y.guid === x.guid); if (i >= 0) topics[i] = x; else topics.push(x); } }, remove: (g: string[]) => { const n = topics.length; topics.splice(0, topics.length, ...topics.filter((t) => !g.includes(t.guid))); return n - topics.length; } };
    const ctx = viewerCtx({}, { host: 'cli', viewer: null, issues: issues as never, io: { read: async () => ({ name: 'p.bcfzip', bytes }), write: async () => undefined } });
    const r = await run('bcf.open', { file: { $file: 'p.bcfzip' } }, ctx);
    expect(r).toMatchObject({ ok: true, value: { version: '3.0', stored: true, merged: false } });
    expect(topics.map((t) => t.guid)).not.toContain('old');
    const n = topics.length;
    expect(n).toBeGreaterThan(0);
    await run('bcf.open', { file: { $file: 'p.bcfzip' }, merge: true }, ctx);
    expect(topics.length).toBe(n);
  });
});

describe('classify, penetrations, point cloud', () => {
  it('classify.stop, classify.review use the classifier of the panel and say so when it is missing', async () => {
    win({});
    const ctx = viewerCtx();
    expect(await run('classify.stop', {}, ctx)).toMatchObject({ ok: false, error: { message: 'The classifier is not available.' } });
    const api = { abort: vi.fn(), selectNeedsReview: vi.fn(() => 3), colourByDiscipline: vi.fn() };
    win({ __xrayClassify: api });
    expect((await run('classify.stop', {}, ctx)).ok).toBe(true);
    expect(api.abort).toHaveBeenCalledTimes(1);
    expect(await run('classify.review', {}, ctx)).toMatchObject({ ok: true, facts: { selected: 3 }, summary: '3 elements need review and are selected' });
  });
  it('classify.all runs the classifier of the panel on all elements', async () => {
    const api = { classify: vi.fn(async () => [{ needsReview: true, discipline: { code: 'ARC' } }, { needsReview: false, discipline: { code: 'ARC' } }]) };
    win({ __xrayClassify: api });
    const r = await run('classify.all', {}, viewerCtx());
    expect(api.classify).toHaveBeenCalledWith('all');
    expect(r).toMatchObject({ ok: true, facts: { elements: 2, needsReview: 1 } });
  });
  it('penetrations.analyse runs the analysis with the settings of the panel unless given', async () => {
    win({});
    expect(await run('penetrations.analyse', {}, viewerCtx())).toMatchObject({ ok: false, error: { message: 'The penetrations tool is not available.' } });
    const analyse = vi.fn(() => ({ summary: { total: 4, opening: 3, none: 1, unknown: 0 }, ms: 12.4 }));
    win({ __xrayPenetrations: { analyse } });
    expect(await run('penetrations.analyse', {}, viewerCtx())).toMatchObject({ ok: true, value: { total: 4, opening: 3, none: 1, unknown: 0 } });
    expect(analyse).toHaveBeenLastCalledWith({});
    await run('penetrations.analyse', { scope: 'focus only', markers: false }, viewerCtx());
    expect(analyse).toHaveBeenLastCalledWith({ scope: 'focus only', markers: false });
    expect(await run('penetrations.analyse', {}, viewerCtx({ geometry: null }))).toMatchObject({ ok: false, error: { code: 'poll_refused' } });
  });
  it('pointcloud.open picks a file or loads the one given; pointcloud.toggle shows, hides or flips', async () => {
    const pc = { pick: vi.fn(), load: vi.fn(async () => ({ name: 'a.ply', format: 'ply', shownCount: 10, originalCount: 20 })), toggle: vi.fn((v?: boolean) => v ?? true) };
    win({ __xrayPointCloud: pc });
    expect(await run('pointcloud.open', {}, viewerCtx())).toMatchObject({ ok: true, facts: { dialog: true } });
    expect(pc.pick).toHaveBeenCalledTimes(1);
    const bytes = new Uint8Array([1, 2]);
    const ctx = viewerCtx({}, { io: { read: async () => ({ name: 'a.ply', bytes }), write: async () => undefined } });
    expect(await run('pointcloud.open', { file: { $file: 'a.ply' } }, ctx)).toMatchObject({ ok: true, facts: { points: 10, original: 20 } });
    expect(pc.load).toHaveBeenCalledWith(bytes, 'a.ply');
    expect(await run('pointcloud.toggle', {}, ctx)).toMatchObject({ ok: true, facts: { visible: true } });
    expect(pc.toggle).toHaveBeenLastCalledWith();
    expect(await run('pointcloud.toggle', { state: 'off' }, ctx)).toMatchObject({ facts: { visible: false } });
    expect(pc.toggle).toHaveBeenLastCalledWith(false);
    win({});
    expect(await run('pointcloud.toggle', {}, ctx)).toMatchObject({ ok: false, error: { message: 'The point cloud tool is not available.' } });
  });
});

describe('sheets, saved views, revision, fly-through, hover', () => {
  it('sheets.open opens the drawer on the sheets and the picker, or the PDF given; list and back', async () => {
    win({});
    expect(await run('sheets.open', {}, viewerCtx())).toMatchObject({ ok: false, error: { message: 'Sheets is not available.' } });
    const sh = { pick: vi.fn(), openFile: vi.fn(async () => ({ ok: true, pages: 3, existing: false })), close: vi.fn() };
    const issues = { open: vi.fn() };
    win({ __xraySheets: sh });
    const ctx = viewerCtx({}, { io: { read: async () => ({ name: 'plans.pdf', bytes: new Uint8Array([37, 80, 68, 70]) }), write: async () => undefined } });
    ctx.services.provide('issues', issues as never);
    expect(await run('sheets.open', {}, ctx)).toMatchObject({ ok: true, facts: { dialog: true } });
    expect(issues.open).toHaveBeenCalledWith('sheets');
    expect(sh.pick).toHaveBeenCalledTimes(1);
    expect(await run('sheets.open', { file: { $file: 'plans.pdf' } }, ctx)).toMatchObject({ ok: true, facts: { pages: 3, existing: false }, summary: 'plans.pdf: 3 pages' });
    sh.openFile.mockResolvedValueOnce({ ok: false, pages: 0, existing: false, error: 'x.pdf is not a PDF' } as never);
    expect(await run('sheets.open', { file: { $file: 'plans.pdf' } }, ctx)).toMatchObject({ ok: false, error: { message: 'x.pdf is not a PDF' } });
    issues.open.mockClear();
    expect((await run('sheets.list', {}, ctx)).ok).toBe(true);
    expect(issues.open).toHaveBeenCalledWith('sheets');
    expect((await run('sheets.back', {}, ctx)).ok).toBe(true);
    expect(sh.close).toHaveBeenCalledTimes(1);
  });
  it('views.play starts, stops or flips, and says whether it plays', async () => {
    const ctx = viewerCtx();
    expect(await run('views.play', {}, ctx)).toMatchObject({ ok: false, error: { message: 'Saved views is not available.' } });
    const v = { playing: false, play: vi.fn(() => { v.playing = true; }), stop: vi.fn(() => { v.playing = false; }) };
    ctx.services.provide('views', v as never);
    expect(await run('views.play', {}, ctx)).toMatchObject({ ok: true, facts: { playing: true } });
    expect(await run('views.play', {}, ctx)).toMatchObject({ facts: { playing: false } });
    await run('views.play', { state: 'on', dwellMs: 2000 }, ctx);
    expect(v.play).toHaveBeenLastCalledWith(2000);
    await run('views.play', { state: 'on' }, ctx);
    await run('views.play', { state: 'off' }, ctx);
    expect(v.playing).toBe(false);
    expect(await run('views.play', { dwellMs: 100 }, ctx)).toMatchObject({ ok: false, error: { code: 'bad_params' } });
  });
  it('revision.walk does what the key did, through the revision tool', async () => {
    win({});
    expect(await run('revision.walk', {}, viewerCtx())).toMatchObject({ ok: false, error: { message: 'The revision tool is not available.' } });
    const rev = { review: vi.fn(async () => undefined), state: () => ({ walking: true }) };
    win({ __xrayRevision: rev });
    expect(await run('revision.walk', {}, viewerCtx())).toMatchObject({ ok: true, facts: { walking: true } });
    expect(rev.review).toHaveBeenCalledTimes(1);
    rev.review.mockRejectedValueOnce(new Error('no store'));
    expect(await run('revision.walk', {}, viewerCtx())).toMatchObject({ ok: false, error: { message: 'no store' } });
  });
  it('flythrough.add adds the current view as a keyframe, with a name when given; its refusal is the message', async () => {
    const ctx = viewerCtx();
    expect(await run('flythrough.add', {}, ctx)).toMatchObject({ ok: false, error: { message: 'Fly-throughs is not available.' } });
    const kf: string[] = [];
    const f = { add: vi.fn((o: { name?: string }) => { if (kf.length >= 2) throw new Error('Too many keyframes'); kf.push(o.name ?? 'k'); return kf.length - 1; }), keyframes: () => kf };
    ctx.services.provide('flythrough', f as never);
    expect(await run('flythrough.add', {}, ctx)).toMatchObject({ ok: true, facts: { keyframe: 1, keyframes: 1 } });
    expect(await run('flythrough.add', { name: 'Atrium' }, ctx)).toMatchObject({ facts: { keyframe: 2, keyframes: 2 } });
    expect(f.add).toHaveBeenLastCalledWith({ name: 'Atrium' });
    expect(await run('flythrough.add', {}, ctx)).toMatchObject({ ok: false, error: { message: 'Too many keyframes' } });
  });
  it('hover.toggle flips or sets the hover card', async () => {
    const mod = await import('../src/plugins/hoverInfo');
    expect(mod.toggleHoverInfo(true)).toBeNull(); // not installed: nothing to toggle
    expect(await run('hover.toggle', {}, viewerCtx())).toMatchObject({ ok: false, error: { message: 'The hover card is not available.' } });
  });
});

describe('the read operators of the script extensions', () => {
  it('clash.list is refused without the viewer and, in the viewer, lists the rows from the engine', async () => {
    const cli = viewerCtx({}, { host: 'cli', viewer: null });
    expect(await run('clash.list', {}, cli)).toMatchObject({ ok: false, error: { code: 'needs_viewer' } });
    const ctx = viewerCtx();
    // no engine: the reason of the extension, in a plain sentence
    expect(await run('clash.list', {}, ctx)).toMatchObject({ ok: false, error: { code: 'poll_refused', message: expect.stringContaining('The clash checks run in the viewer') } });
    const saved = clashEngine();
    const un = setClashEngine({ penetrations: () => [], clearance: () => [] });
    try {
      expect(await run('clash.list', {}, ctx)).toMatchObject({ ok: true, value: { checks: ['penetration'], count: 0, rows: [], truncated: false } });
      expect(await run('clash.list', { checks: ['penetration', 'clearance'], limit: 5 }, ctx)).toMatchObject({ ok: true, value: { checks: ['penetration', 'clearance'] } });
      expect(await run('clash.list', { checks: ['nothing'] }, ctx)).toMatchObject({ ok: false, error: { code: 'bad_params' } });
      un();
      setClashEngine({ penetrations: () => null, clearance: () => null });
      expect(await run('clash.list', {}, ctx)).toMatchObject({ ok: false, error: { message: expect.stringContaining('Penetrations tool is not here') } });
    } finally { un(); setClashEngine(saved); }
  });
  it('fourd.stateAt: a bad date, no plan, several plans, and the counts of a plan by name', async () => {
    const ctx = viewerCtx({}, { model: { modelSetId: 'm', scene: { elements: [], storeys: [], byGlobalId: new Map([['a', 0], ['b', 1], ['c', 2]]) } as never, files: [], query: () => [] } });
    expect(await run('fourd.stateAt', { date: 'tomorrow' }, ctx)).toMatchObject({ ok: false, error: { code: 'bad_params' } });
    expect(await run('fourd.stateAt', { date: '2027-02-30' }, ctx)).toMatchObject({ ok: false, error: { code: 'bad_params' } });
    expect(await run('fourd.stateAt', { date: '2027-03-01' }, ctx)).toMatchObject({ ok: false, error: { code: 'poll_refused', message: expect.stringContaining('No 4D plan is loaded') } });
    const d = (s: string): number => Date.parse(`${s}T00:00:00Z`);
    const plan = {
      schema: 'xray-4d-plan/1', model: { identityKey: 'k', name: 'm' }, schedule: { project: 'Tower', sourceHash: 'x' }, style: { view: 'planned' }, window: { from: d('2027-01-01'), to: d('2027-12-31') },
      tasks: [{ code: 'T1', name: 'Walls', start: d('2027-02-01'), end: d('2027-04-01'), critical: false, milestone: false, elements: 2 }],
      elements: [
        { globalId: 'a', intervals: [{ from: d('2027-02-01'), to: d('2027-04-01'), state: 'active', task: 'T1' }, { from: d('2027-04-01'), to: d('2028-01-01'), state: 'complete', task: 'T1' }] },
        { globalId: 'b', intervals: [{ from: d('2027-05-01'), to: d('2028-01-01'), state: 'active', task: 'T1' }] },
        { globalId: 'z', intervals: [] },
      ],
      milestones: [], timeMap: [], progress: [],
    };
    registerPlan('Tower A', plan as never);
    const r = await run('fourd.stateAt', { date: '2027-03-01', state: 'active' }, ctx);
    expect(r).toMatchObject({ ok: true, value: { date: '2027-03-01', plan: 'Tower A', counts: { active: 1, future: 1 }, total: 2, notInModel: 1, state: 'active', count: 1, elements: ['a'] } });
    expect(await run('fourd.stateAt', { date: '2027-06-01' }, ctx)).toMatchObject({ value: { counts: { complete: 1, active: 1 } } });
    registerPlan('Tower B', plan as never);
    expect(await run('fourd.stateAt', { date: '2027-03-01' }, ctx)).toMatchObject({ ok: false, error: { message: expect.stringContaining('give planName') } });
    expect(await run('fourd.stateAt', { date: '2027-03-01', planName: 'Tower B' }, ctx)).toMatchObject({ ok: true, value: { plan: 'Tower B' } });
    expect(await run('fourd.stateAt', { date: '2027-03-01', planName: 'Nope' }, ctx)).toMatchObject({ ok: false, error: { message: expect.stringContaining('no 4D plan called "Nope"') } });
  });
  it('fourd.stateAt reads a plan file, and refuses one that is not a plan', async () => {
    const mk = (text: string): OpContext => viewerCtx({}, { host: 'cli', viewer: null, io: { read: async () => ({ name: 'build.4d.json', bytes: new TextEncoder().encode(text) }), write: async () => undefined } });
    expect(await run('fourd.stateAt', { date: '2027-03-01', plan: { $file: 'build.4d.json' } }, mk('nope'))).toMatchObject({ ok: false, error: { code: 'bad_params', message: expect.stringContaining('not JSON') } });
    expect(await run('fourd.stateAt', { date: '2027-03-01', plan: { $file: 'build.4d.json' } }, mk('{"a":1}'))).toMatchObject({ ok: false, error: { code: 'bad_params', message: expect.stringContaining('not a 4D plan') } });
  });
  it('plant.connected refuses a missing start, upstream without a source and a criteria text that does not parse', async () => {
    const ctx = viewerCtx({}, { model: { modelSetId: 'm', scene: { elements: [], storeys: [], byGlobalId: new Map(), relations: { systems: [] } } as never, files: [], query: () => { throw new Error('bad criteria'); } } });
    expect(await run('plant.connected', {}, ctx)).toMatchObject({ ok: false, error: { code: 'bad_params' } });
    expect(await run('plant.connected', { of: 'class ===' }, ctx)).toMatchObject({ ok: false, error: { code: 'bad_params', message: 'of: bad criteria' } });
    const ok = viewerCtx({}, { model: { modelSetId: 'm', scene: { elements: [], storeys: [], byGlobalId: new Map() } as never, files: [], query: () => [] } });
    expect(await run('plant.connected', { of: "class = 'IfcPump'", direction: 'downstream' }, ok)).toMatchObject({ ok: false, error: { code: 'bad_params', message: expect.stringContaining('flowFrom') } });
    expect(await run('plant.connected', { of: "class = 'IfcPump'", direction: 'sideways' }, ok)).toMatchObject({ ok: false, error: { code: 'bad_params' } });
  });
});

