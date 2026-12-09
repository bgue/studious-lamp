// Implementations of the shot and still operators (shotOps.ts). They reach the saved views through `ctx.services.get('views')`.

import type { OpContext, OpImpl, OpOutcome, OpValue, ServiceMap } from '../ops/types';
import { fieldTypeText } from '../registry/field';
import { StoreZip } from '../anim/record/zip';
import type { SavedView, Vec3 } from '../views/model';
import { unionBounds } from '../selectionSets';
import { frameBox, fromAngles, fovToLens, lensToFov, named, namedAngles, toAngles, withAngles } from './angles';
import type { NorthOption, Pose } from './angles';
import { VIEW_GROUP, describeShot, getShotField, setShotField, setShotFields, shotRegistry, shotSetsViewField } from './registry';
import type { ShotContext } from './registry';
import { renderStill, stillDefaults, stillFileName, stillSpec, uniqueStillNames } from './still';
import type { StillRequest } from './still';
import type { ViewerApp } from '../app';

type Facts = Record<string, number | boolean | string>;
const ok = (summary: string | undefined, facts: Facts, value: unknown = facts): OpOutcome => ({ ok: true, value, ...(summary ? { summary } : {}), facts });
const fail = (message: string, code: 'failed' | 'bad_params' | 'poll_refused' = 'failed'): OpOutcome => ({ ok: false, error: { code, message } });
const msg = (e: unknown): string => (e instanceof Error ? e.message : String(e));
const plural = (n: number, w: string): string => `${n} ${w}${n === 1 ? '' : 's'}`;
const r2 = (n: number): number => Math.round(n * 100) / 100;

type Views = ServiceMap['views'];
function views(ctx: OpContext): Views | null {
  return ctx.services.get('views') ?? null;
}
const NO_VIEWS = (): OpOutcome => fail('Saved views are not available.', 'poll_refused');

type NorthParams = { north?: 'project' | 'true'; trueNorth?: number };
/** The north option of the parameters; the map alignment gives the rotation for true north. */
function northOf(p: NorthParams): NorthOption | string {
  if (p.north !== 'true') return {};
  let rot = p.trueNorth;
  if (rot === undefined) {
    const g = typeof window === 'undefined' ? null : (window as unknown as { __xrayMap?: { georef(): { rotation: number } | null } }).__xrayMap?.georef?.();
    if (!g) return 'north: true north needs the map alignment (Map tab) or trueNorth = degrees.';
    rot = g.rotation;
  }
  return { north: 'true', trueNorth: rot };
}

function shotOf(v: Views, key: string): SavedView | OpOutcome {
  const s = v.get(key);
  if (s) return s;
  const names = v.list().map((r) => r.name);
  return fail(`shot: no shot called "${key}".${names.length ? ` The shots are ${names.slice(0, 8).map((n) => `"${n}"`).join(', ')}.` : ' Save one first.'}`, 'bad_params');
}
const isOutcome = (x: unknown): x is OpOutcome => typeof x === 'object' && x !== null && 'ok' in x;

function anglesFacts(a: { azimuth: number; elevation: number; roll: number; distance: number }, fov: number): Record<string, number> {
  return { azimuth: r2(a.azimuth), elevation: r2(a.elevation), roll: r2(a.roll), distance: r2(a.distance), fov: r2(fov), lens: r2(fovToLens(fov)) };
}

// ---------------------------------------------------------------- read

export const shotList: OpImpl<{ tag?: string }> = {
  execute(ctx, p) {
    const v = views(ctx);
    if (!v) return NO_VIEWS();
    const want = p.tag?.trim().toLowerCase();
    const shots = v.list().flatMap((r, i) => {
      const s = v.get(r.id);
      if (!s || (want && !(s.tags ?? []).includes(want))) return [];
      return [{ position: i + 1, id: s.id, name: s.name, tags: s.tags ?? [], title: s.caption?.title ?? '', fourdDate: s.fourdDate ?? '' }];
    });
    return ok(`${plural(shots.length, 'shot')}`, { count: shots.length }, { shots, count: shots.length });
  },
};

