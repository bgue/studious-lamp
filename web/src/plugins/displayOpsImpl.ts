// Implementations of the display, sets, presets, flythrough, 4D and exchange operators (`displayOps.ts`). Loaded on the first run. They reach the
// features through `ctx.services` where a service exists, else through the typed readers of `ops/featureApis.ts`.

import { getCinematic, getCleanup, getGantt, getIfcSave, getPenetrations, getSchedule4d, getTopBar } from '../ops/featureApis';
import type { OpContext, OpImpl, OpOutcome } from '../ops/types';

const done = (summary: string | undefined, facts: Record<string, number | boolean | string> = {}, value: unknown = facts): OpOutcome => ({ ok: true, value, ...(summary ? { summary } : {}), facts });
const failed = (message: string, code: 'failed' | 'poll_refused' | 'bad_params' = 'failed'): OpOutcome => ({ ok: false, error: { code, message } });
const missing = (what: string): OpOutcome => failed(`${what} is not available.`, 'poll_refused');
const msg = (e: unknown): string => (e instanceof Error ? e.message : String(e));
/** Facts may hold enum-like strings only: no spaces, at most 40 characters. */
const word = (s: string): string => (/^[A-Za-z0-9_.:-]{1,40}$/.test(s) ? s : 'other');

// ---------------------------------------------------------------- display mode and presets

export const modeSet: OpImpl<{ mode: 'solid' | 'ghost' | 'radiograph' | 'glow' | 'cutaway' | 'seethrough' }> = {
  execute(_ctx, p) {
    const bar = getTopBar();
    if (!bar) return missing('The top bar');
    if (!bar.apply(p.mode)) return failed('The mode could not be applied: presets are not available.');
    return done(`Display mode: ${p.mode}`, { mode: p.mode });
  },
};

export const presetApply: OpImpl<{ preset: string }> = {
  execute(ctx, p) {
    const presets = ctx.services.get('presets');
    if (!presets) return missing('Presets');
    try {
      const r = presets.apply(p.preset);
      return done(`Applied preset "${r.name}"${r.skipped.length ? `, ${r.skipped.length} setting${r.skipped.length === 1 ? '' : 's'} skipped` : ''}`, { applied: r.applied.length, skipped: r.skipped.length }, { id: r.id, name: r.name, applied: r.applied, skipped: r.skipped });
    } catch (e) { return failed(msg(e), 'bad_params'); }
  },
};

export const presetList: OpImpl = {
  execute(ctx) {
    const presets = ctx.services.get('presets');
    if (!presets) return missing('Presets');
    const list = presets.list();
    return done(`${list.length} presets`, { presets: list.length }, { presets: list, active: presets.active() });
  },
};

// ---------------------------------------------------------------- explode

export const explodeSet: OpImpl<{ state?: 'on' | 'off' | 'toggle' }> = {
  execute(_ctx, p) {
    const cin = getCinematic();
    if (!cin) return missing('The exploded view');
    const want = p.state ?? 'toggle';
    const on = want === 'toggle' ? !cin.exploded : want === 'on';
    if (on) {
      const n = cin.explode();
      return n === 0 ? failed('Nothing to explode: select something first.') : done(`Exploded ${n} elements`, { moved: n });
    }
    cin.collapse();
    return done('Collapsed', { moved: 0 });
  },
};

// ---------------------------------------------------------------- sets

export const setsList: OpImpl = {
  execute(ctx) {
    const sets = ctx.services.get('sets');
    if (!sets) return missing('Sets');
    const list = sets.list();
    return done(`${list.length} set${list.length === 1 ? '' : 's'}`, { sets: list.length }, { sets: list });
  },
};

export const setsSave: OpImpl<{ name: string; criteria?: string; from?: string[] }> = {
  execute(ctx, p) {
    const sets = ctx.services.get('sets');
    if (!sets) return missing('Sets');
    const name = p.name.trim();
    if (!name) return failed('name: give the set a name', 'bad_params');
    if (p.criteria) {
      const r = sets.saveCriteria(name, p.criteria);
      if ('error' in r) return failed(`criteria: ${r.error}`, 'bad_params');
      return done(`Saved criteria set "${r.name}" (${r.members})`, { members: r.members, criteria: true });
    }
    const app = ctx.viewer!.app;
    let ids: number[];
    if (p.from) {
      const have = ctx.model!.scene.byGlobalId;
      ids = [...new Set(p.from.map((g) => have.get(g)).filter((i): i is number => i !== undefined))];
      if (ids.length === 0) return failed('from: none of these elements is in the model.', 'bad_params');
    } else {
      ids = [...(app.controller?.selection ?? [])];
      if (ids.length === 0) return failed('Nothing is selected.', 'poll_refused');
    }
    const saved = sets.saveIds(name, ids);
    return saved === null ? failed('The set could not be saved.') : done(`Saved set "${saved}" (${ids.length})`, { members: ids.length, criteria: false });
  },
};

