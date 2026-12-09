// The store managers: sets.* (over editSets and a fake sets service), preset.* (over the real PresetStore), scripts.* (over the real scriptStore
// functions) and the shot gaps (update, link, export, import), with undo.
import { describe, expect, it } from 'vitest';
import { BUILTIN_OPS, registerBuiltinOps } from '../src/ops/builtin';
import { createRegistry } from '../src/ops/registry';
import { createServices } from '../src/ops/services';
import { STORE_OPS } from '../src/ops/storeOps';
import type { OpContext, OpOutcome, OpParams } from '../src/ops/types';
import { findPreset } from '../src/presets/model';
import type { Preset } from '../src/presets/model';
import { PresetStore } from '../src/presets/store';
import { cleanName, emptyDoc, findScript, removeScript, upsertScript } from '../src/anim/scriptStore';
import type { ScriptDoc } from '../src/anim/scriptStore';
import { MemoryStorage } from '../src/selectionSets';
import type { SelectionSet } from '../src/selectionSets';
import { editSets } from '../src/setsEdit';
import { model } from './field-helpers-a';

const reg = createRegistry();
registerBuiltinOps(reg);
const scene = model();

function build() {
  // sets
  let sets: SelectionSet[] = [{ name: 'Walls', globalIds: ['A00000000000000000000A'], kind: 'criteria', query: "ifcClass = 'IfcWall'" }, { name: 'Pick', globalIds: ['B00000000000000000000B'] }];
  let selection = [2];
  const setsApi = {
    list: () => sets.map((s) => ({ name: s.name, members: s.globalIds.length, criteria: s.kind === 'criteria' ? s.query ?? null : null })),
    members: (n: string) => sets.find((s) => s.name === n)?.globalIds ?? null, saveIds: () => null, saveCriteria: () => ({ error: 'x' }),
    manage: (edit: Parameters<typeof editSets>[2]) => { const before = sets; const r = editSets(sets, scene, edit, selection); if (r.ok) sets = r.sets; return { ...r, before }; },
    restore: (l: SelectionSet[]) => { sets = [...l]; },
  };
  // presets
  const store = new PresetStore(new MemoryStorage());
  const presetsApi = {
    list: () => store.list().map((p, i) => ({ id: p.id, name: p.name, description: p.description, group: p.group, key: i < 9 ? String(i + 1) : null, builtIn: p.builtIn, base: p.base, active: false })),
    get: (id: string) => store.get(id),
    save: (name: string, sections?: string[], description?: string) => ({ preset: store.add({ id: name, name, description: description ?? '', group: 'x', base: 'current', params: { schema: 'x', sections: sections ?? ['xray'] }, builtIn: false }), missing: sections?.includes('nope') ? ['nope'] : [] }),
    remove: (id: string) => store.remove(id), update: (id: string, patch: { name?: string; description?: string }) => store.update(id, patch), duplicate: (id: string) => store.duplicate(id),
    recapture: (id: string) => ({ ok: store.setContent(id, { base: 'defaults', params: { schema: 'x', recaptured: true } }), missing: [] }),
    exportJson: (all?: boolean) => store.exportJson(all), importJson: (t: string) => { const r = store.importJson(t); return { added: r.added.map((p) => p.id), errors: r.errors }; },
  };
  // scripts
  let doc: ScriptDoc = upsertScript(emptyDoc(), 'Walk', 'say "hi"');
  const scriptApi = {
    list: () => doc.scripts.map((s) => ({ name: s.name, chars: s.text.length })), peek: (n: string) => findScript(doc, n)?.text ?? null,
    save: (n: string, t: string) => { doc = upsertScript(doc, n, t); return true; }, remove: (n: string) => { const had = !!findScript(doc, n); doc = removeScript(doc, n); return had; },
    rename: (a: string, b: string) => { const s = findScript(doc, a); const n = cleanName(b); if (!s || !n || (findScript(doc, n) && n.toLowerCase() !== a.toLowerCase())) return false; doc = upsertScript(removeScript(doc, a), n, s.text); return true; },
  };
  // shots
  let shot = { id: 's1', name: 'Roof', camera: { v: 1 } } as never as { id: string; name: string; camera: { v: number } };
  const written: Array<{ name: string; data: string }> = [];
  const viewsApi = {
    list: () => [{ id: shot.id, name: shot.name }], get: (k: string) => (k === 'Roof' || k === 's1' ? JSON.parse(JSON.stringify(shot)) : null),
    update: () => { shot = { ...shot, camera: { v: 2 } }; return shot; }, put: (_k: string, s: typeof shot) => { shot = s; return s; },
    shareUrl: () => 'https://x.test/#view=abc', exportJson: () => '{"schema":"xray-views/1"}',
    importJson: (t: string) => (t.includes('xray-views') ? { added: 2, replaced: 1, bad: [] } : { added: 0, replaced: 0, bad: [], error: 'not JSON' }),
  };
  const services = createServices();
  services.provide('sets', setsApi as never);
  services.provide('presets', presetsApi as never);
  services.provide('script', scriptApi as never);
  services.provide('views', viewsApi as never);
  const ctx = {
    host: 'viewer', via: 'palette', model: { modelSetId: 'm', scene, files: [], query: () => [] }, selection: { get: () => [], set: () => undefined }, issues: null, partitions: null, services,
    io: { read: async () => ({ name: 'f.json', bytes: new TextEncoder().encode(JSON.stringify({ schema: 'xray-views/1' })) }), write: async (name: string, data: string) => { written.push({ name, data }); } },
    viewer: { app: { modelName: 'demo' }, say: () => undefined }, signal: new AbortController().signal, progress: () => undefined,
  } as unknown as OpContext;
  return { ctx, store, written, get sets() { return sets; }, setSelection: (s: number[]) => { selection = s; }, get doc() { return doc; }, get shot() { return shot; } };
}
const run = (id: string, p: OpParams, c: OpContext, via: 'palette' | 'script' = 'palette'): Promise<OpOutcome> => reg.run(id, p, { ...c, via }, via === 'script' && /export$/.test(id) ? { scriptExport: true } : undefined);
const val = (o: OpOutcome): Record<string, unknown> => { expect(o.ok, JSON.stringify(o)).toBe(true); return (o as { value: Record<string, unknown> }).value; };
const err = (o: OpOutcome): string => { expect(o.ok).toBe(false); return (o as { error: { message: string } }).error.message; };
const undo = async (o: OpOutcome): Promise<void> => { await (o as { undo?: () => unknown }).undo?.(); };

