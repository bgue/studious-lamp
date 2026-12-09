// The storage keys of the settings: xray.s.<canonical path>, and the one-time move from the old keys (src/settings/stored.ts).
import { describe, expect, it } from 'vitest';
import { MemoryStorage } from '../src/selectionSets';
import { LEGACY_KEYS, STORED_PREFIX, legacyAlias, migrateOne, migrateStored, readStored, removeStored, storedKey, useStoredStorage, writeStored } from '../src/settings/stored';
import { findSetting, getSetting, setSetting, settingsRegistry } from '../src/settings';
import type { SettingDef } from '../src/settings';

/** A value that is not the default and passes the check of the definition. */
function other(d: SettingDef): unknown {
  switch (d.kind) {
    case 'boolean': return !d.default;
    case 'integer': return Math.max(d.min ?? 0, Math.min(d.max ?? 1e6, Number(d.default) + 7));
    case 'number': case 'angle': return Math.max(d.min ?? 0, Math.min(d.max ?? 1e6, Number(d.default) + 0.5 > (d.max ?? 1e6) ? Number(d.default) - 0.25 : Number(d.default) + 0.5));
    case 'enum': return d.values!.find((v) => v !== d.default)!;
    case 'text': return d.path === 'ui.sidebar.tab' || d.path === 'ui.dock.tab' ? 'sets' : d.path === 'film.record.size' ? '1280x720' : d.path === 'film.still.background' ? '#ffffff' : 'x';
    case 'list': return ['title'];
    default: return { a: 1 };
  }
}

/** The text an older version kept for a value. */
function oldRaw(path: string, v: unknown): string {
  const l = LEGACY_KEYS[path]!;
  if (l.field) return JSON.stringify({ [l.field]: l.field === 'dwell' ? v : v });
  switch (path) {
    case 'film.flythrough.panelOpen': return v ? 'open' : 'closed';
    case 'ui.help.enabled': return v ? 'on' : 'off';
    case 'fourd.minimizeGizmo': return v ? 'on' : 'off';
    case 'ui.properties.listOpen': return v ? '1' : '0';
    case 'ui.pointerMode': case 'model.units.length': return String(v);
    case 'issues.split.ratio': case 'scripts.task.maxSeconds': case 'ui.whatsNew.seen': return String(v);
    default: return JSON.stringify(v);
  }
}

const paths = Object.keys(LEGACY_KEYS);

describe('the stored key of a setting', () => {
  it('is xray.s. and the canonical path, with the value as JSON', () => {
    const s = new MemoryStorage();
    expect(storedKey('ui.sidebar.tab')).toBe(`${STORED_PREFIX}ui.sidebar.tab`);
    expect(writeStored('ui.sidebar.tab', 'sets', s)).toBe(true);
    expect(s.getItem('xray.s.ui.sidebar.tab')).toBe('"sets"');
    expect(readStored('ui.sidebar.tab', s)).toBe('sets');
    removeStored('ui.sidebar.tab', s);
    expect(readStored('ui.sidebar.tab', s)).toBeUndefined();
  });
  it('survives a storage that throws and a value that is not JSON', () => {
    const bad = { getItem: () => { throw new Error('blocked'); }, setItem: () => { throw new Error('blocked'); } };
    expect(readStored('ui.help.enabled', bad)).toBeUndefined();
    expect(writeStored('ui.help.enabled', false, bad)).toBe(false);
    const s = new MemoryStorage();
    s.setItem('xray.s.ui.help.enabled', '{nope');
    expect(readStored('ui.help.enabled', s)).toBeUndefined();
    expect(readStored('ui.help.enabled', null)).toBeUndefined();
  });
});

describe('every storage-backed setting has a table row and a registry alias', () => {
  it('the table names real settings and the docs list the old key as an alias', () => {
    for (const p of paths) {
      const f = findSetting(p);
      expect(f.ok, p).toBe(true);
      if (f.ok) expect(f.def.aliases, p).toContain(legacyAlias(p));
    }
  });
});

describe('migration from the old keys', () => {
  for (const path of paths) {
    const l = LEGACY_KEYS[path]!;
    const def = settingsRegistry.get(path)!;
    it(`${path} <- ${legacyAlias(path)}`, () => {
      const v = other(def);
      const s = new MemoryStorage();
      s.setItem(l.key, oldRaw(path, v));
      // a read finds the old value and moves it
      expect(readStored(path, s)).toEqual(v);
      expect(JSON.parse(s.getItem(storedKey(path))!)).toEqual(v);
      expect(s.getItem(l.key)).toBeNull();
      // again: nothing moves, nothing changes
      const before = JSON.stringify([...s.map]);
      expect(migrateOne(path, s)).toBeUndefined();
      expect(migrateStored(s)).toBe(0);
      expect(JSON.stringify([...s.map])).toBe(before);
      // a later old key does not override the new value
      s.setItem(l.key, oldRaw(path, def.default));
      expect(readStored(path, s)).toEqual(v);
    });
    // Live and params settings answer from the running viewer; the storage ones are read here.
    it.skipIf(def.backend.kind !== 'storage')(`${path}: the settings API reads the old value and an old name still finds it`, () => {
      const v = other(def);
      const s = new MemoryStorage();
      useStoredStorage(s);
      try {
        s.setItem(l.key, oldRaw(path, v));
        expect(getSetting(null, legacyAlias(path)!)).toEqual({ ok: true, path, value: v });
        expect(setSetting(null, path, def.default).ok).toBe(true);
        expect(JSON.parse(s.getItem(storedKey(path))!)).toEqual(def.default);
      } finally { useStoredStorage(undefined); }
    });
  }

  it('moves a field out of a shared object and removes the key with the last field', () => {
    const s = new MemoryStorage();
    s.setItem('xray.sidebar', JSON.stringify({ collapsed: true, tab: 'sets', other: 1 }));
    expect(migrateStored(s)).toBe(2);
    expect(JSON.parse(s.getItem('xray.sidebar')!)).toEqual({ other: 1 }); // what no setting claims stays
    expect(readStored('ui.sidebar.collapsed', s)).toBe(true);
    expect(readStored('ui.sidebar.tab', s)).toBe('sets');
    s.setItem('xray.dock', JSON.stringify({ collapsed: false, tab: '4d' }));
    migrateStored(s);
    expect(s.getItem('xray.dock')).toBeNull();
  });
  it('migrates the facet switches one by one', () => {
    const s = new MemoryStorage();
    s.setItem('xray.classify.facets.on.v1', JSON.stringify({ trade: false, phase: true }));
    expect(migrateStored(s)).toBe(2);
    expect(readStored('classify.facets.trade', s)).toBe(false);
    expect(readStored('classify.facets.phase', s)).toBe(true);
    expect(s.getItem('xray.classify.facets.on.v1')).toBeNull();
  });
  it('ignores a broken old value and keeps it', () => {
    const s = new MemoryStorage();
    s.setItem('xray.keynav', '{broken');
    expect(migrateStored(s)).toBe(0);
    expect(s.getItem('xray.keynav')).toBe('{broken');
  });
  it('does not touch secrets or collections', () => {
    const s = new MemoryStorage();
    for (const k of ['xray.classify.apiKey', 'xray.map.apiKey', 'xray.map.customUrl', 'xray.views.model', 'xray.sets.model', 'xray.flythroughs.k', 'xray.presets']) s.setItem(k, '"x"');
    expect(migrateStored(s)).toBe(0);
    expect(s.map.size).toBe(7);
    expect(paths.some((p) => /apiKey|customUrl|token/i.test(p))).toBe(false);
  });
});
