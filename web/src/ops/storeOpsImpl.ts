// Implementation of the store managers (storeOps.ts). Each goes through the service of the feature (sets, presets, script, views), which is the code
// the panel uses; each edit returns the inverse for `ops.undoLast`.

import { PRESETS_SCHEMA } from '../presets/model';
import type { Preset } from '../presets/model';
import type { SelectionSet } from '../selectionSets';
import type { SetEdit } from '../setsEdit';
import type { OpContext, OpImpl, OpOutcome, OpValue, ServiceMap } from './types';
import { fail, ok, plural } from './opKit';

const isFail = (x: unknown): x is OpOutcome => typeof x === 'object' && x !== null && 'ok' in x;
const missing = (what: string): OpOutcome => fail(`${what} is not available.`, 'poll_refused');
const today = (): string => new Date().toISOString().slice(0, 10);

/** The text of a file parameter or of a document parameter (null: nothing given). The viewer's picker opens for an empty file reference. */
async function textOf(ctx: OpContext, p: { file?: { $file: string }; document?: Record<string, OpValue> }): Promise<string | OpOutcome> {
  if (p.document) return JSON.stringify(p.document);
  try { return new TextDecoder().decode((await ctx.io.read(p.file ?? { $file: '' })).bytes); } catch (e) {
    return ctx.viewer && !p.file ? { ok: false, error: { code: 'cancelled', message: 'No file was chosen.' } } : fail(`file: ${e instanceof Error ? e.message : 'could not be read'}`, 'bad_params');
  }
}

// ---------------------------------------------------------------- selection sets

function setEdit(edit: (p: never) => SetEdit): OpImpl<never> {
  return {
    execute(ctx, p) {
      const sets = ctx.services.get('sets');
      if (!sets) return missing('The sets');
      const r = sets.manage(edit(p));
      if (!r.ok) return fail(r.message, 'bad_params');
      const before = r.before as SelectionSet[];
      return { ...ok(`${r.message}`, { members: r.members }, { name: r.name, members: r.members, sets: sets.list().length, ...(r.count > 1 || !r.name ? { imported: r.count } : {}) }), undo: () => sets.restore(before) };
    },
  };
}
export const setsUpdate = setEdit((p: { set: string; query?: string }) => ({ kind: 'update', name: p.set, ...(p.query !== undefined ? { query: p.query } : {}) })) as OpImpl;
export const setsRename = setEdit((p: { set: string; to: string }) => ({ kind: 'rename', name: p.set, to: p.to })) as OpImpl;
export const setsDuplicate = setEdit((p: { set: string }) => ({ kind: 'duplicate', name: p.set })) as OpImpl;
export const setsDelete = setEdit((p: { set: string }) => ({ kind: 'delete', name: p.set })) as OpImpl;

export const setsImport: OpImpl<{ file?: { $file: string }; document?: Record<string, OpValue> }> = {
  async execute(ctx, p) {
    const sets = ctx.services.get('sets');
    if (!sets) return missing('The sets');
    const text = await textOf(ctx, p);
    if (isFail(text)) return text;
    const r = sets.manage({ kind: 'import', text });
    if (!r.ok) return fail(r.message, 'bad_params');
    const before = r.before as SelectionSet[];
    return { ...ok(r.message, { imported: r.count }, { imported: r.count, sets: sets.list().length }), undo: () => sets.restore(before) };
  },
};

// ---------------------------------------------------------------- presets

function presetOf(ctx: OpContext, key: string): { api: ServiceMap['presets']; preset: Preset } | OpOutcome {
  const api = ctx.services.get('presets');
  if (!api) return missing('Presets');
  const n = Number(key);
  const rows = api.list();
  const row = rows.find((r) => r.id === key) ?? rows.find((r) => r.name.toLowerCase() === key.toLowerCase()) ?? (Number.isInteger(n) ? rows.find((r) => r.key === String(n)) : undefined);
  const preset = row ? api.get(row.id) : undefined;
  if (!preset) return fail(`preset: no preset "${key}". The user presets are ${rows.filter((r) => !r.builtIn).map((r) => `"${r.name}"`).slice(0, 8).join(', ') || 'none yet'}.`, 'bad_params');
  return { api, preset };
}
const userOnly = (preset: Preset, verb: string): OpOutcome | null => (preset.builtIn ? fail(`"${preset.name}" is a built-in preset and cannot be ${verb}. Copy it with preset.duplicate first.`, 'bad_params') : null);
/** Put a preset back after it was removed or changed (its id is free again). */
const reinstate = (api: ServiceMap['presets'], preset: Preset, current?: string): void => {
  if (current) api.remove(current);
  api.importJson(JSON.stringify({ schema: PRESETS_SCHEMA, presets: [preset] }));
};
const presetValue = (p: Preset, count: number): Record<string, OpValue> => ({ id: p.id, name: p.name, presets: count });

