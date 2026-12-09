// The settings document `xray-settings/1`: { schema, settings: { "<canonical path>": value } }. Flat, only the values that differ from the
// defaults. Secrets are never in it (none is a setting), and neither is state that cannot be set from a file.

import { findSetting, listSettings, setSetting } from './index';
import { SECRET_NAME } from './exclusions';
import { settingsRegistry } from './registry';
import type { SettingsApp } from './types';

export const SETTINGS_SCHEMA = 'xray-settings/1';

export interface SettingsDocument { schema: typeof SETTINGS_SCHEMA; settings: Record<string, unknown> }

export function exportSettingsDocument(app: SettingsApp | null, prefix = ''): SettingsDocument {
  const settings: Record<string, unknown> = {};
  for (const s of listSettings(app, prefix)) {
    const d = settingsRegistry.get(s.path)!;
    if (d.transient || !s.changed) continue;
    settings[s.path] = s.value;
  }
  return { schema: SETTINGS_SCHEMA, settings };
}

export interface ImportReport { applied: string[]; errors: string[]; notes: string[] }

/** Apply a document. A path may be a canonical one or an old name; each failure is reported and the rest still applies. */
export function importSettingsDocument(app: SettingsApp | null, doc: unknown, o: { persist?: boolean } = {}): ImportReport | { error: string } {
  if (!doc || typeof doc !== 'object' || Array.isArray(doc)) return { error: 'The settings document must be an object.' };
  const d = doc as Record<string, unknown>;
  if (d['schema'] !== SETTINGS_SCHEMA) return { error: `The settings document must have schema "${SETTINGS_SCHEMA}".` };
  const map = d['settings'];
  if (!map || typeof map !== 'object' || Array.isArray(map)) return { error: 'The settings document needs a "settings" object of path to value.' };
  const rep: ImportReport = { applied: [], errors: [], notes: [] };
  for (const [path, value] of Object.entries(map as Record<string, unknown>)) {
    const f = findSetting(path);
    if (!f.ok) { rep.errors.push(f.error); continue; }
    if (f.def.transient) { rep.errors.push(`${f.canonical}: cannot be set from a file.`); continue; }
    if (SECRET_NAME.test(f.canonical) && !f.canonical.startsWith('keys.')) { rep.errors.push(`${f.canonical}: secrets are never imported.`); continue; }
    const r = setSetting(app, f.canonical, value, o);
    if (r.ok) { rep.applied.push(r.path); if (r.note) rep.notes.push(`${r.path}: ${r.note}`); } else rep.errors.push(r.error);
  }
  return rep;
}
