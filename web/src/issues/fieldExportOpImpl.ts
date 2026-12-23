// Implementation of the operators of "Export for the field": issues.select, issues.selection, issues.report and issues.exportField.
// issues.exportField builds its calls in fieldExport.ts and runs the existing operators underneath (issues.overhead, issues.overheadBatch,
// issues.report): nothing of the export code is written twice. The selection lives in the Issues list of the viewer (the picked issues).

import type { OpContext, OpImpl, OpOutcome } from '../ops/types';
import type { FieldTopic } from './fieldTypes';
import { captionText, parseCaptionSpec } from './issueCaption';
import { SubsetError, subsetTopics } from './issueSubset';
import { buildPlan, defaultChoice, fileBase, planSummary } from './fieldExport';
import { FIELD_LOOKS, PICTURES } from './fieldExport';
import type { FieldChoice, FieldIssue, FieldPlan, Format, PanelMode, Panes, Pictures, FieldLook } from './fieldExport';
import { isOpenIssue } from './overheadGps';
import { issuesOverhead, issuesOverheadBatch, overheadSourceOf } from './overheadOpImpl';
import type { OverheadSource } from './overheadModel';
import type { PageSize } from './reportPdf';

const fail = (code: 'bad_params' | 'failed' | 'no_model' | 'needs_viewer' | 'cancelled', message: string): OpOutcome => ({ ok: false, error: { code, message } });
const asError = (e: unknown): OpOutcome => fail('bad_params', e instanceof Error ? e.message : String(e));

type Field = NonNullable<Window['__xrayField']>;
const fieldOf = (ctx: OpContext): Field | undefined => (ctx.viewer ? ctx.services.get('field') : undefined);

const topicsOf = (src: OverheadSource): FieldTopic[] => [...src.issues(false).topics] as FieldTopic[];
const levelOf = (t: FieldTopic): string => t.field?.level?.name?.trim() ?? '';

/** What the dialog and the planner know of an issue. */
export function fieldIssueOf(t: FieldTopic, src: OverheadSource): FieldIssue {
  const n = src.numberOf(t);
  return { guid: t.guid, ...(n > 0 ? { n } : {}), title: t.title, level: levelOf(t), open: isOpenIssue(t.topicStatus), ...(t.priority ? { priority: t.priority } : {}), pin: !!t.pin, ...(t.photos?.length ? { photos: t.photos.length } : {}) };
}

// ---------------------------------------------------------------- issues.select

export type SelectParams = { ids?: string[]; near?: string; radius?: number; sameLevel?: boolean; where?: string; all?: boolean; clear?: boolean; mode?: 'replace' | 'add' | 'remove' | 'toggle' };

export const issuesSelect: OpImpl<SelectParams> = {
  execute(ctx, p): OpOutcome {
    const src = overheadSourceOf(ctx);
    if (!src) return fail('failed', 'The field issues are not installed.');
    const field = fieldOf(ctx);
    const topics = topicsOf(src);
    const mode = p.mode ?? 'replace';
    let guids: string[];
    let text: string;
    if (p.clear) { guids = []; text = 'cleared'; }
    else if (p.all) {
      const shown = field ? new Set(field.visible()) : null;
      guids = topics.filter((t) => !shown || shown.has(t.guid)).map((t) => t.guid);
      text = 'all shown issues';
    } else {
      if (!(p.ids?.length || p.near || p.where)) return fail('bad_params', 'Say which issues: ids (pin numbers such as 12), near and radius, where, all, or clear.');
      if (p.near && !(typeof p.radius === 'number' && p.radius > 0)) return fail('bad_params', 'radius: near needs a radius in metres, such as radius = 10.');
      try {
        const s = subsetTopics(topics, src.scene, {
          ...(p.ids?.length ? { ids: p.ids } : {}), ...(p.where ? { where: p.where } : {}),
          ...(p.near ? { near: p.near, radius: p.radius! } : {}), ...(p.sameLevel ? { sameLevel: true } : {}),
        });
        guids = s.topics.map((t) => t.guid);
        text = s.text || 'the chosen issues';
      } catch (e) { return asError(e); }
    }
    const byGuid = new Map(topics.map((t) => [t.guid, t]));
    const numbers = guids.map((g) => src.numberOf(byGuid.get(g)!)).filter((n) => n > 0);
    if (field?.pick) field.pick(guids, p.clear ? 'replace' : mode);
    else ctx.log?.('[select] no Issues list here: the selection is only reported');
    const now = field?.picked ? field.picked().length : guids.length;
    return {
      ok: true,
      value: { count: guids.length, selected: now, numbers, text, mode },
      summary: p.clear ? 'Selection cleared' : `${mode === 'replace' ? 'Selected' : mode === 'add' ? 'Added' : mode === 'remove' ? 'Removed' : 'Toggled'} ${guids.length} issue${guids.length === 1 ? '' : 's'} (${text}); ${now} selected`,
      facts: { matched: guids.length, selected: now },
    };
  },
};

