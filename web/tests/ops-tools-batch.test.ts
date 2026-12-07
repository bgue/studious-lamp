// The third batch of operators (the viewer actions that moved onto the registry): manifests, safety classes, private parameters, the key
// actions that keep their id, label, group and keys, and each implementation against stubs of the features it reaches. Headless runs are in
// ops-tools-cli.test.ts.
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { actionFromOp } from '../src/input/actions';
import { BUILTIN_OPS, registerBuiltinOps } from '../src/ops/builtin';
import { recordParams } from '../src/ops/record';
import { createRegistry } from '../src/ops/registry';
import { createServices } from '../src/ops/services';
import type { AnyOp, OpContext, OpOutcome, OpParams } from '../src/ops/types';

/** [id, label, group, effect, needs, headless] of the converted actions, as the palette showed them before. */
const BATCH: Array<[string, string, string, AnyOp['effect'], string[], boolean]> = [
  ['cleanup.preview', 'Cleanup: preview matches', 'Cleanup', 'view', ['viewer', 'model'], false],
  ['cleanup.hide', 'Cleanup: hide matches', 'Cleanup', 'view', ['viewer', 'model'], false],
  ['cleanup.restore', 'Cleanup: restore hidden', 'Cleanup', 'view', ['viewer', 'model'], false],
  ['config.save', 'Configuration: save...', 'Settings', 'export', [], true],
  ['config.load', 'Configuration: load...', 'Settings', 'destructive', ['viewer'], false],
  ['config.restore', 'Configuration: restore the last loaded', 'Settings', 'destructive', ['viewer'], false],
  ['identity.export', 'Concrete: export for rebar mapping…', 'Tools', 'export', ['viewer', 'model'], false],
  ['identity.import', 'Concrete: import rebar mapping…', 'Tools', 'write', ['viewer', 'model'], false],
  ['markup.new', 'Drawings: draw on the current view', 'Markup', 'write', ['viewer', 'model'], false],
  ['markup.json', 'Drawings: export JSON of all views with drawings', 'Markup', 'export', ['viewer', 'model'], false],
  ['markup.pdf', 'Drawings: export PDF of all views with drawings', 'Markup', 'export', ['viewer', 'model'], false],
  ['revision.compare', 'Revision: compare with an earlier model…', 'Tools', 'write', ['model'], true],
  ['revision.report', 'Revision: export the report', 'Tools', 'export', ['model'], true],
  ['pointcloud.deviation', 'Point cloud: compute deviation', 'Point cloud', 'view', ['viewer', 'model', 'geometry'], false],
  ['pointcloud.refine', 'Point cloud: refine alignment (ICP)', 'Point cloud', 'view', ['viewer', 'model', 'geometry'], false],
  ['section.toggleBox', 'Section box: toggle', 'Modes', 'view', ['viewer'], false],
  ['section.togglePlane', 'Section plane: toggle', 'Modes', 'view', ['viewer'], false],
  ['clearance.toggle', 'Clearance: toggle colouring', 'Tools', 'view', ['viewer'], false],
  ['mode.peel', 'Partial peelback', 'Modes', 'view', ['viewer'], false],
  ['mode.behind', 'Behind-only view', 'Modes', 'view', ['viewer'], false],
  ['mode.peel.grow', 'Peelback: grow window', 'Modes', 'view', ['viewer'], false],
  ['mode.peel.shrink', 'Peelback: shrink window', 'Modes', 'view', ['viewer'], false],
  ['mode.behind.cycleTreatment', 'Behind-only: next front treatment', 'Modes', 'view', ['viewer'], false],
  ['xray.toggle', 'Toggle x-ray', 'Visibility', 'view', ['viewer'], false],
  ['imaging.cycle', 'Imaging: next style (standard, radiograph, MRI)', 'Modes', 'view', ['viewer'], false],
  ['nav.storeyUp', 'Storey up', 'Navigation', 'view', ['viewer'], false],
  ['nav.storeyDown', 'Storey down', 'Navigation', 'view', ['viewer'], false],
  ['classify.colour', 'Classify: colour by discipline', 'Tools', 'view', ['viewer', 'model'], false],
  ['classify.selection', 'Classify: selection', 'Tools', 'write', ['model'], true],
  ['classify.decisions.export', 'Classify: export decisions (.xrd.json)', 'Tools', 'export', ['viewer'], false],
];
const op = (id: string): AnyOp => BUILTIN_OPS.find((o) => o.id === id)!;

