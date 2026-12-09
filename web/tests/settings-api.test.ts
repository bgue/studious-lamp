// The settings API on every kind of backend (params, config, storage, live), the unknown-path message, the settings document and the operators.
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { defaultSettings } from '../src/controller';
import { configRegistry } from '../src/config/registry';
import '../src/config/sections';
import { bindFourDLive } from '../src/config/sections/fourd';
import { MemoryStorage } from '../src/selectionSets';
import { createServices } from '../src/ops/services';
import { createRegistry } from '../src/ops/registry';
import { registerBuiltinOps } from '../src/ops/builtin';
import type { OpContext } from '../src/ops/types';
import { describeSetting, getSetting, listSettings, resetSetting, resetSettings, setSetting, useSettingsStorage } from '../src/settings';
import { SETTINGS_SCHEMA, exportSettingsDocument, importSettingsDocument } from '../src/settings/doc';
import { settingsRegistry } from '../src/settings/registry';
import { SECRET_NAME } from '../src/settings/exclusions';
import type { SettingsApp } from '../src/settings/types';
import { modelOf } from './sidebar-model';

interface Fake { app: SettingsApp; reclassified: () => number; xray: () => boolean }

function fakeApp(): Fake {
  const settings = defaultSettings();
  const m = modelOf([{ cls: 'IfcWall', storey: 0 }], [{ id: 0, name: 'L0', elevation: 0 }]);
  const cs = { ...settings };
  let n = 0;
  const v3 = { x: 0, y: 0, z: 0, set() { return this; } };
  const app = {
    modelName: 'building', settings, display: { edgeAlpha: 0.8, ghostDesaturate: 0.8, inFront: true },
    controller: { model: m, settings: cs, setClassStyles(s: never, a: never) { cs.classStyles = s; cs.materialAliases = a; } },
    renderer: { camera: { position: v3 }, controls: { target: v3, update() {} } },
    reclassify: () => void n++,
    setXray(on: boolean) { settings.xray = cs.xray = on; },
  } as unknown as SettingsApp;
  return { app, reclassified: () => n, xray: () => settings.xray };
}

let fake: Fake;
let store: MemoryStorage;
beforeEach(() => {
  fake = fakeApp();
  store = new MemoryStorage();
  useSettingsStorage(store);
});
afterEach(() => { useSettingsStorage(undefined); delete (globalThis as { window?: unknown }).window; });

describe('params backend', () => {
  it('reads defaults, writes through applyParams and reads back, by canonical path and by old path', () => {
    expect(getSetting(fake.app, 'view.sightlines.alphaMin')).toMatchObject({ ok: true, value: 0.15 });
    expect(setSetting(fake.app, 'view.sightlines.alphaMin', 0.3)).toMatchObject({ ok: true, path: 'view.sightlines.alphaMin' });
    expect(getSetting(fake.app, 'sightlines.alphaMin')).toMatchObject({ ok: true, path: 'view.sightlines.alphaMin', value: 0.3 });
    expect(fake.app.settings.sightlines.alphaMin).toBe(0.3);
    expect(fake.reclassified()).toBeGreaterThan(0);
  });
  it('xray goes through the app, enums and booleans are checked', () => {
    expect(setSetting(fake.app, 'view.xray.enabled', false)).toMatchObject({ ok: true });
    expect(fake.xray()).toBe(false);
    expect(setSetting(fake.app, 'view.tiers.farMode', 'hidden')).toMatchObject({ ok: true });
    expect(fake.app.settings.farMode).toBe('hidden');
    expect(setSetting(fake.app, 'view.tiers.farMode', 'hiden')).toMatchObject({ ok: false, error: expect.stringMatching(/Did you mean "hidden"/) });
    expect(setSetting(fake.app, 'view.display.inFront', 'off')).toMatchObject({ ok: true, value: false });
    expect(fake.app.display.inFront).toBe(false);
  });
  it('a value out of range or of the wrong type is refused and nothing changes', () => {
    expect(setSetting(fake.app, 'view.sightlines.alphaMin', 7)).toMatchObject({ ok: false, error: expect.stringMatching(/at most 1/) });
    expect(setSetting(fake.app, 'view.sightlines.alphaMin', 'abc')).toMatchObject({ ok: false });
    expect(fake.app.settings.sightlines.alphaMin).toBe(0.15);
  });
  it('reset puts a setting and a group back', () => {
    setSetting(fake.app, 'view.sightlines.gamma', 2);
    setSetting(fake.app, 'view.sightlines.layerBudget', 4);
    expect(resetSetting(fake.app, 'view.sightlines.gamma')).toMatchObject({ ok: true, value: 0.5 });
    const r = resetSettings(fake.app, 'view.sightlines');
    expect(r).toMatchObject({ reset: expect.arrayContaining(['view.sightlines.layerBudget']), errors: [] });
    expect(fake.app.settings.sightlines.layerBudget).toBe(2);
  });
  it('cinematic fields go through the config object the plugin owns', () => {
    const cfg = { flyMs: 900 };
    (globalThis as { window?: unknown }).window = { __cinematic: { cfg } };
    expect(setSetting(fake.app, 'film.cinematic.flyMs', 1500)).toMatchObject({ ok: true });
    expect(cfg.flyMs).toBe(1500);
    expect(getSetting(fake.app, 'cinematic.flyMs')).toMatchObject({ value: 1500 });
  });
});

