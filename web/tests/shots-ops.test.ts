// The shot and still operators against a fake of the views service: manifests and surfaces, reading, camera angles, writing a shot by path, stills.
import { afterEach, describe, expect, it, vi } from 'vitest';
import { readZip } from '../src/bcf/zip';
import { BUILTIN_OPS, registerBuiltinOps } from '../src/ops/builtin';
import { createRegistry } from '../src/ops/registry';
import { createServices } from '../src/ops/services';
import type { OpContext, OpOutcome, OpParams } from '../src/ops/types';
import { fromAngles, toAngles } from '../src/shots/angles';
import { SHOT_OPS } from '../src/shots/shotOps';
import type { SavedView, ViewCamera } from '../src/views/model';
import { duplicateView, findView, moveView, uniqueName } from '../src/views/model';

const rendered: Array<{ w: number; h: number; format: string; hasCaption: boolean }> = [];
vi.mock('../src/shots/still', async (orig) => {
  const m = await orig<typeof import('../src/shots/still')>();
  return {
    ...m,
    renderStill: async (_app: unknown, spec: import('../src/shots/still').StillSpec) => {
      rendered.push({ w: spec.width, h: spec.height, format: spec.format, hasCaption: !!spec.caption });
      return { bytes: new Uint8Array([1, 2, 3, spec.width & 255]), width: spec.width, height: spec.height, format: spec.format, mime: spec.format === 'jpg' ? 'image/jpeg' : 'image/png' };
    },
  };
});

const cam = (az: number): ViewCamera => {
  const c = fromAngles([0, 0, 0], { azimuth: az, elevation: 20, roll: 0, distance: 10 }, 50);
  return { position: c.position, target: c.target, up: c.up, fov: 50, ortho: false };
};
const mk = (id: string, name: string, extra: Partial<SavedView> = {}): SavedView => ({ id, name, created: 'x', updated: 'x', camera: cam(0), selection: [], params: {}, ...extra });

function fakeViews(initial: SavedView[]) {
  let list = initial;
  let live: ViewCamera = cam(10);
  const restored: string[] = [];
  const api = {
    list: () => list.map((v) => ({ id: v.id, name: v.name })),
    get: (k: string) => { const i = findView(list, k); return i < 0 ? null : JSON.parse(JSON.stringify(list[i])) as SavedView; },
    save: (name?: string) => { const v = mk(`n${list.length}`, uniqueName(name ?? 'View', list), { camera: live }); list = [...list, v]; return v; },
    restore: (k: string, o?: { animate?: boolean; over?: number }) => { const v = list[findView(list, k)]!; restored.push(`${v.name}:${o?.over ?? ''}`); live = v.camera; return { name: v.name, missing: [], skipped: [], applied: [] }; },
    put: (k: string, v: SavedView) => { const i = findView(list, k); list = list.map((x, j) => (j === i ? { ...v, id: x.id } : x)); return list[i]!; },
    rename: (k: string, name: string) => { const i = findView(list, k); list = list.map((x, j) => (j === i ? { ...x, name: uniqueName(name, list, x.id) } : x)); },
    duplicate: (k: string) => { const i = findView(list, k); list = duplicateView(list, i); return list[i + 1]!; },
    remove: (k: string) => { list = list.filter((_, j) => j !== findView(list, k)); },
    move: (a: number, b: number) => { list = moveView(list, a, b); },
    camera: () => live,
    moveCamera: vi.fn((c: ViewCamera) => { live = c; }),
    capture: (name: string) => mk('prev', name, { camera: live }),
    restoreView: (v: SavedView) => { live = v.camera; restored.push(`back:${v.name}`); },
  };
  return { api, restored, get list() { return list; }, get live() { return live; } };
}