export const shotGet: OpImpl<{ shot: string; paths?: string[] } & NorthParams> = {
  execute(ctx, p) {
    const v = views(ctx);
    if (!v) return NO_VIEWS();
    const s = shotOf(v, p.shot);
    if (isOutcome(s)) return s;
    const north = northOf(p);
    if (typeof north === 'string') return fail(north, 'bad_params');
    const sc: ShotContext = { north };
    const fields: Record<string, unknown> = {};
    // With no paths: the shot's own fields, and the view settings its snapshot sets (not all 77 defaults; name them in `paths` to read one).
    for (const path of p.paths?.length ? p.paths : shotRegistry.list().filter((d) => d.group !== VIEW_GROUP || shotSetsViewField(s, d.path)).map((d) => d.path)) {
      if (!shotRegistry.get(path)) return fail(`paths: no shot field "${path}". Did you mean "${shotRegistry.suggest(path)[0] ?? 'camera.azimuth'}"?`, 'bad_params');
      fields[path] = getShotField(s, path, sc);
    }
    const a = toAngles(s.camera, north);
    return ok(`Shot "${s.name}"`, { fields: Object.keys(fields).length }, { id: s.id, name: s.name, fields, angles: anglesFacts(a, s.camera.fov) });
  },
};

export const shotDescribe: OpImpl<{ shot?: string; group?: string }> = {
  execute(ctx, p) {
    let rows;
    if (p.shot) {
      const v = views(ctx);
      if (!v) return NO_VIEWS();
      const s = shotOf(v, p.shot);
      if (isOutcome(s)) return s;
      rows = describeShot(s);
    } else {
      rows = shotRegistry.list().map((d) => ({ path: d.path, group: d.group, label: d.label, kind: d.kind, type: fieldTypeOf(d.path), default: d.default, unit: d.unit ?? '', help: d.help ?? d.label, virtual: d.virtual === true, optional: d.optional === true }));
    }
    const list = p.group ? rows.filter((r) => r.group.toLowerCase() === p.group!.toLowerCase()) : rows;
    return ok(`${plural(list.length, 'field')}`, { count: list.length }, { fields: list as unknown as OpValue, count: list.length });
  },
};
function fieldTypeOf(path: string): string {
  return fieldTypeText(shotRegistry.get(path)!);
}

export const cameraGet: OpImpl<NorthParams> = {
  execute(ctx, p) {
    const v = views(ctx);
    if (!v) return NO_VIEWS();
    const north = northOf(p);
    if (typeof north === 'string') return fail(north, 'bad_params');
    const c = v.camera();
    const a = toAngles(c, north);
    return ok(`Azimuth ${r2(a.azimuth)}, elevation ${r2(a.elevation)}, distance ${r2(a.distance)} m`, { azimuth: r2(a.azimuth), elevation: r2(a.elevation) }, { position: c.position, target: c.target, up: c.up, ortho: c.ortho, ...anglesFacts(a, c.fov) });
  },
};

// ---------------------------------------------------------------- view

export const shotGo: OpImpl<{ shot: string; over?: number; animate?: boolean }> = {
  execute(ctx, p) {
    const v = views(ctx);
    if (!v) return NO_VIEWS();
    const s = shotOf(v, p.shot);
    if (isOutcome(s)) return s;
    try {
      const r = v.restore(s.id, { animate: p.animate ?? true, ...(p.over !== undefined ? { over: p.over } : {}) });
      return ok(`Shot "${r.name}"`, { missing: r.missing.length, skipped: r.skipped.length }, { name: r.name, missing: r.missing.length, skipped: r.skipped.length });
    } catch (e) { return fail(msg(e), 'bad_params'); }
  },
};

type AnglesParams = { azimuth?: number; elevation?: number; distance?: number; roll?: number; fov?: number; lens?: number; over?: number } & NorthParams;