// ---------------------------------------------------------------- issues.selection

export const issuesSelection: OpImpl<Record<string, never>> = {
  execute(ctx): OpOutcome {
    const src = overheadSourceOf(ctx);
    if (!src) return fail('failed', 'The field issues are not installed.');
    const field = fieldOf(ctx);
    const picked = field?.picked ? field.picked() : [];
    const by = new Map(topicsOf(src).map((t) => [t.guid, t]));
    const issues = picked.map((g) => by.get(g)).filter((t): t is FieldTopic => !!t).map((t) => ({ number: src.numberOf(t), guid: t.guid, title: t.title, status: t.topicStatus, level: levelOf(t) }));
    return { ok: true, value: { count: issues.length, issues }, summary: `${issues.length} issue${issues.length === 1 ? '' : 's'} selected`, facts: { selected: issues.length } };
  },
};

// ---------------------------------------------------------------- issues.report

export type ReportParams = { ids?: string[]; summary?: boolean; page?: PageSize; photos?: boolean; links?: boolean; sitePlan?: boolean; modelViews?: boolean; planSection?: boolean; look?: 'cutaway' | 'seethrough'; title?: string; fileName?: string; captions?: string[] };

export const issuesReport: OpImpl<ReportParams> = {
  async execute(ctx, p): Promise<OpOutcome> {
    if (!ctx.viewer) return fail('needs_viewer', 'The PDF sheets are drawn by the viewer (snapshots and plans need its renderer).');
    const src = overheadSourceOf(ctx);
    const ctl = (window as unknown as { __xrayIssues?: { controller?: import('./controller').IssuesController } }).__xrayIssues?.controller;
    if (!src || !ctl) return fail('failed', 'The Issues panel is not available.');
    const topics = topicsOf(src);
    let guids: string[] | undefined;
    if (p.ids?.length) {
      try { guids = subsetTopics(topics, src.scene, { ids: p.ids }).topics.map((t) => t.guid); } catch (e) { return asError(e); }
      if (!guids.length) return fail('bad_params', 'None of these issues exists.');
    }
    let spec;
    try { spec = parseCaptionSpec(p.captions); } catch (e) { return asError(e); }
    const captions = spec ? new Map(topics.map((t) => [t.guid, captionText(t, src.numberOf(t), spec, { isPrivate: src.isPrivate })] as const).filter(([, c]) => !!c)) : undefined;
    const { makeIssueReport } = await import('./reportRender');
    const r = await makeIssueReport(ctl, {
      page: p.page ?? 'A4', planSection: p.planSection ?? false,
      ...(guids ? { guids } : {}), ...(p.summary !== undefined ? { summary: p.summary } : {}), ...(p.title ? { title: p.title } : {}), ...(p.fileName ? { fileName: p.fileName } : {}),
      ...(p.photos !== undefined ? { photos: p.photos } : {}), ...(p.links === false ? { links: false } : {}), ...(p.sitePlan ? { sitePlan: true } : {}), ...(p.modelViews !== undefined ? { modelViews: p.modelViews } : {}), ...(p.look === 'seethrough' ? { look: 'seethrough' as const } : {}), ...(captions ? { captions } : {}),
      onProgress: (text, done, total) => ctx.progress(done, total, text), signal: ctx.signal,
    }).catch((e: unknown) => { if (ctx.signal.aborted) return null; throw e; });
    if (!r) return fail('cancelled', 'Stopped.');
    await ctx.io.write(r.name, r.bytes, 'application/pdf');
    return {
      ok: true,
      value: { file: r.name, issues: r.issues, pages: r.pages, bytes: r.bytes.length, images: r.images },
      summary: `Wrote ${r.name}: ${r.issues} issue${r.issues === 1 ? '' : 's'}, ${r.pages} pages, ${(r.bytes.length / 1024).toFixed(0)} KB`,
      facts: { issues: r.issues, pages: r.pages, bytes: r.bytes.length },
    };
  },
};

