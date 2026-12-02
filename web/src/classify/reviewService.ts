// The review side of the classify service: pending changes, commits, reversals, the stored log and the committed results. No DOM.
//
// A confirmation or a correction first goes into the pending set (visible, undone item by item). "Commit" turns the pending set into one
// immutable commit record in the log; the log is stored per model fingerprint (IndexedDB, else localStorage, else this session only).
// The effective state of the log is the committed results of the store: they win over every run, and a run only tells whether the model
// now disagrees.

import type { KeyValueStorage } from './cache';
import { committedResultOf, createReviewPersistence, HUMAN_FACET_SOURCE, isCommittedSource, modelFingerprint, ReviewLog, REVIEW_LOG_SCHEMA, REVIEWER_STORAGE_KEY, sameState, schemaEditionOf, stateOf, UNSURE_CONFIDENCE } from './reviewLog';
import type { EffectiveFacet, ImportOutcome, ReviewAction, ReviewChange, ReviewCommit, ReviewFacetChange, ReviewFacetState, ReviewPersistence, ReviewState, ReviewVia } from './reviewLog';
import { checkSignature, SignatureContext } from './decisionSig';
import type { ChangeReason, ElementSignature } from './decisionSig';
import { createDecisionPersistence, DecisionStore, eventsOfCommit, isCommittedEvent } from './decisionStore';
import type { DecisionEvent, DecisionPersistence, FileIdentity, SchemaRef } from './decisionStore';
import { emptyFileDecisions } from './decisionReadBack';
import type { FileDecisions, FileFacet } from './decisionReadBack';
import { facetRowState, classRowState } from './elementWalk';
import { FACET_IDS } from './facets/defs';
import { CONCRETE_FACET_IDS } from './concrete/defs';
import type { FacetLike } from './facetWalk';
import type { FacetRef } from './reviewWalk';
import { makeManual } from './results';
import type { ManualPartial } from './results';
import type { ResultStore } from './results';
import { SkipList } from './reviewWalk';
import type { ClassificationSchema, ClassifyResult } from './types';
import type { ElementRecord, SceneModel } from '../types';

/** What the review needs from the service. */
export interface ReviewHost {
  schema(): ClassificationSchema;
  schemaHash(): string;
  model(): SceneModel | null;
  modelName(): string;
  store(): ResultStore;
  /** Write results into the model properties, and remove them for the ids (when the setting is on). */
  write(results: readonly ClassifyResult[], clearIds: readonly string[]): void;
  emit(): void;
  /** The facet result of an element (facets and concrete sets), or undefined. Absent in a host without facets. */
  facetResult?(globalId: string, ref: FacetRef): FacetLike | undefined;
  /** The code list of a facet, or null when it has none (the measured concrete sets). */
  facetCodes?(ref: FacetRef): ReadonlyArray<{ code: string; label: string }> | null;
  /** The decided facet values of the log changed: put them into the facet results (and the model properties). */
  applyFacets?(effective: ReadonlyMap<string, EffectiveFacet>): void;
  /** The geometry signatures of the model (11 floats per element, revision/geomSig.ts), when they are computed. Without them only attributes, properties and storey tell a change. */
  geometrySignatures?(): Float32Array | null;
  /** The existing opt-in (includeReviewers): put the reviewer's name into the decision events. Default false. */
  includeReviewers?(): boolean;
}

/** A stored decision that does not apply any more because the element changed since: the walk shows "stale: review again". */
export interface StaleDecision {
  globalId: string;
  /** The decision that was made, with the time and codes. */
  event: DecisionEvent;
  /** What changed since (the same comparison as the revision walk). */
  reasons: ChangeReason[];
  /** The facets whose decisions are stale too. */
  facets: string[];
}

/** The session's review activity that the log does not hold (for the manifest): skips and undone pending items. */
export interface ReviewActivity {
  skipped: number;
  undone: number;
}

export interface PendingChange extends ReviewChange {
  /** The walk item that this change belongs to (undone together). */
  item: string;
}

export interface PendingFacetChange extends ReviewFacetChange {
  item: string;
}

