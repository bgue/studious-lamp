// Implementations of the fifth tranche of operators in `appOps.ts`. Loaded on the first run. `bcfOpen`, `classifyAll` and `classifyReview`
// run headless; the others reach the features through `ctx.services` where a service exists, else through the typed readers of
// `ops/featureApis.ts`.

import { parseBcf } from '../bcf/parse';
import { classifyRun, headlessRun } from './classifyOpsImpl';
import { getClassifyApi, getPenetrations, getPointCloud, getRevision, getSheets } from './featureApis';
import type { OpFileRef, OpImpl, OpOutcome } from './types';

type FileParam = { [key: string]: string };
const ref = (f: FileParam): OpFileRef => f as unknown as OpFileRef;
type Facts = Record<string, number | boolean | string>;

const failed = (message: string, code: 'failed' | 'poll_refused' | 'bad_params' = 'failed'): OpOutcome => ({ ok: false, error: { code, message } });
const missing = (what: string): OpOutcome => failed(`${what} is not available.`, 'poll_refused');
const quiet = (facts: Facts = {}, value: unknown = facts): OpOutcome => ({ ok: true, value, facts });
const done = (summary: string, facts: Facts = {}, value: unknown = facts): OpOutcome => ({ ok: true, value, summary, facts });
const msg = (e: unknown): string => (e instanceof Error ? e.message : String(e));
const plural = (n: number, w: string): string => `${n} ${w}${n === 1 ? '' : 's'}`;
const want = (state: 'on' | 'off' | 'toggle' | undefined): boolean | undefined => (state === 'on' ? true : state === 'off' ? false : undefined);

// ---------------------------------------------------------------- BCF

/** The text before the last extension is not needed: only the two BCF extensions are taken, as the picker and the drop do. */
const isBcfName = (n: string): boolean => /\.(bcf|bcfzip)$/i.test(n);

export const bcfOpen: OpImpl<{ file?: FileParam; merge?: boolean }> = {
  async execute(ctx, p) {
    const merge = p.merge === true;
    if (!p.file) {
      if (ctx.host === 'cli') return failed('file: give the BCF file: --param file=path/to/issues.bcfzip', 'bad_params');
      const bcf = ctx.services.get('bcf');
      if (!bcf) return missing('The BCF tool');
      ctx.services.get('issues')?.open('issues');
      bcf.pick();
      return quiet({ dialog: true });
    }
    let f;
    try { f = await ctx.io.read(ref(p.file)); } catch (e) { return failed(msg(e)); }
    if (!isBcfName(f.name)) return failed(`file: ${f.name} is not a BCF file (.bcf or .bcfzip)`, 'bad_params');
    let project;
    try { project = await parseBcf(f.bytes); } catch (e) { return failed(`Could not read ${f.name}: ${msg(e)}`); }
    const topics = project.topics.length;
    const comments = project.topics.reduce((n, t) => n + t.comments.length, 0);
    const viewpoints = project.topics.reduce((n, t) => n + t.viewpoints.length, 0);
    const counts = { topics, comments, viewpoints, warnings: project.warnings.length };
    const text = `BCF ${project.versionId}: ${plural(topics, 'issue')}, ${plural(viewpoints, 'viewpoint')}${project.warnings.length ? `, ${plural(project.warnings.length, 'warning')}` : ''}`;
    let stored = false;
    if (ctx.viewer) {
      const bcf = ctx.services.get('bcf');
      if (!bcf) return missing('The BCF tool');
      try { await bcf.load(f.bytes, { merge }); stored = true; } catch (e) { return failed(msg(e)); }
      ctx.services.get('issues')?.open('issues');
    } else if (ctx.issues) {
      // the issues of the run (--issues): the topics join them, in memory only
      if (!merge) ctx.issues.remove(ctx.issues.topics().map((t) => t.guid));
      ctx.issues.adopt(project.topics);
      stored = true;
    }
    return done(text, { ...counts, merged: merge, stored }, { version: project.versionId, ...counts, merged: merge, stored });
  },
};

// ---------------------------------------------------------------- classify

export const classifyAll: OpImpl = {
  execute: (ctx) => classifyRun.execute(ctx, { scope: 'all' }),
};

export const classifyReview: OpImpl = {
  async execute(ctx) {
    if (ctx.viewer) {
      const api = getClassifyApi();
      if (!api) return missing('The classifier');
      const n = api.selectNeedsReview();
      return done(`${plural(n, 'element')} need${n === 1 ? 's' : ''} review and ${n === 1 ? 'is' : 'are'} selected`, { selected: n });
    }
    const h = await headlessRun(ctx, 'all');
    if (!('results' in h)) return h;
    const ids = h.results.filter((r) => r.needsReview).map((r) => r.id);
    ctx.selection.set(ids);
    return done(`${plural(ids.length, 'element')} need${ids.length === 1 ? 's' : ''} review (rules only) and ${ids.length === 1 ? 'is' : 'are'} selected`, { selected: ctx.selection.get().length });
  },
};