export const presetSave: OpImpl<{ name: string; description?: string; sections?: string[] }> = {
  execute(ctx, p) {
    const api = ctx.services.get('presets');
    if (!api) return missing('Presets');
    if (!p.name.trim()) return fail('name: give the preset a name.', 'bad_params');
    const r = api.save(p.name, p.sections, p.description);
    return { ...ok(`Preset "${r.preset.name}" saved${r.missing.length ? `; not in this build: ${r.missing.join(', ')}` : ''}`, { missing: r.missing.length }, { ...presetValue(r.preset, api.list().length), missing: r.missing }), undo: () => { api.remove(r.preset.id); } };
  },
};

export const presetUpdate: OpImpl<{ preset: string; name?: string; description?: string; recapture?: boolean; sections?: string[] }> = {
  execute(ctx, p) {
    const f = presetOf(ctx, p.preset);
    if (isFail(f)) return f;
    const bad = userOnly(f.preset, 'changed');
    if (bad) return bad;
    const changed = [...(p.name !== undefined ? ['name'] : []), ...(p.description !== undefined ? ['description'] : []), ...(p.recapture ? ['settings'] : [])];
    if (!changed.length) return fail('Give name, description or recapture.', 'bad_params');
    const old = JSON.parse(JSON.stringify(f.preset)) as Preset;
    let missingSections: string[] = [];
    if (p.recapture) {
      const r = f.api.recapture(f.preset.id, p.sections);
      if (!r.ok) return fail('The settings could not be taken into the preset.');
      missingSections = r.missing;
    }
    if (p.name !== undefined || p.description !== undefined) f.api.update(f.preset.id, { ...(p.name !== undefined ? { name: p.name } : {}), ...(p.description !== undefined ? { description: p.description } : {}) });
    const now = f.api.get(f.preset.id) ?? f.preset;
    return { ...ok(`Preset "${now.name}" changed: ${changed.join(', ')}`, { changed: changed.length }, { ...presetValue(now, f.api.list().length), changed, missing: missingSections }), undo: () => reinstate(f.api, old, f.preset.id) };
  },
};

export const presetRename: OpImpl<{ preset: string; name: string }> = {
  execute(ctx, p) {
    const f = presetOf(ctx, p.preset);
    if (isFail(f)) return f;
    const bad = userOnly(f.preset, 'renamed');
    if (bad) return bad;
    if (!p.name.trim()) return fail('name: give a name.', 'bad_params');
    const oldName = f.preset.name;
    f.api.update(f.preset.id, { name: p.name });
    const now = f.api.get(f.preset.id) ?? f.preset;
    return { ...ok(`Renamed "${oldName}" to "${now.name}"`, { renamed: 1 }, presetValue(now, f.api.list().length)), undo: () => { f.api.update(f.preset.id, { name: oldName }); } };
  },
};

export const presetDuplicate: OpImpl<{ preset: string }> = {
  execute(ctx, p) {
    const f = presetOf(ctx, p.preset);
    if (isFail(f)) return f;
    const copy = f.api.duplicate(f.preset.id);
    if (!copy) return fail('The preset could not be copied.');
    return { ...ok(`Copied to "${copy.name}"`, { copied: 1 }, presetValue(copy, f.api.list().length)), undo: () => { f.api.remove(copy.id); } };
  },
};

