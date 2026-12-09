// Implementation of the 4D schedule operators (fourdOps.ts). They go through `window.__xray4dSchedule` (read by `getSchedule4d()`), the same code the 4D
// tab uses, so a schedule loaded or linked here is the one the tab shows.

import { getScorePlayer } from '../anim/score';
import { getSchedule4d } from '../ops/featureApis';
import type { OpContext, OpImpl, OpOutcome } from '../ops/types';
import { fail, ok, plural } from '../ops/opKit';

type Api = NonNullable<ReturnType<typeof getSchedule4d>>;
const api = (): Api | OpOutcome => getSchedule4d() ?? fail('The 4D tab is not available.', 'poll_refused');
const isFail = (x: unknown): x is OpOutcome => typeof x === 'object' && x !== null && 'ok' in x && typeof (x as { ok: unknown }).ok === 'boolean';
const day = (ms: number): string => new Date(ms).toISOString().slice(0, 10);

async function readFile(ctx: OpContext, ref: unknown): Promise<{ name: string; bytes: Uint8Array } | OpOutcome> {
  try { return await ctx.io.read((ref ?? { $file: '' }) as never); } catch (e) {
    return ref ? fail(`Could not read the file: ${e instanceof Error ? e.message : 'error'}`, 'bad_params') : fail('No file was chosen.', 'cancelled');
  }
}

const summaryFacts = (s: Api): { tasks: number; project: string; pending?: string[] } => {
  const x = s.summary();
  if (x && 'tasks' in x) return { tasks: x.tasks, project: x.project, ...(x.pendingProjects ? { pending: x.pendingProjects } : {}) };
  return { tasks: 0, project: '', ...(x?.pendingProjects ? { pending: x.pendingProjects } : {}) };
};

export const fourdLoad: OpImpl<{ file?: { $file: string }; fromModel?: boolean; project?: string }> = {
  async execute(ctx, p) {
    const s = api();
    if (isFail(s)) return s;
    let r: { ok: boolean; message: string };
    let name = 'model';
    if (p.fromModel) {
      if (!s.modelSchedule.available) return fail('The model has no work schedule inside it. Give a schedule file.', 'bad_params');
      r = await s.useModelSchedule(p.project);
    } else {
      const f = await readFile(ctx, p.file);
      if (isFail(f)) return f;
      name = f.name;
      r = s.load(f.bytes, f.name, p.project);
    }
    if (!r.ok) return fail(r.message, 'bad_params');
    const f = summaryFacts(s);
    return ok(r.message, { tasks: f.tasks, project: f.project, ...(f.pending ? { pending: f.pending.length } : {}) }, { message: r.message, tasks: f.tasks, project: f.project, source: name, ...(f.pending ? { pendingProjects: f.pending } : {}) });
  },
};

export const fourdBaseline: OpImpl<{ file?: { $file: string }; clear?: boolean; project?: string }> = {
  async execute(ctx, p) {
    const s = api();
    if (isFail(s)) return s;
    if (p.clear) { s.clearBaseline(); return ok('Baseline cleared', { cleared: true }, { message: 'Baseline cleared', baseline: '' }); }
    const f = await readFile(ctx, p.file);
    if (isFail(f)) return f;
    const r = s.loadBaseline(f.bytes, f.name, p.project);
    if (!r.ok) return fail(r.message, 'bad_params');
    return ok(r.message, { baseline: f.name }, { message: r.message, baseline: f.name });
  },
};

export const fourdLink: OpImpl = {
  execute() {
    const s = api();
    if (isFail(s)) return s;
    const before = s.links()?.links ?? null;
    const r = s.link();
    if ('error' in r) return fail(r.error, 'poll_refused');
    const v = { accepted: r.accepted, proposed: r.proposed, rejected: r.rejected, elementsLinked: r.elements.linked, activitiesLinked: r.activities.linked };
    const out = ok(`${plural(r.accepted, 'link')} accepted, ${r.proposed} proposed; ${plural(r.elements.linked, 'element')} linked`, v);
    return before ? { ...out, undo: () => s.restoreLinks(before) } : out;
  },
};

