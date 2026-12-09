// Implementation of the fly-through operators (flythroughOps.ts). They go through the `flythrough` service and its store (anim/store.ts), the code the
// Views tab uses, so a keyframe made here is the same as one made by hand. Positions are counted from 1.

import { FLYTHROUGHS_SCHEMA, serializeFlyDoc } from '../anim/flythrough';
import type { FlyDoc, FlyKeyframe, FlyThrough } from '../anim/flythrough';
import type { FlyStore, KeyframePatch } from '../anim/store';
import type { FlythroughApi } from '../plugins/flythrough';
import type { OpContext, OpImpl, OpOutcome, OpValue } from '../ops/types';
import { fail, ok, plural } from '../ops/opKit';

type Api = FlythroughApi;
type Found = { api: Api; store: FlyStore; ft: FlyThrough };

function api(ctx: OpContext): Api | OpOutcome {
  return ctx.services.get('flythrough') ?? fail('Fly-throughs are not available.', 'poll_refused');
}
const isFail = (x: unknown): x is OpOutcome => typeof x === 'object' && x !== null && 'ok' in x;

function find(ctx: OpContext, key?: string): Found | OpOutcome {
  const a = api(ctx);
  if (isFail(a)) return a;
  const ft = key ? a.store.find(key) : a.store.active;
  if (ft) return { api: a, store: a.store, ft };
  const names = a.store.list.map((f) => `"${f.name}"`);
  return fail(key ? `flythrough: no fly-through "${key}".${names.length ? ` The fly-throughs are ${names.slice(0, 8).join(', ')}.` : ' Make one with flythrough.create.'}` : 'There is no fly-through yet. Make one with flythrough.create.', 'bad_params');
}

/** Run `fn` with this fly-through active (the editing functions of the service act on the active one), then put the active one back. */
function withActive<T>(f: Found, fn: () => T): T {
  const prev = f.store.doc.active;
  if (prev !== f.ft.id) f.store.setActive(f.ft.id);
  try { return fn(); } finally { if (prev && prev !== f.ft.id && f.store.doc.flythroughs.some((x) => x.id === prev)) f.store.setActive(prev); }
}

const keysOf = (ft: FlyThrough): FlyKeyframe[] => JSON.parse(JSON.stringify(ft.keyframes)) as FlyKeyframe[];
const restoreKeys = (f: Found): (() => void) => { const before = keysOf(f.ft); return () => f.store.replaceAll(f.ft, before); };
const at = (n: number): number => n - 1;
const inRange = (ft: FlyThrough, i: number, what = 'index'): OpOutcome | null => (i >= 1 && i <= ft.keyframes.length ? null : fail(`${what}: ${ft.name} has ${plural(ft.keyframes.length, 'keyframe')}; give 1 to ${ft.keyframes.length || 1}.`, 'bad_params'));
const where = (f: Found, index: number, extra: Record<string, OpValue> = {}): Record<string, OpValue> => ({ flythrough: f.ft.name, index, keyframes: f.ft.keyframes.length, ...extra });

// ---------------------------------------------------------------- read

export const flyList: OpImpl = {
  execute(ctx) {
    const a = api(ctx);
    if (isFail(a)) return a;
    const active = a.active();
    const flythroughs = a.list().map((f, i) => ({ position: i + 1, id: f.id, name: f.name, keyframes: f.keyframes, duration: Math.round(f.duration * 100) / 100, active: f.id === active }));
    return ok(plural(flythroughs.length, 'fly-through'), { count: flythroughs.length }, { count: flythroughs.length, active: a.store.active?.name ?? '', flythroughs });
  },
};