describe('manifests of the third batch', () => {
  it('30 operators with the labels, groups, safety classes and needs of the table', () => {
    expect(BATCH).toHaveLength(30);
    for (const [id, label, group, effect, needs] of BATCH) {
      const o = op(id);
      expect(o, id).toBeDefined();
      expect([o.label, o.group, o.effect, o.needs], id).toEqual([label, group, effect, needs]);
      expect(o.params.type, id).toBe('object');
      expect(o.params.additionalProperties, id).toBe(false);
      expect(o.description, id).toBeTruthy();
    }
  });

  it('only the data operators are offered on the command line; the rest need the viewer', () => {
    for (const [id, , , , needs, headless] of BATCH) {
      expect(op(id).surfaces.includes('cli'), id).toBe(headless);
      expect(needs.includes('viewer'), id).toBe(!headless && !['classify.selection'].includes(id));
    }
  });

  it('everything that stores or removes data is kept off the script surface; exports may have it', () => {
    for (const [id, , , effect] of BATCH) if (effect === 'write' || effect === 'destructive') expect(op(id).surfaces, id).not.toContain('script');
  });

  it('toggles take on, off or toggle; cycles and steps take their target', () => {
    for (const id of ['xray.toggle', 'section.toggleBox', 'section.togglePlane', 'clearance.toggle', 'mode.peel', 'mode.behind', 'classify.colour']) {
      expect(op(id).params.properties!['state'], id).toMatchObject({ type: 'string', enum: ['on', 'off', 'toggle'], default: 'toggle' });
    }
    expect(op('mode.behind.cycleTreatment').params.properties!['treatment']!.enum).toEqual(['cut', 'ghost', 'cut + cap']);
    expect(op('imaging.cycle').params.properties!['style']!.enum).toEqual(['standard', 'radiograph', 'mri']);
    expect(op('mode.peel.grow').params.properties!['factor']).toMatchObject({ default: 1.25, minimum: 1.01 });
    expect(op('mode.peel.shrink').params.properties!['factor']).toMatchObject({ default: 0.8, maximum: 0.99 });
  });

  it('user-typed names never reach the ledger: they are private', () => {
    expect(op('markup.new').params.properties!['title']!['x-private']).toBe(true);
    expect(op('config.save').params.properties!['name']!['x-private']).toBe(true);
    expect(op('config.save').params.properties!['description']!['x-private']).toBe(true);
    const r = recordParams(op('config.save').params, { name: 'Maria Schmidt office', description: 'for Maria', format: 'json' });
    expect(r).toEqual({ format: 'json' });
    expect(JSON.stringify(recordParams(op('markup.new').params, { title: 'Walk with Jan' }))).not.toMatch(/Jan/);
    // files reach the ledger as a hash and a size, never as a path
    const f = recordParams(op('revision.compare').params, { earlier: { $file: '/home/me/old.ifc' } }, () => ({ sha256: 'ab', bytes: 9 }));
    expect(f).toEqual({ earlier: { sha256: 'ab', bytes: 9 } });
  });

  it('no parameter holds a token, a picture or a person', () => {
    const bad = /key|token|secret|password|credential|snapshot|image|picture|author|reviewer|person/i;
    for (const [id] of BATCH) for (const k of Object.keys(op(id).params.properties ?? {})) expect(bad.test(k), `${id}.${k}`).toBe(false);
  });

  it('only operators that change data are recorded: write and destructive run, the cleanup ones keep their own event', () => {
    for (const [id, , , effect] of BATCH) {
      if (effect === 'view' || effect === 'read') expect(op(id).ledger, id).not.toBe('run');
    }
    for (const id of ['config.load', 'config.restore', 'identity.import', 'markup.new', 'revision.compare']) expect(op(id).ledger, id).toBe('run');
    for (const id of ['cleanup.hide', 'cleanup.restore', 'classify.selection']) expect(op(id).ledger, id).toBe('domain');
  });

  it('the registry takes all of them', () => {
    const reg = createRegistry();
    registerBuiltinOps(reg);
    for (const [id] of BATCH) expect(reg.get(id), id).toBeDefined();
  });
});

