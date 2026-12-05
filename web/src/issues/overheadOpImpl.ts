// Implementation of `issues.overhead`: the overhead view of the issues as a standalone SVG or a one-file HTML with a table. In the viewer
// it takes the live filter, colouring and section box through the `field` service; on the command line it reads the model's element
// bounds and the issues of `--issues` (every issue, coloured by type: there is no filter state headless). The page and its contents are
// described in overheadModel.ts and overheadSvg.ts.

import { headlessProjectData } from '../bcf/projectFile';
import type { FieldTopic } from './fieldTypes';
import { BUILTIN_TEMPLATES, isPrivateProp } from './fieldModel';
import type { OpContext, OpImpl, OpOutcome, OpValue } from '../ops/types';
import { buildOverhead, plainIssueSet } from './overheadModel';
import type { OverheadData, OverheadSource } from './overheadModel';
import { prepareFootprints } from './overheadFootprints';
import type { PreparedPlan, Rect } from './overheadFootprints';
import { SubsetError, fileNameOf, groupTopics, parseJobs, subsetTopics, uniqueName } from './issueSubset';
import type { Job } from './issueSubset';
import { buildIndexHtml } from './overheadIndex';
import type { IndexRow } from './overheadIndex';
import { parseRegion, regionText } from './overheadRegion';
import type { RegionSpec } from './overheadRegion';
import { lookOfMode, parseLook, resolveLook } from './overheadLook';
import type { Look } from './overheadLook';
import { buildOverheadHtml, buildOverheadSvg } from './overheadSvg';
import { hullsOfScene } from './overheadHull';
import { resolveGeoref } from '../map/geo';
import type { MapConversion, SiteGeo } from '../types';

const fail = (code: 'bad_params' | 'failed' | 'no_model', message: string): OpOutcome => ({ ok: false, error: { code, message } });

/** The source on the command line: the files' element bounds, the issues of `--issues`, the partitions when they are computed. */
export function headlessSource(ctx: OpContext): OverheadSource | null {
  const m = ctx.model;
  if (!m) return null;
  const topics = (ctx.issues?.topics() ?? []) as readonly FieldTopic[];
  const templates = headlessProjectData(ctx.issues, null, BUILTIN_TEMPLATES).templates;
  const numbers = new Map<string, number>();
  const used = new Set<number>();
  for (const t of topics) if (t.pinNumber !== undefined && !used.has(t.pinNumber)) { used.add(t.pinNumber); numbers.set(t.guid, t.pinNumber); }
  let next = Math.max(0, ...used) + 1;
  for (const t of topics) if (!numbers.has(t.guid)) numbers.set(t.guid, next++);
  const loc = resolveGeoref({
    ...(m.scene.mapConversion ? { mapConversion: m.scene.mapConversion as MapConversion } : {}),
    ...(m.scene.siteGeo ? { siteGeo: m.scene.siteGeo as SiteGeo } : {}),
    shift: m.scene.originShift,
  });
  return {
    georef: loc.georef,
    geoStatus: loc.status,
    modelName: m.files.map((f) => f.name).join(', ') || 'model',
    scene: m.scene,
    partition: ctx.partitions?.current() ?? null,
    box: null,
    issues: () => plainIssueSet(topics, m.scene),
    isPrivate: (s, p) => isPrivateProp(templates, s, p),
    people: false,
    numberOf: (t) => numbers.get(t.guid) ?? 0,
    hulls: () => hullsOfScene(m.scene),
  };
}


export type IssuesOverheadParams = {
  region?: string; filter?: boolean; format?: 'svg' | 'html'; props?: string[]; gps?: boolean; look?: string; cut?: number;
  where?: string; near?: string; radius?: number; sameLevel?: boolean; splitBy?: string; title?: string; fileName?: string;
};
export type IssuesOverheadBatchParams = { jobs?: OpValue[]; jobsFile?: { $file: string }; filter?: boolean };

type OutFile = { name: string; text: string; row: IndexRow; data: OverheadData; format: string; gps: boolean; look: Look };

/** Everything the jobs of one run share: the source, the prepared plan, the names taken and the files made so far. */
interface Run {
  ctx: OpContext;
  src: OverheadSource;
  plan: PreparedPlan;
  taken: Set<string>;
  files: OutFile[];
  date: Date;
  filter: boolean;
}