export const flyGet: OpImpl<{ flythrough?: string }> = {
  execute(ctx, p) {
    const f = find(ctx, p.flythrough);
    if (isFail(f)) return f;
    const tm = f.api.timing(f.ft.id);
    const ft = f.ft;
    const keyframes = ft.keyframes.map((k, i) => ({
      index: i + 1, id: k.id, name: k.name, travel: Math.round((tm.travel[i] ?? 0) * 100) / 100, hold: k.hold, ease: k.ease, fade: k.fade, fadeFraction: k.fadeFraction, switchAt: k.switchAt,
      ...(k.caption ? { caption: { ...k.caption } } : {}), ...(k.labels ? { labels: { fields: [...k.labels.fields] } } : {}), ...(k.hover ? { hover: true } : {}),
      fromShot: k.viewId ?? '', selection: k.view.selection.length, camera: { position: [...k.view.camera.position], target: [...k.view.camera.target], fov: k.view.camera.fov, ortho: k.view.camera.ortho },
    }));
    return ok(`${ft.name}: ${plural(keyframes.length, 'keyframe')}`, { keyframes: keyframes.length, duration: Math.round(tm.total * 100) / 100 }, {
      id: ft.id, name: ft.name, active: f.store.active?.id === ft.id, duration: Math.round(tm.total * 100) / 100,
      options: { timing: ft.timing, speed: ft.speed, segmentS: ft.segmentS, lookAtSelection: ft.lookAtSelection, loop: ft.loop === true, overlays: ft.overlays === true }, keyframes,
    });
  },
};

// ---------------------------------------------------------------- the fly-throughs

export const flyCreate: OpImpl<{ name?: string }> = {
  execute(ctx, p) {
    const a = api(ctx);
    if (isFail(a)) return a;
    const prev = a.store.doc.active;
    const ft = a.store.create(p.name?.trim() || undefined);
    return { ...ok(`Fly-through "${ft.name}" made`, { count: a.store.list.length }, { id: ft.id, name: ft.name, count: a.store.list.length }), undo: () => { a.store.remove(ft.id); if (prev) a.store.setActive(prev); } };
  },
};

export const flyRename: OpImpl<{ flythrough?: string; name: string }> = {
  execute(ctx, p) {
    const f = find(ctx, p.flythrough);
    if (isFail(f)) return f;
    const old = f.ft.name;
    if (!p.name.trim()) return fail('name: give a name.', 'bad_params');
    f.store.rename(f.ft.id, p.name);
    return { ...ok(`Renamed "${old}" to "${f.ft.name}"`, { renamed: 1 }, { id: f.ft.id, name: f.ft.name }), undo: () => f.store.rename(f.ft.id, old) };
  },
};

export const flyDuplicate: OpImpl<{ flythrough?: string }> = {
  execute(ctx, p) {
    const f = find(ctx, p.flythrough);
    if (isFail(f)) return f;
    const copy = f.store.duplicate(f.ft.id);
    if (!copy) return fail('The fly-through could not be copied.');
    return { ...ok(`Copied to "${copy.name}"`, { keyframes: copy.keyframes.length }, { id: copy.id, name: copy.name, keyframes: copy.keyframes.length }), undo: () => { f.store.remove(copy.id); f.store.setActive(f.ft.id); } };
  },
};

export const flyDelete: OpImpl<{ flythrough?: string }> = {
  execute(ctx, p) {
    const f = find(ctx, p.flythrough);
    if (isFail(f)) return f;
    const saved = serializeFlyDoc({ schema: FLYTHROUGHS_SCHEMA, flythroughs: [f.ft], active: f.ft.id });
    const name = f.ft.name;
    const id = f.ft.id;
    f.store.remove(id);
    return { ...ok(`Fly-through "${name}" deleted`, { remaining: f.store.list.length }, { id, name, remaining: f.store.list.length }), undo: () => { f.store.importDoc(saved); } };
  },
};

// ---------------------------------------------------------------- keyframes