export class ReviewManager {
  log: ReviewLog | null = null;
  private pendingMap = new Map<string, PendingChange>();
  /** Pending facet changes by `GlobalId|Facet`. */
  private pendingFacetMap = new Map<string, PendingFacetChange>();
  /** The item keys of the pending changes in the order they were made (the last one is what "Undo last" takes back). */
  private pendingOrder: string[] = [];
  /** What the log does not hold: skips and undone items of this session (counted for the manifest). */
  readonly activity: ReviewActivity = { skipped: 0, undone: 0 };
  /** The decided facets of the log now (key `GlobalId|Facet`). */
  private facetEff: ReadonlyMap<string, EffectiveFacet> = new Map();
  /** The elements that the reviewer skipped in this session. Not a change: it is not committed, not in the log and not stored. */
  readonly skips = new SkipList();
  /** Resolves when the stored log of the current model is loaded and applied. */
  ready: Promise<void> = Promise.resolve();
  /** Where the last save went, or the reason it failed. */
  storage: { where: 'indexeddb' | 'localstorage' | 'session' | 'none'; error: string } = { where: 'none', error: '' };
  private token = 0;
  private reviewerName = '';
  private persistence: ReviewPersistence;
  /** Every decision event of this browser (all models), the per-element layer under the log. See decisionStore.ts. */
  readonly decisions = new DecisionStore();
  private decisionPersistence: DecisionPersistence;
  private decisionsLoaded: Promise<void> | null = null;
  /** Where the last save of events went. */
  decisionStorage: { where: 'indexeddb' | 'localstorage' | 'session' | 'none'; error: string } = { where: 'none', error: '' };
  /** Decisions read from the loaded IFC file (XR_ sets of our save), set before `reload`. */
  private fileDecisions: FileDecisions = emptyFileDecisions();
  private fileFacetsByGid = new Map<string, FileFacet[]>();
  private fileInForce = 0;
  private staleMap = new Map<string, StaleDecision>();
  /** Decisions whose element shape cannot be checked yet (the geometry signatures are not computed): applied nowhere until they are. */
  private checkingMap = new Map<string, StaleDecision>();
  private foundCount = 0;
  private sourceHashes = new Map<string, string>();
  private sigCache: { model: SceneModel; sig: Float32Array | null; ctx: SignatureContext } | null = null;

  constructor(private readonly host: ReviewHost, private readonly local: KeyValueStorage | null, persistence?: ReviewPersistence, decisionPersistence?: DecisionPersistence) {
    this.persistence = persistence ?? createReviewPersistence({ local });
    this.decisionPersistence = decisionPersistence ?? createDecisionPersistence({ local });
    try {
      this.reviewerName = local?.getItem(REVIEWER_STORAGE_KEY) ?? '';
    } catch {
      this.reviewerName = '';
    }
  }

  // ------------------------------------------------------------ reviewer

  /** The name or initials of the reviewer, kept on this device only. It is not a setting: it is in no params, link, view or preset. */
  reviewer(): string {
    return this.reviewerName;
  }
  setReviewer(name: string): void {
    this.reviewerName = name.trim().slice(0, 80);
    try {
      if (this.reviewerName) this.local?.setItem(REVIEWER_STORAGE_KEY, this.reviewerName);
      else this.local?.removeItem(REVIEWER_STORAGE_KEY);
    } catch {
      /* the name is kept for this session */
    }
    this.host.emit();
  }

  // ------------------------------------------------------------ the log of the model on screen

  fingerprint(): string {
    const m = this.host.model();
    return m ? modelFingerprint(m.elements.map((e) => e.globalId), this.host.schemaHash()) : '';
  }

  /** A model or a schema changed: start an empty log for the new fingerprint, load the stored one, apply it. Pending changes are dropped. */
  reload(): void {
    const m = this.host.model();
    this.pendingMap.clear();
    this.pendingFacetMap.clear();
    this.pendingOrder = [];
    this.skips.clear();
    this.facetEff = new Map();
    const token = ++this.token;
    if (!m) {
      this.log = null;
      this.ready = Promise.resolve();
      return;
    }
    const fp = this.fingerprint();
    const info = { modelName: this.host.modelName(), modelFingerprint: fp, schemaEdition: schemaEditionOf(this.host.schema()) };
    this.log = new ReviewLog(info);
    this.storage = { where: 'none', error: '' };
    const logLoad = this.persistence.load(fp).then((c) => c, () => null);
    this.ready = Promise.all([logLoad, this.loadDecisions()]).then(
      ([commits]) => {
        if (token !== this.token) return;
        this.log = new ReviewLog(info, [...(commits ?? []), ...(this.log?.commits ?? [])]); // a commit made while the stored log was loading stays
        this.syncEvents(this.log.commits, true); // an old per-fingerprint log joins the store the first time its model opens
        this.apply();
      },
      () => undefined,
    );
  }