const text = (f: string): string => readFileSync(join(__dirname, '..', 'src', f), 'utf8');

describe('key actions made from the operators', () => {
  const KEYS: Array<[string, string[]]> = [['xray.toggle', ['x']], ['section.toggleBox', ['c']], ['section.togglePlane', ['Alt+c']], ['mode.behind', ['b']], ['mode.behind.cycleTreatment', ['Shift+b']],
    ['mode.peel', ['p']], ['mode.peel.grow', ['Alt+=']], ['mode.peel.shrink', ['Alt+-']], ['imaging.cycle', ['m']], ['nav.storeyUp', ['PageUp']], ['nav.storeyDown', ['PageDown']]];
  it('keep id, label, group and default keys', () => {
    for (const [id, keys] of KEYS) {
      const o = op(id);
      const a = actionFromOp({ op: id, keys }, { describe: (x) => op(x), poll: () => null, run: () => undefined });
      expect([a.id, a.label, a.group, a.keys], id).toEqual([id, o.label, o.group, keys]);
      expect(a.hold, id).toBeUndefined();
    }
    // keyless ones appear in the palette only
    for (const id of ['cleanup.preview', 'config.save', 'revision.compare', 'markup.pdf', 'identity.import']) expect(actionFromOp({ op: id, keys: [] }, { describe: (x) => op(x), poll: () => null, run: () => undefined }).keys).toEqual([]);
  });
  it('the plugins bind them with bindOp; the plain registerAction of each is gone', async () => {
    const where: Record<string, string> = { 'xray.toggle': 'app.ts', 'section.toggleBox': 'plugins/section.ts', 'section.togglePlane': 'plugins/section.ts', 'clearance.toggle': 'plugins/measure.ts', 'mode.peel': 'plugins/viewModes.ts', 'mode.behind': 'plugins/viewModes.ts',
      'mode.peel.grow': 'plugins/viewModes.ts', 'mode.peel.shrink': 'plugins/viewModes.ts', 'mode.behind.cycleTreatment': 'plugins/viewModes.ts', 'imaging.cycle': 'plugins/imaging.ts', 'nav.storeyUp': 'input/navigation.ts', 'nav.storeyDown': 'input/navigation.ts',
      'cleanup.preview': 'plugins/cleanup.ts', 'cleanup.hide': 'plugins/cleanup.ts', 'cleanup.restore': 'plugins/cleanup.ts', 'config.save': 'plugins/configuration.ts', 'config.load': 'plugins/configuration.ts', 'config.restore': 'plugins/configuration.ts',
      'identity.export': 'plugins/identity.ts', 'identity.import': 'plugins/identity.ts', 'markup.new': 'plugins/markup.ts', 'markup.json': 'plugins/markup.ts', 'markup.pdf': 'plugins/markup.ts', 'revision.compare': 'plugins/revision.ts', 'revision.report': 'plugins/revision.ts',
      'pointcloud.deviation': 'plugins/pointcloud.ts', 'pointcloud.refine': 'plugins/pointcloud.ts', 'classify.colour': 'plugins/classify.ts', 'classify.selection': 'plugins/classify.ts', 'classify.decisions.export': 'plugins/classify.ts' };
    for (const [id, file] of Object.entries(where)) {
      const t = text(file);
      expect(t.includes(`bindOp({ op: '${id}'`), id).toBe(true);
      expect(t.includes(`registerAction({ id: '${id}'`) || new RegExp(`registerAction\\(\\{\\s*id: '${id.replace(/\./g, '\\.')}'`).test(t), id).toBe(false);
    }
  });
  it('the storey keys: up does not repeat on hold, down keeps its default', () => {
    expect(text('input/navigation.ts')).toContain("bindOp({ op: 'nav.storeyUp', keys: ['PageUp'], repeat: false }");
    expect(text('input/navigation.ts')).toContain("bindOp({ op: 'nav.storeyDown', keys: ['PageDown'] }");
  });
});


// ---------------------------------------------------------------- implementations against stubs

