// The fly-through operators over the real FlyStore and a thin fake of the flythrough service: manifests, read, create / rename / duplicate /
// delete with undo, keyframes (add from current and from a shot, update, move, delete), options, export and import.
import { describe, expect, it } from 'vitest';
import { FlyStore } from '../src/anim/store';
import { BUILTIN_OPS, registerBuiltinOps } from '../src/ops/builtin';
import { createRegistry } from '../src/ops/registry';
import { createServices } from '../src/ops/services';
import type { OpContext, OpOutcome, OpParams } from '../src/ops/types';
import { MemoryStorage } from '../src/selectionSets';
import type { SavedView } from '../src/views/model';
import { FLYTHROUGH_OPS } from '../src/views/flythroughOps';

const view = (name: string, x = 0): SavedView => ({ id: name, name, created: 'c', updated: 'u', camera: { position: [x, 0, 1], target: [0, 0, 0], up: [0, 1, 0], fov: 50, ortho: false }, selection: [], params: {} });
const reg = createRegistry();
registerBuiltinOps(reg);

function build() {
  const store = new FlyStore(new MemoryStorage());
  store.load('m|1|a', 'm');
  let live = 0;
  const shots = new Map([['Roof', view('Roof', 9)]]);
  const api = {
    store,
    list: () => store.list.map((f) => ({ id: f.id, name: f.name, keyframes: f.keyframes.length, duration: f.keyframes.length * 2 })),
    active: () => store.active?.id ?? null,
    setActive: (k: string) => { const f = store.find(k); if (f) store.setActive(f.id); },
    add: (o: { view?: string; at?: number; name?: string } & Record<string, unknown> = {}) => {
      const f = store.ensureActive();
      const v = o.view ? shots.get(o.view) : view(`Keyframe ${f.keyframes.length + 1}`, ++live);
      if (!v) throw new Error(`No saved view "${o.view}"`);
      const k = store.add(f, v, o.at as number | undefined, { name: v.name })!;
      const { view: _v, at: _a, name: _n, ...patch } = o;
      if (Object.keys(patch).length) store.update(f, f.keyframes.indexOf(k), patch);
      return f.keyframes.indexOf(k);
    },
    update: (i: number, patch: Record<string, unknown>) => { const { fromCurrent, ...rest } = patch; if (fromCurrent) store.setView(store.active!, i, view('now', 77)); return Object.keys(rest).length ? store.update(store.active!, i, rest) : true; },
    timing: (k?: string) => { const f = k ? store.find(k)! : store.active!; return { arrive: [], depart: [], travel: f.keyframes.map((_, i) => (i ? 2 : 0)), total: f.keyframes.length * 2 }; },
    importJson: (t: string) => { const n = store.importDoc(t); return { ok: n > 0, added: n }; },
  };
  const written: Array<{ name: string; data: string }> = [];
  const services = createServices();
  services.provide('flythrough', api as never);
  const ctx = {
    host: 'viewer', via: 'palette', model: { modelSetId: 'm', scene: {} as never, files: [], query: () => [] }, selection: { get: () => [], set: () => undefined }, issues: null, partitions: null, services,
    io: { read: async () => ({ name: 'x.json', bytes: new TextEncoder().encode(store.exportDoc(true)) }), write: async (name: string, data: string) => { written.push({ name, data }); } },
    viewer: { app: { modelName: 'demo' }, say: () => undefined }, signal: new AbortController().signal, progress: () => undefined,
  } as unknown as OpContext;
  return { store, ctx, written };
}
const run = (id: string, p: OpParams, c: OpContext, via: 'palette' | 'script' = 'palette'): Promise<OpOutcome> => reg.run(id, p, { ...c, via }, via === 'script' && id.endsWith('export') ? { scriptExport: true } : undefined);
const val = (o: OpOutcome): Record<string, unknown> => { expect(o.ok, JSON.stringify(o)).toBe(true); return (o as { value: Record<string, unknown> }).value; };
const err = (o: OpOutcome): string => { expect(o.ok).toBe(false); return (o as { error: { message: string } }).error.message; };
const undo = async (o: OpOutcome): Promise<void> => { await (o as { undo?: () => unknown }).undo?.(); };