const reg = createRegistry();
registerBuiltinOps(reg);
function ctxOf(views: unknown, app: Record<string, unknown> = {}): OpContext & { written: Array<{ name: string; data: Uint8Array | string }> } {
  const written: Array<{ name: string; data: Uint8Array | string }> = [];
  const services = createServices();
  services.provide('views', views as never);
  return {
    host: 'viewer', via: 'palette', model: { modelSetId: 'm', scene: { elements: [], storeys: [], byGlobalId: new Map() } as never, files: [], query: () => [] },
    selection: { get: () => [], set: () => undefined }, issues: null, partitions: null, services,
    io: { read: async () => ({ name: 'x', bytes: new Uint8Array() }), write: async (name: string, data: Uint8Array | string) => { written.push({ name, data }); } },
    viewer: { app: { loaded: { geometry: { totalBounds: () => ({ isEmpty: () => false, min: { x: -5, y: 0, z: -5 }, max: { x: 5, y: 3, z: 5 } }) } }, canvas: { width: 800, height: 600, clientWidth: 800, clientHeight: 600 }, controller: { model: { elements: [] }, selection: new Set() }, renderer: { maxOutputSide: () => 8192 }, ...app }, say: () => undefined },
    signal: new AbortController().signal, progress: () => undefined, written,
  } as unknown as OpContext & { written: typeof written };
}
const run = (id: string, p: OpParams, c: OpContext, via: 'palette' | 'script' = 'palette'): Promise<OpOutcome> => reg.run(id, p, { ...c, via }, via === 'script' && id.startsWith('still.') ? { scriptExport: true } : undefined);
afterEach(() => { rendered.length = 0; });

describe('manifests', () => {
  it('registers every shot and still operator; read and view ones have the script surface, write ones do not', () => {
    const ids = SHOT_OPS.map((o) => o.id);
    expect(ids).toEqual(['shot.list', 'shot.get', 'shot.describe', 'camera.get', 'shot.go', 'camera.angles', 'camera.named', 'shot.save', 'shot.set', 'shot.rename', 'shot.duplicate', 'shot.delete', 'shot.move', 'still.take', 'still.batch']);
    for (const o of SHOT_OPS) {
      expect(BUILTIN_OPS.find((b) => b.id === o.id), o.id).toBeDefined();
      if (o.effect === 'read' || o.effect === 'view') expect(o.surfaces, o.id).toContain('script');
      if (o.effect === 'write' || o.effect === 'destructive') expect(o.surfaces, o.id).not.toContain('script');
      expect(o.result, o.id).toBeDefined();
    }
    expect(SHOT_OPS.filter((o) => o.effect === 'export').map((o) => o.id)).toEqual(['still.take', 'still.batch']);
  });
  it('the views operators are still there', () => {
    for (const id of ['views.save', 'views.go', 'views.list', 'views.next', 'views.prev', 'views.play']) expect(BUILTIN_OPS.some((o) => o.id === id), id).toBe(true);
  });
});

describe('reading', () => {
  const f = () => fakeViews([mk('a', 'Plant room', { tags: ['plan'], caption: { title: 'T' } }), mk('b', 'Roof', { camera: cam(90) })]);
  it('shot.list, with a tag filter', async () => {
    const c = ctxOf(f().api);
    expect(await run('shot.list', {}, c)).toMatchObject({ ok: true, value: { count: 2, shots: [{ position: 1, name: 'Plant room', tags: ['plan'], title: 'T' }, { position: 2, name: 'Roof' }] } });
    expect(await run('shot.list', { tag: 'plan' }, c)).toMatchObject({ value: { count: 1 } });
  });
  it('shot.get gives fields and angles by name, id or position', async () => {
    const c = ctxOf(f().api);
    const r = (await run('shot.get', { shot: 'roof', paths: ['camera.azimuth', 'camera.elevation'] }, c)) as { ok: true; value: { fields: Record<string, number>; angles: Record<string, number> } };
    expect(r.value.fields['camera.azimuth']).toBeCloseTo(90, 3);
    expect(r.value.angles).toMatchObject({ azimuth: 90, elevation: 20, distance: 10 });
    expect(await run('shot.get', { shot: '1' }, c)).toMatchObject({ value: { name: 'Plant room' } });
    expect(await run('shot.get', { shot: 'nope' }, c)).toMatchObject({ ok: false, error: { code: 'bad_params', message: expect.stringContaining('The shots are "Plant room", "Roof"') } });
    expect(await run('shot.get', { shot: 'a', paths: ['camera.azimut'] }, c)).toMatchObject({ ok: false, error: { message: expect.stringContaining('camera.azimuth') } });
  });
  it('shot.get with true north counts the azimuth from true north', async () => {
    const c = ctxOf(f().api);
    const r = (await run('shot.get', { shot: 'roof', north: 'true', trueNorth: 30, paths: ['camera.azimuth'] }, c)) as { value: { fields: Record<string, number> } };
    expect(r.value.fields['camera.azimuth']).toBeCloseTo(120, 3);
    expect(await run('shot.get', { shot: 'roof', north: 'true' }, ctxOf(f().api))).toMatchObject({ ok: false, error: { message: expect.stringContaining('map alignment') } });
  });
  it('shot.describe lists the registry, with values for a shot', async () => {
    const c = ctxOf(f().api);
    const r = (await run('shot.describe', {}, c)) as { value: { fields: Array<{ path: string; type: string; default: unknown; help: string }>; count: number } };
    expect(r.value.count).toBeGreaterThan(20);
    expect(r.value.fields.find((x) => x.path === 'output.format')).toMatchObject({ type: 'one of png|jpg', default: 'png' });
    expect(await run('shot.describe', { shot: 'roof', group: 'Output' }, c)).toMatchObject({ value: { count: 7 } });
  });
  it('camera.get reads the live camera with angles and lens', async () => {
    const r = (await run('camera.get', {}, ctxOf(f().api))) as { value: Record<string, number> };
    expect(r.value['azimuth']).toBeCloseTo(10, 2);
    expect(r.value['lens']).toBeCloseTo(25.73, 1);
  });
});

