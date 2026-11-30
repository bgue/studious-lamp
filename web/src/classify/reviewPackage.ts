// A review package in the viewer (classification-offline.md, section 7.1). Opening a `.xrc.json` turns its values into PROPOSALS: results
// of source model or rule, needing review where the package says so, which the review walk confirms or corrects like any other result.
// Nothing is a decision until a person commits it. Every committed decision is an event of the decision store (decisionStore.ts), and
// `exportDecisions` turns the events of the package's elements into a `.xrd.json` (xrdFile.ts). No DOM.
//
// Privacy (section 10): the reviewer's name goes into the file only with `reviewerNames: true`, which the caller sets from an unticked box;
// the package's own text is never stored or re-exported, only its sha256.

import { sha256Hex } from '../ledger/sha256';
import { isCommittedEvent } from './decisionStore';
import type { DecisionEvent } from './decisionStore';
import { isFacetState } from './decisionStore';
import { propertyNames } from './schema';
import type { ClassifyService } from './service';
import { buildXrd, serializeXrd } from './xrdFile';
import type { XrdDecision, XrdFile } from './xrdFile';
import { checkPackage } from './xrcPackage';
import type { XrcPackage } from './xrcPackage';
import { disciplineResult, facetSets } from './xrcLoad';
import type { ClassifyResult } from './types';
import type { FacetSet } from './facets/defs';
import type { ConcreteSet } from './concrete/defs';
import type { ElementRecord } from '../types';

const stripFed = (gid: string): string => gid.replace(/~\d+$/, '');

export interface PackageMismatch { file: string; expected: string; actual: string }

export interface PackageLoad {
  ok: boolean;
  /** Set when `ok` is false for a reason other than a hash mismatch. */
  error?: string;
  /** Model files whose hash differs from the package's. Apply by GlobalId anyway with `force`. */
  mismatches: PackageMismatch[];
  /** True when the only obstacle is the mismatch: ask the person, then load again with `force`. */
  needsForce: boolean;
  /** Package elements found in the model, and how many values (the Discipline and each facet) became proposals. */
  found: number;
  proposals: number;
  /** Package elements that are not in the model (the first 50, as "file / GlobalId"), and their number. */
  notFound: string[];
  notFoundCount: number;
  /** Package elements whose Discipline code is not in the schema in use: that value was left out. */
  unmapped: number;
  sha256?: string;
}

export interface PackageLoadOptions {
  /** sha256 of the loaded IFC files by file name, when known. A model without a known hash is not checked. */
  modelHashes?: ReadonlyMap<string, string>;
  force?: boolean;
  now?: Date;
}

const fail = (error: string): PackageLoad => ({ ok: false, error, mismatches: [], needsForce: false, found: 0, proposals: 0, notFound: [], notFoundCount: 0, unmapped: 0 });

export class ReviewPackageSession {
  private pkg: XrcPackage | null = null;
  private hash: string | null = null;
  private started = '';
  /** The package elements that are in the model: GlobalId (federation suffix removed) -> the file name that the package gives. */
  private members = new Map<string, string>();

  constructor(private readonly svc: ClassifyService, private readonly tool = 'viewer') {}

  /** The package that is open, or null. */
  get current(): { sha256: string; models: number; elements: number; needsReview: number } | null {
    return this.pkg && this.hash ? { sha256: this.hash, models: this.pkg.models.length, elements: this.pkg.elements.length, needsReview: this.pkg.stats.needsReview } : null;
  }

  /** Forget the package (the model changed). */
  close(): void {
    this.pkg = null;
    this.hash = null;
    this.members.clear();
  }

