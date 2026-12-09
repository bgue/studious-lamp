// Implementations of the cleanup, drawings, point cloud, concrete and classify operators in `toolOps.ts`. Loaded on the first run. They reach
// the features through `ctx.services` where a service exists, else through the typed readers of `ops/featureApis.ts`.

import { getCleanup, getClassifyApi, getIdentity, getMarkup, getPointCloud } from './featureApis';
import { classifyRun } from './classifyOpsImpl';
import type { OpContext, OpFileRef, OpImpl, OpOutcome, ViewerOpContext } from './types';

type FileParam = { [key: string]: string };
const ref = (f: FileParam): OpFileRef => f as unknown as OpFileRef;

const failed = (message: string, code: 'failed' | 'poll_refused' | 'bad_params' = 'failed'): OpOutcome => ({ ok: false, error: { code, message } });
const missing = (what: string): OpOutcome => failed(`${what} is not available.`, 'poll_refused');
const quiet = (facts: Record<string, number | boolean | string> = {}, value: unknown = facts): OpOutcome => ({ ok: true, value, facts });
const done = (summary: string, facts: Record<string, number | boolean | string> = {}, value: unknown = facts): OpOutcome => ({ ok: true, value, summary, facts });
const msg = (e: unknown): string => (e instanceof Error ? e.message : String(e));
const viewer = (ctx: OpContext): ViewerOpContext => ctx as ViewerOpContext;

// ---------------------------------------------------------------- cleanup

export const cleanupPreview: OpImpl = {
  execute() {
    const c = getCleanup();
    if (!c) return missing('The cleanup tool');
    const r = c.preview();
    return r ? quiet({ matches: r.total }) : failed('There is nothing to preview: no model is loaded.');
  },
};

export const cleanupHide: OpImpl = {
  execute() {
    const c = getCleanup();
    if (!c) return missing('The cleanup tool');
    const r = c.hide();
    return r ? quiet({ matches: r.total }) : failed('There is nothing to hide: no model is loaded.');
  },
};

export const cleanupRestore: OpImpl = {
  execute() {
    const c = getCleanup();
    if (!c) return missing('The cleanup tool');
    return quiet({ restored: c.restore() });
  },
};

// ---------------------------------------------------------------- drawings

export const markupNew: OpImpl<{ title?: string }> = {
  execute(ctx, p) {
    const m = getMarkup();
    if (!m) return missing('Drawings');
    try {
      const issues = ctx.services.get('issues');
      const set = issues ? issues.newSketch(p.title || undefined) : m.create(p.title || undefined);
      return quiet({ markups: set.markups.length });
    } catch (e) { return failed(msg(e)); }
  },
};

export const markupJson: OpImpl = {
  execute() {
    const m = getMarkup();
    if (!m) return missing('Drawings');
    try {
      const f = m.exportJson({ download: true });
      return quiet({ bytes: f.bytes.length });
    } catch (e) { return failed(msg(e)); }
  },
};

export const markupPdf: OpImpl = {
  async execute() {
    const m = getMarkup();
    if (!m) return missing('Drawings');
    try {
      const f = await m.exportPdf({ download: true });
      return quiet({ bytes: f.bytes.length });
    } catch (e) { return failed(msg(e)); }
  },
};

// ---------------------------------------------------------------- point cloud

export const pointcloudDeviation: OpImpl = {
  async execute() {
    const pc = getPointCloud();
    if (!pc) return missing('The point cloud tool');
    const d = await pc.computeDeviation();
    return d ? quiet({ sampled: d.sampled, related: d.related, unrelated: d.unrelated }) : failed('Deviation needs an open point cloud and a model with geometry.');
  },
};

export const pointcloudRefine: OpImpl = {
  async execute() {
    const pc = getPointCloud();
    if (!pc) return missing('The point cloud tool');
    const r = await pc.refine();
    return r ? quiet({ refined: true }) : failed('Refining needs an open point cloud and a model with geometry.');
  },
};

// ---------------------------------------------------------------- concrete: rebar mapping

export const identityExport: OpImpl<{ confirmFindings?: boolean }> = {
  async execute(_ctx, p) {
    const id = getIdentity();
    if (!id) return missing('The concrete tool');
    if (p.confirmFindings === undefined) { id.openExport(); return quiet({ dialog: true }); }
    try {
      const r = await id.exportRebar({ confirmed: p.confirmFindings, target: 'download' });
      return done(`Exported ${r.files.length} file${r.files.length === 1 ? '' : 's'} and ${r.manifestName}: ${r.elements} element${r.elements === 1 ? '' : 's'}`, { elements: r.elements, files: r.files.length, findings: r.findings.length }, { exportId: r.exportId, elements: r.elements, files: r.files, manifest: r.manifestName });
    } catch (e) { return failed(msg(e)); }
  },
};