export const cameraAngles: OpImpl<AnglesParams> = {
  execute(ctx, p) {
    const v = views(ctx);
    if (!v) return NO_VIEWS();
    if (['azimuth', 'elevation', 'distance', 'roll', 'fov', 'lens'].every((k) => (p as Record<string, unknown>)[k] === undefined)) return fail('Give at least one of azimuth, elevation, distance, roll, fov or lens.', 'bad_params');
    if (p.fov !== undefined && p.lens !== undefined) return fail('Give fov or lens, not both.', 'bad_params');
    const north = northOf(p);
    if (typeof north === 'string') return fail(north, 'bad_params');
    const cam = v.camera();
    const now: Pose = { position: cam.position, target: cam.target, up: cam.up, fov: cam.fov, ortho: cam.ortho };
    const fov = p.lens !== undefined ? lensToFov(p.lens) : p.fov ?? cam.fov;
    const set: Partial<{ azimuth: number; elevation: number; roll: number; distance: number }> = {};
    for (const k of ['azimuth', 'elevation', 'roll', 'distance'] as const) if (p[k] !== undefined) set[k] = p[k]!;
    const out = withAngles({ ...now, fov }, set, north);
    v.moveCamera({ position: out.position, target: out.target, up: out.up, fov: out.fov, ortho: cam.ortho }, p.over !== undefined ? { over: p.over } : {});
    const a = toAngles(out, north);
    return ok(`Camera at azimuth ${r2(a.azimuth)}, elevation ${r2(a.elevation)}`, { azimuth: r2(a.azimuth), elevation: r2(a.elevation) }, anglesFacts(a, out.fov));
  },
};

/** The box of the selection or of the model in viewer metres, or null. */
function boxFor(app: ViewerApp, fit: 'selection' | 'model'): { min: Vec3; max: Vec3 } | null {
  if (fit === 'selection') {
    const b = unionBounds(app.controller.model, app.controller.selection);
    return b ? { min: [b[0], b[1], b[2]], max: [b[3], b[4], b[5]] } : null;
  }
  const t = app.loaded?.geometry.totalBounds();
  return t && !t.isEmpty() ? { min: [t.min.x, t.min.y, t.min.z], max: [t.max.x, t.max.y, t.max.z] } : null;
}

export const cameraNamed: OpImpl<{ name: string; fit?: 'none' | 'selection' | 'model'; over?: number }> = {
  execute(ctx, p) {
    const v = views(ctx);
    if (!v) return NO_VIEWS();
    const dir = namedAngles(p.name);
    if (!dir) return fail(`name: "${p.name}" is not a named view. Use top, bottom, front, back, left, right or iso (iso ne, iso nw, iso se, iso sw).`, 'bad_params');
    const cam = v.camera();
    let out: Pose;
    const fit = p.fit ?? 'none';
    if (fit === 'none') {
      const a = toAngles(cam);
      out = fromAngles(cam.target, { azimuth: dir.azimuth, elevation: dir.elevation, roll: 0, distance: a.distance }, cam.fov);
    } else {
      const app = ctx.viewer?.app;
      const box = app ? boxFor(app, fit) : null;
      if (!box) return fail(fit === 'selection' ? 'fit: nothing is selected.' : 'fit: the model has no bounds.', 'bad_params');
      const aspect = app!.canvas.clientWidth && app!.canvas.clientHeight ? app!.canvas.clientWidth / app!.canvas.clientHeight : 16 / 9;
      out = named(p.name, box, cam.fov, aspect) ?? frameBox(box, cam.fov, aspect, dir);
    }
    v.moveCamera({ position: out.position, target: out.target, up: out.up, fov: out.fov, ortho: cam.ortho }, p.over !== undefined ? { over: p.over } : {});
    const a = toAngles(out);
    return ok(`Camera: ${p.name}`, { azimuth: r2(a.azimuth), elevation: r2(a.elevation) }, { azimuth: r2(a.azimuth), elevation: r2(a.elevation), distance: r2(a.distance) });
  },
};

// ---------------------------------------------------------------- write

/** A field value from the operator: text for a list or a number is read by the field. */
function fieldValues(fields: Record<string, OpValue> | undefined): Record<string, unknown> {
  return fields ?? {};
}

export const shotSave: OpImpl<{ name?: string; fields?: Record<string, OpValue> }> = {
  execute(ctx, p) {
    const v = views(ctx);
    if (!v) return NO_VIEWS();
    try {
      let saved = v.save(p.name || undefined);
      if (p.fields && Object.keys(p.fields).length) {
        const r = setShotFields(saved, fieldValues(p.fields));
        if (r.error) {
          v.remove(saved.id);
          return fail(r.error, 'bad_params');
        }
        saved = v.put(saved.id, r.shot);
      }
      return ok(`Saved shot "${saved.name}".`, { count: v.list().length }, { id: saved.id, name: saved.name, count: v.list().length });
    } catch (e) { return fail(msg(e)); }
  },
};