  async open(text: string, o: PackageLoadOptions = {}): Promise<PackageLoad> {
    const model = this.svc.model;
    if (!model) return fail('Load a model first.');
    let v: unknown;
    try { v = JSON.parse(text); } catch { return fail('The file is not valid JSON.'); }
    const errs = checkPackage(v);
    if (errs.length) return fail(`This is not a review package: ${errs.slice(0, 3).join(' ')}`);
    const pkg = v as XrcPackage;
    const sha256 = await sha256Hex(text);

    const mismatches: PackageMismatch[] = [];
    for (const m of pkg.models) {
      const actual = o.modelHashes?.get(m.file);
      if (actual && actual !== m.sha256) mismatches.push({ file: m.file, expected: m.sha256, actual });
    }
    if (mismatches.length && !o.force) return { ...fail(''), error: undefined, mismatches, needsForce: true, sha256 };

    // the package's elements in the model, by GlobalId (a federation's "~n" suffix is ignored)
    const byGid = new Map<string, ElementRecord[]>();
    for (const e of model.elements) (byGid.get(stripFed(e.globalId)) ?? byGid.set(stripFed(e.globalId), []).get(stripFed(e.globalId))!).push(e);
    const results: ClassifyResult[] = [];
    const facets = new Map<string, FacetSet>();
    const concrete = new Map<string, ConcreteSet>();
    const notFound: string[] = [];
    let notFoundCount = 0;
    let found = 0;
    let proposals = 0;
    let unmapped = 0;
    const members = new Map<string, string>();
    const defs = this.svc.facetDefs();
    for (const pe of pkg.elements) {
      const cands = byGid.get(stripFed(pe.globalId));
      const el = cands?.find((c) => (c.file ?? pe.file) === pe.file) ?? cands?.[0];
      if (!el) { notFoundCount++; if (notFound.length < 50) notFound.push(`${pe.file} / ${pe.globalId}`); continue; }
      found++;
      members.set(stripFed(el.globalId), pe.file);
      if (pe.facets['Discipline']) {
        const r = disciplineResult(pe, this.svc.schema);
        if (r) { results.push({ ...r, id: el.globalId }); proposals++; } else unmapped++;
      }
      const sets = facetSets(pe, defs);
      const nf = Object.keys(sets.facets).length;
      const nc = Object.keys(sets.concrete).length;
      if (nf) facets.set(el.globalId, sets.facets);
      if (nc) concrete.set(el.globalId, sets.concrete);
      proposals += nf + nc;
    }
    this.svc.adoptResults(results);
    if (facets.size || concrete.size) this.svc.adoptFacetResults(facets, concrete);

    this.pkg = pkg;
    this.hash = sha256;
    this.started = (o.now ?? new Date()).toISOString();
    this.members = members;
    return { ok: true, mismatches, needsForce: false, found, proposals, notFound, notFoundCount, unmapped, sha256 };
  }

  /** The decisions of this browser about the package's elements, as a decisions file. Null when no package is open. */
  buildDecisions(o: { reviewerNames?: boolean } = {}): XrdFile | null {
    const pkg = this.pkg;
    if (!pkg) return null;
    const n = propertyNames(this.svc.schema);
    const latest = new Map<string, DecisionEvent>();
    const events = [...this.svc.review.decisions.all()].sort((a, b) => (a.time < b.time ? -1 : a.time > b.time ? 1 : 0));
    for (const e of events) {
      if (!this.members.has(stripFed(e.gid))) continue;
      latest.set(`${stripFed(e.gid)}\u0001${e.facet ?? 'Discipline'}`, e);
    }
    const decisions: XrdDecision[] = [];
    for (const e of latest.values()) {
      // a revert, or a value that is a rule or model result again, is no decision
      if (e.action === 'revert' || !isCommittedEvent(e)) continue;
      const facet = e.facet ?? 'Discipline';
      const fields: Record<string, string | number | boolean> = {};
      let code: string;
      if (isFacetState(e.after)) code = e.after.code;
      else {
        code = e.after.discipline;
        if (e.action === 'correct' || e.action === 'candidate') {
          if (e.after.subDiscipline) fields[n.subDiscipline] = e.after.subDiscipline;
          if (e.after.division) fields[n.masterformatDivision] = e.after.division;
        }
      }
      const unsure = e.unsure === true || e.action === 'unsure';
      decisions.push({
        at: e.time, file: this.members.get(stripFed(e.gid))!, globalId: stripFed(e.gid), facet,
        action: unsure ? 'unsure' : e.action === 'confirm' ? 'accept' : 'change',
        code: unsure ? null : code, fields: unsure ? {} : fields, scope: 'element', note: e.note ?? null,
        ...(e.signature ? { sig: e.signature } : {}),
      });
    }
    return buildXrd({
      package: { sha256: this.hash, models: pkg.models.map((m) => ({ file: m.file, sha256: m.sha256 })) },
      started: this.started, tool: this.tool, reviewer: this.svc.review.reviewer(), includeReviewer: o.reviewerNames === true, decisions,
    });
  }

  /** The decisions file as text. */
  exportDecisions(o: { reviewerNames?: boolean } = {}): string {
    const f = this.buildDecisions(o);
    if (!f) throw new Error('Open a review package first.');
    return serializeXrd(f);
  }
}