export const presetDelete: OpImpl<{ preset: string }> = {
  execute(ctx, p) {
    const f = presetOf(ctx, p.preset);
    if (isFail(f)) return f;
    const bad = userOnly(f.preset, 'deleted');
    if (bad) return bad;
    const old = JSON.parse(JSON.stringify(f.preset)) as Preset;
    f.api.remove(f.preset.id);
    return { ...ok(`Preset "${old.name}" deleted`, { deleted: 1 }, presetValue(old, f.api.list().length)), undo: () => reinstate(f.api, old) };
  },
};

export const presetImport: OpImpl<{ file?: { $file: string }; document?: Record<string, OpValue> }> = {
  async execute(ctx, p) {
    const api = ctx.services.get('presets');
    if (!api) return missing('Presets');
    const text = await textOf(ctx, p);
    if (isFail(text)) return text;
    const r = api.importJson(text);
    if (!r.added.length && r.errors.length) return fail(`This is not a presets file: ${r.errors[0]}`, 'bad_params');
    return { ...ok(`${plural(r.added.length, 'preset')} imported`, { added: r.added.length, errors: r.errors.length }, { added: r.added, errors: r.errors, presets: api.list().length }), undo: () => { for (const id of r.added) api.remove(id); } };
  },
};

export const presetExport: OpImpl<{ all?: boolean }> = {
  async execute(ctx, p) {
    const api = ctx.services.get('presets');
    if (!api) return missing('Presets');
    const n = api.list().filter((r) => p.all || !r.builtIn).length;
    if (!n) return fail('There are no saved presets to export. Save one with preset.save, or give all.', 'bad_params');
    const text = api.exportJson(p.all === true);
    const file = `xray-presets-${today()}.json`;
    await ctx.io.write(file, text, 'application/json');
    return ok(`Wrote ${file}: ${plural(n, 'preset')}`, { presets: n }, { file, presets: n, bytes: text.length });
  },
};

// ---------------------------------------------------------------- saved scripts

function scriptApi(ctx: OpContext): ServiceMap['script'] | OpOutcome {
  return ctx.services.get('script') ?? missing('The Script tab');
}
const unknownScript = (api: { list(): Array<{ name: string }> }, name: string): OpOutcome => fail(`name: no saved script called "${name}". The saved scripts are ${api.list().map((s) => `"${s.name}"`).slice(0, 8).join(', ') || 'none'}.`, 'bad_params');
const exact = (api: { list(): Array<{ name: string }> }, name: string): string | null => api.list().find((s) => s.name.toLowerCase() === name.trim().toLowerCase())?.name ?? null;

export const scriptsList: OpImpl = {
  execute(ctx) {
    const api = scriptApi(ctx);
    if (isFail(api)) return api;
    const scripts = api.list();
    return ok(plural(scripts.length, 'saved script'), { count: scripts.length }, { count: scripts.length, scripts });
  },
};

export const scriptsGet: OpImpl<{ name: string }> = {
  execute(ctx, p) {
    const api = scriptApi(ctx);
    if (isFail(api)) return api;
    const name = exact(api, p.name);
    const text = name ? api.peek(name) : null;
    if (!name || text === null) return unknownScript(api, p.name);
    return ok(`${name}: ${text.length} characters`, { chars: text.length }, { name, text, chars: text.length, lines: text.split('\n').length });
  },
};

export const scriptsSave: OpImpl<{ name: string; text: string }> = {
  execute(ctx, p) {
    const api = scriptApi(ctx);
    if (isFail(api)) return api;
    if (!p.name.trim()) return fail('name: give the script a name.', 'bad_params');
    if (!p.text.trim()) return fail('text: the script is empty.', 'bad_params');
    const prior = exact(api, p.name);
    const old = prior ? api.peek(prior) : null;
    const before = api.list().length;
    if (before >= 100 && !prior) return fail('There are 100 saved scripts, the most. Delete one first.', 'limit');
    if (!api.save(p.name, p.text)) return fail('The script could not be saved (the browser refused the storage).');
    const scripts = api.list().length;
    return { ...ok(`Script "${p.name.trim()}" ${prior ? 'replaced' : 'saved'}`, { chars: p.text.length, scripts }, { name: prior ?? p.name.trim(), chars: p.text.length, scripts }), undo: () => { if (prior && old !== null) api.save(prior, old); else api.remove(p.name); } };
  },
};