// ---------------------------------------------------------------- issues.exportField

export type ExportFieldParams = {
  links?: boolean;
  name?: string;
  which?: 'selection' | 'filter' | 'open' | 'all';
  ids?: string[]; near?: string; radius?: number; sameLevel?: boolean; where?: string;
  format?: Format;
  panes?: Panes; panel?: PanelMode; gps?: boolean; compass?: boolean; marks?: boolean; headingUp?: boolean; nearbyMode?: boolean; nearby?: number;
  photos?: boolean; progress?: boolean;
  /** html: which 3D pictures the page carries (default both). */
  pictures?: Pictures;
  /** html: the look of the plan and the 3D pictures (default cutaway). */
  look?: FieldLook;
  /** html: the interactive 3D model (default none). */
  model3d?: 'none' | 'near'; model3dRadius?: number;
  summary?: boolean; page?: PageSize; pdfPhotos?: boolean; sitePlan?: boolean; modelViews?: boolean;
  captions?: string[]; perLevel?: boolean; priorityFirst?: boolean;
};

/** Which issues, as guids and in list order: ids, near and where narrow `which`. */
export function chooseIssues(src: OverheadSource, field: Field | undefined, p: { which?: string; ids?: readonly string[]; near?: string; radius?: number; sameLevel?: boolean; where?: string }): { topics: FieldTopic[]; text: string } {
  const all = topicsOf(src);
  let pool = all;
  let text = '';
  if (!p.ids?.length && !p.near && !p.where) {
    const which = p.which ?? (field?.picked?.().length ? 'selection' : 'filter');
    if (which === 'selection') {
      const set = new Set(field?.picked ? field.picked() : []);
      pool = all.filter((t) => set.has(t.guid));
      text = 'the selected issues';
    } else if (which === 'filter') {
      const set = field ? new Set(field.visible()) : null;
      pool = all.filter((t) => !set || set.has(t.guid));
      text = 'the issues the list shows';
    } else if (which === 'open') { pool = all.filter((t) => isOpenIssue(t.topicStatus)); text = 'the open issues'; }
    else { text = 'all issues'; }
    return { topics: pool, text };
  }
  const s = subsetTopics(all, src.scene, {
    ...(p.ids?.length ? { ids: p.ids } : {}), ...(p.where ? { where: p.where } : {}),
    ...(p.near ? { near: p.near, radius: p.radius ?? 10 } : {}), ...(p.sameLevel ? { sameLevel: true } : {}),
  });
  return { topics: s.topics, text: s.text };
}

/** The choice of the operator parameters, over the defaults. */
export function choiceOfParams(p: ExportFieldParams): FieldChoice {
  const d = defaultChoice();
  const gps = p.gps ?? d.html.gps;
  const pics = p.pictures ?? 'both';
  if (!PICTURES.includes(pics)) throw new Error('pictures: none, area, issues or both');
  const look = p.look ?? d.html.look;
  if (!FIELD_LOOKS.includes(look)) throw new Error(`look: ${FIELD_LOOKS.join(', ')}`);
  let words: string[] = [];
  try { const sp = parseCaptionSpec(p.captions); words = sp ? ['number'].filter(() => sp.number).concat(sp.id ? ['id'] : [], sp.tags ? ['tags'] : [], sp.title ? ['title'] : [], sp.field ? [sp.field] : []) : []; } catch { words = []; }
  return {
    ...d,
    format: p.format ?? 'html',
    name: p.name?.trim() || d.name,
    perLevel: p.perLevel ?? false,
    priorityFirst: p.priorityFirst ?? false,
    links: p.links ?? true,
    html: {
      panes: p.panes ?? d.html.panes, panel: p.panel ?? d.html.panel, gps, compass: p.compass ?? d.html.compass, marks: p.marks ?? d.html.marks, headingUp: p.headingUp ?? false,
      nearby: p.nearbyMode ?? true, nearbyRadius: p.nearby ?? d.html.nearbyRadius, photos: p.photos ?? false, progress: p.progress ?? false,
      area: pics === 'area' || pics === 'both', perIssue: pics === 'issues' || pics === 'both', look,
      model3d: p.model3d === 'near', model3dRadius: p.model3dRadius ?? d.html.model3dRadius,
    },
    pdf: { summary: p.summary ?? true, page: p.page ?? 'A4', photos: p.pdfPhotos ?? true, sitePlan: p.sitePlan ?? true, modelViews: p.modelViews ?? true },
    captions: { on: words.length > 0, words: words.length ? words : d.captions.words },
  };
}