const asError = (e: unknown): OpOutcome => fail('bad_params', e instanceof Error ? e.message : String(e));

/** The columns of the properties a template marks private, as they occur in the issues: they must not show in an exported file. */
function privateWords(src: OverheadSource, topics: readonly FieldTopic[]): string[] {
  const out = new Set<string>();
  for (const t of topics) for (const s in t.field?.psets ?? {}) for (const p in t.field!.psets![s]!) if (src.isPrivate(s, p)) { out.add(`${s}.${p}`.toLowerCase()); out.add(p.toLowerCase()); }
  return [...out];
}

/** Render one job (one operator call, or one entry of a job file) into `run.files`. Returns an outcome only on failure. */
async function renderJob(run: Run, p: IssuesOverheadParams & { name?: string }): Promise<OpOutcome | null> {
  const { ctx, src } = run;
  let region: RegionSpec;
  try { region = parseRegion(p.region ?? 'model'); } catch (e) { return asError(e); }
  const format = p.format ?? 'svg';
  if (format !== 'svg' && format !== 'html') return fail('bad_params', 'format: svg or html');
  let choice;
  try { choice = parseLook(p.look); } catch (e) { return asError(e); }
  if (p.cut !== undefined && !(typeof p.cut === 'number' && Number.isFinite(p.cut))) return fail('bad_params', 'cut: a number of metres (IFC z).');
  // `current`: the display mode of the viewer, solid on the command line
  let nowLook: Look | null = null;
  if (choice === 'current' && ctx.viewer && typeof window !== 'undefined') {
    try { nowLook = lookOfMode((window as unknown as { __xrayTopBar?: { active(): string | null } }).__xrayTopBar?.active() ?? null); } catch { nowLook = null; }
  }
  const look = resolveLook(choice, nowLook);
  const gps = p.gps === true;
  if (gps && format !== 'html') return fail('bad_params', 'gps is for format html');
  // the partitions are computed on first use when the region is a cell, a unit or a part is asked for; the outlines only show when they are there already
  if (ctx.partitions && (region.kind === 'cell' || /\b(unit|part|cell|zone|system|location)\b/i.test(`${p.where ?? ''} ${p.splitBy ?? ''}`))) await ctx.partitions.ensure();

  // ---- the subset: where, near, then the groups
  const base = src.issues(run.filter);
  let subset;
  try { subset = subsetTopics(base.topics, src.scene, { ...(p.where !== undefined ? { where: p.where } : {}), ...(p.near !== undefined ? { near: p.near } : {}), ...(p.radius !== undefined ? { radius: p.radius } : {}), ...(p.sameLevel !== undefined ? { sameLevel: p.sameLevel } : {}) }); } catch (e) { return asError(e); }
  const priv = privateWords(src, base.topics);
  const words = (t: string): boolean => priv.some((w) => t.toLowerCase().includes(w));
  const subsetText = words(subset.text) ? 'a filter on private properties' : subset.text;
  let groups: Array<{ key: string; label: string; slug: string; topics: readonly FieldTopic[] } | null>;
  const splitBy = (p.splitBy ?? '').trim();
  if (splitBy) {
    if (words(splitBy)) return fail('bad_params', `splitBy: "${splitBy}" is a private property and is not exported`);
    try { groups = groupTopics(subset.topics, src.scene, splitBy); } catch (e) { return asError(e); }
    if (!groups.length) groups = [];
  } else groups = [null];

  // the neighbourhood: the plan of a `near` is the square around the point
  let rect: Rect | undefined;
  if (subset.centre && p.radius) rect = [subset.centre[0] - p.radius, subset.centre[1] - p.radius, subset.centre[0] + p.radius, subset.centre[1] + p.radius];

  for (const g of groups) {
    const keep = g ? new Set(g.topics.map((t) => t.guid)) : new Set(subset.topics.map((t) => t.guid));
    const view: OverheadSource = { ...src, issues: (f) => { const s = src.issues(f); return { ...s, topics: s.topics.filter((t) => keep.has(t.guid)) }; } };
    // splitBy=level on the whole model draws the level's own plan
    let rg = region;
    if (g && g.key !== 'none' && /^level$|^storey$/i.test(splitBy) && region.kind === 'model') rg = { kind: 'level', name: g.key };
    const text = [subsetText, g?.label].filter(Boolean).join('; ');
    const title = p.title ? p.title.replace(/\{group\}/g, g?.label ?? '').replace(/\{model\}/g, src.modelName).replace(/\{job\}/g, p.name ?? '').trim() : undefined;
    const opt = { region: rg, ...(rect ? { rect } : {}), filter: run.filter, grid: true, units: !!src.partition, cells: !!src.partition, props: p.props ?? [], date: run.date, look, ...(p.cut !== undefined ? { cut: p.cut } : {}), ...(title ? { title } : {}), ...(text ? { subsetText: text } : {}) };
    let data: OverheadData;
    try { data = buildOverhead(view, opt, run.plan); } catch (e) {
      // a storey that has no plan of its own (a level of the issues the model does not have): the issues alone, in the whole model
      if (rg !== region) { try { data = buildOverhead(view, { ...opt, region }, run.plan); } catch (e2) { return asError(e2); } } else return asError(e);
    }
    if (gps && !data.geo) return fail('bad_params', 'The model has no location (no IfcMapConversion in a UTM system and no IfcSite latitude and longitude), so gps is not possible. In the viewer, set a map location (Settings > Map > Align manually) and export from there.');
    const out = format === 'html' ? buildOverheadHtml(data, { gps }) : buildOverheadSvg(data);
    let name;
    try { name = fileNameOf({ model: src.modelName, region: data.regionSlug, ...(g ? { group: g.slug } : {}), look, ...(p.name ? { job: p.name } : {}), ...(g ? { split: splitBy } : {}), n: run.files.length + 1 }, format, p.fileName); } catch (e) { return asError(e); }
    name = uniqueName(name, run.taken);
    run.files.push({ name, text: out, row: { file: name, label: g?.label ?? p.name ?? data.regionLabel, issues: data.pins.length, bytes: out.length, detail: [data.regionLabel, subsetText].filter(Boolean).join(' · ') }, data, format, gps, look });
    ctx.log?.(`[overhead] ${name}: ${data.regionLabel}${g ? `, ${g.label}` : ''}, ${data.pins.length} issues, ${(out.length / 1024).toFixed(0)} KB. ${data.footNote}`);
    if (data.droppedProps.length) ctx.log?.(`[overhead] properties left out (private or on no issue): ${data.droppedProps.join(', ')}`);
  }
  if (!groups.length) ctx.log?.(`[overhead] nothing to write: no issue passes ${subsetText || 'the filter'}${splitBy ? `, so there is nothing to split by ${splitBy}` : ''}`);
  return null;
}