export const setsApply: OpImpl<{ name: string; mode?: 'replace' | 'add' | 'remove' }> = {
  execute(ctx, p) {
    const sets = ctx.services.get('sets');
    if (!sets) return missing('Sets');
    const members = sets.members(p.name);
    if (!members) return failed(`name: no set called "${p.name}"`, 'bad_params');
    const have = ctx.model!.scene.byGlobalId;
    const live = members.filter((g) => have.has(g));
    const mode = p.mode ?? 'replace';
    const now = ctx.selection.get();
    const next = mode === 'replace' ? live : mode === 'add' ? [...new Set([...now, ...live])] : now.filter((g) => !new Set(live).has(g));
    ctx.selection.set(next);
    return done(`Selected ${next.length} element${next.length === 1 ? '' : 's'}`, { members: live.length, selected: next.length });
  },
};

// ---------------------------------------------------------------- saved views, flythrough, 4D

export const viewsGo: OpImpl<{ view: string; animate?: boolean }> = {
  execute(ctx, p) {
    const v = ctx.services.get('views');
    if (!v) return missing('Saved views');
    try {
      const r = v.restore(p.view, { animate: p.animate ?? true });
      return done(`View "${r.name}"`, { missing: r.missing.length, skipped: r.skipped.length });
    } catch (e) { return failed(msg(e), 'bad_params'); }
  },
};

export const viewsList: OpImpl = {
  execute(ctx) {
    const v = ctx.services.get('views');
    if (!v) return missing('Saved views');
    const views = v.list().map((r, i) => ({ position: i + 1, id: r.id, name: r.name }));
    return done(`${views.length} saved view${views.length === 1 ? '' : 's'}`, { views: views.length }, { views });
  },
};

export const flythroughPlay: OpImpl<{ name?: string; loop?: boolean }> = {
  execute(ctx, p) {
    const f = ctx.services.get('flythrough');
    if (!f) return missing('Fly-throughs');
    let key: string | undefined;
    if (p.name) {
      key = f.list().find((x) => x.id === p.name || x.name === p.name)?.id;
      if (!key) return failed(`name: no fly-through called "${p.name}"`, 'bad_params');
    }
    const ok = f.play({ ...(key ? { key } : {}), ...(p.loop ? { loop: true } : {}) });
    return ok ? done('Playing', { playing: true }) : failed('The fly-through has no keyframes.');
  },
};

export const flythroughStop: OpImpl = {
  execute(ctx) {
    const f = ctx.services.get('flythrough');
    if (!f) return missing('Fly-throughs');
    f.stop();
    return done(undefined, { playing: false });
  },
};

export const fourdSeekDate: OpImpl<{ date: string }> = {
  async execute(_ctx, p) {
    const s = getSchedule4d();
    if (!s) return missing('The 4D schedule');
    const ms = Date.parse(p.date);
    if (!Number.isFinite(ms)) return failed('date: not a date; use 2026-03-15', 'bad_params');
    const ok = await s.seekDate(ms);
    return ok ? done(`Showing ${p.date}`, { date: word(p.date) }) : failed('There is no plan to show: link a schedule in the 4D tab first.', 'poll_refused');
  },
};

export const fourdGanttShow: OpImpl<{ state?: 'open' | 'collapse' | 'toggle' | 'close'; zoom?: 'fit' | 'weeks' | 'months' }> = {
  execute(_ctx, p) {
    const g = getGantt();
    const s = getSchedule4d();
    if (!g || !s) return missing('The Gantt chart');
    if ('error' in s.plan()) return failed('There is no 4D plan to chart: open and link a schedule in the 4D tab first.', 'poll_refused');
    const how = p.state ?? 'open';
    if (how === 'open') g.open(); else if (how === 'collapse') g.collapse(true); else if (how === 'toggle') g.toggle(); else g.close();
    if (p.zoom && how !== 'close') g.zoom(p.zoom);
    const st = g.state();
    return done(st.shown ? `Gantt chart ${st.collapsed ? 'folded to its header' : 'open'}` : 'Gantt chart closed', { shown: st.shown, collapsed: st.collapsed, rows: st.rows, activities: st.activities });
  },
};

// ---------------------------------------------------------------- 4D site progress

