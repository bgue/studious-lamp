// Implementation of `issues.import` (docs/design/operators.md section 7): the pure importer of the field issues (parse, map, tag scan, plan)
// without a dialog. Headless it reads the file through `ctx.io`, anchors by tag, gets the location from the partitions (computed on first
// use), writes the issues as BCF under --out and prints the import console summary through `ctx.log`. In the viewer it adopts the topics
// through the field issues host and records the `issue.import` event. The tag property "auto" is taken only when the scan's suggest rule
// accepts one; otherwise the run stops and lists the candidates.

import type { BcfTopic } from '../bcf/model';
import type { OpContext, OpImpl, OpOutcome } from '../ops/types';
import { BUILTIN_TEMPLATES } from './fieldModel';
import { loadTemplates } from './fieldStore';
import type { ColumnMapping, FieldHost, FieldTopic, ImportOptions, ImportTarget, LengthUnit, TagScan } from './fieldTypes';
import { cleanName, detectMapping, sourceNameOf } from './importMap';
import { ImportLimitError, formatOfName, parseIssueListAsync } from './importParse';
import { ledgerData, logImport, reportOf } from './importLog';
import type { LogConsole } from './importLog';
import { levelFn, planImportAsync, tagsOf } from './importPlan';
import { SAMPLE_ISSUE_LISTS, loadSampleIssueList, sampleSetFor } from './sampleLists';
import { DEFAULT_TIERS, modelTagSource, scanTags } from './tagIndex';

export type IssuesImportParams = {
  file?: { $file: string };
  source?: string;
  tagProp: string;
  mapping?: Record<string, string>;
  unit: LengthUnit;
  frame: 'ifc' | 'viewer';
  defaultType: string;
  updateStatus: boolean;
  dryRun: boolean;
};

const fail = (code: 'bad_params' | 'failed' | 'cancelled', message: string): OpOutcome => ({ ok: false, error: { code, message } });
const noYield = (): Promise<void> => Promise.resolve();

const TARGETS: ReadonlySet<string> = new Set(['ignore', 'externalId', 'title', 'description', 'type', 'status', 'priority', 'dueDate', 'labels', 'level', 'tag', 'globalId', 'source', 'x', 'y', 'z', 'lat', 'lon', 'elevation', 'person']);

/** The console of the import, as lines: `group` and `table` print flat so a terminal reads them. */
export function lineConsole(write: (line: string) => void): LogConsole {
  let depth = 0;
  const pad = (): string => '  '.repeat(depth);
  const text = (a: unknown[]): string => a.map((x) => (typeof x === 'string' ? x : JSON.stringify(x))).join(' ');
  return {
    group: (...a: unknown[]) => { write(`${pad()}${text(a)}`); depth++; },
    groupEnd: () => { depth = Math.max(0, depth - 1); },
    log: (...a: unknown[]) => write(`${pad()}${text(a)}`),
    table: (rows: unknown) => { if (Array.isArray(rows)) for (const r of rows) write(`${pad()}${Object.entries(r as Record<string, unknown>).map(([k, v]) => `${k}=${String(v)}`).join(' ')}`); },
  } as LogConsole;
}

/** `--param mapping` laid over the detected mapping: a column named there gets that target (`Set.Prop` for a property). */
function applyMapping(detected: ColumnMapping[], given: Record<string, string> | undefined): { mapping: ColumnMapping[]; unknown: string[] } {
  if (!given) return { mapping: detected, unknown: [] };
  const cols = new Set(detected.map((m) => m.column));
  const unknown = Object.keys(given).filter((c) => !cols.has(c));
  const mapping = detected.map((m): ColumnMapping => {
    const t = given[m.column];
    if (t === undefined) return m;
    let target: ImportTarget;
    if (TARGETS.has(t)) target = t as ImportTarget;
    else { const dot = t.indexOf('.'); target = dot > 0 ? { pset: cleanName(t.slice(0, dot)), prop: cleanName(t.slice(dot + 1)) } : { pset: 'Field', prop: cleanName(t) }; }
    return { column: m.column, target, confidence: 1 };
  });
  return { mapping, unknown };
}

/** The source tree of a model when it is loaded in this process (a viewer); the command line has none. */
async function sourceIndexCtx(scene: import('../types').SceneModel, viewer: boolean): Promise<{ sourceIndex?: import('./importPlan').PlanCtx['sourceIndex'] }> {
  if (!viewer) return {};
  try {
    const idx = (await import('../sourcetree/host')).sourceIndexOf(scene);
    return idx ? { sourceIndex: idx } : {};
  } catch { return {}; }
}

const percent = (x: number): string => `${Math.round(x * 100)}%`;