const KEY_FIELD_NAMES = ['name', 'hold', 'travel', 'ease', 'fade', 'fadeFraction', 'switchAt', 'caption', 'hover'] as const;
function patchOf(fields: Record<string, OpValue> | undefined): KeyframePatch {
  const out: Record<string, unknown> = {};
  for (const k of KEY_FIELD_NAMES) if (fields && k in fields) out[k] = fields[k];
  return out as KeyframePatch;
}

export const flyKeyAdd: OpImpl<{ flythrough?: string; from?: 'current' | 'shot'; shot?: string; at?: number; fields?: Record<string, OpValue> }> = {
  execute(ctx, p) {
    const f = find(ctx, p.flythrough);
    if (isFail(f)) return f;
    if (p.at !== undefined && p.at > f.ft.keyframes.length + 1) return fail(`at: ${f.ft.name} has ${plural(f.ft.keyframes.length, 'keyframe')}; the position is 1 to ${f.ft.keyframes.length + 1}.`, 'bad_params');
    if (p.from === 'shot' && !p.shot) return fail('shot: name the shot to take.', 'bad_params');
    const undo = restoreKeys(f);
    let i: number;
    try { i = withActive(f, () => f.api.add({ ...(p.from === 'shot' ? { view: p.shot! } : {}), ...(p.at !== undefined ? { at: at(p.at) } : {}), ...patchOf(p.fields) })); } catch (e) { return fail(e instanceof Error ? e.message : String(e), 'bad_params'); }
    return { ...ok(`Keyframe ${i + 1} added to "${f.ft.name}"`, { keyframes: f.ft.keyframes.length }, where(f, i + 1)), undo };
  },
};

export const flyKeyUpdate: OpImpl<{ flythrough?: string; index: number; fields?: Record<string, OpValue>; fromCurrent?: boolean }> = {
  execute(ctx, p) {
    const f = find(ctx, p.flythrough);
    if (isFail(f)) return f;
    const bad = inRange(f.ft, p.index);
    if (bad) return bad;
    const patch = patchOf(p.fields);
    const changed = [...Object.keys(patch), ...(p.fromCurrent ? ['view'] : [])];
    if (!changed.length) return fail('Give fields to change, or fromCurrent.', 'bad_params');
    const undo = restoreKeys(f);
    const done = withActive(f, () => f.api.update(at(p.index), { ...patch, ...(p.fromCurrent ? { fromCurrent: true } : {}) }));
    if (!done) return fail(`Keyframe ${p.index} could not be changed.`);
    return { ...ok(`Keyframe ${p.index} of "${f.ft.name}" changed: ${changed.join(', ')}`, { changed: changed.length }, where(f, p.index, { changed })), undo };
  },
};

export const flyKeyMove: OpImpl<{ flythrough?: string; from: number; to: number }> = {
  execute(ctx, p) {
    const f = find(ctx, p.flythrough);
    if (isFail(f)) return f;
    const bad = inRange(f.ft, p.from, 'from') ?? inRange(f.ft, p.to, 'to');
    if (bad) return bad;
    if (p.from === p.to) return ok(`Keyframe ${p.from} stays where it is`, { moved: 0 }, where(f, p.to));
    const undo = restoreKeys(f);
    if (!f.store.move(f.ft, at(p.from), at(p.to))) return fail('The keyframe could not be moved.');
    return { ...ok(`Keyframe ${p.from} moved to ${p.to}`, { moved: 1 }, where(f, p.to)), undo };
  },
};

export const flyKeyDelete: OpImpl<{ flythrough?: string; index: number }> = {
  execute(ctx, p) {
    const f = find(ctx, p.flythrough);
    if (isFail(f)) return f;
    const bad = inRange(f.ft, p.index);
    if (bad) return bad;
    const undo = restoreKeys(f);
    const name = f.ft.keyframes[at(p.index)]!.name;
    f.store.removeKeyframe(f.ft, at(p.index));
    return { ...ok(`Keyframe "${name}" deleted from "${f.ft.name}"`, { keyframes: f.ft.keyframes.length }, where(f, p.index)), undo };
  },
};