export const fourdProgressList: OpImpl<{ limit?: number }> = {
  async execute(_ctx, p) {
    const s = getSchedule4d();
    if (!s) return missing('The 4D schedule');
    await s.progress.sync();
    const pc = s.progress;
    const limit = Math.max(1, Math.min(2000, Math.floor(p.limit ?? 200)));
    const o = pc.overlay();
    const records = [...pc.records].reverse().slice(0, limit);
    return {
      ok: true,
      value: { records, count: pc.records.length, applying: pc.applying, applied: o?.applied ?? [], conflicts: o?.conflicts ?? [] },
      summary: pc.summary(),
      facts: { records: pc.records.length, applying: pc.applying, applied: o?.applied.length ?? 0, conflicts: o?.conflicts.length ?? 0 },
    };
  },
};

export const fourdProgressMark: OpImpl<{ state: 'started' | 'installed' | 'percent' | 'not-started'; percent?: number; activity?: string; date?: string; note?: string }> = {
  async execute(_ctx, p) {
    const s = getSchedule4d();
    if (!s) return missing('The 4D schedule');
    await s.progress.sync();
    const pc = s.progress;
    const before = new Set(pc.records.map((r) => r.id));
    const r = pc.mark({ state: p.state, ...(p.percent !== undefined ? { percent: p.percent } : {}), ...(p.activity ? { activity: p.activity } : {}), ...(p.date ? { date: p.date } : {}), ...(p.note ? { note: p.note } : {}) });
    if (!r.ok) return failed(r.message, 'bad_params');
    const made = pc.records.filter((x) => !before.has(x.id)).map((x) => x.id);
    return { ok: true, value: { added: r.added, ids: made }, summary: r.message, facts: { added: r.added, state: word(p.state) }, undo: () => { for (const id of made) pc.remove(id); } };
  },
};

// ---------------------------------------------------------------- penetrations

export const penetrationsRun: OpImpl<{ scope?: 'focus classes' | 'focus only'; markers?: boolean }> = {
  execute(_ctx, p) {
    const pen = getPenetrations();
    if (!pen) return missing('The penetrations tool');
    const run = pen.analyse({ ...(p.scope ? { scope: p.scope } : {}), markers: p.markers ?? true });
    const s = run.summary;
    return done(`${s.total} penetrations: ${s.opening} with an opening, ${s.none} without`, { total: s.total, opening: s.opening, none: s.none, unknown: s.unknown, ms: Math.round(run.ms) }, { total: s.total, opening: s.opening, none: s.none, unknown: s.unknown });
  },
};

export const penetrationsExport: OpImpl = {
  execute() {
    const pen = getPenetrations() as (NonNullable<ReturnType<typeof getPenetrations>> & { exportCsv?(): void }) | undefined;
    if (!pen) return missing('The penetrations tool');
    if (typeof pen.exportCsv !== 'function') return missing('The CSV export');
    if (pen.rows.length === 0) pen.analyse();
    pen.exportCsv();
    return done(`Exported ${pen.rows.length} rows`, { rows: pen.rows.length });
  },
};

// ---------------------------------------------------------------- IFC and glb

export const ifcSaveCleaned: OpImpl<{ withClassification?: boolean }> = {
  async execute(_ctx, p) {
    const api = getIfcSave();
    if (!api) return missing('Save IFC');
    if (api.busy()) return failed('A save is already running.');
    try {
      const r = await api.saveCleaned({ withClassification: p.withClassification ?? true });
      const removed = r.files.reduce((a, f) => a + f.removed, 0);
      return done(`Saved ${r.files.length} cleaned file${r.files.length === 1 ? '' : 's'}, ${removed} elements removed`, { files: r.files.length, removed, kept: r.kept.length });
    } catch (e) { return failed(msg(e)); }
  },
};

export const ifcSave: OpImpl<{ scope?: 'all' | 'reviewed' }> = {
  async execute(_ctx, p) {
    const api = getIfcSave();
    if (!api) return missing('Save IFC');
    if (api.busy()) return failed('A save is already running.');
    try {
      const r = await api.save({ scope: p.scope ?? 'all' });
      const files = (r as { files?: unknown[] }).files?.length ?? 0;
      return done(`Saved ${files} file${files === 1 ? '' : 's'}`, { files });
    } catch (e) { return failed(msg(e)); }
  },
};

export const exportGlb: OpImpl<{ stripProperties?: boolean }> = {
  async execute(_ctx, p) {
    const c = getCleanup();
    if (!c) return missing('The cleanup tool');
    try {
      const r = await c.simplify.save(p.stripProperties ?? false);
      return done(`Exported ${r.fileName} (${Math.round(r.bytes / 1024)} KB)`, { bytes: r.bytes }, { bytes: r.bytes });
    } catch (e) { return failed(msg(e)); }
  },
};

export type { OpContext };