  private loadDecisions(): Promise<void> {
    this.decisionsLoaded ??= this.decisionPersistence.loadAll().then((events) => { this.decisions.add(events); }, () => undefined);
    return this.decisionsLoaded;
  }

  // ------------------------------------------------------------ decisions per element

  /** The decisions that the loaded file holds (decisionReadBack.ts). Call before `reload`; the walk says how many are in force. */
  setFileDecisions(d: FileDecisions): void {
    this.fileDecisions = d;
    this.fileFacetsByGid = new Map();
    for (const f of d.facets.values()) (this.fileFacetsByGid.get(f.globalId) ?? this.fileFacetsByGid.set(f.globalId, []).get(f.globalId)!).push(f);
  }

  /** Content sketches of the source files by file name (decisionStore.ts `contentSketch`): a renamed copy of a file finds its decisions by them. */
  setSourceHashes(hashes: ReadonlyMap<string, string>): void {
    const next = new Map([...hashes].map(([k, v]) => [k.toLowerCase(), v] as const));
    if (next.size === this.sourceHashes.size && [...next].every(([k, v]) => this.sourceHashes.get(k) === v)) return;
    this.sourceHashes = next;
    this.apply();
  }

  /** The geometry signatures came in (or changed): the stale check can now see shape and position. */
  geometryChanged(): void {
    this.sigCache = null;
    this.apply();
  }

  /** Decisions read from the file that are in force (not overridden by a newer decision of this browser). */
  fileDecisionCount(): number {
    return this.fileInForce;
  }
  /** Elements found in the store from earlier loads (any model) that are in force. */
  storedDecisionCount(): number {
    return this.foundCount;
  }
  /** Stale decisions: the element changed since it was decided. */
  staleDecisions(): StaleDecision[] {
    return [...this.staleMap.values()];
  }
  staleFor(globalId: string): StaleDecision | undefined {
    return this.staleMap.get(globalId);
  }
  staleCount(): number {
    return this.staleMap.size;
  }
  /** Decisions that wait for the geometry signatures: not applied, not stale, not dropped. They apply when the check passes. */
  checkingDecisions(): StaleDecision[] {
    return [...this.checkingMap.values()];
  }
  checkingCount(): number {
    return this.checkingMap.size;
  }

  private fileOf(e: ElementRecord): FileIdentity {
    const name = e.file ?? '';
    const hash = this.sourceHashes.get(name.toLowerCase());
    return hash ? { name, hash } : { name };
  }

  private sigContext(model: SceneModel): SignatureContext {
    const sig = this.host.geometrySignatures?.() ?? null;
    if (!this.sigCache || this.sigCache.model !== model || this.sigCache.sig !== sig) this.sigCache = { model, sig, ctx: new SignatureContext(model, sig) };
    return this.sigCache.ctx;
  }

  private schemaRef(): SchemaRef {
    const s = this.host.schema();
    return { id: s.codeList ?? s.title, version: schemaEditionOf(s), hash: this.host.schemaHash() };
  }

  /** Make events of commits that the store does not have yet, add them and keep them. Commits are atomic: a known first event id skips the commit. */
  private syncEvents(commits: readonly ReviewCommit[], migrated = false): DecisionEvent[] {
    const model = this.host.model();
    if (!model || commits.length === 0) return [];
    const sc = this.sigContext(model);
    const ref = this.schemaRef();
    const fresh: DecisionEvent[] = [];
    for (const c of commits) {
      const first = c.changes[0] ? `${c.id}/${c.changes[0].globalId}` : c.facetChanges?.[0] ? `${c.id}/${c.facetChanges[0].globalId}/${c.facetChanges[0].facet}` : '';
      if (!first || this.decisions.has(first)) continue;
      const elOf = (gid: string): ElementRecord | undefined => model.elements[model.byGlobalId.get(gid) ?? -1];
      fresh.push(...eventsOfCommit(c, {
        file: (gid) => { const e = elOf(gid); return e ? this.fileOf(e) : { name: '' }; },
        signature: (gid) => { const e = elOf(gid); return e ? sc.of(e) : undefined; },
        schema: ref, includeReviewers: this.host.includeReviewers?.() === true, migrated,
      }));
    }
    const added = this.decisions.add(fresh);
    if (added.length) void this.persistEvents(added);
    return added;
  }