describe('manifests', () => {
  it('registers every fly-through operator; read ones are scriptable, edits are not', () => {
    expect(FLYTHROUGH_OPS.map((o) => o.id)).toEqual(['flythrough.list', 'flythrough.get', 'flythrough.create', 'flythrough.rename', 'flythrough.duplicate', 'flythrough.delete', 'flythrough.keyframe.add', 'flythrough.keyframe.update', 'flythrough.keyframe.move', 'flythrough.keyframe.delete', 'flythrough.set', 'flythrough.export', 'flythrough.import']);
    for (const o of FLYTHROUGH_OPS) {
      expect(BUILTIN_OPS.find((b) => b.id === o.id), o.id).toBeDefined();
      expect(o.result, o.id).toBeDefined();
      expect(o.surfaces.includes('script'), o.id).toBe(o.effect === 'read' || o.effect === 'export');
      if (o.effect === 'write') expect(o.undo, o.id).toBe('own');
    }
  });
});

describe('fly-through operators', () => {
  it('creates, renames, duplicates and deletes, each undoable', async () => {
    const h = build();
    const made = await run('flythrough.create', { name: 'Tour' }, h.ctx);
    expect(val(made)['name']).toBe('Tour');
    expect(val(await run('flythrough.rename', { flythrough: 'Tour', name: 'Walk' }, h.ctx))['name']).toBe('Walk');
    const dup = await run('flythrough.duplicate', { flythrough: '1' }, h.ctx);
    expect(val(dup)['name']).toBe('Walk copy');
    expect(h.store.list.length).toBe(2);
    await undo(dup);
    expect(h.store.list.map((f) => f.name)).toEqual(['Walk']);
    await run('flythrough.keyframe.add', {}, h.ctx);
    const del = await run('flythrough.delete', { flythrough: 'Walk' }, h.ctx);
    expect(val(del)['remaining']).toBe(0);
    await undo(del);
    expect(h.store.list[0]!.name).toBe('Walk');
    expect(h.store.list[0]!.keyframes.length).toBe(1);
    expect(err(await run('flythrough.rename', { flythrough: 'Nope', name: 'x' }, h.ctx))).toContain('no fly-through "Nope"');
  });

  it('adds keyframes from the current view and from a shot, updates, moves and deletes them', async () => {
    const h = build();
    await run('flythrough.create', { name: 'Tour' }, h.ctx);
    await run('flythrough.keyframe.add', {}, h.ctx);
    const shot = await run('flythrough.keyframe.add', { from: 'shot', shot: 'Roof', fields: { hold: 3, caption: { title: 'Roof' } } }, h.ctx);
    expect(val(shot)).toMatchObject({ index: 2, keyframes: 2 });
    await run('flythrough.keyframe.add', { at: 1 }, h.ctx);
    expect(h.store.active!.keyframes.map((k) => k.name)).toEqual(['Keyframe 3', 'Keyframe 1', 'Roof']);
    expect(h.store.active!.keyframes[2]).toMatchObject({ hold: 3, caption: { title: 'Roof' } });
    expect(err(await run('flythrough.keyframe.add', { from: 'shot', shot: 'Nope' }, h.ctx))).toContain('No saved view');
    expect(err(await run('flythrough.keyframe.add', { at: 9 }, h.ctx))).toContain('1 to 4');
    const up = await run('flythrough.keyframe.update', { index: 2, fields: { name: 'Door', ease: true, switchAt: 'end', travel: 4 }, fromCurrent: true }, h.ctx);
    expect(val(up)['changed']).toEqual(['name', 'travel', 'ease', 'switchAt', 'view']);
    expect(h.store.active!.keyframes[1]).toMatchObject({ name: 'Door', ease: true, switchAt: 'end', travel: 4 });
    expect(h.store.active!.keyframes[1]!.view.camera.position[0]).toBe(77);
    await undo(up);
    expect(h.store.active!.keyframes[1]!.name).toBe('Keyframe 1');
    expect(err(await run('flythrough.keyframe.update', { index: 2 }, h.ctx))).toContain('Give fields');
    expect(err(await run('flythrough.keyframe.update', { index: 7, fields: { hold: 1 } }, h.ctx))).toContain('has 3 keyframes');
    const mv = await run('flythrough.keyframe.move', { from: 3, to: 1 }, h.ctx);
    expect(h.store.active!.keyframes.map((k) => k.name)).toEqual(['Roof', 'Keyframe 3', 'Keyframe 1']);
    await undo(mv);
    expect(h.store.active!.keyframes[0]!.name).toBe('Keyframe 3');
    const del = await run('flythrough.keyframe.delete', { index: 1 }, h.ctx);
    expect(val(del)['keyframes']).toBe(2);
    await undo(del);
    expect(h.store.active!.keyframes.length).toBe(3);
  });

  it('works on a fly-through that is not the active one and leaves the active one alone', async () => {
    const h = build();
    await run('flythrough.create', { name: 'A' }, h.ctx);
    await run('flythrough.create', { name: 'B' }, h.ctx);
    await run('flythrough.keyframe.add', { flythrough: 'A' }, h.ctx);
    expect(h.store.find('A')!.keyframes.length).toBe(1);
    expect(h.store.find('B')!.keyframes.length).toBe(0);
    expect(h.store.active!.name).toBe('B');
  });

  it('reads the list and one fly-through, scriptable', async () => {
    const h = build();
    await run('flythrough.create', { name: 'Tour' }, h.ctx);
    await run('flythrough.keyframe.add', {}, h.ctx);
    await run('flythrough.keyframe.add', { fields: { hold: 2 } }, h.ctx);
    const list = val(await run('flythrough.list', {}, h.ctx, 'script'));
    expect(list['count']).toBe(1);
    expect((list['flythroughs'] as Array<Record<string, unknown>>)[0]).toMatchObject({ name: 'Tour', keyframes: 2, active: true });
    const g = val(await run('flythrough.get', {}, h.ctx, 'script'));
    expect(g['options']).toMatchObject({ timing: 'speed', loop: false });
    expect((g['keyframes'] as Array<Record<string, unknown>>).map((k) => [k['index'], k['hold'], k['travel']])).toEqual([[1, 0, 0], [2, 2, 2]]);
  });

  it('sets options and undoes them', async () => {
    const h = build();
    await run('flythrough.create', { name: 'Tour' }, h.ctx);
    const seg = h.store.active!.segmentS;
    const o = await run('flythrough.set', { options: { timing: 'seconds', segmentS: 5, loop: true } }, h.ctx);
    expect(val(o)['changed']).toEqual(['timing', 'segmentS', 'loop']);
    expect(h.store.active).toMatchObject({ timing: 'seconds', segmentS: 5, loop: true });
    await undo(o);
    expect(h.store.active).toMatchObject({ timing: 'speed', segmentS: seg });
    expect(h.store.active!.loop).toBeUndefined();
    expect(err(await run('flythrough.set', { options: {} }, h.ctx))).toContain('at least one');
    expect(err(await run('flythrough.set', { options: { speed: -1 } }, h.ctx))).toContain('speed');
  });

  it('exports (a script needs the export statement) and imports with undo', async () => {
    const h = build();
    await run('flythrough.create', { name: 'Tour' }, h.ctx);
    await run('flythrough.keyframe.add', {}, h.ctx);
    expect(err(await reg.run('flythrough.export', {}, { ...h.ctx, via: 'script' }))).toContain('export statement');
    expect(val(await run('flythrough.export', {}, h.ctx, 'script'))['flythroughs']).toBe(1);
    h.written.length = 0;
    const e = val(await run('flythrough.export', { all: true, thumbnails: false }, h.ctx));
    expect(e).toMatchObject({ flythroughs: 1, keyframes: 1 });
    expect(h.written[0]!.name).toMatch(/^xray-flythrough-demo-\d{4}-\d{2}-\d{2}\.json$/);
    expect(JSON.parse(h.written[0]!.data).schema).toBe('xray-flythroughs/1');
    const imp = await run('flythrough.import', { file: { $file: 'x.json' } }, h.ctx);
    expect(val(imp)['names']).toEqual(['Tour 2']);
    expect(h.store.list.length).toBe(2);
    await undo(imp);
    expect(h.store.list.length).toBe(1);
  });
});
