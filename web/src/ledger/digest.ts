// Digests and compact result rows of the ledger. A digest is a sha256 over sorted lines, so two states are the same exactly when their
// digests are. `packResult` / `unpackResult` keep the numbers of a classification result in a row, so re-apply can put a run back as recorded.
// No DOM.

import { findDiscipline, findSub, divisionTitle } from '../classify/schema';
import type { ClassificationSchema, ClassifyResult, ResultSource } from '../classify/types';
import { sha256HexSync } from './sha256';

/** Runs with more results than this keep their digest and counts but not the rows (re-apply cannot put such a run back). */
export const MAX_STORED_RESULTS = 20000;

/** The GlobalId without the federation suffix (`~2`). Same rule as revision/snapshot.ts; the revision core is imported by plugins and classify only. */
const stripFederation = (gid: string): string => (gid.indexOf('~') < 0 ? gid : gid.replace(/~\d+$/, ''));

const num = (x: number | undefined | null): string => (x === undefined || x === null || !Number.isFinite(x) ? '' : String(x));

/** One digest line of a classification result: element, codes, source, confidence. */
const resultLine = (r: ClassifyResult): string => [
  stripFederation(r.id), r.discipline.code, r.subDiscipline?.code ?? '', r.masterformat?.division ?? '', r.source, num(r.discipline.confidence), r.unsure ? 'u' : '',
].join('|');

export const digestLines = (lines: readonly string[]): string => sha256HexSync([...lines].sort().join('\n'));

/** Digest of a set of run results. */
export const resultsDigest = (results: Iterable<ClassifyResult>): string => digestLines([...results].map(resultLine));

export interface FacetDecisionLike {
  globalId: string;
  facet: string;
  code: string;
  source: string;
  unsure?: boolean;
}

/**
 * Digest of the decisions in force: the committed classification results (codes, source, unsure) and the human facet decisions. This is
 * the number a replay compares: the same decisions give the same digest, whatever the commit ids and times.
 */
export function decisionDigest(committed: Iterable<ClassifyResult>, facets: Iterable<FacetDecisionLike>): string {
  const lines: string[] = [];
  for (const r of committed) lines.push(`c|${stripFederation(r.id)}|${r.discipline.code}|${r.subDiscipline?.code ?? ''}|${r.masterformat?.division ?? ''}|${r.source}|${r.unsure ? 'u' : ''}`);
  for (const f of facets) lines.push(`f|${stripFederation(f.globalId)}|${f.facet}|${f.code}|${f.source}|${f.unsure ? 'u' : ''}`);
  return digestLines(lines);
}

/** [gid, discipline, conf, sub, conf, division, conf, buildingElement, source, needsReview, unsure, rationale, model, section] */
export type ResultRow = [string, string, number, string, number, string, number, number, string, 0 | 1, 0 | 1, string, string, string];

export function packResult(r: ClassifyResult): ResultRow {
  return [
    r.id, r.discipline.code, r.discipline.confidence, r.subDiscipline?.code ?? '', r.subDiscipline?.confidence ?? 0, r.masterformat?.division ?? '',
    r.masterformat?.confidence ?? 0, r.buildingElement, r.source, r.needsReview ? 1 : 0, r.unsure ? 1 : 0, r.rationale ?? '', r.model ?? '', r.masterformat?.section ?? '',
  ];
}

/** A result from a row, with the labels of `schema`. Throws a plain Error for a code the schema does not have. */
export function unpackResult(row: readonly unknown[], schema: ClassificationSchema): ClassifyResult {
  const [gid, disc, dc, sub, sc, div, mc, be, source, nr, un, why, model, section] = row as ResultRow;
  const d = findDiscipline(schema, disc);
  if (!d) throw new Error(`The discipline "${disc}" is not in the schema.`);
  let subR: ClassifyResult['subDiscipline'] = null;
  if (sub) {
    const s = findSub(d, sub);
    if (!s) throw new Error(`The sub-discipline "${sub}" is not in the schema.`);
    subR = { code: s.code, label: s.label, confidence: sc, probabilities: { [s.code]: sc } };
  }
  let mf: ClassifyResult['masterformat'] = null;
  if (div) {
    const title = divisionTitle(schema, div);
    if (!title) throw new Error(`The division "${div}" is not in the schema.`);
    mf = { division: div, title, confidence: mc, probabilities: { [div]: mc }, ...(section ? { section } : {}) };
  }
  return {
    id: gid, discipline: { code: d.code, label: d.label, confidence: dc, probabilities: { [d.code]: dc } }, subDiscipline: subR, masterformat: mf,
    buildingElement: be, source: source as ResultSource, needsReview: nr === 1, ...(un === 1 ? { unsure: true } : {}), ...(why ? { rationale: why } : {}), ...(model ? { model } : {}),
  };
}