describe('moving the camera', () => {
  it('shot.go restores with the time given', async () => {
    const v = fakeViews([mk('a', 'Plant room')]);
    expect(await run('shot.go', { shot: 'Plant room', over: 2 }, ctxOf(v.api))).toMatchObject({ ok: true, value: { name: 'Plant room' } });
    expect(v.restored).toEqual(['Plant room:2']);
  });
  it('camera.angles sets any subset and keeps the rest and the target', async () => {
    const v = fakeViews([]);
    const before = toAngles(v.live);
    expect(await run('camera.angles', { azimuth: 45, over: 1.5 }, ctxOf(v.api))).toMatchObject({ ok: true, value: { azimuth: 45, elevation: 20, distance: 10 } });
    const a = toAngles(v.live);
    expect([a.azimuth, a.elevation, a.distance]).toEqual([45, before.elevation, before.distance].map((n) => expect.closeTo(n, 4)));
    expect(v.api.moveCamera).toHaveBeenLastCalledWith(expect.anything(), { over: 1.5 });
    await run('camera.angles', { elevation: 90, lens: 35 }, ctxOf(v.api));
    expect(toAngles(v.live).elevation).toBeCloseTo(90, 4);
    expect(v.live.fov).toBeCloseTo(37.85, 1);
    expect(v.live.position.every(Number.isFinite)).toBe(true);
  });
  it('camera.angles needs an angle and refuses fov with lens', async () => {
    const c = ctxOf(fakeViews([]).api);
    expect(await run('camera.angles', {}, c)).toMatchObject({ ok: false, error: { code: 'bad_params' } });
    expect(await run('camera.angles', { fov: 40, lens: 35 }, c)).toMatchObject({ ok: false });
    expect(await run('camera.angles', { elevation: 100 }, c)).toMatchObject({ ok: false, error: { code: 'bad_params' } });
  });
  it('camera.named keeps the target and the distance, or fits the model', async () => {
    const v = fakeViews([]);
    await run('camera.named', { name: 'top' }, ctxOf(v.api));
    expect(toAngles(v.live)).toMatchObject({ elevation: 90, distance: 10 });
    await run('camera.named', { name: 'iso ne', fit: 'model' }, ctxOf(v.api));
    const a = toAngles(v.live);
    expect(a.azimuth).toBeCloseTo(-135, 3);
    expect(a.elevation).toBeCloseTo(35.264, 2);
    expect(v.live.target[1]).toBeCloseTo(1.5, 4);
    expect(await run('camera.named', { name: 'iso ne', fit: 'selection' }, ctxOf(v.api))).toMatchObject({ ok: false, error: { message: 'fit: nothing is selected.' } });
  });
  it('the read and view operators run from a script, the write ones are refused', async () => {
    const c = ctxOf(fakeViews([mk('a', 'A')]).api);
    expect((await run('camera.angles', { azimuth: 10 }, c, 'script')).ok).toBe(true);
    expect((await run('shot.list', {}, c, 'script')).ok).toBe(true);
    expect(await run('shot.set', { shot: 'A', path: 'notes', value: 'x' }, c, 'script')).toMatchObject({ ok: false, error: { code: 'not_allowed' } });
  });
});