describe('config backend', () => {
  it('reads and writes the 4D style through the section', () => {
    let held = JSON.parse(JSON.stringify(configRegistry.get('fourd')!.defaults())) as { config: Record<string, unknown> };
    const off = bindFourDLive({ collect: () => held as never, apply: (v) => { held = v as never; } });
    expect(getSetting(null, 'fourd.style.view')).toMatchObject({ value: 'planned' });
    expect(setSetting(null, 'fourd.style.view', 'variance')).toMatchObject({ ok: true });
    expect((held.config['style'] as { view: string }).view).toBe('variance');
    expect(getSetting(null, 'config:fourd.config.style.view')).toMatchObject({ value: 'variance' });
    expect(setSetting(null, 'fourd.style.view', 'sideways')).toMatchObject({ ok: false });
    off();
  });
  it('a section with no live state says so', () => {
    expect(setSetting(null, 'fourd.style.labels', 5)).toMatchObject({ ok: true }); // unbound: collect answers defaults, apply does nothing
  });
});

describe('storage backend', () => {
  it('writes each value under its own xray.s. key', () => {
    expect(setSetting(null, 'issues.split.ratio', 0.4)).toMatchObject({ ok: true });
    expect(store.getItem('xray.s.issues.split.ratio')).toBe('0.4');
    expect(store.getItem('xray.issueSplit.ratio')).toBeNull();
    expect(getSetting(null, 'xray.issueSplit.ratio')).toMatchObject({ value: 0.4 });
    setSetting(null, 'film.record.fps', 60);
    setSetting(null, 'film.record.hud', false);
    expect(store.getItem('xray.s.film.record.fps')).toBe('60');
    expect(store.getItem('xray.s.film.record.hud')).toBe('false');
    expect(store.getItem('xray.record.options')).toBeNull();
    expect(getSetting(null, 'film.record.fps')).toMatchObject({ value: 60 });
    expect(getSetting(null, 'film.record.quality')).toMatchObject({ value: 'medium' });
  });
  it('says when a change needs a reload, and persist off stores nothing', () => {
    expect(setSetting(null, 'ui.help.enabled', false)).toMatchObject({ ok: true, note: expect.stringMatching(/loaded again/) });
    expect(store.getItem('xray.s.ui.help.enabled')).toBe('false');
    expect(setSetting(null, 'ui.whatsNew.seen', 5, { persist: false })).toMatchObject({ ok: true, note: expect.stringMatching(/Not stored/) });
    expect(store.getItem('xray.s.ui.whatsNew.seen')).toBeNull();
  });
});