export const issuesImport: OpImpl<IssuesImportParams> = {
  async execute(ctx: OpContext, p): Promise<OpOutcome> {
    const model = ctx.model;
    if (!model) return fail('bad_params', 'No model is open.');
    const scene = model.scene;
    const field: FieldHost | undefined = ctx.viewer ? (ctx.services.get('field')?.host as FieldHost | undefined) : undefined;
    if (ctx.viewer && !field) return fail('failed', 'The field issues are not installed.');
    // ---- the file
    let file: { name: string; bytes: Uint8Array };
    try { file = await ctx.io.read(p.file ?? { $file: '' }); } catch (e) {
      if (ctx.viewer && !p.file) return fail('cancelled', 'No file was chosen.');
      return fail('bad_params', p.file ? `Could not read the file: ${e instanceof Error ? e.message : 'error'}` : 'file: give the list to import, --param file=list.csv');
    }
    const out = ctx.log ? lineConsole(ctx.log) : console;
    const t0 = Date.now();
    let parsed;
    try { parsed = await parseIssueListAsync(formatOfName(file.name), new TextDecoder('utf-8').decode(file.bytes), undefined, noYield); } catch (e) {
      return fail('bad_params', e instanceof ImportLimitError ? e.message : 'The file could not be read as a CSV or JSON issue list. Nothing was imported.');
    }
    const parseMs = Date.now() - t0;
    // ---- the mapping
    const templates = field ? field.templates() : (ctx.viewer ? loadTemplates(null) : [...BUILTIN_TEMPLATES]);
    const detected = detectMapping(parsed, { storeys: scene.storeys.map((s) => s.name), templates });
    const { mapping, unknown } = applyMapping(detected, p.mapping);
    if (unknown.length) return fail('bad_params', `mapping: the file has no column ${unknown.map((c) => `"${c}"`).join(', ')}`);
    const source = (p.source ?? '').trim() || parsed.meta?.sourceName || sourceNameOf(file.name);
    // a document that declares frame or units gives them when the parameter was left at its default
    const frame = p.frame === 'ifc' && parsed.meta?.frame ? parsed.meta.frame : p.frame;
    const unit = p.unit === 'm' && parsed.meta?.units ? parsed.meta.units : p.unit;
    const options: ImportOptions = { source, mapping, frame, unit, defaultType: p.defaultType, tagProperties: [], tiers: [...DEFAULT_TIERS], updateStatus: p.updateStatus, keepPeople: false, ...(parsed.meta?.system ? { system: parsed.meta.system } : {}), ...(parsed.meta?.recordUrl ? { recordUrl: parsed.meta.recordUrl } : {}), ...(parsed.meta?.complete ? { complete: true } : {}),
      ...(parsed.meta?.sources ? { sources: parsed.meta.sources.map((e) => ({ name: e.name, ...(e.system ? { system: e.system } : {}), ...(e.recordUrl ? { recordUrl: e.recordUrl } : {}), ...(e.complete ? { complete: true } : {}) })) } : {}) };
    // ---- the tag property
    let scan: TagScan | null = null;
    let scanMs = 0;
    const tags = tagsOf(parsed, options);
    const want = p.tagProp.trim();
    if (tags.length && want !== 'none') {
      const t1 = Date.now();
      scan = await scanTags(tags, modelTagSource(scene), { tiers: options.tiers, yielder: noYield, signal: { cancelled: false } });
      scanMs = Date.now() - t1;
      if (want === 'auto') {
        if (scan.suggested.length) options.tagProperties = [...scan.suggested];
        else if (scan.candidates.length) {
          const list = scan.candidates.slice(0, 6).map((c) => `${c.property} (${c.oneToOne} one-to-one, ${c.ambiguous} ambiguous, ${percent(c.coverage)} of the tags)`).join('; ');
          return fail('bad_params', `tagProp=auto: no property is clearly the tag property. Candidates: ${list}. Run again with --param tagProp=<property>, or tagProp=none to place rows by coordinates.`);
        } else (ctx.log ? lineConsole(ctx.log) : console).log(`no element property holds the ${scan.distinctTags} tags of the file: rows are placed by coordinates`);
      } else {
        const names = want.split(',').map((s) => s.trim()).filter(Boolean);
        const have = new Set(scan.candidates.map((c) => c.property));
        const miss = names.filter((n) => !have.has(n));
        if (miss.length) return fail('bad_params', `tagProp: no element has tags of the file in ${miss.map((m) => `"${m}"`).join(', ')}${scan.candidates.length ? `. Candidates: ${scan.candidates.slice(0, 6).map((c) => c.property).join(', ')}` : ''}`);
        options.tagProperties = names;
      }
    }
    // ---- the partitions, for the location (computed on first use)
    const locator = ctx.partitions ? ((await ctx.partitions.ensure()), ctx.partitions.locator()) : null;
    // ---- the plan
    const existing: readonly FieldTopic[] = field ? field.topics() : (ctx.issues?.topics() ?? []);
    let pin = 1 + existing.reduce((m, t) => Math.max(m, t.pinNumber ?? 0), 0);
    const planCtx = {
      topics: existing, model: scene, georef: field ? field.georef() : null, level: levelFn(scene), author: field ? field.author() : 'unknown', now: new Date(),
      newGuid: () => (field ? field.newGuid() : crypto.randomUUID()), nextPinNumber: () => (field ? field.nextPinNumber() : pin++), templates,
      ...(locator ? { locator } : {}),
      ...(await sourceIndexCtx(scene, !!ctx.viewer)),
    };
    const t2 = Date.now();
    const plan = await planImportAsync(parsed, options, scan, planCtx, { yielder: noYield, signal: { cancelled: false } });
    if (!plan) return fail('cancelled', 'Cancelled.');
    const planMs = Date.now() - t2;
    const located = [...plan.create, ...plan.update].filter((t) => t.field?.location).length;
    const t3 = Date.now();
    // ---- adopt (or not)
    let written = 0;
    if (!p.dryRun) {
      if (plan.templates) field?.setTemplates?.(plan.templates);
      if (field) field.adopt(plan.create, plan.update);
      else if (ctx.issues) ctx.issues.adopt([...plan.create, ...plan.update] as BcfTopic[]);
      if (!ctx.viewer) {
        const topics = ctx.issues ? [...ctx.issues.topics()] : [...existing, ...plan.create];
        const { emptyProject } = await import('../bcf/model');
        const { writeBcf } = await import('../bcf/write');
        const { headlessProjectData, rememberProjectFile } = await import('../bcf/projectFile');
        const pd = headlessProjectData(ctx.issues, ctx.partitions as { stored?(): never } | null, plan.templates ?? templates);
        // the definitions of the import (private, person) travel with the list, so that a page made later in this run leaves those properties out
        if (ctx.issues) rememberProjectFile(ctx.issues, { ...pd, extensions: (pd.extensions ?? {}) as never, issueSets: [...(pd.issueSets ?? [])], partitions: [...(pd.partitions ?? [])], version: 1, problems: [] });
        const bytes = await writeBcf({ ...emptyProject('2.1'), topics: topics as BcfTopic[] }, '2.1', { templates: pd.templates, project: pd });
        await ctx.io.write('issues.bcfzip', bytes, 'application/octet-stream');
        written = topics.length;
      }
    }
    const report = reportOf(plan, { file: file.name, format: parsed.format, source, ms: { parse: parseMs, scan: scanMs, plan: planMs, adopt: Date.now() - t3 }, ...(parsed.meta?.validation ? { validation: parsed.meta.validation } : {}) });
    logImport(report, out);
    if (!p.dryRun) field?.record('issue.import', ledgerData(report));
    const k = report.counts;
    const value = {
      format: report.format,
      ...(report.sources ? { sources: report.sources.map((x) => ({ ...x })) } : {}),
      counts: { ...k },
      tagProperties: report.tagProperties.map((x) => ({ ...x })),
      levels: { ...report.levels },
      located,
      dryRun: p.dryRun,
      written,
      ...(report.validation ? { validation: { ...report.validation } } : {}),
    };
    return {
      ok: true,
      value,
      summary: `${p.dryRun ? 'Would import' : 'Imported'}: ${k.rows} rows, ${k.created} created, ${k.updated} updated, ${k.errors} errors, ${located} located`,
      facts: { rows: k.rows, created: k.created, updated: k.updated, errors: k.errors, anchoredByTag: k.byTag + k.byTagXyz, unplaced: k.unplaced, located, dryRun: p.dryRun },
    };
  },
};

/** `issues.loadSample`: the sample set of the open sample model through the same path as `issues.import`. */
export const issuesLoadSample: OpImpl<{ name?: string }> = {
  async execute(ctx: OpContext, p): Promise<OpOutcome> {
    if (!ctx.viewer) return fail('failed', 'The sample issues are loaded in the viewer.');
    const modelName = ctx.viewer.app.modelName;
    const list = p.name ? SAMPLE_ISSUE_LISTS.find((l) => l.id === p.name) : sampleSetFor(modelName);
    if (!list) return fail('bad_params', p.name ? `name: no sample list "${p.name}". Lists: ${SAMPLE_ISSUE_LISTS.map((l) => l.id).join(', ')}.` : `The open model (${modelName}) has no sample issues.`);
    const file = await loadSampleIssueList(list.id);
    if (!file) return fail('failed', 'The sample list could not be loaded.');
    const io = { ...ctx.io, read: async () => file };
    const r = await issuesImport.execute({ ...ctx, io }, { source: '', tagProp: 'auto', unit: 'm', frame: 'ifc', defaultType: 'Punch', updateStatus: false, dryRun: false } as IssuesImportParams);
    if (!r.ok) return r;
    return { ...r, value: { list: list.id, ...(r.value as object) } };
  },
};