export const shotSet: OpImpl<{ shot: string; path?: string; value?: OpValue; fields?: Record<string, OpValue> } & NorthParams> = {
  execute(ctx, p) {
    const v = views(ctx);
    if (!v) return NO_VIEWS();
    const s = shotOf(v, p.shot);
    if (isOutcome(s)) return s;
    const north = northOf(p);
    if (typeof north === 'string') return fail(north, 'bad_params');
    const values: Record<string, unknown> = { ...fieldValues(p.fields) };
    if (p.path !== undefined) {
      if (!('value' in p)) return fail('value: give the value for the path, or null to clear it.', 'bad_params');
      values[p.path] = p.value;
    }
    if (Object.keys(values).length === 0) return fail('Give a path and value, or fields.', 'bad_params');
    const r = setShotFields(s, values, { north });
    if (r.error) return fail(r.error, 'bad_params');
    if (!r.changed) return ok('Nothing changed.', { changed: 0 }, { name: s.name, changed: [] });
    const cameraMoved = JSON.stringify(r.shot.camera) !== JSON.stringify(s.camera);
    const lookChanged = JSON.stringify(r.shot.params) !== JSON.stringify(s.params);
    const next = { ...r.shot };
    if (cameraMoved || lookChanged) delete next.thumb; // the picture would show the old camera or the old look
    try {
      const stored = v.put(s.id, next);
      return ok(`Set ${Object.keys(values).join(', ')} of "${stored.name}".`, { changed: Object.keys(values).length }, { name: stored.name, changed: Object.keys(values) });
    } catch (e) { return fail(msg(e)); }
  },
};

export const shotRename: OpImpl<{ shot: string; name: string }> = {
  execute(ctx, p) {
    const v = views(ctx);
    if (!v) return NO_VIEWS();
    const s = shotOf(v, p.shot);
    if (isOutcome(s)) return s;
    if (!p.name.trim()) return fail('name: a shot needs a name.', 'bad_params');
    v.rename(s.id, p.name);
    const now = v.get(s.id)!;
    return ok(`Renamed to "${now.name}".`, {}, { name: now.name });
  },
};

export const shotDuplicate: OpImpl<{ shot: string }> = {
  execute(ctx, p) {
    const v = views(ctx);
    if (!v) return NO_VIEWS();
    const s = shotOf(v, p.shot);
    if (isOutcome(s)) return s;
    const c = v.duplicate(s.id);
    return ok(`Copied to "${c.name}".`, {}, { id: c.id, name: c.name });
  },
};

export const shotDelete: OpImpl<{ shot: string }> = {
  execute(ctx, p) {
    const v = views(ctx);
    if (!v) return NO_VIEWS();
    const s = shotOf(v, p.shot);
    if (isOutcome(s)) return s;
    v.remove(s.id);
    const count = v.list().length;
    return ok(`Deleted "${s.name}".`, { count }, { name: s.name, count });
  },
};

export const shotMove: OpImpl<{ shot: string; to: number }> = {
  execute(ctx, p) {
    const v = views(ctx);
    if (!v) return NO_VIEWS();
    const s = shotOf(v, p.shot);
    if (isOutcome(s)) return s;
    const rows = v.list();
    const from = rows.findIndex((r) => r.id === s.id);
    const to = Math.min(Math.max(1, p.to), rows.length) - 1;
    v.move(from, to);
    return ok(`"${s.name}" is now number ${to + 1}.`, { position: to + 1 }, { name: s.name, position: to + 1 });
  },
};

// ---------------------------------------------------------------- stills

type OutputParams = { width?: number; height?: number; scale?: number; format?: 'png' | 'jpg'; background?: string; transparent?: boolean; hud?: boolean };
const outputOf = (p: OutputParams): StillRequest => {
  const r: StillRequest = {};
  for (const k of ['width', 'height', 'scale', 'format', 'background', 'transparent', 'hud'] as const) if (p[k] !== undefined) (r as Record<string, unknown>)[k] = p[k];
  return r;
};
const windowSize = (app: ViewerApp): { width: number; height: number } => ({ width: app.canvas.width || 1280, height: app.canvas.height || 720 });
const maxSide = (app: ViewerApp): number => { try { return app.renderer.maxOutputSide(); } catch { return 8192; } };