export const scriptsRename: OpImpl<{ name: string; to: string }> = {
  execute(ctx, p) {
    const api = scriptApi(ctx);
    if (isFail(api)) return api;
    const name = exact(api, p.name);
    if (!name) return unknownScript(api, p.name);
    if (!p.to.trim()) return fail('to: give the new name.', 'bad_params');
    if (!api.rename(name, p.to)) return fail(`to: a saved script called "${p.to.trim()}" already exists.`, 'bad_params');
    return { ...ok(`Renamed "${name}" to "${p.to.trim()}"`, { renamed: 1 }, { name: p.to.trim(), chars: api.peek(p.to.trim())?.length ?? 0, scripts: api.list().length }), undo: () => { api.rename(p.to, name); } };
  },
};

export const scriptsDelete: OpImpl<{ name: string }> = {
  execute(ctx, p) {
    const api = scriptApi(ctx);
    if (isFail(api)) return api;
    const name = exact(api, p.name);
    const text = name ? api.peek(name) : null;
    if (!name || text === null) return unknownScript(api, p.name);
    api.remove(name);
    return { ...ok(`Script "${name}" deleted`, { deleted: 1 }, { name, chars: text.length, scripts: api.list().length }), undo: () => { api.save(name, text); } };
  },
};

// ---------------------------------------------------------------- saved views

function viewsApi(ctx: OpContext, key: string): { api: ServiceMap['views']; shot: import('../views/model').SavedView } | OpOutcome {
  const api = ctx.services.get('views');
  if (!api) return missing('Saved views');
  const shot = api.get(key);
  if (!shot) return fail(`shot: no shot called "${key}". The shots are ${api.list().map((s) => `"${s.name}"`).slice(0, 8).join(', ') || 'none yet'}.`, 'bad_params');
  return { api, shot };
}

export const shotUpdate: OpImpl<{ shot: string }> = {
  execute(ctx, p) {
    const f = viewsApi(ctx, p.shot);
    if (isFail(f)) return f;
    const old = JSON.parse(JSON.stringify(f.shot)) as typeof f.shot;
    try {
      const v = f.api.update(f.shot.id);
      return { ...ok(`Shot "${v.name}" updated from the view`, { updated: 1 }, { id: v.id, name: v.name }), undo: () => { f.api.put(old.id, old); } };
    } catch (e) { return fail(e instanceof Error ? e.message : String(e)); }
  },
};

export const shotLink: OpImpl<{ shot: string }> = {
  execute(ctx, p) {
    const f = viewsApi(ctx, p.shot);
    if (isFail(f)) return f;
    const url = f.api.shareUrl(f.shot.id);
    return url ? ok(`Link of "${f.shot.name}": ${url.length} characters`, { chars: url.length }, { name: f.shot.name, url, chars: url.length }) : fail('The link needs a loaded model.', 'poll_refused');
  },
};

export const shotExport: OpImpl<{ thumbnails?: boolean }> = {
  async execute(ctx, p) {
    const api = ctx.services.get('views');
    if (!api) return missing('Saved views');
    const shots = api.list().length;
    if (!shots) return fail('There are no shots to export.', 'bad_params');
    const text = api.exportJson(p.thumbnails !== false);
    const file = `xray-views-${ctx.viewer?.app.modelName ?? 'model'}-${today()}.json`;
    await ctx.io.write(file, text, 'application/json');
    return ok(`Wrote ${file}: ${plural(shots, 'shot')}`, { shots }, { file, shots, bytes: text.length });
  },
};

export const shotImport: OpImpl<{ file?: { $file: string }; document?: Record<string, OpValue> }> = {
  async execute(ctx, p) {
    const api = ctx.services.get('views');
    if (!api) return missing('Saved views');
    const text = await textOf(ctx, p);
    if (isFail(text)) return text;
    const r = api.importJson(text);
    if (r.error) return fail(`file: ${r.error}`, 'bad_params');
    return ok(`${plural(r.added, 'shot')} added, ${r.replaced} replaced`, { added: r.added, replaced: r.replaced }, { added: r.added, replaced: r.replaced, bad: r.bad });
  },
};
