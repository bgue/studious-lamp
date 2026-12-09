// The settings API: one way to read, write, list and describe any setting by its canonical path, whatever store it lives in.
// Operators (src/ops/settingsOps.ts), the script compiler and the settings document use it.

import { checkField, fieldTypeText, parseField } from '../registry/field';
import { makeReader, readSetting, writeSetting } from './backends';
import { settingsRegistry } from './registry';
import { suggestPaths } from './suggest';
import type { SettingDef, SettingsApp } from './types';

export { settingsRegistry } from './registry';
export { useSettingsStorage } from './backends';
export type { SettingDef, SettingsApp } from './types';

export type Err = { ok: false; error: string };
export type Found = { ok: true; def: SettingDef; canonical: string; viaAlias: boolean };

/** Find a setting by canonical path or alias (old params path, config path, storage key), ignoring case and spaces at the ends. */
export function findSetting(path: string): Found | Err {
  const p = String(path ?? '').trim();
  let def = settingsRegistry.get(p);
  if (!def) {
    const low = p.toLowerCase();
    const hit = settingsRegistry.list().find((d) => d.path.toLowerCase() === low || (d.aliases ?? []).some((a) => a.toLowerCase() === low));
    def = hit;
  }
  if (def) return { ok: true, def, canonical: def.path, viaAlias: def.path !== p };
  if (settingsRegistry.list(p).length > 0) return { ok: false, error: `"${p}" is a group of settings, not one setting. Use settings.list to see them.` };
  const near = suggestPaths(settingsRegistry, p);
  return { ok: false, error: `There is no setting "${p}".${near.length ? ` Did you mean ${near.map((n) => `"${n}"`).join(' or ')}?` : ' Use settings.list to see the paths.'}` };
}

const same = (a: unknown, b: unknown): boolean => JSON.stringify(a) === JSON.stringify(b);

export interface Described {
  path: string; type: string; default: unknown; min?: number; max?: number; unit?: string; values?: readonly string[];
  help: string; label: string; scope: string; film: boolean; aliases: string[]; backend: string; current?: unknown;
}

export function describeSetting(app: SettingsApp | null, path: string): { ok: true; value: Described } | Err {
  const f = findSetting(path);
  if (!f.ok) return f;
  const d = f.def;
  const cur = readSetting(app, d);
  return {
    ok: true,
    value: {
      path: d.path, type: fieldTypeText(d), default: d.default, label: d.label, help: d.help ?? '', scope: d.scope ?? 'user', film: !!d.film, aliases: [...(d.aliases ?? [])], backend: d.backend.kind,
      ...(d.min !== undefined ? { min: d.min } : {}), ...(d.max !== undefined ? { max: d.max } : {}), ...(d.unit ? { unit: d.unit } : {}), ...(d.values ? { values: d.values } : {}),
      current: cur === undefined ? d.default : cur,
    },
  };
}

export function getSetting(app: SettingsApp | null, path: string): { ok: true; path: string; value: unknown } | Err {
  const f = findSetting(path);
  if (!f.ok) return f;
  const v = readSetting(app, f.def);
  return { ok: true, path: f.canonical, value: v === undefined ? f.def.default : v };
}

export interface ListedSetting { path: string; value: unknown; default: unknown; changed: boolean; type: string }

export function listSettings(app: SettingsApp | null, prefix = ''): ListedSetting[] {
  const reader = makeReader(app);
  const canon = prefix ? (settingsRegistry.canonical(prefix) ?? prefix) : '';
  return settingsRegistry.list(canon).map((d) => {
    const v = reader.read(d);
    const value = v === undefined ? d.default : v;
    return { path: d.path, value, default: d.default, changed: !same(value, d.default), type: fieldTypeText(d) };
  });
}

/** Check a value (typed, or text for a form or the CLI) against the definition. */
export function checkSettingValue(def: SettingDef, value: unknown): { ok: true; value: unknown } | Err {
  const textual = typeof value === 'string' && !['text', 'enum', 'colour'].includes(def.kind);
  const r = textual ? parseField(def, value as string) : checkField(def, value);
  return r.ok ? { ok: true, value: r.value } : { ok: false, error: r.error };
}

export interface SetOptions { persist?: boolean }
export type SetResult = { ok: true; path: string; value: unknown; note?: string } | Err;

export function setSetting(app: SettingsApp | null, path: string, value: unknown, o: SetOptions = {}): SetResult {
  const f = findSetting(path);
  if (!f.ok) return f;
  const c = checkSettingValue(f.def, value);
  if (!c.ok) return c;
  const w = writeSetting(app, f.def, c.value, { persist: o.persist !== false });
  if (w.error) return { ok: false, error: w.error };
  return { ok: true, path: f.canonical, value: c.value, ...(w.note ? { note: w.note } : {}) };
}

/** Put one setting back to its default. */
export function resetSetting(app: SettingsApp | null, path: string, o: SetOptions = {}): SetResult {
  const f = findSetting(path);
  if (!f.ok) return f;
  return setSetting(app, f.canonical, JSON.parse(JSON.stringify(f.def.default ?? null)), o);
}

/** Reset a path or a group (a prefix). Transient settings are skipped. Returns what was reset and what failed. */
export function resetSettings(app: SettingsApp | null, pathOrPrefix: string, o: SetOptions = {}): { reset: string[]; errors: string[] } | Err {
  const f = findSetting(pathOrPrefix);
  const defs = f.ok ? [f.def] : settingsRegistry.list(pathOrPrefix.trim());
  if (!f.ok && defs.length === 0) return f;
  const reset: string[] = [];
  const errors: string[] = [];
  for (const d of defs) {
    if (d.transient) continue;
    const r = resetSetting(app, d.path, o);
    if (r.ok) reset.push(d.path); else errors.push(r.error);
  }
  return { reset, errors };
}