/** Start a run: the source of the viewer or the command line, and the plan of the elements prepared once. */
async function startRun(ctx: OpContext, filter: boolean): Promise<Run | OpOutcome> {
  if (!ctx.model) return fail('no_model', 'No model is loaded.');
  const field = ctx.viewer ? ctx.services.get('field') : undefined;
  const src = field?.overhead ? field.overhead.source() : headlessSource(ctx);
  if (!src) return fail('failed', 'The field issues are not installed.');
  return { ctx, src, plan: prepareFootprints(src.scene.elements, src.scene.originShift ?? [0, 0, 0]), taken: new Set(['index.html']), files: [], date: new Date(), filter };
}

/** Write the files of a run: one by one (command line: into --out), or as one zip when the viewer has several. Returns the result. */
async function finishRun(run: Run, label: string, multi: boolean): Promise<OpOutcome> {
  const { ctx, src, files } = run;
  if (!files.length) return { ok: true, value: { files: [], count: 0, issues: 0, bytes: 0 }, summary: 'Nothing to write: no issue passes the subset', facts: { files: 0, issues: 0, bytes: 0 } };
  const total = files.reduce((a, f) => a + f.text.length, 0);
  const issues = files.reduce((a, f) => a + f.row.issues, 0);
  const list = files.map((f) => ({ file: f.name, label: f.row.label, issues: f.row.issues, bytes: f.text.length }));
  if (files.length === 1 && !multi) {
    const f = files[0]!;
    await ctx.io.write(f.name, f.text, f.name.endsWith('.html') ? 'text/html;charset=utf-8' : 'image/svg+xml;charset=utf-8');
    const d = f.data;
    return {
      ok: true,
      value: { file: f.name, region: d.regionText, issues: d.pins.length, withoutPin: d.noPin, bytes: f.text.length, look: f.look, shapes: d.footStats.drawn, elements: d.footStats.input, filter: d.filtered ? d.filterText : 'none', types: Object.fromEntries(d.byType), files: list, count: 1 },
      summary: `Wrote ${f.name}: ${d.pins.length} issue${d.pins.length === 1 ? '' : 's'}, ${d.regionLabel}, ${(f.text.length / 1024).toFixed(0)} KB`,
      facts: { issues: d.pins.length, bytes: f.text.length, shapes: d.footStats.drawn, format: f.format, gps: f.gps, look: f.look },
    };
  }
  const index = buildIndexHtml({ title: `${src.modelName} · issues overhead views`, modelName: src.modelName, date: run.date, rows: files.map((f) => f.row) });
  const enc = new TextEncoder();
  let where: string;
  if (ctx.host === 'viewer') {
    // several files in the viewer: one zip, one download
    const { writeZip } = await import('../bcf/zip');
    const zip = await writeZip([...files.map((f) => ({ name: f.name, data: enc.encode(f.text) })), { name: 'index.html', data: enc.encode(index) }]);
    where = `${slugBase(src.modelName)}-issues-${slugBase(label)}.zip`;
    await ctx.io.write(where, zip, 'application/zip');
  } else {
    for (const f of files) await ctx.io.write(f.name, f.text, f.name.endsWith('.html') ? 'text/html;charset=utf-8' : 'image/svg+xml;charset=utf-8');
    await ctx.io.write('index.html', index, 'text/html;charset=utf-8');
    where = 'index.html';
  }
  return {
    ok: true,
    value: { file: where, index: 'index.html', files: list, count: files.length, issues, bytes: total },
    summary: `Wrote ${files.length} files and index.html: ${issues} issue${issues === 1 ? '' : 's'} in all, ${(total / 1024).toFixed(0)} KB${ctx.host === 'viewer' ? ` (one zip, ${where})` : ''}`,
    facts: { files: files.length, issues, bytes: total },
  };
}