export const classifyStop: OpImpl = {
  execute() {
    const api = getClassifyApi();
    if (!api) return missing('The classifier');
    api.abort();
    return quiet({ stopped: true });
  },
};

// ---------------------------------------------------------------- penetrations

export const penetrationsAnalyse: OpImpl<{ scope?: 'focus classes' | 'focus only'; markers?: boolean }> = {
  execute(_ctx, p) {
    const pen = getPenetrations();
    if (!pen) return missing('The penetrations tool');
    const run = pen.analyse({ ...(p.scope ? { scope: p.scope } : {}), ...(p.markers !== undefined ? { markers: p.markers } : {}) });
    const s = run.summary;
    return done(`${plural(s.total, 'penetration')}: ${s.opening} with an opening, ${s.none} without`, { total: s.total, opening: s.opening, none: s.none, unknown: s.unknown, ms: Math.round(run.ms) }, { total: s.total, opening: s.opening, none: s.none, unknown: s.unknown });
  },
};

// ---------------------------------------------------------------- point cloud

export const pointcloudOpen: OpImpl<{ file?: FileParam }> = {
  async execute(ctx, p) {
    const pc = getPointCloud();
    if (!pc) return missing('The point cloud tool');
    if (!p.file) { pc.pick(); return quiet({ dialog: true }); }
    try {
      const f = await ctx.io.read(ref(p.file));
      const st = await pc.load(f.bytes, f.name);
      return done(`Point cloud ${st.name}: ${plural(st.shownCount, 'point')} shown of ${st.originalCount}`, { points: st.shownCount, original: st.originalCount, format: st.format });
    } catch (e) { return failed(msg(e)); }
  },
};

export const pointcloudToggle: OpImpl<{ state?: 'on' | 'off' | 'toggle' }> = {
  execute(_ctx, p) {
    const pc = getPointCloud();
    if (!pc) return missing('The point cloud tool');
    const w = want(p.state);
    return quiet({ visible: w === undefined ? pc.toggle() : pc.toggle(w) });
  },
};

// ---------------------------------------------------------------- sheets

export const sheetsOpen: OpImpl<{ file?: FileParam }> = {
  async execute(ctx, p) {
    const sh = getSheets();
    if (!sh) return missing('Sheets');
    ctx.services.get('issues')?.open('sheets');
    if (!p.file) { sh.pick(); return quiet({ dialog: true }); }
    try {
      const f = await ctx.io.read(ref(p.file));
      const r = await sh.openFile(new Blob([f.bytes as BlobPart], { type: 'application/pdf' }));
      if (!r.ok) return failed(r.error ?? 'The PDF could not be opened.');
      return done(`${f.name}: ${plural(r.pages, 'page')}${r.existing ? ' (already open)' : ''}`, { pages: r.pages, existing: r.existing });
    } catch (e) { return failed(msg(e)); }
  },
};

export const sheetsList: OpImpl = {
  execute(ctx) {
    const issues = ctx.services.get('issues');
    if (!issues) return missing('The Issues drawer');
    issues.open('sheets');
    return quiet({ opened: true });
  },
};

export const sheetsBack: OpImpl = {
  execute() {
    const sh = getSheets();
    if (!sh) return missing('Sheets');
    sh.close();
    return quiet({ closed: true });
  },
};

// ---------------------------------------------------------------- saved views, revision, fly-through, hover

export const viewsPlay: OpImpl<{ state?: 'on' | 'off' | 'toggle'; dwellMs?: number }> = {
  execute(ctx, p) {
    const v = ctx.services.get('views');
    if (!v) return missing('Saved views');
    const on = want(p.state) ?? !v.playing;
    if (on) v.play(p.dwellMs); else if (v.playing) v.stop();
    return quiet({ playing: v.playing });
  },
};

export const revisionWalk: OpImpl = {
  async execute() {
    const r = getRevision();
    if (!r) return missing('The revision tool');
    try { await r.review(); } catch (e) { return failed(msg(e)); }
    return quiet({ walking: r.state().walking });
  },
};

export const flythroughAdd: OpImpl<{ name?: string }> = {
  execute(ctx, p) {
    const f = ctx.services.get('flythrough');
    if (!f) return missing('Fly-throughs');
    try {
      const i = f.add(p.name ? { name: p.name } : {});
      return quiet({ keyframe: i + 1, keyframes: f.keyframes().length });
    } catch (e) { return failed(msg(e)); }
  },
};

export const hoverToggle: OpImpl<{ state?: 'on' | 'off' | 'toggle' }> = {
  async execute(_ctx, p) {
    const { toggleHoverInfo } = await import('../plugins/hoverInfo');
    const on = toggleHoverInfo(want(p.state));
    return on === null ? missing('The hover card') : quiet({ on });
  },
};