describe('manifests', () => {
  it('registers every store operator with a result schema; edits are own-undo and not scriptable, reads and exports are', () => {
    expect(STORE_OPS.map((o) => o.id)).toEqual(['sets.update', 'sets.rename', 'sets.duplicate', 'sets.delete', 'sets.import', 'preset.save', 'preset.update', 'preset.rename', 'preset.duplicate', 'preset.delete', 'preset.import', 'preset.export', 'scripts.list', 'scripts.get', 'scripts.save', 'scripts.rename', 'scripts.delete', 'shot.update', 'shot.link', 'shot.export', 'shot.import']);
    for (const o of STORE_OPS) {
      expect(BUILTIN_OPS.find((b) => b.id === o.id), o.id).toBeDefined();
      expect(o.result, o.id).toBeDefined();
      expect(o.surfaces.includes('script'), o.id).toBe(o.effect === 'read' || o.effect === 'export');
      if (o.effect === 'write' && o.id !== 'shot.import') expect(o.undo, o.id).toBe('own');
    }
  });
});

describe('sets.*', () => {
  it('updates a plain set from the selection, re-evaluates a criteria set, or gives it a new query', async () => {
    const h = build();
    const u = await run('sets.update', { set: 'Pick' }, h.ctx);
    expect(val(u)).toMatchObject({ name: 'Pick', members: 1 });
    expect(h.sets[1]!.globalIds).toEqual(['C00000000000000000000C']);
    await undo(u);
    expect(h.sets[1]!.globalIds).toEqual(['B00000000000000000000B']);
    h.setSelection([]);
    expect(err(await run('sets.update', { set: 'Pick' }, h.ctx))).toContain('Nothing is selected');
    expect(val(await run('sets.update', { set: 'walls' }, h.ctx))['members']).toBe(1);
    const q = await run('sets.update', { set: 'Pick', query: "ifcClass = 'IfcPump'" }, h.ctx);
    expect(h.sets[1]).toMatchObject({ kind: 'criteria', globalIds: ['B00000000000000000000B'] });
    expect(q.ok).toBe(true);
    expect(err(await run('sets.update', { set: 'Pick', query: 'ifcClass = =' }, h.ctx))).toContain('query:');
    expect(err(await run('sets.update', { set: 'Nope' }, h.ctx))).toContain('No set called "Nope"');
  });
  it('renames, duplicates and deletes, each undoable', async () => {
    const h = build();
    expect(val(await run('sets.rename', { set: 'Pick', to: 'Walls' }, h.ctx))['name']).toBe('Walls 2');
    const d = await run('sets.duplicate', { set: 'Walls' }, h.ctx);
    expect(val(d)['name']).toBe('Walls copy');
    expect(h.sets.length).toBe(3);
    await undo(d);
    expect(h.sets.length).toBe(2);
    const del = await run('sets.delete', { set: 'Walls' }, h.ctx);
    expect(val(del)['sets']).toBe(1);
    await undo(del);
    expect(h.sets.map((s) => s.name)).toEqual(['Walls', 'Walls 2']);
  });
  it('imports a document and refuses a bad one', async () => {
    const h = build();
    const o = await run('sets.import', { document: { schema: 'xray-sets/1', model: 'm', sets: [{ name: 'New', globalIds: ['A00000000000000000000A'] }, { name: 'Pick', globalIds: [] }] } }, h.ctx);
    expect(val(o)['imported']).toBe(2);
    expect(h.sets.map((s) => s.name)).toEqual(['Walls', 'Pick', 'New']);
    await undo(o);
    expect(h.sets.length).toBe(2);
    expect(err(await run('sets.import', { document: { nope: 1 } }, h.ctx))).toContain('not a sets file');
  });
  it('is refused from a script', async () => {
    const h = build();
    expect(err(await run('sets.delete', { set: 'Pick' }, h.ctx, 'script'))).toContain('cannot run from a script');
  });
});