type Fake = { [k: string]: unknown };
function viewerCtx(app: Fake = {}, over: Partial<OpContext> = {}): OpContext & { written: Array<{ name: string; data: unknown; mime?: string }> } {
  const written: Array<{ name: string; data: unknown; mime?: string }> = [];
  let sel: string[] = [];
  const ctx = {
    host: 'viewer', via: 'palette', model: { modelSetId: 'm', scene: { elements: [], storeys: [], byGlobalId: new Map() } as never, files: [], query: () => [] },
    selection: { get: () => sel, set: (g: readonly string[]) => { sel = [...g]; } }, issues: null, partitions: null, services: createServices(),
    io: { read: async () => ({ name: 'in.csv', bytes: new TextEncoder().encode('Uid,DetailRef,ExportId\n') }), write: async (name: string, data: unknown, mime?: string) => { written.push({ name, data, ...(mime ? { mime } : {}) }); } },
    viewer: { app: { loaded: {}, geometry: {}, settings: { xray: false }, modelName: 'plant', ...app }, say: () => undefined }, signal: new AbortController().signal, progress: () => undefined, ...over,
  } as unknown as OpContext & { written: typeof written };
  ctx.written = written;
  return ctx;
}
const reg = createRegistry();
registerBuiltinOps(reg);
const run = (id: string, params: OpParams, ctx: OpContext): Promise<OpOutcome> => reg.run(id, params, ctx);
const win = (o: Fake): void => { vi.stubGlobal('window', o); };
afterEach(() => { vi.unstubAllGlobals(); });

describe('toggles and cycles', () => {
  it('xray.toggle: toggle, on, off; the app is told', async () => {
    const setXray = vi.fn();
    const app = { settings: { xray: false }, setXray };
    expect(await run('xray.toggle', {}, viewerCtx(app))).toMatchObject({ ok: true, facts: { on: true } });
    expect(setXray).toHaveBeenLastCalledWith(true);
    app.settings.xray = true;
    await run('xray.toggle', {}, viewerCtx(app));
    expect(setXray).toHaveBeenLastCalledWith(false);
    await run('xray.toggle', { state: 'on' }, viewerCtx(app));
    expect(setXray).toHaveBeenLastCalledWith(true);
    expect(await run('xray.toggle', { state: 'maybe' }, viewerCtx(app))).toMatchObject({ ok: false, error: { code: 'bad_params' } });
  });

  it('section.toggleBox and section.togglePlane use the section service; without it they say so', async () => {
    const ctx = viewerCtx();
    expect(await run('section.toggleBox', {}, ctx)).toMatchObject({ ok: false, error: { code: 'poll_refused', message: 'The section tool is not available.' } });
    const config = { box: { enabled: false }, plane: { enabled: false } };
    const setBox = vi.fn((on: boolean) => { config.box.enabled = on; });
    const set = vi.fn((p: { plane: { enabled: boolean } }) => { config.plane.enabled = p.plane.enabled; });
    ctx.services.provide('section', { config, setBox, set } as never);
    expect(await run('section.toggleBox', {}, ctx)).toMatchObject({ ok: true, facts: { on: true } });
    expect(setBox).toHaveBeenLastCalledWith(true);
    await run('section.toggleBox', { state: 'off' }, ctx);
    expect(config.box.enabled).toBe(false);
    expect(await run('section.togglePlane', {}, ctx)).toMatchObject({ ok: true, facts: { on: true } });
    await run('section.togglePlane', { state: 'on' }, ctx);
    expect(config.plane.enabled).toBe(true);
  });

  it('clearance.toggle', async () => {
    const ctx = viewerCtx();
    expect((await run('clearance.toggle', {}, ctx)).ok).toBe(false);
    const c = { enabled: false, setEnabled: vi.fn((on: boolean) => { c.enabled = on; }) };
    win({ __xrayClearance: c });
    expect(await run('clearance.toggle', {}, ctx)).toMatchObject({ ok: true, facts: { on: true } });
    expect(await run('clearance.toggle', { state: 'on' }, ctx)).toMatchObject({ ok: true, facts: { on: true } });
    await run('clearance.toggle', {}, ctx);
    expect(c.enabled).toBe(false);
  });

  it('mode.peel, mode.behind, the peel window and the front treatment', async () => {
    const config = { behind: { enabled: false, frontTreatment: 'cut' }, peel: { enabled: false, radius: 1 } };
    const vm = {
      config,
      setBehind: vi.fn((p: Fake) => { Object.assign(config.behind, p); return []; }),
      setPeel: vi.fn((p: Fake) => { Object.assign(config.peel, p); return []; }),
    };
    win({ __xrayViewModes: vm });
    const ctx = viewerCtx();
    await run('mode.peel', {}, ctx);
    expect(config.peel.enabled).toBe(true);
    await run('mode.peel', { state: 'off' }, ctx);
    expect(config.peel.enabled).toBe(false);
    await run('mode.behind', {}, ctx);
    expect(config.behind.enabled).toBe(true);
    await run('mode.peel.grow', {}, ctx);
    expect(config.peel.radius).toBeCloseTo(1.25);
    await run('mode.peel.shrink', {}, ctx);
    expect(config.peel.radius).toBeCloseTo(1);
    await run('mode.peel.grow', { factor: 4 }, ctx);
    await run('mode.peel.grow', { factor: 4 }, ctx);
    await run('mode.peel.grow', { factor: 4 }, ctx);
    expect(config.peel.radius).toBe(10);
    for (let i = 0; i < 12; i++) await run('mode.peel.shrink', { factor: 0.25 }, ctx);
    expect(config.peel.radius).toBe(0.02);
    expect(await run('mode.peel.grow', { factor: 1 }, ctx)).toMatchObject({ ok: false, error: { code: 'bad_params' } });
    await run('mode.behind.cycleTreatment', {}, ctx);
    expect(config.behind.frontTreatment).toBe('ghost');
    await run('mode.behind.cycleTreatment', {}, ctx);
    await run('mode.behind.cycleTreatment', {}, ctx);
    expect(config.behind.frontTreatment).toBe('cut');
    await run('mode.behind.cycleTreatment', { treatment: 'cut + cap' }, ctx);
    expect(config.behind.frontTreatment).toBe('cut + cap');
  });

  it('imaging.cycle steps or sets the style', async () => {
    const im = { style: 'standard', setStyle: vi.fn((s: string) => (im.style = s)), cycle: vi.fn(() => (im.style = 'radiograph')) };
    win({ __xrayImaging: im });
    expect(await run('imaging.cycle', {}, viewerCtx())).toMatchObject({ ok: true, facts: { style: 'radiograph' } });
    expect(await run('imaging.cycle', { style: 'mri' }, viewerCtx())).toMatchObject({ ok: true, facts: { style: 'mri' } });
    expect(await run('imaging.cycle', { style: 'x' }, viewerCtx())).toMatchObject({ ok: false, error: { code: 'bad_params' } });
  });
});