  /** Called after commits were made, reverted, imported or carried (and applied): the activity ledger records them. Not called for migrated events. */
  onDecisions: ((info: { origin: 'commit' | 'revert' | 'import' | 'carried'; commits: readonly ReviewCommit[]; events: readonly DecisionEvent[] }) => void) | null = null;

  private told(origin: 'commit' | 'revert' | 'import' | 'carried', commits: readonly ReviewCommit[], events: readonly DecisionEvent[]): void {
    if (!this.onDecisions || commits.length === 0) return;
    try { this.onDecisions({ origin, commits, events }); } catch { /* the ledger never breaks a review */ }
  }

  private rematchIndex: { model: SceneModel; byA: Map<string, ElementRecord[]> } | null = null;

  /**
   * The element of the model now that a decision of an element with this signature belongs to, when the GlobalId is gone (a revision that
   * re-keyed it): the one element whose attributes hash is the same and whose signature compares as unchanged (decisionSig.ts, the revision
   * comparison). Null when there is none or more than one. Waits up to `waitMs` for the geometry signatures when the old one has a shape.
   */
  async findBySignature(then: ElementSignature | undefined, waitMs = 30000): Promise<string | null> {
    const model = this.host.model();
    if (!model || !then) return null;
    const t0 = Date.now();
    while (then.g && !this.host.geometrySignatures?.() && Date.now() - t0 < waitMs) await new Promise((r) => setTimeout(r, 200));
    const sc = this.sigContext(model);
    if (!this.rematchIndex || this.rematchIndex.model !== model) {
      const byA = new Map<string, ElementRecord[]>();
      for (const e of model.elements) { const a = sc.of(e).a; (byA.get(a) ?? byA.set(a, []).get(a)!).push(e); }
      this.rematchIndex = { model, byA };
    }
    const found = (this.rematchIndex.byA.get(then.a) ?? []).filter((e) => checkSignature(then, () => sc.of(e), sc.hasGeometry).state === 'ok');
    return found.length === 1 ? found[0]!.globalId : null;
  }

  /**
   * Is the element still the one a decision was made on? Compares the signature of then with the element now (the revision comparison of
   * decisionSig.ts). 'gone': no element with this GlobalId. Waits up to `waitMs` for the geometry signatures when the old signature has a shape.
   */
  async signatureCheck(globalId: string, then: ElementSignature | undefined, waitMs = 30000): Promise<'ok' | 'changed' | 'gone'> {
    const model = this.host.model();
    const idx = model?.byGlobalId.get(globalId);
    const e = model && idx !== undefined ? model.elements[idx] : undefined;
    if (!model || !e) return 'gone';
    if (!then) return 'ok';
    const t0 = Date.now();
    while (then.g && !this.host.geometrySignatures?.() && Date.now() - t0 < waitMs) await new Promise((r) => setTimeout(r, 200));
    const c = checkSignature(then, () => this.sigContext(model).of(e), this.sigContext(model).hasGeometry);
    return c.state === 'ok' ? 'ok' : 'changed';
  }

  private async persistEvents(events: readonly DecisionEvent[]): Promise<void> {
    try {
      const r = await this.decisionPersistence.append(events);
      this.decisionStorage = { where: r.where, error: '' };
    } catch (e) {
      this.decisionStorage = { where: 'session', error: e instanceof Error ? e.message : String(e) };
    }
  }

  private authorOf(ev: DecisionEvent): string | undefined {
    return ev.reviewer ?? (ev.commitId ? this.log?.get(ev.commitId)?.author : undefined);
  }