describe('preset.*', () => {
  it('saves, renames, updates, duplicates and deletes user presets, never built-in ones', async () => {
    const h = build();
    const s = await run('preset.save', { name: 'Mine', description: 'My look', sections: ['xray', 'nope'] }, h.ctx);
    expect(val(s)).toMatchObject({ name: 'Mine', missing: ['nope'] });
    expect(val(await run('preset.rename', { preset: 'mine', name: 'Look' }, h.ctx))['name']).toBe('Look');
    const u = await run('preset.update', { preset: 'Look', description: 'New text', recapture: true }, h.ctx);
    expect(val(u)['changed']).toEqual(['description', 'settings']);
    expect(findPreset(h.store.list(), 'Look')).toMatchObject({ description: 'New text', params: { recaptured: true }, base: 'defaults' });
    await undo(u);
    expect(findPreset(h.store.list(), 'Look')).toMatchObject({ description: 'My look' });
    expect(err(await run('preset.update', { preset: 'Look' }, h.ctx))).toContain('Give name');
    const dup = await run('preset.duplicate', { preset: 'Look' }, h.ctx);
    expect(val(dup)['name']).toBe('Look copy');
    const del = await run('preset.delete', { preset: 'Look copy' }, h.ctx);
    expect(h.store.userPresets().length).toBe(2 - 1);
    await undo(del);
    expect(h.store.userPresets().map((p: Preset) => p.name)).toEqual(['Look', 'Look copy']);
    expect(err(await run('preset.delete', { preset: 'coordination' }, h.ctx))).toContain('built-in');
    expect(err(await run('preset.rename', { preset: '1', name: 'x' }, h.ctx))).toContain('built-in');
    expect(err(await run('preset.delete', { preset: 'Nope' }, h.ctx))).toContain('no preset "Nope"');
    expect(val(await run('preset.duplicate', { preset: 'coordination' }, h.ctx))['name']).toBe('Coordination copy');
  });
  it('exports and imports', async () => {
    const h = build();
    expect(err(await run('preset.export', {}, h.ctx))).toContain('no saved presets');
    await run('preset.save', { name: 'Mine' }, h.ctx);
    const e = val(await run('preset.export', {}, h.ctx, 'script'));
    expect(e['presets']).toBe(1);
    expect(h.written[0]!.name).toMatch(/^xray-presets-\d{4}-\d{2}-\d{2}\.json$/);
    const doc = JSON.parse(h.written[0]!.data) as Record<string, unknown>;
    const imp = await run('preset.import', { document: doc }, h.ctx);
    expect(val(imp)['added']).toHaveLength(1);
    expect(h.store.userPresets().length).toBe(2);
    await undo(imp);
    expect(h.store.userPresets().length).toBe(1);
    expect(err(await run('preset.import', { document: { schema: 'wrong' } }, h.ctx))).toContain('not a presets file');
  });
});