describe('cleanup, drawings and point cloud', () => {
  it('cleanup.preview, hide and restore call the cleanup tool and count', async () => {
    const ctx = viewerCtx();
    expect(await run('cleanup.preview', {}, ctx)).toMatchObject({ ok: false, error: { message: 'The cleanup tool is not available.' } });
    const c = { preview: vi.fn(() => ({ total: 7 })), hide: vi.fn(() => ({ total: 5 })), restore: vi.fn(() => 5) };
    win({ __xrayCleanup: c });
    expect(await run('cleanup.preview', {}, ctx)).toMatchObject({ ok: true, facts: { matches: 7 } });
    expect(await run('cleanup.hide', {}, ctx)).toMatchObject({ ok: true, facts: { matches: 5 } });
    expect(await run('cleanup.restore', {}, ctx)).toMatchObject({ ok: true, facts: { restored: 5 } });
    c.preview.mockReturnValueOnce(null as never);
    expect(await run('cleanup.preview', {}, ctx)).toMatchObject({ ok: false });
  });

  it('markup.new makes a sketch through the issues service, else a set; markup.json and markup.pdf download', async () => {
    const m = { create: vi.fn(() => ({ markups: [] })), exportJson: vi.fn(() => ({ name: 'a.json', bytes: new Uint8Array(3) })), exportPdf: vi.fn(async () => ({ name: 'a.pdf', bytes: new Uint8Array(9) })) };
    win({ __xrayMarkup: m });
    const ctx = viewerCtx();
    expect(await run('markup.new', {}, ctx)).toMatchObject({ ok: true, facts: { markups: 0 } });
    expect(m.create).toHaveBeenCalledWith(undefined);
    const newSketch = vi.fn(() => ({ markups: [1, 2] }));
    ctx.services.provide('issues', { newSketch } as never);
    expect(await run('markup.new', { title: 'Level 2' }, ctx)).toMatchObject({ ok: true, facts: { markups: 2 } });
    expect(newSketch).toHaveBeenCalledWith('Level 2');
    expect(await run('markup.json', {}, ctx)).toMatchObject({ ok: true, facts: { bytes: 3 } });
    expect(m.exportJson).toHaveBeenCalledWith({ download: true });
    expect(await run('markup.pdf', {}, ctx)).toMatchObject({ ok: true, facts: { bytes: 9 } });
    m.exportJson.mockImplementationOnce(() => { throw new Error('No drawings to export'); });
    expect(await run('markup.json', {}, ctx)).toMatchObject({ ok: false, error: { message: 'No drawings to export' } });
  });

  it('pointcloud.deviation and refine report the numbers, or why nothing happened', async () => {
    const pc = { computeDeviation: vi.fn(async () => ({ sampled: 100, related: 90, unrelated: 10 })), refine: vi.fn(async () => ({ iterations: 5 })) };
    win({ __xrayPointCloud: pc });
    const ctx = viewerCtx();
    expect(await run('pointcloud.deviation', {}, ctx)).toMatchObject({ ok: true, facts: { sampled: 100, related: 90, unrelated: 10 } });
    expect(await run('pointcloud.refine', {}, ctx)).toMatchObject({ ok: true });
    pc.computeDeviation.mockResolvedValueOnce(null as never);
    pc.refine.mockResolvedValueOnce(null as never);
    expect(await run('pointcloud.deviation', {}, ctx)).toMatchObject({ ok: false, error: { message: 'Deviation needs an open point cloud and a model with geometry.' } });
    expect(await run('pointcloud.refine', {}, ctx)).toMatchObject({ ok: false });
    // both need the geometry of the model
    const noGeom = viewerCtx({ geometry: undefined });
    expect(await run('pointcloud.refine', {}, noGeom)).toMatchObject({ ok: false, error: { code: 'poll_refused' } });
  });
});

