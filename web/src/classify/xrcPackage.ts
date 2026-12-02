// The review package `.xrc.json` (schema id `xray-classify-results/1`): the machine's results for one or several models, versioned and
// self-describing. Pure: it turns batch results into plain data and text. Design: docs/design/classification-offline.md, section 5.
//
// Privacy (section 10): nothing here reads a key, a token, an endpoint or a user name; the provider block holds the kind, the model id and
// the calibration mode only. Determinism: elements are sorted by (file, GlobalId), facets and fields in a fixed order, so equal input
// gives equal bytes. The only values that vary between runs are `created` and `stats.seconds`, and both can be left out.

import type { BatchResult, BatchScope } from './batch';
import { CONCRETE_FACET_IDS } from './concrete/defs';
import type { ConcreteFacetResult } from './concrete/defs';
import { FACET_IDS } from './facets/defs';
import type { FacetResult } from './facets/defs';
import { propertyNames, schemaHash } from './schema';
import { signatureOf } from './state';
import type { ClassificationSchema, ClassifyResult } from './types';

export const XRC_SCHEMA_ID = 'xray-classify-results/1';

export interface XrcModel { file: string; sha256: string; ifcSchema: string; elements: number }
export interface XrcFacetValue {
  code: string;
  confidence: number;
  source: string;
  needsReview: boolean;
  /** The top 3 other options with probabilities when a model decided; empty for a measured value. */
  alternatives: Array<[string, number]>;
  rationale?: string;
  fields: Record<string, string | number | boolean>;
  /** Set by `apply` (xrdApply.ts): the machine value is kept and a person was unsure about it or refused it. */
  flag?: 'unsure' | 'rejected';
}
export interface XrcElement { file: string; globalId: string; signature: string; facets: Record<string, XrcFacetValue> }
export interface XrcSignature { id: string; class: string; label: string; elements: number }
export interface XrcPackage {
  schema: typeof XRC_SCHEMA_ID;
  created?: string;
  tool: string;
  models: XrcModel[];
  classificationSchema: { title: string; version: string; hash: string };
  facets: string[];
  provider: { kind: string; model: string | null; calibration: string };
  /** sha256 of the resolved configuration (src/config) and the identity cell size it set, in mm. */
  config: { hash: string };
  identity: { resolution: number };
  prior: Array<{ file: string; sha256: string }>;
  scope: BatchScope;
  signatures: XrcSignature[];
  elements: XrcElement[];
  stats: { calls: number; signatures: number; needsReview: number; seconds?: number };
}

export interface XrcPart {
  model: XrcModel;
  batch: BatchResult;
}

export interface XrcOptions {
  tool: string;
  /** ISO time. Left out of the package when absent (reproducible builds). */
  created?: string;
  seconds?: number;
  schema: ClassificationSchema;
  provider: { kind: string; model?: string | null; calibration: string };
  config: { hash: string; identityResolution: number };
  scope?: BatchScope;
  parts: readonly XrcPart[];
}

const cmp = (a: string, b: string): number => (a < b ? -1 : a > b ? 1 : 0);
const r4 = (n: number): number => Math.round(n * 1e4) / 1e4;
const r2 = (n: number): number => Math.round(n * 100) / 100;

function alternatives(code: string, probabilities: Record<string, number> | undefined): Array<[string, number]> {
  if (!probabilities) return [];
  return Object.entries(probabilities)
    .filter(([c]) => c !== code)
    .sort((a, b) => b[1] - a[1] || cmp(a[0], b[0]))
    .slice(0, 3)
    .map(([c, p]) => [c, r4(p)] as [string, number]);
}

const sortedFields = (f: Record<string, string | number | boolean> | undefined): Record<string, string | number | boolean> =>
  Object.fromEntries(Object.entries(f ?? {}).sort(([a], [b]) => cmp(a, b)));

function facetValue(r: FacetResult | ConcreteFacetResult): XrcFacetValue {
  return {
    code: r.code,
    confidence: r2(r.confidence),
    source: r.source,
    needsReview: r.needsReview,
    alternatives: r.source === 'model' || r.source === 'batch-learned' ? alternatives(r.code, r.probabilities) : [],
    ...(r.rationale ? { rationale: r.rationale } : {}),
    fields: sortedFields(r.fields),
  };
}

function disciplineValue(r: ClassifyResult, schema: ClassificationSchema): XrcFacetValue {
  const n = propertyNames(schema);
  const fields: Record<string, string | number | boolean> = {};
  if (r.subDiscipline) fields[n.subDiscipline] = r.subDiscipline.code;
  if (r.masterformat) {
    fields[n.masterformatDivision] = r.masterformat.division;
    if (r.masterformat.title) fields[n.masterformatTitle] = r.masterformat.title;
    if (r.masterformat.section) fields[n.masterformatSection] = r.masterformat.section;
  }
  if (r.author) {
    fields['AuthorCode'] = r.author.code;
    if (r.author.system) fields['AuthorSystem'] = r.author.system;
    fields['Conflict'] = r.author.conflict;
  }
  return {
    code: r.discipline.code,
    confidence: r2(r.discipline.confidence),
    // a cached decision is a model decision made earlier: the package says the same whether the run asked or remembered
    source: r.source === 'cache' ? 'model' : r.source,
    needsReview: r.needsReview,
    alternatives: r.source === 'model' || r.source === 'cache' ? alternatives(r.discipline.code, r.discipline.probabilities) : [],
    ...(r.rationale ? { rationale: r.rationale } : {}),
    fields: sortedFields(fields),
  };
}

