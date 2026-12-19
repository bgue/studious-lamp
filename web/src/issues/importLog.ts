// Field import: the report and the console log (design 4.6). Pure: the console is passed in.
// The log holds row numbers, external ids, tags, property names and counts. Never a title, a description, a person, an author or a
// property value. `problem` and `reason` are fixed phrases.

import type { ImportError, ImportFormat, ImportReport, ImportValidation, LevelSource, PlacedHow, TagTier } from './fieldTypes';
import type { ImportPlanX } from './importPlan';
import { sourcesLine } from './importSources';

export const LOG_ROW_CAP = 200;

export interface ImportReportX extends ImportReport {
  /** Rows whose level text matched no storey. */
  levelNotInModel?: number;
}

export interface ReportMeta {
  file: string;
  format: ImportFormat;
  source: string;
  ms: { parse: number; scan: number; plan: number; adopt: number };
  /** The schema check of a JSON file that declares its format. */
  validation?: ImportValidation;
}

export function reportOf(plan: ImportPlanX, meta: ReportMeta): ImportReportX {
  const props = new Map<string, number>();
  const tiers: Record<TagTier, number> = { exact: 0, loose: 0, zeros: 0, token: 0 };
  const unmatched: ImportReport['unmatched'] = [];
  for (const r of plan.rows) {
    if (r.outcome !== 'create' && r.outcome !== 'update') continue;
    const a = r.anchor;
    if ((a.how === 'tag' || a.how === 'tag+xyz') && a.property) {
      props.set(a.property, (props.get(a.property) ?? 0) + 1);
      if (a.tier) tiers[a.tier]++;
    }
    if (!r.elementGuid) {
      unmatched.push({ row: r.row, externalId: r.externalId ?? '', tag: a.tag ?? '', placed: a.how as PlacedHow, reason: r.reason ?? '', candidates: a.candidates?.length ?? 0 });
    }
  }
  return {
    file: meta.file,
    format: meta.format,
    source: meta.source,
    ...(plan.sources && plan.sources.length > 1 ? { sources: plan.sources.map((x) => ({ ...x })) } : {}),
    counts: { ...plan.counts },
    tagProperties: [...props].map(([property, matched]) => ({ property, matched })).sort((a, b) => b.matched - a.matched || a.property.localeCompare(b.property)),
    tiers,
    levels: { ...plan.levels },
    ms: { ...meta.ms },
    unmatched,
    errors: plan.errors.map((e) => ({ ...e })),
    levelNotInModel: plan.levelNotInModel,
    ...(meta.validation ? { validation: { ...meta.validation } } : {}),
  };
}

export type LogConsole = Pick<Console, 'group' | 'groupEnd' | 'log' | 'table'>;

const total = (m: ImportReport['ms']): number => Math.round(m.parse + m.scan + m.plan + m.adopt);
const LEVEL_ORDER: ReadonlyArray<[LevelSource | 'none', string]> = [['element', 'from element'], ['z', 'from z'], ['import', 'from file'], ['none', 'none']];

function capped<T extends object>(c: LogConsole, rows: readonly T[]): void {
  c.table(rows.slice(0, LOG_ROW_CAP));
  if (rows.length > LOG_ROW_CAP) c.log(`... and ${rows.length - LOG_ROW_CAP} more`);
}

/** Print the report once, in the exact form of design 4.6. */
export function logImport(r: ImportReportX, c: LogConsole): void {
  const k = r.counts;
  c.group(`[field-import] ${r.file}: ${k.rows} rows, ${k.created} created, ${k.updated} updated, ${k.errors} errors (${total(r.ms)} ms)`);
  c.log(`source "${r.source}", format ${r.format}`);
  if (r.sources && r.sources.length > 1) c.log(`sources: ${sourcesLine(r.sources)}`);
  if (r.validation) c.log(`schema ${r.validation.format}: ${r.validation.issues} issues checked, ${r.validation.invalid} with problems (not imported), ${r.validation.errors} problems`);
  const anchored = k.byTag + k.byTagXyz;
  const props = r.tagProperties.map((p) => `${p.property} ${p.matched}`).join(', ');
  const tiers = (['exact', 'loose', 'zeros', 'token'] as const).map((t) => `${t} ${r.tiers[t]}`).join(', ');
  c.log(`anchored by tag: ${anchored} (${props ? `${props}; ` : ''}${tiers})`);
  c.log(`ambiguous tag: ${k.ambiguous} (chosen by x,y,z ${k.byTagXyz}, left ambiguous ${Math.max(0, k.ambiguous - k.byTagXyz)})`);
  c.log(`placed by x,y,z: ${k.byXyz}`);
  c.log(`placed by lat/lon: ${k.byLatLon}`);
  c.log(`unplaced: ${k.unplaced}`);
  c.log(`duplicates updated: ${k.updated}, duplicates in file: ${k.duplicatesInFile}, not in file: ${k.notInFile}`);
  if (k.props !== undefined || k.links !== undefined || k.propsDropped !== undefined || k.flagged !== undefined) {
    c.log(`properties: ${k.props ?? 0}, links: ${k.links ?? 0}, people left out: ${k.propsDropped ?? 0}, flagged not-in-source: ${k.flagged ?? 0}, closed: ${k.closed ?? 0}`);
  }
  c.log(`level: ${LEVEL_ORDER.map(([key, label]) => `${label} ${r.levels[key]}`).join(', ')}`);
  if (r.levelNotInModel) c.log(`level not in model: ${r.levelNotInModel}`);
  c.log(`time: parse ${Math.round(r.ms.parse)} ms, scan ${Math.round(r.ms.scan)} ms, plan ${Math.round(r.ms.plan)} ms, adopt ${Math.round(r.ms.adopt)} ms`);
  if (r.errors.length) capped(c, r.errors.map((e: ImportError) => ({ row: e.row, column: e.column ?? '', problem: e.problem })));
  if (r.unmatched.length) capped(c, r.unmatched);
  c.groupEnd();
}

export function logCancelled(file: string, c: Pick<Console, 'log'>): void {
  c.log(`[field-import] ${file}: cancelled, nothing changed`);
}

/** The data of the one `issue.import` ledger event: source name, format, counts and the tag property names. No row, title or value. */
export function ledgerData(r: ImportReport): Record<string, unknown> {
  const k = r.counts;
  return {
    source: r.source,
    ...(r.sources && r.sources.length > 1 ? { sources: r.sources.map((x) => ({ name: x.name, rows: x.rows })) } : {}),
    format: r.format,
    rows: k.rows,
    created: k.created,
    updated: k.updated,
    errors: k.errors,
    duplicatesInFile: k.duplicatesInFile,
    anchoredByTag: k.byTag + k.byTagXyz,
    ambiguous: k.ambiguous,
    placedByXyz: k.byXyz,
    placedByLatLon: k.byLatLon,
    unplaced: k.unplaced,
    tagProperties: r.tagProperties.map((p) => p.property),
    ...(k.props !== undefined ? { properties: k.props } : {}),
    ...(k.links !== undefined ? { links: k.links } : {}),
    ...(k.propsDropped !== undefined ? { peopleLeftOut: k.propsDropped } : {}),
    ...(k.flagged !== undefined ? { flagged: k.flagged } : {}),
    ...(k.closed !== undefined ? { closedNotInSource: k.closed } : {}),
  };
}
