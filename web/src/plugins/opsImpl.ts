// Implementations of the plugin operators (section, views, measure, bcf, configuration). Loaded on the first run (`pluginOps.ts`). They reach
// the features through `ctx.services`, never through `window.__xray*`.

import type { BcfVersion } from '../bcf/model';
import { emptyProject } from '../bcf/model';
import type { OpContext, OpImpl, OpOutcome, ViewerOpContext } from '../ops/types';

const done = (summary: string | undefined, facts: Record<string, number | boolean | string> = {}, value: unknown = facts): OpOutcome => ({ ok: true, value, ...(summary ? { summary } : {}), facts });
const quiet = (facts: Record<string, number | boolean | string> = {}): OpOutcome => done(undefined, facts);
const failed = (message: string, code: 'failed' | 'poll_refused' = 'failed'): OpOutcome => ({ ok: false, error: { code, message } });
const missing = (what: string): OpOutcome => failed(`${what} is not available.`, 'poll_refused');
const msg = (e: unknown): string => (e instanceof Error ? e.message : String(e));

// ---------------------------------------------------------------- section

export const sectionFitSelection: OpImpl = {
  execute(ctx) {
    const s = ctx.services.get('section');
    if (!s) return missing('The section tool');
    s.fitToSelection();
    return quiet();
  },
};

export const sectionClear: OpImpl = {
  execute(ctx) {
    const s = ctx.services.get('section');
    if (!s) return missing('The section tool');
    s.clear();
    return quiet();
  },
};

// ---------------------------------------------------------------- views

export const viewsSave: OpImpl<{ name?: string }> = {
  execute(ctx, p) {
    const v = ctx.services.get('views');
    if (!v) return missing('Saved views');
    try {
      const saved = v.save(p.name || undefined);
      return done(`Saved view "${saved.name}". Shift+PageUp and Shift+PageDown step through the views.`, { views: v.list().length });
    } catch (e) { return failed(msg(e)); }
  },
};

export const viewsNext: OpImpl = {
  execute(ctx) {
    const v = ctx.services.get('views');
    if (!v) return missing('Saved views');
    return quiet({ moved: v.next() !== null });
  },
};

export const viewsPrev: OpImpl = {
  execute(ctx) {
    const v = ctx.services.get('views');
    if (!v) return missing('Saved views');
    return quiet({ moved: v.prev() !== null });
  },
};

// ---------------------------------------------------------------- measure

export const measureClear: OpImpl = {
  execute(ctx) {
    const m = ctx.services.get('measure');
    if (!m) return missing('The measure tool');
    const before = m.snapshot();
    m.clear();
    return { ok: true, value: { cleared: before.length }, facts: { cleared: before.length }, undo: () => m.restore(before) };
  },
};

// ---------------------------------------------------------------- bcf

export const bcfCreate: OpImpl<{ title?: string }> = {
  async execute(ctx, p) {
    const issues = ctx.services.get('issues');
    const bcf = issues?.controller.bcf;
    if (!issues || !bcf) return missing('Issues');
    issues.open('issues');
    if (!p.title) {
      const { openTopicDialog } = await import('../bcf/ui');
      openTopicDialog(bcf);
      return quiet({ dialog: true });
    }
    const t = bcf.createTopic({ title: p.title });
    return done(`Issue created`, { created: 1 }, { guid: t.guid });
  },
};

async function exportBcf(ctx: OpContext, version: BcfVersion | undefined): Promise<OpOutcome> {
  const topics = ctx.issues?.topics() ?? [];
  const v = version ?? '2.1';
  if (ctx.viewer) {
    const bcf = (ctx as ViewerOpContext).viewer.app.services.get('bcf');
    if (!bcf) return missing('BCF');
    await bcf.download(version);
    return done(undefined, { topics: topics.length, version: version ?? 'default' });
  }
  const { writeBcf } = await import('../bcf/write');
  const project = { ...emptyProject(v), topics: [...topics] };
  const { headlessProjectData } = await import('../bcf/projectFile');
  const { BUILTIN_TEMPLATES } = await import('../issues/fieldModel');
  const pd = headlessProjectData(ctx.issues, ctx.partitions as { stored?(): never } | null, BUILTIN_TEMPLATES);
  const bytes = await writeBcf(project, v, { templates: pd.templates, project: pd });
  await ctx.io.write('issues.bcfzip', bytes, 'application/octet-stream');
  return done(`Wrote ${topics.length} issue${topics.length === 1 ? '' : 's'} as BCF ${v}`, { topics: topics.length, version: v, bytes: bytes.length });
}

export const bcfExport: OpImpl<{ version?: BcfVersion }> = {
  execute: (ctx, p) => exportBcf(ctx, p.version),
};

export const bcfClear: OpImpl = {
  execute(ctx) {
    const bcf = ctx.services.get('bcf');
    if (!bcf) return missing('BCF');
    const n = bcf.clearViewpoint();
    return quiet({ cleared: n });
  },
};

// ---------------------------------------------------------------- configuration

export const configReset: OpImpl = {
  async execute(ctx) {
    const cfg = ctx.services.get('config');
    if (!cfg) return missing('The configuration');
    const issues = await cfg.reset();
    const app = (ctx as ViewerOpContext).viewer.app;
    const text = issues.length ? `Reset with ${issues.length} problem${issues.length === 1 ? '' : 's'}: ${issues[0]!.path}` : 'Settings reset to the defaults.';
    app.showMessage(text);
    setTimeout(() => app.showMessage(null), 3000);
    return { ok: true, value: { problems: issues.length }, facts: { problems: issues.length } };
  },
};