describe('writing', () => {
  it('shot.save saves the view with fields; a bad field saves nothing', async () => {
    const v = fakeViews([]);
    const c = ctxOf(v.api);
    expect(await run('shot.save', { name: 'North', fields: { 'caption.title': 'North face', tags: 'plan, report' } }, c)).toMatchObject({ ok: true, value: { name: 'North', count: 1 } });
    expect(v.list[0]).toMatchObject({ caption: { title: 'North face' }, tags: ['plan', 'report'] });
    expect(await run('shot.save', { name: 'Bad', fields: { 'camera.fov': 999 } }, c)).toMatchObject({ ok: false, error: { message: expect.stringContaining('camera.fov') } });
    expect(v.list).toHaveLength(1);
  });
  it('shot.set sets by path, by fields, clears with null, drops the thumbnail when the camera moves', async () => {
    const v = fakeViews([mk('a', 'A', { thumb: 'data:image/jpeg;base64,AA' })]);
    const c = ctxOf(v.api);
    expect(await run('shot.set', { shot: 'A', path: 'camera.azimuth', value: 90 }, c)).toMatchObject({ ok: true, value: { changed: ['camera.azimuth'] } });
    expect(toAngles(v.list[0]!.camera).azimuth).toBeCloseTo(90, 3);
    expect(v.list[0]!.thumb).toBeUndefined();
    await run('shot.set', { shot: 'A', fields: { notes: 'hello', 'output.width': '1920' } }, c);
    expect(v.list[0]).toMatchObject({ notes: 'hello', output: { width: 1920 } });
    await run('shot.set', { shot: 'A', path: 'notes', value: null }, c);
    expect(v.list[0]!.notes).toBeUndefined();
    expect(await run('shot.set', { shot: 'A', path: 'output.format', value: 'gif' }, c)).toMatchObject({ ok: false, error: { message: expect.stringContaining('not one of png, jpg') } });
    expect(await run('shot.set', { shot: 'A' }, c)).toMatchObject({ ok: false });
    expect(await run('shot.set', { shot: 'A', path: 'notes' }, c)).toMatchObject({ ok: false, error: { message: expect.stringContaining('value') } });
  });
  it('shot.set, shot.get and shot.describe work with view settings; the snapshot keeps the old paths and the thumbnail goes', async () => {
    const v = fakeViews([mk('a', 'A', { thumb: 'data:image/jpeg;base64,AA', params: { xray: true } })]);
    const c = ctxOf(v.api);
    expect(await run('shot.set', { shot: 'A', path: 'view.modes.peel.slope', value: 0.4 }, c)).toMatchObject({ ok: true, value: { changed: ['view.modes.peel.slope'] } });
    expect(v.list[0]!.params).toEqual({ xray: true, viewModes: { peel: { slope: 0.4 } } });
    expect(v.list[0]!.thumb).toBeUndefined();
    const g = await run('shot.get', { shot: 'A' }, c);
    expect((g as { value: { fields: Record<string, unknown> } }).value.fields).toMatchObject({ 'view.modes.peel.slope': 0.4, 'view.xray.enabled': true });
    expect(Object.keys((g as { value: { fields: Record<string, unknown> } }).value.fields)).not.toContain('view.sightlines.alphaMax'); // the shot does not set it
    expect(await run('shot.get', { shot: 'A', paths: ['view.sightlines.alphaMax'] }, c)).toMatchObject({ ok: true, value: { fields: { 'view.sightlines.alphaMax': expect.any(Number) } } });
    const d = await run('shot.describe', { shot: 'A', group: 'View settings' }, c);
    expect((d as { value: { fields: Array<{ path: string; changed: boolean }> } }).value.fields.find((f) => f.path === 'view.modes.peel.slope')).toMatchObject({ changed: true });
    expect(await run('shot.set', { shot: 'A', path: 'view.modes.peel.slope', value: null }, c)).toMatchObject({ ok: true });
    expect(v.list[0]!.params).toEqual({ xray: true });
    expect(await run('shot.set', { shot: 'A', path: 'view.modes.peel.slope', value: 'steep' }, c)).toMatchObject({ ok: false, error: { message: expect.stringContaining('view.modes.peel.slope') } });
  });
  it('rename, duplicate, move and delete', async () => {
    const v = fakeViews([mk('a', 'A'), mk('b', 'B'), mk('c', 'C')]);
    const c = ctxOf(v.api);
    expect(await run('shot.rename', { shot: 'B', name: 'A' }, c)).toMatchObject({ value: { name: 'A 2' } });
    expect(await run('shot.duplicate', { shot: 'c' }, c)).toMatchObject({ value: { name: 'C copy' } });
    expect(v.list.map((x) => x.name)).toEqual(['A', 'A 2', 'C', 'C copy']);
    expect(await run('shot.move', { shot: 'C copy', to: 1 }, c)).toMatchObject({ value: { position: 1 } });
    expect(v.list[0]!.name).toBe('C copy');
    expect(await reg.run('shot.delete', { shot: 'A 2' }, { ...c, via: 'agent' })).toMatchObject({ ok: false, error: { code: 'confirm_required' } });
    expect(await reg.run('shot.delete', { shot: 'A 2' }, { ...c, via: 'agent' }, { confirmed: true })).toMatchObject({ ok: true, value: { count: 3 } });
  });
});

