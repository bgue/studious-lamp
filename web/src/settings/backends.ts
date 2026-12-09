// Reading and writing a setting through the store it lives in today. Params: collectParams / applyParams (the Parameters tab updates as it
// does for a document import). Config: the section's collect and apply. Storage: localStorage. Live: the plugin's own functions.

import { configRegistry } from '../config/registry';
import { PARAMS_SCHEMA, applyParams, collectParams } from '../ui/params';
import type { ParamsApp } from '../ui/params';
import { getPath, setPath } from '../registry/field';
import { browserStore, readStored, useStoredStorage, writeStored } from './stored';
import type { SettingDef, SettingsApp } from './types';

const clone = <T>(v: T): T => (v === undefined ? v : (JSON.parse(JSON.stringify(v)) as T));

export const useSettingsStorage = useStoredStorage;

/** A snapshot of the params document, shared by the reads of one call (collecting it is the costly part). */
export interface Reader { read(def: SettingDef): unknown }

export function makeReader(app: SettingsApp | null): Reader {
  let doc: unknown;
  const params = (): unknown => {
    if (doc === undefined) {
      try { doc = app ? collectParams(app as unknown as ParamsApp) : null; } catch { doc = null; }
    }
    return doc;
  };
  return { read: (def) => readOne(app, def, params) };
}

function readOne(app: SettingsApp | null, def: SettingDef, params: () => unknown): unknown {
  const b = def.backend;
  switch (b.kind) {
    case 'params': return getPath(params(), b.path);
    case 'config': {
      const sec = configRegistry.get(b.section);
      if (!sec?.collect) return undefined;
      try { return getPath(sec.collect(), b.path); } catch { return undefined; }
    }
    case 'storage': return readStored(def.path);
    case 'live': try { return b.get(app); } catch { return undefined; }
  }
}

export const readSetting = (app: SettingsApp | null, def: SettingDef): unknown => makeReader(app).read(def);

const RECLASSIFY = new Set(['classification', 'sightlines', 'farMode', 'tiers', 'tiersMode', 'xray']);

/** Write one value. Returns an error text, or nothing; `note` says what the caller should tell the user. */
export function writeSetting(app: SettingsApp | null, def: SettingDef, v: unknown, o: { persist: boolean }): { error?: string; note?: string } {
  const b = def.backend;
  switch (b.kind) {
    case 'params': {
      if (!app) return { error: `${def.path} needs the viewer.` };
      if (b.path === 'xray' && typeof v === 'boolean') { app.setXray(v); return {}; }
      const doc: Record<string, unknown> = { schema: PARAMS_SCHEMA };
      setPath(doc, b.path, clone(v));
      const root = b.path.split('.')[0]!;
      const bad = applyParams(app as unknown as ParamsApp, doc, { reclassify: RECLASSIFY.has(root), skipCamera: true });
      if (root === 'cinematic') (globalThis as unknown as { __cinematic?: { refreshFromConfig?(): void } }).__cinematic?.refreshFromConfig?.();
      if (bad.length) return { error: `${def.path}: the viewer did not take it (${bad.slice(0, 3).join(', ')}).` };
      return {};
    }
    case 'config': {
      const sec = configRegistry.get(b.section);
      if (!sec?.collect || !sec.apply) return { error: `${def.path}: the ${b.section} section has no live state in this viewer.` };
      const whole = clone(sec.collect()) as Record<string, unknown>;
      setPath(whole, b.path, clone(v));
      const issues = sec.validate(whole, b.section).filter((i) => i.severity === 'error');
      if (issues.length) return { error: `${def.path}: ${issues[0]!.message}` };
      try { sec.apply(whole); } catch (e) { return { error: `${def.path}: ${e instanceof Error ? e.message : 'could not apply'}` }; }
      return {};
    }
    case 'storage': {
      if (!o.persist) return { note: 'Not stored (persist is off).' };
      if (!browserStore()) return { error: `${def.path}: this browser gives no storage.` };
      if (!writeStored(def.path, v)) return { error: `${def.path}: could not write to storage.` };
      return b.reload ? { note: 'Stored. It takes effect when the page is loaded again.' } : {};
    }
    case 'live': {
      const e = b.set(app, v);
      return typeof e === 'string' ? { error: `${def.path}: ${e}` } : {};
    }
  }
}