/** Which facet names a run reports, in the fixed order: Discipline, the six facets, the concrete sets. */
const NAMES: readonly string[] = ['Discipline', ...FACET_IDS, ...CONCRETE_FACET_IDS];

export function buildPackage(o: XrcOptions): XrcPackage {
  const scope = o.scope ?? 'all';
  const present = new Set<string>(['Discipline']);
  type Row = { file: string; globalId: string; sig: string; cls: string; name: string; facets: Record<string, XrcFacetValue> };
  const rows: Row[] = [];
  for (const part of o.parts) {
    const { batch, model } = part;
    const byId = new Map(batch.results.map((r) => [r.id, r]));
    for (const input of batch.inputs) {
      const r = byId.get(input.id);
      if (!r) continue;
      const facets: Record<string, XrcFacetValue> = { Discipline: disciplineValue(r, o.schema) };
      const fs = batch.facets.get(input.id);
      const cs = batch.concrete.get(input.id);
      for (const f of FACET_IDS) if (fs?.[f]) { facets[f] = facetValue(fs[f]!); present.add(f); }
      for (const f of CONCRETE_FACET_IDS) if (cs?.[f]) { facets[f] = facetValue(cs[f]!); present.add(f); }
      if (scope === 'needs-review' && !Object.values(facets).some((v) => v.needsReview)) continue;
      rows.push({ file: model.file, globalId: input.id, sig: signatureOf(input), cls: input.ifcClass, name: input.name, facets });
    }
  }
  rows.sort((a, b) => cmp(a.file, b.file) || cmp(a.globalId, b.globalId));

  const sigKeys = [...new Set(rows.map((r) => r.sig))].sort(cmp);
  const sigId = new Map(sigKeys.map((k, i) => [k, `s${i + 1}`]));
  const signatures: XrcSignature[] = sigKeys.map((k) => {
    const mine = rows.filter((r) => r.sig === k);
    const first = mine[0]!;
    return { id: sigId.get(k)!, class: first.cls, label: first.name, elements: mine.length };
  });

  const elements: XrcElement[] = rows.map((r) => ({
    file: r.file,
    globalId: r.globalId,
    signature: sigId.get(r.sig)!,
    facets: Object.fromEntries(NAMES.filter((n) => r.facets[n]).map((n) => [n, r.facets[n]!])),
  }));
  const stat = o.parts.reduce((a, p) => ({ calls: a.calls + p.batch.stats.calls, signatures: a.signatures + p.batch.stats.signatures }), { calls: 0, signatures: 0 });
  const needsReview = elements.filter((e) => Object.values(e.facets).some((v) => v.needsReview)).length;
  const sv = o.schema.version ?? '';

  return {
    schema: XRC_SCHEMA_ID,
    ...(o.created ? { created: o.created } : {}),
    tool: o.tool,
    models: o.parts.map((p) => p.model),
    classificationSchema: { title: o.schema.title, version: sv, hash: schemaHash(o.schema) },
    facets: NAMES.filter((n) => present.has(n)),
    provider: { kind: o.provider.kind, model: o.provider.model ?? null, calibration: o.provider.calibration },
    config: { hash: o.config.hash },
    identity: { resolution: o.config.identityResolution },
    prior: [],
    scope,
    signatures,
    elements,
    stats: { ...stat, needsReview, ...(o.seconds !== undefined ? { seconds: Math.round(o.seconds * 10) / 10 } : {}) },
  };
}

/** The package as text: 1-space indent, a final newline. */
export const serializePackage = (p: XrcPackage): string => JSON.stringify(p, null, 1) + '\n';

/** Problems with a package read from a file (plain messages); empty when it is a package this tool understands. */
export function checkPackage(v: unknown): string[] {
  const errs: string[] = [];
  if (!v || typeof v !== 'object' || Array.isArray(v)) return ['The package must be a JSON object.'];
  const p = v as Record<string, unknown>;
  if (p['schema'] !== XRC_SCHEMA_ID) errs.push(`"schema" must be ${XRC_SCHEMA_ID}.`);
  for (const k of ['models', 'facets', 'signatures', 'elements'] as const) if (!Array.isArray(p[k])) errs.push(`"${k}" must be a list.`);
  if (!p['config'] || typeof p['config'] !== 'object') errs.push('"config" is missing.');
  if (!p['identity'] || typeof p['identity'] !== 'object') errs.push('"identity" is missing.');
  if (Array.isArray(p['elements'])) {
    const sigs = new Set((Array.isArray(p['signatures']) ? p['signatures'] : []).map((s) => (s as { id?: unknown }).id));
    (p['elements'] as unknown[]).forEach((e, i) => {
      const x = e as Record<string, unknown>;
      if (typeof x?.['file'] !== 'string' || typeof x['globalId'] !== 'string') errs.push(`elements[${i}] needs "file" and "globalId".`);
      else if (!sigs.has(x['signature'])) errs.push(`elements[${i}] names an unknown signature.`);
      if (!x?.['facets'] || typeof x['facets'] !== 'object') errs.push(`elements[${i}] needs "facets".`);
    });
  }
  return errs.slice(0, 20);
}