describe('stills', () => {
  it('still.take renders at the size asked, names the file after the shot and goes back to the view', async () => {
    const v = fakeViews([mk('a', 'Plant room', { output: { format: 'jpg', hud: true }, caption: { title: 'T' } })]);
    const c = ctxOf(v.api);
    const r = await run('still.take', { shot: 'Plant room', width: 1600, height: 900 }, c);
    expect(r).toMatchObject({ ok: true, value: { file: 'Plant room.jpg', width: 1600, height: 900, format: 'jpg' } });
    expect(rendered).toEqual([{ w: 1600, h: 900, format: 'jpg', hasCaption: true }]);
    expect(c.written[0]!.name).toBe('Plant room.jpg');
    expect(v.restored).toEqual(['Plant room:', 'back:before']);
  });
  it('still.take of the current view uses film.still.* (1920 x 1080) unless a size is given, png by default', async () => {
    const c = ctxOf(fakeViews([]).api);
    expect(await run('still.take', { scale: 2, name: 'now' }, c)).toMatchObject({ ok: true, value: { file: 'now.png', width: 1600, height: 1200 } });
    expect(await run('still.take', {}, c)).toMatchObject({ ok: true, value: { width: 1920, height: 1080 } });
    expect(await run('still.take', { width: 400 }, c, 'script')).toMatchObject({ ok: true, value: { width: 400, height: 300 } });
  });
  it('still.batch puts the stills of the shots named, tagged or all in one zip', async () => {
    const v = fakeViews([mk('a', 'A', { tags: ['plan'] }), mk('b', 'B'), mk('c', 'A', { tags: ['plan', 'report'] })]);
    const c = ctxOf(v.api);
    const r = await run('still.batch', { tags: ['plan'], name: 'plans', format: 'jpg', width: 640, height: 480 }, c);
    expect(r).toMatchObject({ ok: true, value: { file: 'plans.zip', count: 2, files: ['A.jpg', 'A-2.jpg'] } });
    const z = readZip(c.written[0]!.data as Uint8Array);
    expect(z.map((e) => e.name).sort()).toEqual(['A-2.jpg', 'A.jpg']);
    expect(rendered.every((x) => x.w === 640 && x.format === 'jpg')).toBe(true);
    expect(v.restored.at(-1)).toBe('back:before');
    expect(await run('still.batch', { all: true }, ctxOf(fakeViews([mk('a', 'A'), mk('b', 'B')]).api))).toMatchObject({ value: { count: 2, file: 'stills.zip' } });
    expect(await run('still.batch', {}, c)).toMatchObject({ ok: false, error: { code: 'bad_params' } });
    expect(await run('still.batch', { shots: ['nope'] }, c)).toMatchObject({ ok: false });
  });
});
