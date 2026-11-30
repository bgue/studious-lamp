// Apply decisions (`.xrd.json`, xrdFile.ts) to a review package (`.xrc.json`, xrcPackage.ts). Pure. Design: classification-offline.md
// sections 4 and 6.
//
// A decision is applied only while it still holds. It is STALE (not applied, counted) when the element it was made on has changed
// (its `sig` against the element's current signature, same comparison as the viewer's decision store), or when an `accept` named a code
// that the package no longer proposes. It is UNKNOWN (not applied, counted) when the element, the facet or the signature is not in the
// package. Applying sets Source = manual, Confidence = 1, NeedsReview = false for accepted and changed values; `unsure` and `reject` keep
// the machine value with NeedsReview = true and a flag. No reviewer name is read or written here.

import { compareSignatures } from './decisionSig';
import type { ChangeReason, ElementSignature } from './decisionSig';
import { decisionKey } from './xrdFile';
import type { XrdConflict, XrdDecision } from './xrdFile';
import type { XrcElement, XrcFacetValue, XrcPackage } from './xrcPackage';

const stripFed = (gid: string): string => gid.replace(/~\d+$/, '');
/** The key of an element in `ApplyOptions.signatures`. */
export const elementSigKey = (file: string, globalId: string): string => `${file}\u0001${stripFed(globalId)}`;

export interface ApplyOptions {
  /** The current signature of each element (key `elementSigKey`), when the model is at hand. Without it stale elements cannot be told. */
  signatures?: ReadonlyMap<string, ElementSignature>;
  /** Decisions files that were applied: added to `prior` of the result. */
  prior?: ReadonlyArray<{ file: string; sha256: string }>;
}

export interface ApplyItem { file: string; globalId: string; facet: string; reason: string }

export interface ApplyReport {
  decisions: number;
  /** Decisions that set at least one value. */
  applied: number;
  /** Values set (a decision of scope signature sets many). */
  values: number;
  stale: number;
  unknown: number;
  conflicts: number;
  /** Applied decisions that could not be checked for change because the element's current signature was not given. */
  unchecked: number;
  /** Values left needing review because a person was unsure or refused. */
  flagged: number;
  staleItems: ApplyItem[];
  unknownItems: ApplyItem[];
}

export interface ApplyOutcome {
  package: XrcPackage;
  report: ApplyReport;
}

const cmp = (a: string, b: string): number => (a < b ? -1 : a > b ? 1 : 0);
const reasonText = (r: readonly ChangeReason[]): string => `the element changed (${r.join(', ')})`;

function decided(v: XrcFacetValue, d: XrdDecision): XrcFacetValue {
  const { flag: _f, ...rest } = v;
  if (d.action === 'accept' || d.action === 'change') {
    return { ...rest, code: d.code!, confidence: 1, source: 'manual', needsReview: false, alternatives: [], fields: { ...v.fields, ...d.fields } };
  }
  return { ...rest, needsReview: true, flag: d.action === 'unsure' ? 'unsure' : 'rejected' };
}