describe('scripts.*', () => {
  it('lists and reads without touching the editor, scriptable', async () => {
    const h = build();
    expect(val(await run('scripts.list', {}, h.ctx, 'script'))).toMatchObject({ count: 1, scripts: [{ name: 'Walk' }] });
    expect(val(await run('scripts.get', { name: 'walk' }, h.ctx, 'script'))).toMatchObject({ name: 'Walk', text: 'say "hi"', lines: 1 });
    expect(err(await run('scripts.get', { name: 'Nope' }, h.ctx))).toContain('no saved script called "Nope"');
  });
  it('saves, replaces, renames and deletes with undo', async () => {
    const h = build();
    const s = await run('scripts.save', { name: 'Tour', text: 'wait 1 s' }, h.ctx);
    expect(val(s)).toMatchObject({ name: 'Tour', scripts: 2 });
    const r = await run('scripts.save', { name: 'tour', text: 'wait 2 s' }, h.ctx);
    expect(val(r)['name']).toBe('Tour');
    await undo(r);
    expect(findScript(h.doc, 'Tour')!.text).toBe('wait 1 s');
    await undo(s);
    expect(findScript(h.doc, 'Tour')).toBeUndefined();
    expect(err(await run('scripts.save', { name: 'x', text: '  ' }, h.ctx))).toContain('empty');
    const ren = await run('scripts.rename', { name: 'Walk', to: 'Stroll' }, h.ctx);
    expect(val(ren)['name']).toBe('Stroll');
    await undo(ren);
    expect(h.doc.scripts.map((x) => x.name)).toEqual(['Walk']);
    await run('scripts.save', { name: 'Other', text: 'x' }, h.ctx);
    expect(err(await run('scripts.rename', { name: 'Walk', to: 'Other' }, h.ctx))).toContain('already exists');
    const del = await run('scripts.delete', { name: 'Walk' }, h.ctx);
    expect(h.doc.scripts.map((x) => x.name)).toEqual(['Other']);
    await undo(del);
    expect(findScript(h.doc, 'Walk')!.text).toBe('say "hi"');
  });
});

describe('shot gaps', () => {
  it('updates from the view with undo, gives the link, exports and imports', async () => {
    const h = build();
    const u = await run('shot.update', { shot: 'Roof' }, h.ctx);
    expect(val(u)['name']).toBe('Roof');
    expect(h.shot.camera.v).toBe(2);
    await undo(u);
    expect(h.shot.camera.v).toBe(1);
    expect(val(await run('shot.link', { shot: 'Roof' }, h.ctx, 'script'))).toMatchObject({ name: 'Roof', url: 'https://x.test/#view=abc' });
    expect(err(await run('shot.link', { shot: 'Nope' }, h.ctx))).toContain('no shot called "Nope"');
    expect(val(await run('shot.export', {}, h.ctx, 'script'))).toMatchObject({ shots: 1 });
    expect(h.written[0]!.name).toMatch(/^xray-views-demo-\d{4}-\d{2}-\d{2}\.json$/);
    expect(val(await run('shot.import', {}, h.ctx))).toMatchObject({ added: 2, replaced: 1 });
    expect(err(await run('shot.import', { document: { nope: 1 } }, h.ctx))).toContain('not JSON');
  });
});