  /**
   * Put the decisions in force into the store (and the model properties). A decision is found by element (GlobalId and source file), not by
   * model: the stored events of every earlier load count, and so do decisions read from the IFC file (source "file") unless this browser
   * holds a newer one. A decision made on a signed shape waits (`checkingDecisions`) until the geometry signatures exist; it is never applied unchecked. A decision applies only while the element still has the signature it was made on; a changed element's decision is
   * stale (`staleDecisions`), applied nowhere and not dropped.
   */
  apply(): void {
    const store = this.host.store();
    const schema = this.host.schema();
    const model = this.host.model();
    const before = new Set(store.committed.keys());
    const next = new Map<string, ClassifyResult>();
    const facetEff = new Map<string, EffectiveFacet>();
    const stale = new Map<string, StaleDecision>();
    const checking = new Map<string, StaleDecision>();
    let fileN = 0;
    let foundN = 0;
    if (model) {
      const sc = this.sigContext(model);
      const ref = this.schemaRef();
      const okSchema = (ev: DecisionEvent): boolean => ev.schema.id === ref.id && ev.schema.version === ref.version;
      const markStale = (e: ElementRecord, ev: DecisionEvent, reasons: ChangeReason[]): void => {
        const cur = stale.get(e.globalId) ?? { globalId: e.globalId, event: ev, reasons: [], facets: [] };
        if (!ev.facet && cur.event.facet) cur.event = ev;
        for (const r of reasons) if (!cur.reasons.includes(r)) cur.reasons.push(r);
        cur.facets.push(ev.facet ?? '');
        stale.set(e.globalId, cur);
      };
      const markChecking = (e: ElementRecord, ev: DecisionEvent): void => {
        const cur = checking.get(e.globalId) ?? { globalId: e.globalId, event: ev, reasons: [], facets: [] };
        if (!ev.facet && cur.event.facet) cur.event = ev;
        cur.facets.push(ev.facet ?? '');
        checking.set(e.globalId, cur);
      };
      for (const e of model.elements) {
        const gid = e.globalId;
        if (!gid) continue;
        const evs = this.decisions.forElement(gid, this.fileOf(e));
        const ffs = this.fileFacetsByGid.get(gid);
        const fc = this.fileDecisions.classification.get(gid);
        if (evs.size === 0 && !fc && !ffs) continue;
        let sig: ElementSignature | undefined;
        const check = (ev: DecisionEvent) => checkSignature(ev.signature, () => (sig ??= sc.of(e)), sc.hasGeometry);
        const ev = evs.get('');
        if (ev && okSchema(ev) && !(fc && fc.time > ev.time)) {
          if (isCommittedEvent(ev)) {
            const c = check(ev);
            if (c.state === 'checking') markChecking(e, ev);
            else if (c.state === 'changed') markStale(e, ev, c.reasons);
            else {
              try {
                next.set(gid, committedResultOf(schema, { globalId: gid, after: ev.after as ReviewState, unsure: ev.unsure === true, author: this.authorOf(ev), time: ev.time, commitId: ev.commitId }, store.get(gid)));
                foundN++;
              } catch { /* a code that the schema does not have: the element has no committed result */ }
            }
          }
        } else if (fc) {
          try {
            next.set(gid, committedResultOf(schema, { globalId: gid, after: fc.state, unsure: fc.unsure, time: fc.time, origin: 'file' }, store.get(gid)));
            fileN++;
          } catch { /* a code that the schema does not have */ }
        }
        const facets = new Set<string>([...evs.keys()].filter((f) => f !== ''));
        for (const f of ffs ?? []) facets.add(f.facet);
        for (const facet of facets) {
          const fev = evs.get(facet);
          const ff = this.fileDecisions.facets.get(`${gid}|${facet}`);
          const key = `${gid}|${facet}`;
          if (fev && okSchema(fev) && !(ff && ff.time > fev.time)) {
            if (!isCommittedEvent(fev)) continue;
            const c = check(fev);
            if (c.state === 'checking') { markChecking(e, fev); continue; }
            if (c.state === 'changed') { markStale(e, fev, c.reasons); continue; }
            facetEff.set(key, { change: { globalId: gid, facet, before: fev.before as ReviewFacetState, after: fev.after as ReviewFacetState, action: fev.after.source === fev.before.source && (fev.after as ReviewFacetState).code === (fev.before as ReviewFacetState).code ? 'confirm' : 'correct', ...(fev.note ? { comment: fev.note } : {}), ...(fev.unsure ? { unsure: true as const } : {}), ...(fev.via ? { via: fev.via } : {}) }, commit: this.stubCommit(fev.commitId ?? fev.id, this.authorOf(fev) ?? '', fev.time) });
            foundN++;
          } else if (ff) {
            facetEff.set(key, { change: { globalId: gid, facet, before: { ...ff.state }, after: { ...ff.state }, action: 'confirm', ...(ff.unsure ? { unsure: true as const } : {}) }, commit: this.stubCommit(`file:${gid}:${facet}`, '', ff.time) });
            fileN++;
          }
        }
      }
    }
    this.staleMap = stale;
    this.checkingMap = checking;
    this.fileInForce = fileN;
    this.foundCount = foundN;
    this.facetEff = facetEff;
    this.host.applyFacets?.(this.facetEff);
    store.setCommitted(next);
    const gone = [...before].filter((id) => !next.has(id));
    const back = gone.map((id) => store.get(id)).filter((r): r is ClassifyResult => !!r);
    this.host.write([...next.values(), ...back], gone.filter((id) => !store.get(id)));
    this.host.emit();
  }