export const identityImport: OpImpl<{ file?: FileParam; manifest?: FileParam }> = {
  async execute(ctx, p) {
    const id = getIdentity();
    if (!id) return missing('The concrete tool');
    if (!p.file) { id.openImport(); return quiet({ dialog: true }); }
    try {
      const dec = new TextDecoder();
      const f = await ctx.io.read(ref(p.file));
      const m = p.manifest ? dec.decode((await ctx.io.read(ref(p.manifest))).bytes) : undefined;
      const cov = await id.importText(f.name, dec.decode(f.bytes), m);
      const counts = cov.counts as unknown as Record<string, number>;
      return done(Object.entries(counts).map(([k, n]) => `${n} ${k}`).join(', '), counts, { counts });
    } catch (e) { return failed(msg(e)); }
  },
};

// ---------------------------------------------------------------- classify

export const classifySelection: OpImpl = {
  execute: (ctx) => classifyRun.execute(ctx, { scope: 'selection' }),
};

export const classifyColour: OpImpl<{ state?: 'on' | 'off' | 'toggle' }> = {
  execute(_ctx, p) {
    const api = getClassifyApi();
    if (!api) return missing('The classifier');
    const now = api.colourByDiscipline();
    const on = api.colourByDiscipline(p.state === 'on' ? true : p.state === 'off' ? false : !now);
    return quiet({ on });
  },
};

export const classifyEpdList: OpImpl = {
  execute() {
    const api = getClassifyApi();
    if (!api) return missing('The classifier');
    const st = api.epd.state();
    const links = st.links as { materials?: Record<string, string>; sets?: Array<{ name: string; epdId: string; members: string[] }>; elements?: Record<string, string> };
    const sets = (links.sets ?? []).map((x) => ({ name: x.name, epd: x.epdId, elements: x.members.length }));
    const elementLinks = Object.keys(links.elements ?? {}).length;
    return done(`${st.epds.length} EPD${st.epds.length === 1 ? '' : 's'}, ${Object.keys(links.materials ?? {}).length} material link${Object.keys(links.materials ?? {}).length === 1 ? '' : 's'}`, { epds: st.epds.length, elementLinks }, { epds: st.epds, materials: links.materials ?? {}, sets, elementLinks });
  },
};

export const classifyEpdLink: OpImpl<{ level: 'material' | 'set' | 'element'; epd?: string; material?: string; name?: string }> = {
  execute(ctx, p) {
    const api = getClassifyApi();
    if (!api) return missing('The classifier');
    const id = p.epd && p.epd.trim() ? p.epd.trim() : null;
    try {
      const sel = ctx.selection.get() ?? [];
      const gids = (): string[] => {
        if (sel.length === 0) throw new Error('Select elements in the model first.');
        return sel.map((i) => api.buildInput(i)?.id ?? '').filter((g) => g !== '');
      };
      if (p.level === 'material') {
        const code = (p.material ?? '').trim() || (sel[0] !== undefined ? api.facets.of(sel[0]).Material?.code ?? '' : '');
        if (!code) throw new Error('Give a material code, or select an element that has a Material facet value.');
        api.epd.linkMaterial(code, id);
        return done(id ? `Linked ${code} to ${id}` : `Removed the EPD link of ${code}`, { elements: 0 }, { level: 'material', elements: 0 });
      }
      const g = gids();
      if (p.level === 'set') {
        const name = (p.name ?? '').trim();
        if (!name) throw new Error('A set needs a name.');
        api.epd.linkSet(name, id, g);
      } else api.epd.linkElements(g, id);
      return done(id ? `Linked ${g.length} element${g.length === 1 ? '' : 's'} to ${id}` : `Removed the EPD link of ${g.length} element${g.length === 1 ? '' : 's'}`, { elements: g.length }, { level: p.level, elements: g.length });
    } catch (e) { return failed(msg(e), 'bad_params'); }
  },
};

export const classifyEpdImport: OpImpl<{ file: FileParam }> = {
  async execute(ctx, p) {
    const api = getClassifyApi();
    if (!api) return missing('The classifier');
    try {
      const f = await ctx.io.read(ref(p.file));
      const r = api.epd.import(new TextDecoder().decode(f.bytes));
      if (r.count === 0 && r.problems.length) return failed(r.problems.slice(0, 3).join(' '), 'bad_params');
      return done(`Imported ${r.count} EPD${r.count === 1 ? '' : 's'}${r.problems.length ? `, ${r.problems.length} problem${r.problems.length === 1 ? '' : 's'}` : ''}`, { imported: r.count, problems: r.problems.length }, { imported: r.count, problems: r.problems });
    } catch (e) { return failed(msg(e)); }
  },
};

export const classifyDecisionsExport: OpImpl = {
  async execute(ctx) {
    const api = getClassifyApi();
    if (!api) return missing('The classifier');
    try {
      const text = api.package.exportDecisions();
      const name = `classification-decisions-${viewer(ctx).viewer.app.modelName}.xrd.json`;
      await ctx.io.write(name, text, 'application/json');
      return done(`Wrote ${name}`, { bytes: text.length });
    } catch (e) { return failed(msg(e)); }
  },
};