// ---------------------------------------------------------------- options, files

export const flySet: OpImpl<{ flythrough?: string; options: Record<string, OpValue> }> = {
  execute(ctx, p) {
    const f = find(ctx, p.flythrough);
    if (isFail(f)) return f;
    const names = ['timing', 'speed', 'segmentS', 'lookAtSelection', 'loop', 'overlays'] as const;
    const o: Record<string, unknown> = {};
    for (const k of names) if (k in p.options) o[k] = p.options[k];
    const changed = Object.keys(o);
    if (!changed.length) return fail(`options: give at least one of ${names.join(', ')}.`, 'bad_params');
    const ft = f.ft;
    const prev = { timing: ft.timing, speed: ft.speed, segmentS: ft.segmentS, lookAtSelection: ft.lookAtSelection, loop: ft.loop === true, overlays: ft.overlays === true };
    f.store.setOptions(ft.id, o as Parameters<FlyStore['setOptions']>[1]);
    return {
      ...ok(`${ft.name}: ${changed.join(', ')} set`, { changed: changed.length }, { id: ft.id, name: ft.name, changed, options: { timing: ft.timing, speed: ft.speed, segmentS: ft.segmentS, lookAtSelection: ft.lookAtSelection, loop: ft.loop === true, overlays: ft.overlays === true } }),
      undo: () => f.store.setOptions(ft.id, prev),
    };
  },
};

export const flyExport: OpImpl<{ flythrough?: string; all?: boolean; thumbnails?: boolean }> = {
  async execute(ctx, p) {
    const f = p.all ? (() => { const a = api(ctx); return isFail(a) ? a : { api: a, store: a.store } as const; })() : find(ctx, p.flythrough);
    if (isFail(f)) return f;
    const list = p.all ? [...f.store.list] : [(f as Found).ft];
    if (!list.length) return fail('There is no fly-through to export.', 'bad_params');
    const doc: FlyDoc = { schema: FLYTHROUGHS_SCHEMA, flythroughs: list, active: list[0]!.id, ...(f.store.doc.hud ? { hud: f.store.doc.hud } : {}) };
    const text = serializeFlyDoc(doc, p.thumbnails !== false) + '\n';
    const model = ctx.viewer?.app.modelName ?? 'model';
    const file = `xray-flythrough-${model}-${new Date().toISOString().slice(0, 10)}.json`;
    await ctx.io.write(file, text, 'application/json');
    const keyframes = list.reduce((n, x) => n + x.keyframes.length, 0);
    return ok(`Wrote ${file}: ${plural(list.length, 'fly-through')}`, { flythroughs: list.length, keyframes }, { file, flythroughs: list.length, keyframes, bytes: text.length });
  },
};

export const flyImport: OpImpl<{ file?: { $file: string } }> = {
  async execute(ctx, p) {
    const a = api(ctx);
    if (isFail(a)) return a;
    let text: string;
    try { text = new TextDecoder().decode((await ctx.io.read(p.file ?? { $file: '' })).bytes); } catch (e) {
      return ctx.viewer && !p.file ? { ok: false, error: { code: 'cancelled', message: 'No file was chosen.' } } : fail(`file: ${e instanceof Error ? e.message : 'could not be read'}`, 'bad_params');
    }
    const before = new Set(a.store.list.map((x) => x.id));
    const prev = a.store.doc.active;
    const r = a.importJson(text);
    if (!r.ok) return fail('file: this is not a fly-through file.', 'bad_params');
    const added = a.store.list.filter((x) => !before.has(x.id));
    return {
      ...ok(`${plural(r.added, 'fly-through')} imported`, { added: r.added }, { added: r.added, names: added.map((x) => x.name) }),
      undo: () => { for (const x of added) a.store.remove(x.id); if (prev) a.store.setActive(prev); },
    };
  },
};