  private stubCommit(id: string, author: string, time: string): ReviewCommit {
    return { id, author, time, note: '', modelName: '', modelFingerprint: '', schemaEdition: '', changes: [] };
  }

  private async persist(): Promise<void> {
    const log = this.log;
    if (!log) return;
    try {
      const r = await this.persistence.save(log.fingerprint, log.info, log.commits);
      this.storage = { where: r.where, error: '' };
    } catch (e) {
      this.storage = { where: 'session', error: e instanceof Error ? e.message : String(e) };
    }
    this.host.emit();
  }

  // ------------------------------------------------------------ pending

  pending(): PendingChange[] {
    return [...this.pendingMap.values()];
  }
  pendingFor(globalId: string): PendingChange | undefined {
    return this.pendingMap.get(globalId);
  }

  pendingFacets(): PendingFacetChange[] {
    return [...this.pendingFacetMap.values()];
  }
  pendingFacetFor(globalId: string, facet: string): PendingFacetChange | undefined {
    return this.pendingFacetMap.get(`${globalId}|${facet}`);
  }
  /** Every pending item (classification and facets): the count the Pending tab and the Commit button show. */
  pendingCount(): number {
    return this.pendingMap.size + this.pendingFacetMap.size;
  }
  /** The decided facets of the log now, by `GlobalId|Facet`. */
  facetEffective(): ReadonlyMap<string, EffectiveFacet> {
    return this.facetEff;
  }
  /** A facet of an element: its pending decision, or the committed one. */
  facetDecision(globalId: string, facet: string): 'confirmed' | 'corrected' | null {
    const key = `${globalId}|${facet}`;
    const p = this.pendingFacetMap.get(key);
    if (p) return p.action === 'correct' ? 'corrected' : 'confirmed';
    const e = this.facetEff.get(key);
    return e ? (e.change.action === 'correct' ? 'corrected' : 'confirmed') : null;
  }

  /**
   * Verified (derived, stored nowhere): the classification is committed and sure, every facet and concrete row that has a result is a
   * person's sure decision or does not need review, and nothing about the element is stale.
   */
  verified(globalId: string): boolean {
    const r = this.host.store().get(globalId);
    if (!r || this.staleMap.has(globalId) || this.checkingMap.has(globalId)) return false;
    if (classRowState(r, false) !== 'decided') return false;
    const fr = this.host.facetResult;
    if (!fr) return true;
    for (const id of FACET_IDS) { const f = fr.call(this.host, globalId, { id, family: 'facet' }); if (f && facetRowState(f, false) === 'doubt') return false; }
    for (const id of CONCRETE_FACET_IDS) { const f = fr.call(this.host, globalId, { id, family: 'concrete' }); if (f && facetRowState(f, false) === 'doubt') return false; }
    return true;
  }

  /** The state that a result has now, or its pending state. */
  decision(globalId: string): 'confirmed' | 'corrected' | null {
    const p = this.pendingMap.get(globalId);
    if (p) return p.after.source === 'corrected' ? 'corrected' : 'confirmed';
    const s = this.host.store().get(globalId);
    return s && isCommittedSource(s.source) ? (s.source as 'confirmed' | 'corrected') : null;
  }