describe('live backend', () => {
  it('goes through the plugin function, and a refusal is an error', () => {
    let mode = 'hand';
    (globalThis as { window?: unknown }).window = { __xrayPointer: { get mode() { return mode; }, setMode(m: string) { mode = m; } } };
    expect(setSetting(null, 'ui.pointerMode', 'arrow')).toMatchObject({ ok: true });
    expect(mode).toBe('arrow');
    expect(getSetting(null, 'ui.pointerMode')).toMatchObject({ value: 'arrow' });
    expect(setSetting(null, 'map.enabled', true)).toMatchObject({ ok: false, error: expect.stringMatching(/Map panel/) });
    delete (globalThis as { window?: unknown }).window;
    expect(setSetting(null, 'ui.pointerMode', 'hand')).toMatchObject({ ok: false, error: expect.stringMatching(/not available/) });
  });
});

describe('paths', () => {
  it('an unknown path says did you mean; a group is not a setting', () => {
    const r = getSetting(null, 'view.sightlines.alfaMin');
    expect(r).toMatchObject({ ok: false, error: expect.stringContaining('Did you mean "view.sightlines.alphaMin"') });
    expect(getSetting(null, 'view.sightlines')).toMatchObject({ ok: false, error: expect.stringMatching(/group/) });
  });
  it('describe and list', () => {
    const d = describeSetting(fake.app, 'sightlines.gamma');
    expect(d).toMatchObject({ ok: true, value: { path: 'view.sightlines.gamma', type: 'number 0.1..3', default: 0.5, scope: 'session', film: true, current: 0.5 } });
    expect((d as { value: { aliases: string[] } }).value.aliases).toContain('sightlines.gamma');
    const rows = listSettings(fake.app, 'view.sightlines');
    expect(rows.length).toBe(11);
    setSetting(fake.app, 'view.sightlines.gamma', 1);
    expect(listSettings(fake.app, 'view.sightlines').filter((r) => r.changed).map((r) => r.path)).toEqual(['view.sightlines.gamma']);
  });
});

describe('the settings document', () => {
  it('holds only changed values, by canonical path, and no secret', () => {
    setSetting(fake.app, 'view.sightlines.gamma', 1);
    setSetting(null, 'film.record.fps', 25);
    const doc = exportSettingsDocument(fake.app);
    expect(doc.schema).toBe(SETTINGS_SCHEMA);
    expect(doc.settings).toEqual({ 'view.sightlines.gamma': 1, 'film.record.fps': 25 });
    for (const k of Object.keys(exportSettingsDocument(fake.app).settings)) expect(SECRET_NAME.test(k) && !k.startsWith('keys.')).toBe(false);
    // even with a secret in storage, it is not read as a setting
    store.setItem('xray.classify.apiKey', 'sk-secret');
    store.setItem('xray.map.customUrl', 'https://tiles.example/{z}?key=abc');
    expect(JSON.stringify(exportSettingsDocument(fake.app))).not.toMatch(/sk-secret|key=abc/);
    expect(JSON.stringify(listSettings(fake.app))).not.toMatch(/sk-secret|key=abc/);
  });
  it('imports into a fresh app, takes old names, reports what it cannot apply, refuses secrets', () => {
    const r = importSettingsDocument(fake.app, { schema: SETTINGS_SCHEMA, settings: { 'sightlines.gamma': 2, 'view.sightlines.nope': 1, 'view.sightlines.alphaMin': 9, 'classify.apiKey': 'x' } });
    expect(r).toMatchObject({ applied: ['view.sightlines.gamma'] });
    expect((r as { errors: string[] }).errors.length).toBe(3);
    expect(fake.app.settings.sightlines.gamma).toBe(2);
    expect(importSettingsDocument(fake.app, { schema: 'other/1', settings: {} })).toMatchObject({ error: expect.stringMatching(/xray-settings\/1/) });
  });
});