export const fourdAssign: OpImpl<{ activity: string; elements?: string[]; role?: 'build' | 'remove'; replace?: boolean }> = {
  execute(ctx, p) {
    const s = api();
    if (isFail(s)) return s;
    const ids = p.elements ?? ctx.selection.get();
    if (!ids.length) return fail('elements: give GlobalIds, or select elements first.', 'bad_params');
    const r = s.assign(p.activity, ids, { ...(p.role ? { role: p.role } : {}), ...(p.replace ? { replace: true } : {}) });
    if (!r.ok) return fail(r.error, 'bad_params');
    const out = ok(`${plural(r.linked, 'element')} linked to ${p.activity}${r.unknown.length ? `; ${r.unknown.length} not in the model` : ''}`, { linked: r.linked, unknown: r.unknown.length }, { link: r.link, linked: r.linked, unknown: r.unknown });
    return { ...out, undo: () => s.restoreLinks(r.previous) };
  },
};

export const fourdActivities: OpImpl<{ filter?: string; onlyCritical?: boolean; onlyLinked?: boolean; limit?: number }> = {
  execute(_ctx, p) {
    const s = api();
    if (isFail(s)) return s;
    if ('error' in s.plan()) return fail('There is no 4D plan: open a schedule and link it first (fourd.load, fourd.link).', 'poll_refused');
    const q = p.filter?.toLowerCase();
    const all = s.activities().filter((a) => (!q || a.code.toLowerCase().includes(q) || a.name.toLowerCase().includes(q)) && (!p.onlyCritical || a.critical) && (!p.onlyLinked || a.elements > 0));
    const rows = all.slice(0, p.limit ?? 500).map((a) => ({
      code: a.code, name: a.name, start: day(a.start), end: day(a.end), ...(a.percent !== undefined ? { percent: a.percent } : {}),
      critical: a.critical, milestone: a.milestone, elements: a.elements, ...(a.trade ? { trade: a.trade } : {}),
    }));
    return ok(`${plural(all.length, 'activity')}${rows.length < all.length ? `, ${rows.length} returned` : ''}`, { total: all.length, returned: rows.length }, { total: all.length, activities: rows });
  },
};

export const fourdConfigSave: OpImpl<{ name?: string }> = {
  async execute(ctx, p) {
    const s = api();
    if (isFail(s)) return s;
    const text = s.exportConfig();
    const base = (p.name ?? 'config').replace(/[^\w.-]+/g, '_').replace(/\.4d\.json$/, '') || 'config';
    const file = `${base}.4d.json`;
    await ctx.io.write(file, text, 'application/json');
    return ok(`Saved ${file}`, { bytes: text.length }, { file, bytes: text.length });
  },
};

export const fourdConfigLoad: OpImpl<{ file?: { $file: string } }> = {
  async execute(ctx, p) {
    const s = api();
    if (isFail(s)) return s;
    const f = await readFile(ctx, p.file);
    if (isFail(f)) return f;
    const before = s.config();
    const r = s.loadConfig(new TextDecoder('utf-8').decode(f.bytes));
    if (!r.config) return fail(`This is not a 4D configuration. ${r.problems[0] ?? ''}`.trim(), 'bad_params');
    const out = ok(`Configuration loaded${r.problems.length ? `, ${plural(r.problems.length, 'problem')} left out` : ''}`, { problems: r.problems.length }, { loaded: true, problems: r.problems });
    return { ...out, undo: () => s.setConfig(before) };
  },
};

export const fourdPlay: OpImpl<{ from?: string }> = {
  async execute(_ctx, p) {
    const s = api();
    if (isFail(s)) return s;
    const player = getScorePlayer();
    if (player?.paused && p.from === undefined) { player.resume(); return ok('Playing', { playing: true }, { playing: true, message: 'Resumed' }); }
    let from: number | undefined;
    if (p.from !== undefined) {
      from = Date.parse(p.from);
      if (!Number.isFinite(from)) return fail('from: not a date; use 2026-03-15', 'bad_params');
    }
    const r = await s.play(from);
    return r.ok ? ok('Playing', { playing: true }, { playing: true, message: r.message }) : fail(r.message, 'poll_refused');
  },
};

export const fourdPause: OpImpl = {
  execute() {
    const p = getScorePlayer();
    if (!p || !p.playing) return fail('No film is playing.', 'poll_refused');
    p.pause();
    return ok('Paused', { paused: true });
  },
};

export const fourdStop: OpImpl = {
  execute() {
    const s = api();
    if (isFail(s)) return s;
    s.stop();
    return ok('Stopped', { playing: false });
  },
};