  /**
   * Put confirmations or corrections of elements into the pending set. `confirm` keeps the codes that the element has now; `correct`
   * takes `codes`. A confirmation of an element that is committed with these codes already is left out. Throws a plain Error for a code
   * that is not in the schema.
   */
  propose(globalIds: readonly string[], o: { action: ReviewAction; codes?: ManualPartial; item: string; comment?: string; unsure?: boolean; via?: ReviewVia }): PendingChange[] {
    const store = this.host.store();
    const schema = this.host.schema();
    const made: PendingChange[] = [];
    const unsure = o.unsure === true;
    const confidence = unsure ? UNSURE_CONFIDENCE : 1;
    for (const gid of globalIds) {
      const cur = store.get(gid);
      if (!cur) continue;
      const before = stateOf(cur);
      let after: ReviewState;
      if (o.action === 'confirm') {
        after = { discipline: before.discipline, subDiscipline: before.subDiscipline, division: before.division, source: 'confirmed', confidence };
      } else {
        const r = makeManual(schema, gid, o.codes ?? {}, cur);
        after = { discipline: r.discipline.code, subDiscipline: r.subDiscipline?.code ?? null, division: r.masterformat?.division ?? null, source: 'corrected', confidence };
        if (after.discipline === before.discipline && after.subDiscipline === before.subDiscipline && after.division === before.division) after = { ...after, source: 'confirmed' };
      }
      // The same codes again leave a committed element alone, unless the sureness changes: a sure confirmation replaces an unsure one.
      if (isCommittedSource(before.source) && sameState(before, after) && (cur.unsure === true) === unsure) {
        this.pendingMap.delete(gid);
        this.skips.remove([gid]);
        continue;
      }
      const ch: PendingChange = { globalId: gid, before, after, action: after.source === 'corrected' ? 'correct' : 'confirm', item: o.item, ...(o.comment ? { comment: o.comment } : {}), ...(unsure ? { unsure: true as const } : {}), ...(o.via && after.source === 'corrected' ? { via: o.via } : {}) };
      this.pendingMap.set(gid, ch);
      this.skips.remove([gid]); // a decision settles a skip
      made.push(ch);
    }
    if (made.length) this.noteItem(o.item);
    this.host.emit();
    return made;
  }

  private noteItem(item: string): void {
    this.pendingOrder = this.pendingOrder.filter((k) => k !== item);
    this.pendingOrder.push(item);
  }

  /**
   * Put the confirmation or correction of one facet of one element into the pending set. `confirm` keeps the code it has; `correct` takes
   * `code`, which must be in the facet's code list. The result becomes source `human` when the change is committed. Throws a plain Error
   * for a code that is not in the list, or for a facet that has no result. Returns null when nothing changes (the same human decision again).
   */
  proposeFacet(ref: FacetRef, globalId: string, o: { action: ReviewAction; code?: string; item: string; comment?: string; unsure?: boolean; via?: ReviewVia }): PendingFacetChange | null {
    const cur = this.host.facetResult?.(globalId, ref);
    if (!cur) throw new Error(`The element has no ${ref.id} result.`);
    const codes = this.host.facetCodes?.(ref) ?? null;
    let code = cur.code;
    if (o.action === 'correct') {
      if (!codes) throw new Error(`${ref.id} has no code list to pick from: confirm it or skip it.`);
      const pick = o.code ?? '';
      if (!codes.some((c) => c.code === pick)) throw new Error(`"${pick}" is not a ${ref.id} code. Use one of: ${codes.map((c) => c.code).join(', ')}.`);
      code = pick;
    }
    const unsure = o.unsure === true;
    const action: ReviewAction = code === cur.code ? 'confirm' : 'correct';
    const key = `${globalId}|${ref.id}`;
    if (cur.source === HUMAN_FACET_SOURCE && cur.code === code && (cur.confidence < 1) === unsure) {
      this.pendingFacetMap.delete(key);
      this.skips.remove([globalId]);
      return null;
    }
    const ch: PendingFacetChange = {
      globalId, facet: ref.id, item: o.item, action,
      before: { code: cur.code, source: cur.source, confidence: cur.confidence },
      after: { code, source: HUMAN_FACET_SOURCE, confidence: unsure ? UNSURE_CONFIDENCE : 1 },
      ...(o.comment ? { comment: o.comment } : {}), ...(unsure ? { unsure: true as const } : {}), ...(o.via && action === 'correct' ? { via: o.via } : {}),
    };
    this.pendingFacetMap.set(key, ch);
    this.skips.remove([globalId]);
    this.noteItem(o.item);
    this.host.emit();
    return ch;
  }

  /** The item key that "Undo last" takes back: the newest pending item (classification or facet). */
  lastPendingItem(): string | null {
    return this.pendingOrder[this.pendingOrder.length - 1] ?? null;
  }