/** Run the plan's operator calls with their downloads collected, then hand out one file (or one zip). */
export async function runPlan(ctx: OpContext, plan: FieldPlan, zipName: string): Promise<OpOutcome> {
  const got: Array<{ name: string; data: Uint8Array | string; mime?: string }> = [];
  const sub: OpContext = { ...ctx, io: { ...ctx.io, write: async (name, data, mime) => { got.push({ name, data, ...(mime ? { mime } : {}) }); } } };
  const lines: string[] = [];
  let pages = 0;
  if (plan.html) {
    const r = plan.html.op === 'issues.overheadBatch'
      ? await issuesOverheadBatch.execute(sub, plan.html.params as never)
      : await issuesOverhead.execute(sub, plan.html.params as never);
    if (!r.ok) return r;
    if (r.summary) lines.push(r.summary);
  }
  if (ctx.signal.aborted) return fail('cancelled', 'Stopped.');
  if (plan.pdf) {
    const r = await issuesReport.execute(sub, plan.pdf.params as never);
    if (!r.ok) return r;
    pages = (r.value as { pages?: number }).pages ?? 0;
    if (r.summary) lines.push(r.summary);
  }
  if (!got.length) return fail('bad_params', 'Nothing to write: none of the chosen issues has a pin for the page, and no PDF was asked for.');
  let file = got[0]!.name;
  if (got.length === 1) await ctx.io.write(got[0]!.name, got[0]!.data, got[0]!.mime);
  else {
    const { writeZip } = await import('../bcf/zip');
    const enc = new TextEncoder();
    file = zipName;
    await ctx.io.write(file, await writeZip(got.map((g) => ({ name: g.name, data: typeof g.data === 'string' ? enc.encode(g.data) : g.data }))), 'application/zip');
  }
  return {
    ok: true,
    value: { file, files: got.map((g) => g.name), issues: plan.count, pinned: plan.pinned, pages, html: !!plan.html, pdf: !!plan.pdf, notes: plan.notes },
    summary: `Exported for the field: ${file} (${lines.join('; ')})`,
    facts: { issues: plan.count, pinned: plan.pinned, pages, files: got.length },
  };
}

export const issuesExportField: OpImpl<ExportFieldParams> = {
  async execute(ctx, p): Promise<OpOutcome> {
    const src = overheadSourceOf(ctx);
    if (!src) return fail('failed', 'The field issues are not installed.');
    let chosen;
    try { chosen = chooseIssues(src, fieldOf(ctx), p); } catch (e) { return asError(e); }
    if (!chosen.topics.length) return fail('bad_params', `No issue to export: ${chosen.text || 'the choice'} is empty. Select issues first, or say which with ids, near and radius, where or which.`);
    let choice;
    try { choice = choiceOfParams(p); } catch (e) { return asError(e); }
    if ((choice.format === 'pdf' || choice.format === 'both') && !ctx.viewer) return fail('needs_viewer', 'The PDF sheets are drawn by the viewer; format = "html" works on the command line.');
    const plan = buildPlan(choice, chosen.topics.map((t) => fieldIssueOf(t, src)), { located: !!src.georef });
    ctx.log?.(`[exportField] ${planSummary(plan, choice)}`);
    for (const n of plan.notes) ctx.log?.(`[exportField] ${n}`);
    return runPlan(ctx, plan, `${fileBase(choice.name)}.zip`);
  },
};

export { SubsetError };