describe('concrete: rebar mapping', () => {
  it('identity.export opens the dialog without a parameter, exports with one; no concrete means a plain refusal', async () => {
    const id = { openExport: vi.fn(), concreteCount: vi.fn(() => 0), exportRebar: vi.fn(async () => ({ exportId: 'e1', elements: 3, files: [{ name: 'a.ifc', bytes: 9 }], manifestName: 'a.xray-concrete.json', findings: [] })) };
    win({ __xrayIdentity: id });
    const ctx = viewerCtx();
    expect(await run('identity.export', {}, ctx)).toMatchObject({ ok: false, error: { code: 'poll_refused', message: 'No element has a concrete role yet. Classify with the Concrete switch on first.' } });
    id.concreteCount.mockReturnValue(4);
    expect(await run('identity.export', {}, ctx)).toMatchObject({ ok: true, facts: { dialog: true } });
    expect(id.openExport).toHaveBeenCalledTimes(1);
    expect(await run('identity.export', { confirmFindings: true }, ctx)).toMatchObject({ ok: true, facts: { elements: 3, files: 1 }, value: { exportId: 'e1' } });
    expect(id.exportRebar).toHaveBeenCalledWith({ confirmed: true, target: 'download' });
    id.exportRebar.mockRejectedValueOnce(new Error('The pre-export checks found problems that need your confirmation.'));
    expect(await run('identity.export', { confirmFindings: false }, ctx)).toMatchObject({ ok: false, error: { message: 'The pre-export checks found problems that need your confirmation.' } });
  });

  it('identity.import opens the dialog without a file, reads a CSV with one', async () => {
    const id = { openImport: vi.fn(), importText: vi.fn(async () => ({ counts: { mapped: 2, unmapped: 1 } })) };
    win({ __xrayIdentity: id });
    const ctx = viewerCtx();
    expect(await run('identity.import', {}, ctx)).toMatchObject({ ok: true, facts: { dialog: true } });
    expect(id.openImport).toHaveBeenCalledTimes(1);
    const r = await run('identity.import', { file: { $file: 'back.csv' } }, ctx);
    expect(r).toMatchObject({ ok: true, facts: { mapped: 2, unmapped: 1 }, summary: '2 mapped, 1 unmapped' });
    expect(id.importText).toHaveBeenCalledWith('in.csv', 'Uid,DetailRef,ExportId\n', undefined);
  });
});