  /** Take back the pending changes of one walk item (or of one element). */
  undoPending(itemOrGlobalId: string): number {
    let n = 0;
    for (const [gid, p] of [...this.pendingMap]) if (p.item === itemOrGlobalId || gid === itemOrGlobalId) { this.pendingMap.delete(gid); n++; }
    for (const [k, p] of [...this.pendingFacetMap]) if (p.item === itemOrGlobalId || p.globalId === itemOrGlobalId) { this.pendingFacetMap.delete(k); n++; }
    if (n) {
      this.pendingOrder = this.pendingOrder.filter((k) => k !== itemOrGlobalId);
      this.activity.undone += 1;
      this.host.emit();
    }
    return n;
  }
  discardPending(): void {
    if (this.pendingCount()) this.activity.undone += new Set([...this.pendingMap.values(), ...this.pendingFacetMap.values()].map((p) => p.item)).size;
    this.pendingMap.clear();
    this.pendingFacetMap.clear();
    this.pendingOrder = [];
    this.host.emit();
  }

  // ------------------------------------------------------------ commit, revert

  /** Write the pending changes as one commit. Throws a plain Error when there is no reviewer, no log or nothing pending. */
  commit(note = '', o: { id?: string; now?: Date } = {}): ReviewCommit {
    const log = this.log;
    if (!log) throw new Error('Load a model first.');
    const changes = this.pending();
    const facetChanges = this.pendingFacets();
    if (changes.length === 0 && facetChanges.length === 0) throw new Error('There are no pending changes to commit.');
    const c = log.commit({ author: this.reviewerName, note, ...(o.id ? { id: o.id } : {}), ...(o.now ? { now: o.now } : {}), changes: changes.map(({ item: _i, ...ch }) => ch), facetChanges: facetChanges.map(({ item: _i, ...ch }) => ch) });
    this.pendingMap.clear();
    this.pendingFacetMap.clear();
    this.pendingOrder = [];
    const added = this.syncEvents([c]);
    this.apply();
    void this.persist();
    this.told('commit', [c], added);
    return c;
  }

  /** Append a commit that reverses an earlier one. Returns it and the elements that were left alone. */
  revert(commitId: string, note?: string, o: { id?: string; now?: Date } = {}): { commit: ReviewCommit; skipped: string[] } {
    const log = this.log;
    if (!log) throw new Error('Load a model first.');
    const r = log.revert(commitId, { author: this.reviewerName, ...(note ? { note } : {}), ...(o.id ? { id: o.id } : {}), ...(o.now ? { now: o.now } : {}) });
    const added = this.syncEvents([r.commit]);
    this.apply();
    void this.persist();
    this.told('revert', [r.commit], added);
    return r;
  }

  history(): ReviewCommit[] {
    return [...(this.log?.commits ?? [])].reverse();
  }

  // ------------------------------------------------------------ export, import

  exportLog(): string {
    if (!this.log) throw new Error('Load a model first.');
    return this.log.exportJson();
  }

  importLog(text: unknown): ImportOutcome {
    if (!this.log) return { ok: false, error: 'Load a model first.', added: [], duplicates: [] };
    const r = this.log.importDoc(text);
    if (r.ok && r.added.length) {
      const commits = this.log.commits.filter((c) => r.added.includes(c.id));
      const added = this.syncEvents(commits);
      this.apply();
      void this.persist();
      this.told('import', commits, added);
    }
    return r;
  }

  /**
   * Add commits carried over from another model's log (the revision walk). They carry the head's fingerprint, so `importDoc` accepts
   * them; commits whose id is in the log already are skipped, so carrying twice adds nothing. Waits for the stored log first.
   */
  async appendCarried(commits: readonly ReviewCommit[]): Promise<ImportOutcome> {
    await this.ready;
    const log = this.log;
    if (!log) return { ok: false, error: 'Load a model first.', added: [], duplicates: [] };
    const r = log.importDoc({ schema: REVIEW_LOG_SCHEMA, ...log.info, exportedAt: new Date().toISOString(), commits });
    if (r.ok && r.added.length) {
      const commits = log.commits.filter((c) => r.added.includes(c.id));
      const added = this.syncEvents(commits);
      this.apply();
      await this.persist();
      this.told('carried', commits, added);
    }
    return r;
  }

  /** The stored commits of another model fingerprint (the base of a revision). Empty when there are none or storage fails. */
  async commitsOf(fingerprint: string): Promise<ReviewCommit[]> {
    if (this.log && this.log.fingerprint === fingerprint) return [...this.log.commits];
    try {
      return [...(await this.persistence.load(fingerprint))];
    } catch {
      return [];
    }
  }

  /** Elements that are committed and where the latest run says something else: id -> the run's result. */
  disagreements(): ReadonlyMap<string, ClassifyResult> {
    return this.host.store().disagreements;
  }
}