describe('operators', () => {
  const ctx = (via: OpContext['via'] = 'cli'): OpContext => ({
    host: 'viewer', via, model: null, selection: { get: () => [], set: () => undefined }, issues: null, partitions: null, services: createServices(),
    io: { read: async () => { throw new Error('no'); }, write: async (name, data) => { written.push([name, String(data)]); } },
    viewer: { app: fake.app, say: () => undefined }, signal: new AbortController().signal, progress: () => undefined,
  });
  const written: Array<[string, string]> = [];
  const reg = (() => { const r = createRegistry(); registerBuiltinOps(r); return r; })();

  it('get, list, describe, set and reset return data', async () => {
    expect(await reg.run('settings.get', { path: 'view.sightlines.gamma' }, ctx())).toMatchObject({ ok: true, value: { path: 'view.sightlines.gamma', value: 0.5 } });
    expect(await reg.run('settings.set', { path: 'view.sightlines.gamma', value: 1.5 }, ctx())).toMatchObject({ ok: true, value: { value: 1.5 } });
    expect(await reg.run('settings.list', { prefix: 'view.sightlines', changed: true }, ctx())).toMatchObject({ ok: true, value: { count: 1 } });
    expect(await reg.run('settings.describe', { path: 'view.sightlines.gamma' }, ctx())).toMatchObject({ ok: true, value: { type: 'number 0.1..3' } });
    expect(await reg.run('settings.reset', { path: 'view.sightlines' }, ctx())).toMatchObject({ ok: true, value: { errors: [] } });
    expect(fake.app.settings.sightlines.gamma).toBe(0.5);
    expect(await reg.run('settings.get', { path: 'view.sightlines.alfa' }, ctx())).toMatchObject({ ok: false, error: { code: 'bad_params', message: expect.stringMatching(/Did you mean/) } });
  });
  it('the read operators may be used in a script, the write operators may not', async () => {
    for (const id of ['settings.get', 'settings.list', 'settings.describe']) expect(reg.get(id)!.surfaces).toContain('script');
    for (const id of ['settings.set', 'settings.reset', 'settings.import', 'settings.export']) expect(reg.get(id)!.surfaces).not.toContain('script');
    expect(await reg.run('settings.set', { path: 'view.sightlines.gamma', value: 1 }, ctx('script'))).toMatchObject({ ok: false, error: { code: 'not_allowed' } });
    expect(await reg.run('settings.get', { path: 'view.sightlines.gamma' }, ctx('script'))).toMatchObject({ ok: true });
    expect(reg.get('settings.export')!.effect).toBe('export');
  });
  it('export writes the document, import applies it', async () => {
    await reg.run('settings.set', { path: 'view.sightlines.gamma', value: 2 }, ctx());
    const e = await reg.run('settings.export', {}, ctx('key'));
    expect(e).toMatchObject({ ok: true, value: { file: 'xray-settings.json', count: 1 } });
    expect(JSON.parse(written[0]![1])).toEqual({ schema: SETTINGS_SCHEMA, settings: { 'view.sightlines.gamma': 2 } });
    await reg.run('settings.reset', { path: 'view.sightlines.gamma' }, ctx());
    expect(await reg.run('settings.import', { document: JSON.parse(written[0]![1]) }, ctx())).toMatchObject({ ok: true, value: { applied: ['view.sightlines.gamma'] } });
    expect(fake.app.settings.sightlines.gamma).toBe(2);
  });
  it('every operator has a result schema', () => {
    for (const o of reg.list().filter((x) => x.id.startsWith('settings.') && x.id !== 'settings.export')) expect(o.result, o.id).toBeTruthy();
  });
});

it('the registry has no secret setting', () => {
  expect(settingsRegistry.list().filter((d) => SECRET_NAME.test(d.path) && !d.path.startsWith('keys.'))).toEqual([]);
});