/** Run `fn` with the shot restored (no animation), then put the view back as it was. */
async function withShot<T>(ctx: OpContext, v: Views, shot: SavedView | null, fn: () => Promise<T>): Promise<T> {
  if (!shot) return fn();
  const before = v.capture('before');
  try {
    v.restore(shot.id, { animate: false });
    return await fn();
  } finally {
    try { v.restoreView(before, { animate: false }); } catch { /* the view is gone with the model */ }
    void ctx;
  }
}

export const stillTake: OpImpl<{ shot?: string; name?: string; title?: string; subtitle?: string } & OutputParams> = {
  async execute(ctx, p) {
    const v = views(ctx);
    const app = ctx.viewer?.app;
    if (!v || !app) return NO_VIEWS();
    let shot: SavedView | null = null;
    if (p.shot !== undefined) {
      const s = shotOf(v, p.shot);
      if (isOutcome(s)) return s;
      shot = s;
    }
    const req: StillRequest = outputOf(p);
    if (p.title || p.subtitle) req.caption = { ...(p.title ? { title: p.title } : {}), ...(p.subtitle ? { subtitle: p.subtitle } : {}) };
    const spec = stillSpec(shot, req, windowSize(app), maxSide(app), stillDefaults(app));
    try {
      const r = await withShot(ctx, v, shot, () => renderStill(app, spec));
      const file = stillFileName(p.name ?? shot?.name ?? 'still', r.format);
      await ctx.io.write(file, r.bytes, r.mime);
      return ok(`Saved ${file} (${r.width} x ${r.height}).`, { width: r.width, height: r.height, bytes: r.bytes.length, format: r.format }, { file, width: r.width, height: r.height, bytes: r.bytes.length, format: r.format });
    } catch (e) { return fail(`The still could not be made: ${msg(e)}`); }
  },
};

export const stillBatch: OpImpl<{ shots?: string[]; tags?: string[]; all?: boolean; name?: string } & OutputParams> = {
  async execute(ctx, p) {
    const v = views(ctx);
    const app = ctx.viewer?.app;
    if (!v || !app) return NO_VIEWS();
    const all = v.list().map((r) => v.get(r.id)).filter((s): s is SavedView => !!s);
    const picked = new Map<string, SavedView>();
    for (const key of p.shots ?? []) {
      const s = shotOf(v, key);
      if (isOutcome(s)) return s;
      picked.set(s.id, s);
    }
    const tags = (p.tags ?? []).map((t) => t.trim().toLowerCase()).filter(Boolean);
    for (const s of all) if (p.all || (tags.length && (s.tags ?? []).some((t) => tags.includes(t)))) picked.set(s.id, s);
    const list = all.filter((s) => picked.has(s.id)); // in the order of the list
    if (list.length === 0) return fail('No shot to take: name shots, give tags that match some, or set all.', 'bad_params');
    const req = outputOf(p);
    const zip = new StoreZip();
    const files: string[] = [];
    const before = v.capture('before');
    try {
      const specs = list.map((s) => stillSpec(s, req, windowSize(app), maxSide(app), stillDefaults(app)));
      const names = uniqueStillNames(list.map((s) => s.name), 'png');
      for (let i = 0; i < list.length; i++) {
        ctx.progress(i, list.length, list[i]!.name);
        if (ctx.signal.aborted) return { ok: false, error: { code: 'cancelled', message: 'Cancelled.' } };
        v.restore(list[i]!.id, { animate: false });
        const r = await renderStill(app, specs[i]!);
        const file = names[i]!.replace(/\.png$/, `.${r.format}`);
        zip.add(file, r.bytes);
        files.push(file);
      }
    } catch (e) {
      return fail(`The stills could not be made: ${msg(e)}`);
    } finally {
      try { v.restoreView(before, { animate: false }); } catch { /* ignore */ }
    }
    const zipName = `${stillFileName(p.name ?? 'stills', 'png').replace(/\.png$/, '')}.zip`;
    const blob = zip.finish();
    const bytes = new Uint8Array(await blob.arrayBuffer());
    await ctx.io.write(zipName, bytes, 'application/zip');
    return ok(`Saved ${zipName} with ${plural(files.length, 'still')}.`, { count: files.length, bytes: bytes.length }, { file: zipName, count: files.length, files, bytes: bytes.length });
  },
};