describe('classify', () => {
  it('classify.colour toggles and sets; the classifier must be there', async () => {
    const ctx = viewerCtx();
    expect(await run('classify.colour', {}, ctx)).toMatchObject({ ok: false, error: { code: 'poll_refused', message: 'The classifier is not available.' } });
    let on = false;
    win({ __xrayClassify: { colourByDiscipline: vi.fn((v?: boolean) => { if (v !== undefined) on = v; return on; }) } });
    expect(await run('classify.colour', {}, ctx)).toMatchObject({ ok: true, facts: { on: true } });
    expect(await run('classify.colour', {}, ctx)).toMatchObject({ ok: true, facts: { on: false } });
    expect(await run('classify.colour', { state: 'on' }, ctx)).toMatchObject({ ok: true, facts: { on: true } });
    expect(await run('classify.colour', { state: 'on' }, ctx)).toMatchObject({ ok: true, facts: { on: true } });
  });

  it('classify.selection classifies the selection with the panel classifier in the viewer', async () => {
    const classify = vi.fn(async () => [{ discipline: { code: 'STR' }, needsReview: true }, { discipline: { code: 'STR' }, needsReview: false }]);
    win({ __xrayClassify: { classify } });
    const r = await run('classify.selection', {}, viewerCtx());
    expect(classify).toHaveBeenCalledWith('selection');
    expect(r).toMatchObject({ ok: true, value: { elements: 2, byDiscipline: { STR: 2 }, needsReview: 1 } });
  });

  it('classify.decisions.export: refused until a review package is open, then the file goes through io', async () => {
    const api = { package: { state: vi.fn(() => null), exportDecisions: vi.fn(() => '{"schema":"xray-classify-decisions/1"}') } };
    win({ __xrayClassify: api });
    const ctx = viewerCtx();
    expect(await run('classify.decisions.export', {}, ctx)).toMatchObject({ ok: false, error: { code: 'poll_refused', message: 'No review package is open: open a .xrc.json package and review it first.' } });
    api.package.state.mockReturnValue({ sha256: 'a' } as never);
    const r = await run('classify.decisions.export', {}, ctx);
    expect(r.ok).toBe(true);
    expect(ctx.written).toEqual([{ name: 'classification-decisions-plant.xrd.json', data: '{"schema":"xray-classify-decisions/1"}', mime: 'application/json' }]);
    // the reviewer name is not asked for: the export is the default one
    expect(api.package.exportDecisions).toHaveBeenCalledWith();
  });
});