const slugBase = (s: string): string => s.replace(/\.[a-z0-9]+$/i, '').replace(/[^\w.-]+/g, '-').replace(/^-+|-+$/g, '') || 'model';

export const issuesOverhead: OpImpl<IssuesOverheadParams> = {
  async execute(ctx, p): Promise<OpOutcome> {
    const run = await startRun(ctx, p.filter !== false);
    if (!('files' in run)) return run;
    const bad = await renderJob(run, p);
    if (bad) return bad;
    return finishRun(run, p.splitBy ?? p.region ?? 'model', !!(p.splitBy ?? '').trim());
  },
};

export const issuesOverheadBatch: OpImpl<IssuesOverheadBatchParams> = {
  async execute(ctx, p): Promise<OpOutcome> {
    let jobs: Job[];
    try {
      if (p.jobs && p.jobsFile) return fail('bad_params', 'give jobs or jobsFile, not both');
      if (p.jobsFile) {
        let f;
        try { f = await ctx.io.read(p.jobsFile); } catch (e) { return fail('bad_params', `Could not read the job file: ${e instanceof Error ? e.message : 'error'}`); }
        jobs = parseJobs(new TextDecoder('utf-8').decode(f.bytes));
      } else if (p.jobs) jobs = parseJobs(p.jobs);
      else return fail('bad_params', 'jobs: give the list of jobs, or --param jobsFile=jobs.json');
    } catch (e) { return asError(e); }
    const run = await startRun(ctx, p.filter !== false);
    if (!('files' in run)) return run;
    for (const [i, job] of jobs.entries()) {
      const bad = await renderJob(run, { ...job, name: job.name ?? `job${i + 1}` });
      if (bad) return bad.ok ? bad : { ok: false, error: { ...bad.error, message: `jobs[${i}]${job.name ? ` (${job.name})` : ''}: ${bad.error.message}` } };
    }
    return finishRun(run, 'batch', true);
  },
};

export { SubsetError, regionText };
