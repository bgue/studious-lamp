// Implementations of the settings operators (`settingsOps.ts`). Results are data; facts hold counts only (a value may be a name).

import { SETTINGS_SCHEMA, exportSettingsDocument, importSettingsDocument } from '../settings/doc';
import { describeSetting, getSetting, listSettings, resetSettings, setSetting } from '../settings';
import type { OpContext, OpImpl, OpOutcome, OpValue, ViewerOpContext } from './types';

const app = (ctx: OpContext) => (ctx as ViewerOpContext).viewer.app;
const bad = (message: string): OpOutcome => ({ ok: false, error: { code: 'bad_params', message } });
const val = (v: unknown): OpValue => (v === undefined ? null : (JSON.parse(JSON.stringify(v)) as OpValue));

export const settingsGet: OpImpl<{ path: string }> = {
  execute(ctx, p) {
    const r = getSetting(app(ctx), p.path);
    if (!r.ok) return bad(r.error);
    return { ok: true, value: { path: r.path, value: val(r.value) }, summary: `${r.path} is ${JSON.stringify(r.value)}`, facts: {} };
  },
};

export const settingsList: OpImpl<{ prefix?: string; changed?: boolean }> = {
  execute(ctx, p) {
    let rows = listSettings(app(ctx), p.prefix ?? '');
    if (p.prefix && rows.length === 0) return bad(`No settings under "${p.prefix}".`);
    if (p.changed) rows = rows.filter((r) => r.changed);
    return { ok: true, value: { count: rows.length, settings: rows.map((r) => ({ path: r.path, value: val(r.value), default: val(r.default), changed: r.changed, type: r.type })) }, summary: `${rows.length} settings`, facts: { count: rows.length } };
  },
};

export const settingsDescribe: OpImpl<{ path: string }> = {
  execute(ctx, p) {
    const r = describeSetting(app(ctx), p.path);
    if (!r.ok) return bad(r.error);
    return { ok: true, value: JSON.parse(JSON.stringify(r.value)) as OpValue, summary: `${r.value.path}: ${r.value.type}`, facts: {} };
  },
};

export const settingsSet: OpImpl<{ path: string; value: OpValue; persist?: boolean }> = {
  execute(ctx, p) {
    const r = setSetting(app(ctx), p.path, p.value, { persist: p.persist !== false });
    if (!r.ok) return bad(r.error);
    return { ok: true, value: { path: r.path, value: val(r.value), ...(r.note ? { note: r.note } : {}) }, summary: `${r.path} is now ${JSON.stringify(r.value)}${r.note ? `. ${r.note}` : ''}`, facts: {} };
  },
};

export const settingsReset: OpImpl<{ path: string; persist?: boolean }> = {
  execute(ctx, p) {
    const r = resetSettings(app(ctx), p.path, { persist: p.persist !== false });
    if ('ok' in r) return bad(r.error);
    if (r.errors.length && r.reset.length === 0) return bad(r.errors[0]!);
    return { ok: true, value: { reset: r.reset, errors: r.errors }, summary: `Reset ${r.reset.length} setting${r.reset.length === 1 ? '' : 's'}${r.errors.length ? `, ${r.errors.length} failed` : ''}.`, facts: { reset: r.reset.length, failed: r.errors.length } };
  },
};

export const settingsExport: OpImpl<{ prefix?: string }> = {
  async execute(ctx, p) {
    const doc = exportSettingsDocument(app(ctx), p.prefix ?? '');
    const file = 'xray-settings.json';
    await ctx.io.write(file, `${JSON.stringify(doc, null, 2)}\n`, 'application/json');
    const count = Object.keys(doc.settings).length;
    return { ok: true, value: { file, count, settings: val(doc.settings) as { [k: string]: OpValue } }, summary: `Wrote ${file} (${count} setting${count === 1 ? '' : 's'}).`, facts: { count } };
  },
};

export const settingsImport: OpImpl<{ file?: { $file: string }; document?: { [k: string]: OpValue }; persist?: boolean }> = {
  async execute(ctx, p) {
    let doc: unknown = p.document;
    if (p.file) {
      try { doc = JSON.parse(new TextDecoder().decode((await ctx.io.read(p.file)).bytes)); } catch { return bad(`The file is not a ${SETTINGS_SCHEMA} document.`); }
    }
    if (doc === undefined) return bad('Give a file or a document.');
    const r = importSettingsDocument(app(ctx), doc, { persist: p.persist !== false });
    if ('error' in r) return bad(r.error);
    return { ok: true, value: { applied: r.applied, errors: r.errors, notes: r.notes }, summary: `Applied ${r.applied.length} setting${r.applied.length === 1 ? '' : 's'}${r.errors.length ? `, ${r.errors.length} not applied` : ''}.`, facts: { applied: r.applied.length, failed: r.errors.length } };
  },
};