describe('configuration', () => {
  it('config.save in the viewer: the dialog without parameters, a download with them', async () => {
    const cfg = { openSave: vi.fn(), save: vi.fn(() => ({ text: 'schema: x', fileName: 'xray-config.xray.json', format: 'json', sections: ['viewer'] })) };
    win({ __xrayConfig: cfg });
    const ctx = viewerCtx();
    expect(await run('config.save', {}, ctx)).toMatchObject({ ok: true, facts: { dialog: true } });
    expect(cfg.openSave).toHaveBeenCalledTimes(1);
    const r = await run('config.save', { format: 'json', inline: true, name: 'Office set', sections: ['viewer'] }, ctx);
    expect(r).toMatchObject({ ok: true, facts: { sections: 1, format: 'json' } });
    expect(cfg.save).toHaveBeenCalledWith({ format: 'json', inline: true, sections: ['viewer'], name: 'Office set' });
    expect(ctx.written[0]).toMatchObject({ name: 'xray-config.xray.json', mime: 'application/json;charset=utf-8' });
    expect(await run('config.save', { format: 'toml' }, ctx)).toMatchObject({ ok: false, error: { code: 'bad_params' } });
  });

  it('config.load opens the picker, or applies the file; config.restore is refused until something was loaded', async () => {
    const report = { ok: true, file: 'a.yaml', name: 'a', version: 1, hash: 'h', applied: ['viewer'], skipped: [], issues: [] };
    const cfg = { openLoad: vi.fn(), load: vi.fn(async () => report), canRestore: vi.fn(() => false), restoreLast: vi.fn(async () => report) };
    win({ __xrayConfig: cfg });
    const ctx = viewerCtx();
    expect(await run('config.load', {}, ctx)).toMatchObject({ ok: true, facts: { dialog: true } });
    expect(cfg.openLoad).toHaveBeenCalledTimes(1);
    expect(await run('config.load', { file: { $file: 'a.yaml' } }, ctx)).toMatchObject({ ok: true, facts: { applied: 1, skipped: 0, issues: 0 } });
    expect(cfg.load).toHaveBeenCalledWith([{ name: 'in.csv', text: 'Uid,DetailRef,ExportId\n' }]);
    cfg.load.mockResolvedValueOnce({ ...report, ok: false, applied: [], message: 'Not a configuration file.' } as never);
    expect(await run('config.load', { file: { $file: 'b' } }, ctx)).toMatchObject({ ok: false, error: { message: 'Not a configuration file.' } });
    expect(await run('config.restore', {}, ctx)).toMatchObject({ ok: false, error: { code: 'poll_refused', message: 'No configuration was loaded in this browser yet.' } });
    cfg.canRestore.mockReturnValue(true);
    expect(await run('config.restore', {}, ctx)).toMatchObject({ ok: true, facts: { applied: 1 } });
    // the destructive ones need the user to confirm when an agent asks
    expect(await reg.run('config.load', {}, { ...ctx, via: 'agent' })).toMatchObject({ ok: false, error: { code: 'confirm_required' } });
  });
});

describe('revision in the viewer', () => {
  it('revision.compare opens the banner; revision.report needs an open walk and writes both files', async () => {
    const rev: Fake = { compare: vi.fn(), controller: { walking: false }, report: vi.fn(() => ({ csv: 'a,b', summary: '# s', names: { csv: 'r.csv', summary: 'r-summary.md' } })) };
    win({ __xrayRevision: rev });
    const ctx = viewerCtx();
    expect(await run('revision.compare', {}, ctx)).toMatchObject({ ok: true, facts: { dialog: true } });
    expect(rev['compare']).toHaveBeenCalledTimes(1);
    expect(await run('revision.report', {}, ctx)).toMatchObject({ ok: false, error: { code: 'poll_refused', message: 'Open a revision walk first: compare with an earlier model.' } });
    (rev['controller'] as { walking: boolean; state: unknown }).walking = true;
    (rev['controller'] as { state: unknown }).state = { session: { diff: { entries: [1, 2, 3] } } };
    vi.useFakeTimers();
    const p = run('revision.report', {}, ctx);
    await vi.advanceTimersByTimeAsync(400);
    vi.useRealTimers();
    expect(await p).toMatchObject({ ok: true, facts: { changes: 3 } });
    expect(ctx.written.map((w) => w.name)).toEqual(['r.csv', 'r-summary.md']);
    expect(await run('revision.report', { earlier: { $file: 'x.ifc' } }, ctx)).toMatchObject({ ok: false, error: { code: 'bad_params' } });
  });

  it('on the command line the earlier model is required and the model must be open', async () => {
    const cli = { ...viewerCtx(), host: 'cli', via: 'cli', viewer: null } as OpContext;
    expect(await run('revision.compare', {}, cli)).toMatchObject({ ok: false, error: { code: 'bad_params' } });
    expect(await run('revision.compare', { earlier: { $file: 'a.ifc' } }, { ...cli, model: null })).toMatchObject({ ok: false, error: { code: 'no_model' } });
    expect(await run('revision.compare', { earlier: { $file: 'a.ifc' } }, cli)).toMatchObject({ ok: false, error: { code: 'poll_refused' } });
  });
});

describe('refusals without a viewer', () => {
  it('each viewer operator is refused with a plain sentence before anything loads', async () => {
    const cli = { ...viewerCtx(), host: 'cli', via: 'cli', viewer: null } as OpContext;
    for (const [id, , , , needs] of BATCH) {
      if (!needs.includes('viewer')) continue;
      const r = await run(id, {}, cli);
      expect(r, id).toMatchObject({ ok: false, error: { code: 'needs_viewer', message: 'This operator needs the viewer; it cannot run from the command line.' } });
    }
  });
});