/** Apply merged decisions (`mergeXrd`) to a package. The input package is not changed. */
export function applyToPackage(pkg: XrcPackage, decisions: readonly XrdDecision[], conflicts: readonly XrdConflict[] = [], o: ApplyOptions = {}): ApplyOutcome {
  const out: XrcPackage = JSON.parse(JSON.stringify(pkg)) as XrcPackage;
  const byEl = new Map<string, XrcElement>(out.elements.map((e) => [elementSigKey(e.file, e.globalId), e]));
  const bySig = new Map<string, XrcElement[]>();
  const sigIds = new Set(out.signatures.map((s) => s.id));
  for (const e of out.elements) { const k = `${e.file}\u0001${e.signature}`; (bySig.get(k) ?? bySig.set(k, []).get(k)!).push(e); }
  const report: ApplyReport = { decisions: decisions.length, applied: 0, values: 0, stale: 0, unknown: 0, conflicts: conflicts.length, unchecked: 0, flagged: 0, staleItems: [], unknownItems: [] };

  // an element-scope decision beats a signature-scope one on the same element and facet
  const elementKeys = new Set(decisions.filter((d) => d.scope === 'element').map((d) => decisionKey(d)));
  const ordered = [...decisions].sort((a, b) => (a.scope === b.scope ? 0 : a.scope === 'signature' ? -1 : 1));

  const item = (d: XrdDecision, reason: string): ApplyItem => ({ file: d.file, globalId: d.globalId, facet: d.facet, reason });
  for (const d of ordered) {
    const rep = byEl.get(elementSigKey(d.file, d.globalId));
    let targets: XrcElement[];
    if (d.scope === 'signature') {
      if (!d.signature || !sigIds.has(d.signature)) { report.unknown++; report.unknownItems.push(item(d, `no signature ${d.signature ?? ''} in the package`)); continue; }
      targets = (bySig.get(`${d.file}\u0001${d.signature}`) ?? []).filter((e) => !elementKeys.has(decisionKey({ scope: 'element', file: e.file, globalId: e.globalId, facet: d.facet })));
    } else {
      if (!rep) { report.unknown++; report.unknownItems.push(item(d, 'the element is not in the package')); continue; }
      targets = [rep];
    }
    if (!targets.some((e) => e.facets[d.facet]) && !(rep?.facets[d.facet])) { report.unknown++; report.unknownItems.push(item(d, `the package has no ${d.facet} value for it`)); continue; }

    // has the element changed since the decision? (the element it was made on)
    const now = o.signatures?.get(elementSigKey(d.file, d.globalId));
    if (d.sig) {
      if (now) {
        const reasons = compareSignatures(d.sig, now);
        if (reasons.length) { report.stale++; report.staleItems.push(item(d, reasonText(reasons))); continue; }
      } else if (o.signatures) {
        // the model was given but the element is gone from it
        report.unknown++; report.unknownItems.push(item(d, 'the element is not in the model')); continue;
      }
    }
    if (d.action === 'accept' && d.scope === 'element' && rep?.facets[d.facet] && rep.facets[d.facet]!.code !== d.code && rep.facets[d.facet]!.source !== 'manual') {
      report.stale++; report.staleItems.push(item(d, `the package now proposes ${rep.facets[d.facet]!.code}, not ${d.code}`)); continue;
    }
    let set = 0;
    for (const e of targets) {
      const cur = e.facets[d.facet];
      if (!cur) continue;
      // accept all like this: only the elements that carry the accepted value
      if (d.scope === 'signature' && d.action === 'accept' && cur.code !== d.code) continue;
      e.facets[d.facet] = decided(cur, d);
      set++;
      if (d.action === 'unsure' || d.action === 'reject') report.flagged++;
    }
    if (set === 0) { report.stale++; report.staleItems.push(item(d, 'no element of the signature carries that value')); continue; }
    report.applied++;
    report.values += set;
    if (d.sig && !now) report.unchecked++;
  }

  out.stats = { ...out.stats, needsReview: out.elements.filter((e) => Object.values(e.facets).some((v) => v.needsReview)).length };
  if (o.prior?.length) {
    const seen = new Set(out.prior.map((p) => `${p.file}\u0001${p.sha256}`));
    out.prior = [...out.prior, ...o.prior.filter((p) => !seen.has(`${p.file}\u0001${p.sha256}`))].sort((a, b) => cmp(a.file, b.file) || cmp(a.sha256, b.sha256));
  }
  report.staleItems.sort((a, b) => cmp(a.file, b.file) || cmp(a.globalId, b.globalId) || cmp(a.facet, b.facet));
  report.unknownItems.sort((a, b) => cmp(a.file, b.file) || cmp(a.globalId, b.globalId) || cmp(a.facet, b.facet));
  return { package: out, report };
}

/**
 * A package made of the decisions alone, for `apply` without the review package: one element per decided item, holding the decided code.
 * Decisions that need a machine value (unsure, reject) and decisions of scope signature have nothing to act on and come out as unknown.
 */
export function packageFromDecisions(decisions: readonly XrdDecision[], models: ReadonlyArray<{ file: string; sha256: string; ifcSchema: string; elements: number }>, base: Pick<XrcPackage, 'tool' | 'classificationSchema' | 'config' | 'identity'>): XrcPackage {
  const els = new Map<string, XrcElement>();
  for (const d of decisions) {
    if (d.scope !== 'element' || (d.action !== 'accept' && d.action !== 'change') || !d.code) continue;
    const k = elementSigKey(d.file, d.globalId);
    const e = els.get(k) ?? { file: d.file, globalId: stripFed(d.globalId), signature: 's1', facets: {} };
    e.facets[d.facet] = { code: d.code, confidence: 1, source: 'manual', needsReview: false, alternatives: [], fields: { ...d.fields } };
    els.set(k, e);
  }
  const elements = [...els.values()].sort((a, b) => cmp(a.file, b.file) || cmp(a.globalId, b.globalId));
  const facets = [...new Set(elements.flatMap((e) => Object.keys(e.facets)))].sort(cmp);
  return {
    schema: 'xray-classify-results/1', tool: base.tool, models: [...models], classificationSchema: base.classificationSchema, facets, provider: { kind: 'decisions', model: null, calibration: 'off' },
    config: base.config, identity: base.identity, prior: [], scope: 'all', signatures: [{ id: 's1', class: '', label: 'decided by hand', elements: elements.length }], elements,
    stats: { calls: 0, signatures: 1, needsReview: 0 },
  };
}
