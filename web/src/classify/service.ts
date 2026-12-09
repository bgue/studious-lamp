// The classifier as one object, for the viewer: settings, the schema in use, the key store, results, the signature cache and
// writing the results into the model as properties. No DOM (the drawer and window.__xrayClassify live in plugins/classify.ts),
// so tests drive it with a stub fetch and the mock provider.

import { readStored, removeStored, writeStored } from '../settings/stored';
import { resetModelTable } from '../query/table';
import type { SceneModel } from '../types';
import { buildInput, buildInputs } from './build';
import { StorageCache, cacheKey } from './cache';
import type { KeyValueStorage, SignatureCache } from './cache';
import { buildRequest, JEV_DEFAULT_MODEL } from './jevAdapter';
import type { JevRequest } from './jevAdapter';
import { calibrationStatus } from './calibrationStatus';
import type { CalibrationStatus } from './calibrationStatus';
import { collectSamples, confirmedTruths, fitFromSamples, pickTruths, ruleTruths, toStoredFit } from './calibrateRules';
import type { RuleTruth } from './calibrateRules';
import { ReviewManager } from './reviewService';
import type { DecisionPersistence } from './decisionStore';
import { readFileDecisions } from './decisionReadBack';
import type { ReviewPersistence } from './reviewLog';
import type { CalibrationReport } from './calibrateRules';
import { FitStore } from './calibrationStore';
import { chooseTemperatures } from './calibrate';
import type { CalibrationChoice } from './calibrate';
import { shippedFor } from './calibrationDefaults';
import { ApiKeyStore, D3_KEY_STORAGE_NAME, HF_TOKEN_STORAGE_NAME } from './keyStore';
import type { KeyStorages } from './keyStore';
import { classifyInputs, estimateCalls, rescoreResult, SUB_STRATEGIES } from './pipeline';
import type { CallEstimate, SubDisciplineStrategy } from './pipeline';
import { createProvider, providerId, sendsGeometry, sendsImages, testConnection } from './providers';
import type { GeometrySet, GeometrySettings } from './geometrySvg';
import type { ConnectionTest } from './providers';
import { clearD3Cache, d3CacheInfo, inspectD3Repo } from './providers/d3';
import type { D3BrowserProvider, D3CacheInfo, D3Inspection } from './providers/d3';
import type { ThumbSet, ThumbSettings } from './thumbs';
import { clearModelCache, decisionModelInfo, inspectModel, modelCacheInfo, probeGpu, probeGpu as probeGpuF, runtimeText } from './providers/decision';
import type { CacheStorageLike, DecisionProgress, DecisionProvider, DecisionStats, GpuProbe, LoadReport, ModelCacheInfo, ModelInspection } from './providers/decision';
import type { WebLlmStats } from './providers/webllm';
import { importDisciplineList, exportThroughlineJson } from './throughline';
import type { ImportOptions } from './throughline';
import { classByRules, resolveRule } from './rules';
import { mainQuestions, subQuestions } from './questions';
import { exportCsv, exportJson, makeManual, manualKey, ResultStore } from './results';
import type { ManualPartial } from './results';
import { overallConfidence } from './review';
import { defaultSchema, facetDefs, facetsHash, parseSchema, propertyNames, schemaHash } from './schema';
import { classifyFacets, estimateFacetCalls, MemoryFacetCache, StorageFacetCache, facetCacheKey } from './facets/engine';
import type { FacetCache, FacetElementInfo, FacetRun, FacetStats } from './facets/engine';
import { FACET_IDS, FACETS_VERSION } from './facets/defs';
import type { FacetDefs, FacetId, FacetResult, FacetSet } from './facets/defs';
import { isFacetId } from './facets/defs';
import type { EffectiveFacet } from './reviewLog';
import { buildManifest } from './manifest';
import { applyToFacets, applyToResult, conflictsOf, consensusFor, collectEvidence, unmappedRefs } from './evidence/collect';
import type { ElementFacts } from './evidence/collect';
import { authorRefsOf } from './evidence/authorMap';
import type { RawRefLike } from './evidence/authorMap';
import { setEvidenceHost } from './evidence/host';
import type { AnswerMode, ConflictRecord, Consensus, Evidence, EvidenceHost, QuestionId } from './evidenceTypes';
import type { ClassificationManifest } from './manifest';
import type { FacetLike } from './facetWalk';
import type { ReviewZoom } from './reviewZoom';
import { hasTop, measureOrientation } from './facets/orientation';
import type { OrientationMeasure, OrientationMesh } from './facets/orientation';
import { createPlacementProbe } from './facets/placementGeometry';
import type { Box6, PlacementGeo, PlacementProbe, RayHits } from './facets/placementGeometry';
import { facetSetProperties, isFacetKey, makeManualFacet } from './facets/write';
import { EpdBook } from './epd/book';
import { EPD_PSET, epdProperties, readEpdBack } from './epd/model';
import { classifyConcrete } from './concrete/engine';
import type { ConcreteItem, ConcreteRun, ConcreteStats } from './concrete/engine';
import { isConcreteKey, METHOD_CODES, REINFORCEMENT_CODES, ROLE_CODES } from './concrete/defs';
import { mayBeConcrete } from './concrete/rules';
import type { ConcreteFacetId, ConcreteFacetResult, ConcreteSet } from './concrete/defs';
import { concreteSetProperties, makeManualConcrete } from './concrete/write';
import { defaultCoverTable, parseCoverTable } from './concrete/spec';
import type { CoverTable } from './concrete/spec';
import type { ManualFacetPartial } from './facets/write';
import { effectiveMinConfidence, defaultDraft, toDraft, toSettings, validateSettings } from './settings';
import type { ClassifyDraft, ClassifySettings, SettingsCheck } from './settings';
import { DEFAULT_MAX_STATE_BYTES } from './state';
import { buildState } from './state';
import type { ClassificationSchema, ClassifyInput, ClassifyResult, ClassifyStats, DecisionModel, ProgressInfo } from './types';

export const SCHEMA_STORAGE_KEY = 'xray.classify.schema.v1';

export interface ServiceEnv {
  /** For the persisted state (cache, manual overrides, schema). null: memory only. */
  storage: KeyValueStorage | null;
  keyStorages: KeyStorages;
  fetchImpl?: typeof fetch;
  /** Current selection as element indexes. */
  selection?: () => number[];
  onWebLlmProgress?: (text: string, progress: number) => void;
  /** Progress of the model download (decision provider). */
  onDecisionProgress?: (p: DecisionProgress) => void;
  /** The Cache API (tests inject a fake). Default: the browser's `caches`. */
  cacheStorage?: CacheStorageLike | null;
  /** Replace the library loaders and the GPU probe (tests). */
  decisionLoad?: Parameters<typeof createProvider>[1]['decisionLoad'];
  decisionGpu?: () => Promise<GpuProbe>;
  webllmLoad?: Parameters<typeof createProvider>[1]['webllmLoad'];
  /** Draws the pictures of an element for a provider that reads images (the viewer has the geometry; tests pass a fake). */
  thumbnails?: (id: number, s: ThumbSettings) => Promise<ThumbSet> | ThumbSet;
  /** Builds the SVG geometry of an element (the viewer has the meshes; tests pass a fake). */
  geometry?: (id: number, s: GeometrySettings) => GeometrySet;
  /** The one-line numeric shape of an element (geometryVector; the viewer has the meshes, tests pass a fake). Empty when it has none. */
  shape?: (id: number) => string;
  /** Replace the loaders of the d3 browser backend (tests): the runtime, the tokenizer, the file source and the cache. */
  d3LoadOrt?: Parameters<typeof createProvider>[1]['d3LoadOrt'];
  d3LoadTokenizerLib?: Parameters<typeof createProvider>[1]['d3LoadTokenizerLib'];
  d3Source?: Parameters<typeof createProvider>[1]['d3Source'];
  d3Decode?: Parameters<typeof createProvider>[1]['d3Decode'];
  d3CacheStorage?: Parameters<typeof createProvider>[1]['d3CacheStorage'];
  d3Gpu?: () => Promise<GpuProbe>;
  /** Where the review log is kept (tests inject a fake). Default: IndexedDB, then `storage`. */
  reviewPersistence?: ReviewPersistence;
  /** Where the per-element decision events are kept (tests inject a fake). Default: IndexedDB, then `storage`. */
  decisionPersistence?: DecisionPersistence;
  /** The geometry that the measured facets (Orientation, the geometric part of Placement) read. Absent: those facets are not measured. */
  facetGeometry?: FacetGeometryEnv;
}

/** What the viewer lends to the facets engine. Element ids are the viewer's element indexes. */
export interface FacetGeometryEnv {
  /** World-space triangles of one element in the viewer frame (y up), or null. `dispose` frees a copy. */
  mesh(id: number): (OrientationMesh & { dispose?: () => void }) | null;
  /** Ray caster over the viewer's BVH (the ids of the candidate elements the segment crosses). Absent: Placement has no geometric part. */
  raycast?: RayHits;
}

/** The facet switches are the settings classify.facets.<id>, kept when they differ from the schema's switch. */
export const facetSwitchPath = (id: string): string => `classify.facets.${id}`;
export const FACET_MANUAL_PREFIX = 'xray.classify.facets.manual.v1.';
export const CONCRETE_MANUAL_PREFIX = 'xray.classify.concrete.manual.v1.';
export const CONCRETE_SWITCH_PATH = 'classify.concrete.enabled';

/** The result of "Test model". */
export interface ModelTest {
  ok: boolean;
  message: string;
  model?: string;
  device?: string;
  dtype?: string;
  /** Library and model load, ms. */
  loadMs?: number;
  /** Size of the files that the loader reported, MB. */
  sizeMB?: number;
  /** One tiny choice: the option it chose and its probability. */
  choice?: { code: string; probability: number; ms: number };
  note?: string;
}

export type Target = readonly (string | number)[] | 'selection' | 'all';

/** What `ClassifyService.onRun` tells: one run of the classifier or of the facets. */
export interface RunNotice {
  kind: 'classify' | 'facets';
  scope: 'all' | 'selection' | 'list';
  inputs: number;
  results?: readonly ClassifyResult[];
  facetResults?: ReadonlyMap<string, FacetSet>;
  concreteResults?: ReadonlyMap<string, ConcreteSet>;
  stats: ClassifyStats | FacetStats;
  settings: ClassifySettings;
  rules: boolean;
}
export interface RunOptions {
  /** false: skip the rules for this run (every element goes to the cache and the model). Default: the `rulesMode` setting. */
  rules?: boolean;
  subDiscipline?: keyof typeof SUB_STRATEGIES | SubDisciplineStrategy;
}

const emptyStats = (): ClassifyStats => ({ total: 0, bySource: { rules: 0, cache: 0, model: 0, manual: 0, confirmed: 0, corrected: 0 }, calls: 0, signatures: 0, needsReview: 0, failed: 0, aborted: false, errors: [], models: {}, usage: { input_tokens: 0, output_tokens: 0 } });

export class ClassifyService {
  draft: ClassifyDraft = defaultDraft();
  /** The messages from the last settings check. */
  issues: SettingsCheck = { settings: toSettings(defaultDraft()), errors: [], warnings: [] };
  schema: ClassificationSchema = defaultSchema();
  schemaHashValue = schemaHash(this.schema);
  /** True when the schema in use is the shipped placeholder. */
  customSchema = false;
  readonly keys: ApiKeyStore;
  /** The Hugging Face token (gated or private models). Same rules as the API key: not a setting, never in params, links or views. */
  readonly hfToken: ApiKeyStore;
  /** The API key of a d3 endpoint. Its own entry, same rules: not a setting, never in params, links or views. */
  readonly d3Key: ApiKeyStore;
  /** Fitted temperatures per model id (localStorage; not secret, not part of the settings). */
  readonly fits: FitStore;
  /** The last "Calibrate on rules" report of this page. */
  lastCalibration: CalibrationReport | null = null;
  calibrating = false;
  /** The person confirmed the download of the d3 files in this page. */
  d3Confirmed = false;
  /** Messages of the last schema import (warnings that did not stop it). */
  importNotes: string[] = [];
  /** The last load of the decision model, and the download progress while it loads. */
  lastLoad: LoadReport | null = null;
  decisionProgress: DecisionProgress | null = null;
  gpu: GpuProbe | null = null;
  private testCtl: AbortController | null = null;
  model: SceneModel | null = null;
  modelName = '';
  store = new ResultStore();
  cache: SignatureCache = new StorageCache(null, '');
  lastStats: ClassifyStats | null = null;
  lastEstimate: CallEstimate | null = null;
  running = false;
  progress: ProgressInfo | null = null;
  private ctl: AbortController | null = null;
  private readonly listeners = new Set<() => void>();
  /** Pset properties written to the model (keys), to remove them again. */
  private written = new Set<number>();
  /** Facets: switches (per viewer), results by GlobalId, manual choices, the cache and the geometry measured so far. */
  facetOn: Record<FacetId, boolean> = Object.fromEntries(FACET_IDS.map((f) => [f, true])) as Record<FacetId, boolean>;
  facetStore = new Map<string, FacetSet>();
  /** The EPD library and links of the model on screen (see classify/epd). */
  readonly epd: EpdBook;
  facetManual = new Map<string, FacetSet>();
  facetCache: FacetCache = new MemoryFacetCache();
  lastFacetStats: FacetStats | null = null;
  /** The concrete family (XR_Concrete* sets): switch, results by GlobalId, manual choices, the cover table and the last run. */
  /** Experimental, off until the person turns it on in the Concrete tool; a stored choice wins (loadConcreteManual). */
  concreteOn = false;
  concreteStore = new Map<string, ConcreteSet>();
  concreteManual = new Map<string, ConcreteSet>();
  concreteCover: CoverTable = defaultCoverTable();
  lastConcreteStats: ConcreteStats | null = null;
  private writtenConcrete = new Set<number>();
  facetsRunning = false;
  /** The facet and concrete results that a review decision replaced, by `GlobalId|Facet` (put back when a revert removes the decision). */
  private humanPrior = new Map<string, FacetResult | ConcreteFacetResult>();
  private measures = new Map<number, OrientationMeasure | null>();
  private placementGeo = new Map<number, PlacementGeo>();
  private probe: PlacementProbe | null = null;
  private writtenFacets = new Set<number>();
  private writtenPset = '';

  /** The review walk's state: pending changes, the commit log, the committed results. */
  readonly review: ReviewManager;
  /** Geometry signatures of the model on screen (revision/geomSig.ts), for the stale check of stored decisions. Null until they are computed. */
  private geometrySigs: Float32Array | null = null;

  constructor(private readonly env: ServiceEnv) {
    this.review = new ReviewManager(
      {
        schema: () => this.schema,
        schemaHash: () => this.schemaHashValue,
        model: () => this.model,
        modelName: () => this.modelName,
        store: () => this.store,
        write: (results, clearIds) => {
          if (!this.draft.writePset) return;
          if (clearIds.length) this.clearWritten(clearIds);
          if (results.length) this.writeToModel(results);
        },
        emit: () => this.emit(),
        facetResult: (gid, ref) => (ref.family === 'facet' ? this.facetStore.get(gid)?.[ref.id as FacetId] : this.concreteStore.get(gid)?.[ref.id as ConcreteFacetId]),
        facetCodes: (ref) => this.facetCodesOf(ref),
        applyFacets: (eff) => this.overlayHuman(eff),
        geometrySignatures: () => this.geometrySigs,
      },
      env.storage,
      env.reviewPersistence,
      env.decisionPersistence,
    );
    this.keys = new ApiKeyStore(env.keyStorages);
    this.hfToken = new ApiKeyStore(env.keyStorages, HF_TOKEN_STORAGE_NAME);
    this.d3Key = new ApiKeyStore(env.keyStorages, D3_KEY_STORAGE_NAME);
    this.fits = new FitStore(env.storage);
    this.epd = new EpdBook(env.storage);
    this.epd.onChange(() => { this.syncEpdProps(); this.emit(); });
    this.loadStoredSchema();
    this.loadFacetSwitches();
  }

  onChange(cb: () => void): () => void {
    this.listeners.add(cb);
    return () => this.listeners.delete(cb);
  }
  /** Tell the listeners (the drawer) that something changed. */
  notify(): void {
    for (const l of this.listeners) l();
  }
  private emit(): void {
    this.notify();
  }

  // ------------------------------------------------------------ settings

  settings(): ClassifySettings {
    return toSettings(this.draft);
  }

  /** The value of the `classify` params section. It never holds the API key. */
  collect(): ClassifySettings {
    return this.settings();
  }

  /** Apply untrusted settings (a params document). Bad values keep their defaults; the messages are in `issues`. */
  applySettings(raw: unknown): SettingsCheck {
    const c = validateSettings(raw);
    this.issues = c;
    this.draft = toDraft(c.settings);
    this.afterSettingsChange();
    return c;
  }

  /** Change fields of the draft (the drawer), validate, and keep the valid result. */
  patch(p: Partial<ClassifyDraft>): SettingsCheck {
    const next = { ...this.draft, ...p };
    const c = validateSettings(toSettings(next));
    this.issues = c;
    // Keep what the person typed in the fields of other providers; take the checked values of the active one.
    this.draft = toDraft(c.settings, { ...next });
    this.afterSettingsChange();
    return c;
  }

  private afterSettingsChange(): void {
    this.reloadCaches();
    this.rescore();
    this.store.rereview(this.minConfidence());
    if (this.store.size) {
      if (this.draft.writePset) this.writeToModel(this.store.all());
      else this.clearWritten();
    }
    if (this.facetStore.size) {
      if (this.draft.writePset) this.writeFacetsToModel([...this.facetStore.keys()]);
      else this.clearWrittenFacets();
    }
    this.emit();
  }

  minConfidence(): number {
    return effectiveMinConfidence(this.draft, this.schema.minConfidence);
  }

  // ------------------------------------------------------------ calibration (logit scaling)

  /** The temperatures in use: shipped, fitted on this model, manual or none, from the calibration setting. */
  calibration(): CalibrationChoice {
    const s = this.settings();
    return chooseTemperatures({ mode: s.calibration, manual: s.temperatures, shipped: shippedFor(s), fitted: this.fits.get(this.modelId()) });
  }

  /** Everything the drawer shows about calibration. */
  calibrationStatus(): CalibrationStatus {
    return calibrationStatus(this.settings(), this.calibration(), this.fits.get(this.modelId()), this.lastCalibration);
  }

  /** Score the results again from the raw scores in the cache, at the temperatures in use. The model does not run. */
  rescore(): void {
    if (!this.store.size) return;
    const temps = this.calibration().temperatures;
    const min = this.minConfidence();
    const next = this.store.all().map((r) => (r.signature ? rescoreResult(this.schema, r, this.cache.get(r.signature), temps, min) : r));
    this.store.merge(next);
  }

  /**
   * Fit one temperature per question on the elements that the rules labelled in the loaded model (the rules as proxy labels), and report
   * numbers on a held-out share. The model runs for the signatures that are not in the cache yet; the raw scores are kept in the cache,
   * so a second fit costs nothing. The fit is stored for this model id and the calibration mode is set to `fitted`.
   */
  async calibrateOnRules(o: { maxSignatures?: number; heldOut?: number } = {}): Promise<CalibrationReport> {
    if (!this.model) throw new Error('Load a model first: the rules label its elements.');
    if (this.running || this.calibrating) throw new Error('A run is already in progress. Stop it first.');
    const provider = this.provider();
    if (!provider) throw new Error('Choose a decision model first. Calibration fits the temperatures of the model that is selected.');
    return this.calibrateOn(ruleTruths(this.inputsFor('all'), this.schema), 'rules', o);
  }

  /**
   * Like "Calibrate on rules", with the labels that a person committed in the review walk as truth. The model runs for the committed kinds
   * of element that are not in the cache yet.
   */
  async calibrateOnConfirmed(o: { maxSignatures?: number; heldOut?: number } = {}): Promise<CalibrationReport> {
    if (!this.model) throw new Error('Load a model first: the committed labels belong to it.');
    if (this.running || this.calibrating) throw new Error('A run is already in progress. Stop it first.');
    if (!this.provider()) throw new Error('Choose a decision model first. Calibration fits the temperatures of the model that is selected.');
    if (this.store.committed.size === 0) throw new Error('Nothing is confirmed yet. Confirm or correct elements in the review walk and commit them first.');
    const unsureLeftOut = [...this.store.committed.values()].filter((r) => r.unsure === true).length;
    const confirmedUsed = this.store.committed.size - unsureLeftOut;
    if (confirmedUsed === 0) throw new Error(`Nothing is confirmed for sure yet: all ${unsureLeftOut} committed element${unsureLeftOut === 1 ? ' is' : 's are'} flagged unsure, and unsure changes are left out of the calibration. Confirm some without the flag first.`);
    return this.calibrateOn(confirmedTruths(this.inputsFor([...this.store.committed.keys()]), this.store.committed), 'confirmed', o, { confirmedUsed, unsureLeftOut });
  }

  private async calibrateOn(all: RuleTruth[], kind: 'rules' | 'confirmed', o: { maxSignatures?: number; heldOut?: number }, counts?: { confirmedUsed: number; unsureLeftOut: number }): Promise<CalibrationReport> {
    const provider = this.provider();
    if (!provider) throw new Error('Choose a decision model first. Calibration fits the temperatures of the model that is selected.');
    if (all.length < 8) throw new Error(kind === 'rules'
      ? `The rules label only ${all.length} kinds of element in this model (by signature). At least 8 are needed to fit a temperature. Load a model with more elements that the rules know.`
      : `Only ${all.length} kinds of element are committed in this model (by signature). At least 8 are needed to fit a temperature. Confirm more kinds in the review walk.${counts && counts.unsureLeftOut > 0 ? ` (${counts.unsureLeftOut} unsure change${counts.unsureLeftOut === 1 ? ' was' : 's were'} left out.)` : ''}`);
    const picked = pickTruths(all, o.maxSignatures ?? 120);
    this.calibrating = true;
    this.ctl = new AbortController();
    this.progress = null;
    this.emit();
    try {
      const s = this.settings();
      await classifyInputs(picked.map((t) => t.input), this.runOptions(s, provider, this.ctl.signal, { rules: false, manual: new Map() }));
      const sets = collectSamples(picked, (sig) => this.cache.get(sig));
      const scored = picked.filter((t) => this.cache.get(t.signature)?.raw).length;
      if (scored < 8) throw new Error(`Only ${scored} of ${picked.length} signatures were scored by the model, which is too few to fit. ${this.lastStats?.errors[0] ?? ''}`.trim());
      const rep0 = fitFromSamples(sets, { modelId: this.modelId(), source: this.modelName, minConfidence: this.minConfidence(), signatures: all.length, scored, ...(o.heldOut !== undefined ? { heldOut: o.heldOut } : {}) });
      const rep: CalibrationReport = counts ? { ...rep0, ...counts } : rep0;
      if (!rep.questions.length) throw new Error('No question had enough labelled answers (4 or more) to fit.');
      this.fits.set(this.modelId(), toStoredFit(rep));
      this.lastCalibration = rep;
      this.draft = { ...this.draft, calibration: 'fitted' };
      this.afterSettingsChange();
      return rep;
    } finally {
      this.calibrating = false;
      this.ctl = null;
      this.emit();
    }
  }

  /** Forget the fit of the model in use. */
  forgetFit(): void {
    this.fits.remove(this.modelId());
    this.lastCalibration = null;
    this.afterSettingsChange();
  }

  /** The options that both a normal run and the calibration run pass to the pipeline. */
  private runOptions(s: ClassifySettings, provider: DecisionModel | null, signal: AbortSignal, o: { rules?: boolean; manual?: ReadonlyMap<string, ClassifyResult>; sub?: SubDisciplineStrategy } = {}): Parameters<typeof classifyInputs>[1] {
    const d3 = s.provider === 'd3';
    const imgs = this.imageSettings();
    return {
      schema: this.schema,
      provider,
      minConfidence: this.minConfidence(),
      cache: this.cache,
      manual: o.manual ?? this.store.manual,
      concurrency: s.provider === 'jev' || (d3 && s.d3Backend === 'endpoint') ? s.concurrency : 1,
      maxStateBytes: s.provider === 'jev' ? s.maxStateBytes : d3 ? s.d3MaxStateBytes : DEFAULT_MAX_STATE_BYTES,
      subDiscipline: o.sub ?? SUB_STRATEGIES['top2-when-unsure'],
      temperatures: this.calibration().temperatures,
      signal,
      ...(o.rules === false || s.rulesMode === 'off' ? { rules: false } : {}),
      ...(this.geometrySettings() && this.env.geometry ? { geometry: (input: ClassifyInput) => this.geometryOf(input.id, this.geometrySettings()!) } : {}),
      ...(this.settings().geometryVector && this.env.shape ? { shape: (input: ClassifyInput) => this.shapeOf(input.id) } : {}),
      ...(imgs && this.env.thumbnails ? { images: async (input: ClassifyInput) => this.thumbnailPictures(input.id, imgs) } : {}),
      onProgress: (p: ProgressInfo) => {
        this.progress = p;
        this.emit();
      },
    };
  }

  // ------------------------------------------------------------ pictures

  /** The picture settings in use, or null when this provider sends none. */
  imageSettings(): ThumbSettings | null {
    const s = this.settings();
    if (s.images === 'off' || !sendsImages(s, this.visionNow())) return null;
    return { mode: s.images, style: s.imageStyle, plan: s.imagePlan, size: s.imageSize, margin: s.imageMargin };
  }

  /** The SVG settings in use, or null when this provider puts no geometry into the state. */
  geometrySettings(): GeometrySettings | null {
    const s = this.settings();
    return sendsGeometry(s) ? { context: s.geometryContext, margin: s.imageMargin } : null;
  }

  /** The numeric shape line of one element (geometryVector), or '' when the page has none. Works for every provider. */
  shapeOf(id: string | number): string {
    const idx = typeof id === 'number' ? id : this.model?.byGlobalId.get(id);
    if (idx === undefined || !this.model?.elements[idx]) throw new Error(`No element "${String(id)}" in the model.`);
    return this.env.shape?.(idx) ?? '';
  }

  private readonly geoMemo = new Map<string, GeometrySet>();

  /** The SVG geometry of one element (kept for a short while, like the pictures). */
  geometryOf(id: string | number, s: GeometrySettings): GeometrySet {
    const idx = typeof id === 'number' ? id : this.model?.byGlobalId.get(id);
    if (idx === undefined || !this.model?.elements[idx]) throw new Error(`No element "${String(id)}" in the model.`);
    if (!this.env.geometry) throw new Error('This page cannot build geometry.');
    const key = `${this.modelName}|${idx}|${s.context}|${s.margin}`;
    const hit = this.geoMemo.get(key);
    if (hit) return hit;
    const set = this.env.geometry(idx, s);
    if (this.geoMemo.size >= 60) this.geoMemo.delete(this.geoMemo.keys().next().value as string);
    this.geoMemo.set(key, set);
    return set;
  }

  private readonly thumbMemo = new Map<string, ThumbSet>();

  /** The pictures of one element (a set per element and settings, kept for a short while: a rerun does not draw again). */
  async thumbnails(id: string | number, s: ThumbSettings): Promise<ThumbSet> {
    const idx = typeof id === 'number' ? id : this.model?.byGlobalId.get(id);
    if (idx === undefined || !this.model?.elements[idx]) throw new Error(`No element "${String(id)}" in the model.`);
    if (!this.env.thumbnails) throw new Error('This page cannot draw pictures.');
    const key = `${this.modelName}|${idx}|${s.mode}|${s.style}|${s.plan}|${s.size}|${s.margin}`;
    const hit = this.thumbMemo.get(key);
    if (hit) return hit;
    const set = await this.env.thumbnails(idx, s);
    if (this.thumbMemo.size >= 60) this.thumbMemo.delete(this.thumbMemo.keys().next().value as string);
    this.thumbMemo.set(key, set);
    return set;
  }

  private async thumbnailPictures(gid: string, s: ThumbSettings): Promise<{ images: string[]; note: string }> {
    const set = await this.thumbnails(gid, s);
    return { images: set.thumbs.map((t) => t.dataUrl), note: set.note };
  }

  /** Cache identity: the provider and the model id. */
  modelId(): string {
    return providerId(this.settings(), { vision: this.visionNow() });
  }

  // ------------------------------------------------------------ schema

  private loadStoredSchema(): void {
    try {
      const t = this.env.storage?.getItem(SCHEMA_STORAGE_KEY);
      if (t) {
        const p = parseSchema(t);
        if (p.schema) this.useSchema(p.schema, true);
      }
    } catch {
      /* ignore */
    }
  }

  private useSchema(s: ClassificationSchema, custom: boolean): void {
    this.schema = s;
    this.schemaHashValue = schemaHash(s);
    this.customSchema = custom;
    this.clearWritten();
    this.clearWrittenFacets();
    this.reloadCaches();
    this.reloadStore();
    this.loadFacetSwitches();
  }

  /** Replace the schema with a JSON object or text. Returns the problems (empty when it was accepted). */
  setSchema(json: unknown, persist = true): string[] {
    const p = parseSchema(json);
    if (!p.schema) return p.errors;
    this.useSchema(p.schema, true);
    try {
      if (persist) this.env.storage?.setItem(SCHEMA_STORAGE_KEY, JSON.stringify(p.schema));
    } catch {
      /* ignore */
    }
    this.emit();
    return [];
  }

  useDefaultSchema(): void {
    this.importNotes = [];
    this.useSchema(defaultSchema(), false);
    try {
      this.env.storage?.removeItem(SCHEMA_STORAGE_KEY);
    } catch {
      /* ignore */
    }
    this.emit();
  }

  /** Fetch a schema file from a URL and use it. Returns the problems. */
  async loadSchemaUrl(url: string): Promise<string[]> {
    try {
      const f = this.env.fetchImpl ?? globalThis.fetch.bind(globalThis);
      const r = await f(url, { credentials: 'omit' });
      if (!r.ok) return [`The schema file answered HTTP ${r.status}.`];
      return this.setSchema(await r.text(), false);
    } catch (e) {
      return [`Could not read the schema file: ${e instanceof Error ? e.message : String(e)}`];
    }
  }

  // ------------------------------------------------------------ model, cache

  /** The geometry signatures of the model on screen came in: a stored decision now also notices a change of shape or position. */
  setGeometrySignatures(sig: Float32Array | null): void {
    this.geometrySigs = sig;
    this.review.geometryChanged();
  }

  setModel(model: SceneModel, name: string): void {
    this.model = model;
    this.modelName = name;
    this.geometrySigs = null;
    // decisions that a saved IFC carries (XR_ sets of our save), read before the classifier writes anything into the properties
    this.review.setFileDecisions(readFileDecisions(model, this.schema));
    setEvidenceHost(this.evidenceHost);
    this.written.clear();
    this.writtenFacets.clear();
    this.writtenConcrete.clear();
    this.concreteStore = new Map();
    this.lastConcreteStats = null;
    this.writtenPset = '';
    this.measures.clear();
    this.placementGeo.clear();
    this.probe = null;
    this.lastFacetStats = null;
    this.reloadCaches();
    this.reloadStore();
    this.lastStats = null;
    this.lastEstimate = null;
    this.emit();
  }

  private reloadCaches(): void {
    this.cache = new StorageCache(this.env.storage, cacheKey(this.modelName, this.schemaHashValue, this.modelId()));
    this.facetCache = new StorageFacetCache(this.env.storage, facetCacheKey(this.modelName, facetsHash(this.schema), this.modelId()));
  }

  /** Results and manual overrides belong to a model and a schema. */
  private reloadStore(): void {
    this.store = new ResultStore(this.env.storage, manualKey(this.modelName, this.schemaHashValue));
    this.loadFacetManual();
    this.loadConcreteManual();
    this.loadEpd();
    this.review.reload(); // the committed results of this model and schema come back when the stored log is read
  }

  clearCache(): void {
    this.cache.clear();
    this.facetCache.clear();
    this.emit();
  }

  // ------------------------------------------------------------ evidence and consensus

  /** How an answer is chosen where the file's own data and our sources differ (setting `answerMode`; default `first`). */
  answerMode(): AnswerMode {
    return this.draft.answerMode === 'consensus' ? 'consensus' : 'first';
  }

  /** The author's classification references of an element: the file's own, ours (written by an earlier save of this schema) left out. */
  authorRefsOf(gid: string): RawRefLike[] {
    return authorRefsOf(this.model?.authorRefs?.get(gid), this.schema);
  }

  /** What is known about one element for the evidence: its input, the author's references and the current results. Null when it is not in the model. */
  private factsOf(gid: string): ElementFacts | null {
    const input = this.buildInput(gid);
    if (!input) return null;
    return { input, refs: this.authorRefsOf(gid), result: this.store.get(gid) ?? null, facets: this.facetStore.get(gid) ?? {}, info: this.facetInfo(input) };
  }

  /** Who said what, for the By element card and the conflicts report. Registered with `setEvidenceHost` when a model is set. */
  readonly evidenceHost: EvidenceHost = {
    evidenceOf: (gid: string, q: QuestionId): Evidence[] => {
      const f = this.factsOf(gid);
      return f ? collectEvidence(f, { schema: this.schema }, [q]).get(q) ?? [] : [];
    },
    consensusOf: (gid: string, q: QuestionId): Consensus | null => {
      const f = this.factsOf(gid);
      return f ? consensusFor(f, { schema: this.schema }, q) : null;
    },
  };

  /** The places where the file's own data disagrees with our answers, with the counts the report needs. Computed on demand. */
  conflictRecords(): { records: ConflictRecord[]; elements: number; withRefs: number; unmapped: number } {
    const m = this.model;
    const out = { records: [] as ConflictRecord[], elements: 0, withRefs: 0, unmapped: 0 };
    if (!m) return out;
    for (const e of m.elements) {
      const f = this.factsOf(e.globalId);
      if (!f || (!f.result && Object.keys(f.facets ?? {}).length === 0)) continue;
      out.elements++;
      if (f.refs.length) out.withRefs++;
      out.unmapped += unmappedRefs(f.refs).length;
      out.records.push(...conflictsOf(f, { schema: this.schema }));
    }
    return out;
  }

  /** The discipline results after the author's references and the file's own data have voted (both modes: `author`; `consensus`: the answer). */
  private voteResults(results: readonly ClassifyResult[], inputs: readonly ClassifyInput[]): ClassifyResult[] {
    if (!this.model?.authorRefs?.size) return [...results];
    const byId = new Map(inputs.map((i) => [i.id, i]));
    const mode = this.answerMode();
    return results.map((r) => {
      const refs = this.authorRefsOf(r.id);
      const input = byId.get(r.id);
      return refs.length && input ? applyToResult({ input, refs, result: r }, { schema: this.schema }, mode) ?? r : r;
    });
  }

  /** The facets after the file's own data has voted: the conflict fields in both modes, the consensus answer in `consensus` mode. */
  private voteFacets(results: Map<string, FacetSet>, inputs: readonly ClassifyInput[]): void {
    const byId = new Map(inputs.map((i) => [i.id, i]));
    const mode = this.answerMode();
    for (const [gid, set] of results) {
      const input = byId.get(gid);
      if (!input || !Object.keys(set).length) continue;
      const next = applyToFacets({ input, refs: this.authorRefsOf(gid), result: this.store.get(gid) ?? null, facets: set, info: this.facetInfo(input) }, { schema: this.schema }, mode);
      if (next !== set) results.set(gid, next);
    }
  }

  // ------------------------------------------------------------ inputs

  idsOf(target: Target): number[] {
    const m = this.model;
    if (!m) return [];
    if (target === 'all') return m.elements.map((e) => e.id);
    if (target === 'selection') return this.env.selection?.() ?? [];
    const out: number[] = [];
    for (const t of target) {
      const id = typeof t === 'number' ? t : m.byGlobalId.get(t);
      if (id !== undefined && m.elements[id]) out.push(id);
    }
    return out;
  }

  buildInput(id: number | string): ClassifyInput | null {
    return this.model ? buildInput(this.model, id) : null;
  }

  inputsFor(target: Target): ClassifyInput[] {
    return this.model ? buildInputs(this.model, this.idsOf(target)) : [];
  }

  // ------------------------------------------------------------ provider

  /** The provider for the current settings. It is reused while the settings stay the same (a browser model keeps its engine). */
  provider(): DecisionModel | null {
    // The key leaves out what does not change the provider (the confidence limit, the calibration, the schema): a loaded model is kept.
    const { calibration: _c, temperatures: _t, minConfidence: _m, writePset: _w, schemaUrl: _s, rulesMode: _r, reviewZoom: _z, answerMode: _a, ...providerSettings } = this.settings();
    const key = JSON.stringify(providerSettings);
    if (this.providerMemo?.key !== key) {
      this.providerMemo = {
        key,
        provider: createProvider(this.settings(), {
          apiKey: () => this.keys.get(),
          d3ApiKey: () => this.d3Key.get(),
          hfToken: () => this.hfToken.get(),
          d3Confirm: () => this.d3Confirmed,
          onD3Progress: (p) => {
            this.decisionProgress = p;
            this.env.onDecisionProgress?.(p);
            this.emit();
          },
          ...(this.env.d3LoadOrt ? { d3LoadOrt: this.env.d3LoadOrt } : {}),
          ...(this.env.d3LoadTokenizerLib ? { d3LoadTokenizerLib: this.env.d3LoadTokenizerLib } : {}),
          ...(this.env.d3Source ? { d3Source: this.env.d3Source } : {}),
          ...(this.env.d3Decode ? { d3Decode: this.env.d3Decode } : {}),
          ...(this.env.d3CacheStorage !== undefined ? { d3CacheStorage: this.env.d3CacheStorage } : {}),
          d3Gpu: () => (this.env.d3Gpu ?? this.env.decisionGpu ?? probeGpuF)(),
          ...(this.env.fetchImpl ? { fetchImpl: this.env.fetchImpl } : {}),
          ...(this.env.onWebLlmProgress ? { onWebLlmProgress: (p: { text: string; progress: number }) => this.env.onWebLlmProgress?.(p.text, p.progress) } : {}),
          onDecisionProgress: (p) => {
            this.decisionProgress = p;
            this.env.onDecisionProgress?.(p);
            this.emit();
          },
          ...(this.env.decisionLoad ? { decisionLoad: this.env.decisionLoad } : {}),
          ...(this.env.decisionGpu ? { decisionGpu: this.env.decisionGpu } : {}),
          ...(this.env.webllmLoad ? { webllmLoad: this.env.webllmLoad } : {}),
        }),
      };
    }
    return this.providerMemo.provider;
  }
  private providerMemo: { key: string; provider: DecisionModel | null } | null = null;

  /** Counts of the decision model (pairs, passes) since the provider was created. Null for other providers. */
  decisionStats(): DecisionStats | null {
    const p = this.provider() as Partial<DecisionProvider> | null;
    return p && p.provider === 'decision' && p.stats ? p.stats() : null;
  }

  webllmStats(): WebLlmStats | null {
    const p = this.provider() as { provider?: string; stats?: () => WebLlmStats } | null;
    return p && p.provider === 'webllm' && p.stats ? p.stats() : null;
  }

  /** Look at the GPU once and keep the answer for the drawer. */
  async probeGpu(): Promise<GpuProbe> {
    this.gpu = await (this.env.decisionGpu ?? probeGpu)();
    return this.gpu;
  }

  /** Size of the downloaded models in the Cache API. */
  modelCacheInfo(): Promise<ModelCacheInfo> {
    if (this.draft.provider === 'd3') return this.d3CacheInfo();
    return modelCacheInfo(this.env.cacheStorage === undefined ? undefined : this.env.cacheStorage);
  }

  /** Delete the downloaded models (the Cache API entry of transformers.js) and free the loaded one. */
  async clearModelCache(): Promise<boolean> {
    const p = this.provider() as Partial<DecisionProvider> | null;
    await p?.dispose?.();
    this.lastLoad = null;
    this.decisionProgress = null;
    if (this.draft.provider === 'd3') {
      this.d3Confirmed = false;
      const ok = await clearD3Cache(this.env.d3CacheStorage === undefined ? undefined : this.env.d3CacheStorage as never);
      this.emit();
      return ok;
    }
    const ok = await clearModelCache(this.env.cacheStorage === undefined ? undefined : this.env.cacheStorage);
    this.emit();
    return ok;
  }

  /**
   * Load the decision model, run one tiny choice and report the load time, the device, the data type and the size.
   * For other providers it is the connection test. Never throws.
   */
  async testModel(): Promise<ModelTest> {
    if (this.draft.provider === 'd3' && this.draft.d3Backend === 'browser') return this.testD3();
    if (this.draft.provider !== 'decision') {
      const r = await this.testConnection();
      return { ok: r.ok, message: r.message, ...(r.model ? { model: r.model } : {}) };
    }
    const s = this.settings();
    if (s.provider !== 'decision') return { ok: false, message: 'The decision model is not selected.' };
    const provider = this.provider() as DecisionProvider;
    this.testCtl = new AbortController();
    const signal = this.testCtl.signal;
    this.decisionProgress = null;
    this.emit();
    try {
      let sizeNote = '';
      const modelName = s.decisionMode === 'embed' ? s.embedModel : s.hfModel;
      if (s.decisionMode === 'nli' && !decisionModelInfo(s.hfModel)) {
        const ins: ModelInspection = await inspectModel(s.hfModel, { endpoint: s.hfEndpoint, token: this.hfToken.get(), ...(this.env.fetchImpl ? { fetchImpl: this.env.fetchImpl } : {}), signal });
        if (!ins.ok) return { ok: false, message: ins.message, model: s.hfModel };
        sizeNote = ins.sizesMB ? ` Files: ${Object.entries(ins.sizesMB).map(([k, v]) => `${k} ${v} MB`).join(', ')}.` : '';
      }
      const rep = await provider.load(signal);
      this.lastLoad = rep;
      const t0 = Date.now();
      const a = await provider.decide(
        { class: 'IfcDuctSegment', name: 'Duct 300x200', building_context: true },
        {
          pick: {
            type: 'choice',
            instructions: 'Choose the discipline.',
            criteria: { MEC: 'Mechanical. Heating, ventilation and air conditioning: ducts, fans.', ARC: 'Architectural. Walls, doors, windows, finishes.', PLB: 'Plumbing. Water supply and drainage pipes.' },
          },
        },
        signal,
      );
      const ans = a.answers['pick'];
      const choice = ans && ans.type === 'choice' ? { code: ans.choice, probability: ans.probabilities[ans.choice] ?? ans.confidence, ms: Date.now() - t0 } : undefined;
      const sizeText = rep.sizeMB > 0 ? `, ${rep.sizeMB} MB of files` : '';
      return {
        ok: true,
        model: modelName,
        device: rep.device,
        dtype: rep.dtype,
        loadMs: rep.loadMs,
        sizeMB: rep.sizeMB,
        ...(choice ? { choice } : {}),
        ...(rep.note ? { note: rep.note } : {}),
        message: `Ready: ${modelName} on ${rep.device} (${rep.dtype}) in ${(rep.loadMs / 1000).toFixed(1)} s${sizeText}.${choice ? ` Test question: chose ${choice.code} (${choice.probability.toFixed(2)}) in ${choice.ms} ms.` : ''}${rep.note ? ` ${rep.note}` : ''}${sizeNote}`,
      };
    } catch (e) {
      if (signal.aborted) return { ok: false, message: 'Stopped.' };
      return { ok: false, message: e instanceof Error ? e.message : String(e) };
    } finally {
      this.testCtl = null;
      this.emit();
    }
  }

  // ------------------------------------------------------------ d3 (browser backend)

  private d3Inspection: { key: string; value: Promise<D3Inspection> } | null = null;

  /** Read the manifest of the d3 repository (a few KB) so the drawer can show the size before anything is downloaded. */
  inspectD3(): Promise<D3Inspection> {
    const s = this.settings();
    if (s.provider !== 'd3') return Promise.resolve({ ok: false, message: 'd3 is not selected.', files: {}, totalBytes: 0, torsoBytes: 0, vision: false, graphs: { torso: '', readout: '', vision: null }, mm: { patchSize: 16, mergeSize: 2, posGrid: 48, minPixels: 65_536, maxPixels: 1_638_400, imageTokenId: null }, scope: '' });
    const key = this.d3RepoKey(s);
    if (this.d3Inspection?.key !== key) {
      const value = inspectD3Repo({ repo: s.d3Repo, revision: s.d3Revision, endpoint: s.d3HfEndpoint, token: this.hfToken.get(), ...(this.env.fetchImpl ? { fetchImpl: this.env.fetchImpl } : {}) });
      this.d3Inspection = { key, value };
      void value.then((r) => {
        if (!r.ok && this.d3Inspection?.key === key) this.d3Inspection = null;
        if (r.ok && this.d3Inspection?.key === key && this.d3Vision?.key !== key) {
          this.d3Vision = { key, vision: r.vision };
          // The identity of a decision includes the pictures when they are sent: it changes now.
          if (this.imageSettingsUsed()) this.afterSettingsChange();
          else this.emit();
        }
      });
    }
    return this.d3Inspection.value;
  }

  private d3Vision: { key: string; vision: boolean } | null = null;
  private d3RepoKey(s: ClassifySettings): string {
    return s.provider === 'd3' ? `${s.d3Repo}|${s.d3Revision}|${s.d3HfEndpoint}` : '';
  }
  /** Does the d3 export in use (browser backend) read pictures? Known after its manifest was read. */
  visionNow(): boolean {
    const s = this.settings();
    return s.provider === 'd3' && s.d3Backend === 'browser' && this.d3Vision?.key === this.d3RepoKey(s) && this.d3Vision.vision;
  }
  private imageSettingsUsed(): boolean {
    return this.settings().images !== 'off';
  }

  d3CacheInfo(): Promise<D3CacheInfo> {
    return d3CacheInfo(this.env.d3CacheStorage === undefined ? undefined : this.env.d3CacheStorage as never);
  }

  /** The person confirmed the download (the drawer asks first and shows the size). */
  confirmD3Download(): void {
    this.d3Confirmed = true;
    this.emit();
  }

  /** Load the d3 browser model, run one tiny choice, report the load time, the device and the answer. Never throws. */
  private async testD3(): Promise<ModelTest> {
    const s = this.settings();
    if (s.provider !== 'd3') return { ok: false, message: 'd3 is not selected.' };
    const provider = this.provider() as D3BrowserProvider;
    this.testCtl = new AbortController();
    const signal = this.testCtl.signal;
    this.decisionProgress = null;
    this.emit();
    try {
      const ins = await this.inspectD3();
      if (!ins.ok) return { ok: false, message: ins.message, model: s.d3Repo };
      const rep = await provider.load(signal);
      const t0 = Date.now();
      const a = await provider.decide(
        { class: 'IfcDuctSegment', name: 'Duct 300x200', building_context: true },
        { pick: { type: 'choice', instructions: 'Choose the discipline.', criteria: { MEC: 'Mechanical. Heating, ventilation and air conditioning: ducts, fans.', ARC: 'Architectural. Walls, doors, windows, finishes.', PLB: 'Plumbing. Water supply and drainage pipes.' } } },
        signal,
      );
      const ans = a.answers['pick'];
      const choice = ans && ans.type === 'choice' ? { code: ans.choice, probability: ans.probabilities[ans.choice] ?? ans.confidence, ms: Date.now() - t0 } : undefined;
      this.lastLoad = { device: rep.device, dtype: 'fp16', note: rep.note, loadMs: rep.loadMs, sizeMB: Math.round(rep.totalBytes / 1e5) / 10, labels: [] };
      return {
        ok: true, model: s.d3Repo, device: rep.device, dtype: 'fp16', loadMs: rep.loadMs, sizeMB: Math.round(rep.totalBytes / 1e5) / 10, ...(choice ? { choice } : {}), ...(rep.note ? { note: rep.note } : {}),
        message: `Ready: ${s.d3Repo} on ${rep.device} in ${(rep.loadMs / 1000).toFixed(1)} s.${choice ? ` Test question: chose ${choice.code} (${choice.probability.toFixed(2)}) in ${choice.ms} ms.` : ''}${rep.note ? ` ${rep.note}` : ''}`,
      };
    } catch (e) {
      if (signal.aborted) return { ok: false, message: 'Stopped.' };
      return { ok: false, message: e instanceof Error ? e.message : String(e) };
    } finally {
      this.testCtl = null;
      this.emit();
    }
  }

  /** Text for the drawer: where the decision model runs, and what that costs. */
  runtimeNote(): string {
    return runtimeText(this.lastLoad, this.gpu);
  }

  async testConnection(): Promise<ConnectionTest> {
    const ctl = new AbortController();
    const t = setTimeout(() => ctl.abort(), (this.draft.provider === 'jev' ? this.draft.timeoutMs : 60_000) + 1000);
    try {
      return await testConnection(this.provider(), ctl.signal);
    } finally {
      clearTimeout(t);
    }
  }

  // ------------------------------------------------------------ estimate

  estimate(target: Target, o: RunOptions = {}): CallEstimate {
    const e = estimateCalls(this.inputsFor(target), { schema: this.schema, cache: this.cache, manual: this.store.manual, ...(o.rules === false || this.settings().rulesMode === 'off' ? { rules: false } : {}) });
    this.lastEstimate = e;
    return e;
  }

  /** The exact requests the viewer would send for an element: the first (discipline, building_element, masterformat) and an example of the second. */
  questions(input: ClassifyInput, discipline?: string): { model: string; stateBytes: number; main: JevRequest; sub: JevRequest | null; subFor: string } {
    const model = this.draft.provider === 'jev' ? this.draft.model : this.draft.provider === 'd3' ? this.draft.d3Model : JEV_DEFAULT_MODEL;
    const maxBytes = this.draft.provider === 'jev' ? this.draft.maxStateBytes : this.draft.provider === 'd3' ? this.draft.d3MaxStateBytes : DEFAULT_MAX_STATE_BYTES;
    const state = buildState(input, maxBytes);
    const guess = classByRules(input);
    const resolved = guess ? resolveRule(guess, this.schema, true) : null;
    const subFor = discipline ?? resolved?.discipline ?? this.schema.disciplines[0]!.code;
    const sq = subQuestions(this.schema, [subFor]);
    return { model, stateBytes: new TextEncoder().encode(JSON.stringify(state)).length, main: buildRequest(model, state, mainQuestions(this.schema)), sub: sq ? buildRequest(model, state, sq) : null, subFor };
  }

  // ------------------------------------------------------------ run

  async classify(target: Target, o: RunOptions = {}): Promise<ClassifyResult[]> {
    this.runScope = target === 'all' || target === 'selection' ? { kind: target } : { kind: 'list' };
    return this.classifyInputs(this.inputsFor(target), o);
  }

  /** What the last `classify` call was asked to do (for the activity ledger). Direct `classifyInputs` calls are a list. */
  private runScope: { kind: 'all' | 'selection' | 'list' } | null = null;
  private readonly runListeners = new Set<(r: RunNotice) => void>();
  /** Tell the activity ledger about runs: a classification run (with its results) or a facet run (with its counts). */
  onRun(cb: (r: RunNotice) => void): () => void {
    this.runListeners.add(cb);
    return () => this.runListeners.delete(cb);
  }
  private noteRun(r: RunNotice): void {
    for (const l of this.runListeners) {
      try { l(r); } catch { /* the ledger never breaks a run */ }
    }
  }

  async classifyInputs(inputs: readonly ClassifyInput[], o: RunOptions = {}): Promise<ClassifyResult[]> {
    if (this.running) throw new Error('A classification is already running. Stop it first.');
    this.running = true;
    this.ctl = new AbortController();
    this.progress = null;
    this.emit();
    try {
      // A browser export that reads pictures is known only after its manifest was read: do it first, so the identity of the decisions is right.
      const s0 = this.settings();
      if (s0.provider === 'd3' && s0.d3Backend === 'browser' && s0.images !== 'off') await this.inspectD3().catch(() => undefined);
      const s = this.settings();
      const sub = typeof o.subDiscipline === 'function' ? o.subDiscipline : SUB_STRATEGIES[o.subDiscipline ?? 'top2-when-unsure'];
      const run = await classifyInputs(inputs, this.runOptions(s, this.provider(), this.ctl.signal, { sub, ...(o.rules === false ? { rules: false } : {}) }));
      run.results = this.voteResults(run.results, inputs);
      this.store.merge(run.results);
      this.lastStats = run.stats;
      this.noteRun({ kind: 'classify', scope: this.runScope?.kind ?? 'list', inputs: inputs.length, results: run.results, stats: run.stats, settings: s, rules: o.rules !== false });
      this.runScope = null;
      if (s.writePset) this.writeToModel(run.results.map((r) => this.store.get(r.id) ?? r)); // a committed result is not overwritten
      // The facets come after the discipline: Trade and Phase read it. A failure here never fails the run.
      if (this.anyFacetOn() && !this.ctl?.signal.aborted) {
        try {
          const f = await this.runFacets(inputs, this.ctl!.signal);
          if (f) {
            run.stats.calls += f.stats.calls;
            run.stats.signatures += f.stats.signatures;
            for (const e of f.stats.errors) if (run.stats.errors.length < 20 && !run.stats.errors.includes(e)) run.stats.errors.push(e);
            for (const [m, n] of Object.entries(f.stats.models)) run.stats.models[m] = (run.stats.models[m] ?? 0) + n;
            run.stats.usage.input_tokens += f.stats.usage.input_tokens;
            run.stats.usage.output_tokens += f.stats.usage.output_tokens;
          }
        } catch (e) {
          run.stats.errors.push(`Facets: ${e instanceof Error ? e.message : String(e)}`);
        }
      }
      return run.results;
    } finally {
      this.running = false;
      this.ctl = null;
      this.emit();
    }
  }

  abort(): void {
    this.ctl?.abort();
    this.testCtl?.abort();
  }

  // ------------------------------------------------------------ results

  results(): ClassifyResult[] {
    return this.store.all();
  }

  stats(): ClassifyStats {
    const bySource = { rules: 0, cache: 0, model: 0, manual: 0, confirmed: 0, corrected: 0 };
    let nr = 0;
    for (const r of this.store.all()) {
      bySource[r.source]++;
      if (r.needsReview) nr++;
    }
    return { ...(this.lastStats ?? emptyStats()), total: this.store.size, bySource, needsReview: nr };
  }

  /** Set the discipline, sub-discipline or division of one element by hand. Source `manual`; it wins over everything and is kept. */
  override(id: string | number, partial: ManualPartial): ClassifyResult {
    const m = this.model;
    const gid = typeof id === 'number' ? m?.elements[id]?.globalId : id;
    if (!gid) throw new Error(`No element "${String(id)}" in the model.`);
    const r = makeManual(this.schema, gid, partial, this.store.get(gid));
    this.store.setManual(r);
    if (this.draft.writePset) this.writeToModel([r]);
    this.emit();
    return r;
  }

  /**
   * Take results into the store without a run (the revision walk carries a base model's results over to the revised model). A manual
   * or committed result is never replaced, like after a run. Returns how many were offered.
   */
  adoptResults(results: readonly ClassifyResult[]): number {
    if (results.length === 0) return 0;
    this.store.merge(results);
    if (this.draft.writePset) this.writeToModel(results.map((r) => this.store.get(r.id) ?? r));
    this.emit();
    return results.length;
  }

  /**
   * Take facet and concrete results into the stores without a run (the activity ledger's re-apply). A human decision stays on top, like after
   * a run. Written to the model when `writePset` is on.
   */
  adoptFacetResults(facets: ReadonlyMap<string, FacetSet>, concrete: ReadonlyMap<string, ConcreteSet>): void {
    for (const [gid, set] of facets) { if (Object.keys(set).length) this.facetStore.set(gid, set); else this.facetStore.delete(gid); }
    for (const [gid, set] of concrete) this.concreteStore.set(gid, set);
    if (this.draft.writePset) { if (facets.size) this.writeFacetsToModel([...facets.keys()]); if (concrete.size) this.writeConcreteToModel([...concrete.keys()]); }
    this.overlayHuman(this.review.facetEffective());
    this.emit();
  }

  /** Remove a manual override. The element has no result until it is classified again. */
  removeOverride(id: string): void {
    this.store.removeManual(id);
    this.clearWritten([id]);
    this.emit();
  }

  clear(): void {
    this.clearWritten();
    this.clearWrittenFacets();
    this.facetStore = new Map(this.facetManual);
    if (this.draft.writePset) this.writeFacetsToModel([...this.facetStore.keys()]);
    this.lastFacetStats = null;
    this.clearWrittenConcrete();
    this.concreteStore = new Map();
    this.lastConcreteStats = null;
    this.store.clear(false);
    this.lastStats = null;
    this.progress = null;
    this.emit();
  }

  /** Needs-review elements, as element indexes. */
  needsReviewIds(): number[] {
    const m = this.model;
    if (!m) return [];
    return this.store.all().filter((r) => r.needsReview).map((r) => m.byGlobalId.get(r.id)).filter((x): x is number => x !== undefined);
  }

  export(kind: 'json' | 'csv' | 'throughline'): string {
    const all = this.store.all();
    if (kind === 'throughline') return exportThroughlineJson(all, this.schema, this.modelName);
    const fs = this.facetStore.size ? this.facetStore : undefined;
    const cs = this.concreteStore.size ? this.concreteStore : undefined;
    return kind === 'csv' ? exportCsv(all, fs, this.facetIds(), cs) : exportJson(all, this.schema, this.stats(), this.modelName, fs, cs, this.epd.hasData() ? JSON.parse(this.epd.exportJson()) : undefined);
  }

  /**
   * Use a Throughline `Discipline` code list (JSON of CodeValue entries) as the schema. Returns the problems (empty: accepted).
   * Warnings that did not stop the import are in `importNotes`.
   */
  importThroughline(json: unknown, o: ImportOptions = {}): string[] {
    const r = importDisciplineList(json, o);
    this.importNotes = r.warnings;
    if (!r.schema) return r.errors;
    return this.setSchema(r.schema);
  }

  // ------------------------------------------------------------ facets

  /** The classification manifest of the model on screen (see classify/manifest.ts). The reviewer names and the per-element list are opt-in. */
  manifest(o: { perElement?: boolean; reviewerNames?: boolean; now?: Date } = {}): ClassificationManifest {
    const m = this.model;
    const facetResults: Array<{ globalId: string; result: FacetLike }> = [];
    for (const [globalId, set] of this.facetStore) for (const r of Object.values(set)) if (r) facetResults.push({ globalId, result: r });
    for (const [globalId, set] of this.concreteStore) for (const r of Object.values(set)) if (r) facetResults.push({ globalId, result: r });
    return buildManifest({
      ...(o.now ? { now: o.now } : {}),
      modelName: this.modelName,
      reviewFingerprint: this.review.fingerprint(),
      schema: { id: this.schema.schema, title: this.schema.title, ...(this.schema.version ? { version: this.schema.version } : {}), ...(this.schema.edition ? { edition: this.schema.edition } : {}) },
      settings: this.settings(),
      minConfidence: this.minConfidence(),
      facetsOn: this.facetIds(),
      concreteOn: this.concreteOn,
      results: this.store.all(),
      facetResults,
      commits: this.review.log?.commits ?? [],
      activity: this.review.activity,
      elementInfo: (g) => { const e = m?.elements[m.byGlobalId.get(g) ?? -1]; return e ? { ifcClass: e.ifcClass, name: e.name ?? '' } : undefined; },
      perElement: o.perElement === true,
      reviewerNames: o.reviewerNames === true,
    });
  }

  /** The code list of a facet or concrete set for the review walk, or null when it has none (the measured concrete sets). */
  facetCodesOf(ref: { id: string; family: 'facet' | 'concrete' }): ReadonlyArray<{ code: string; label: string }> | null {
    if (ref.family === 'facet') return isFacetId(ref.id) ? this.facetDefs()[ref.id].codes : null;
    if (ref.id === 'ConcreteElement') return ROLE_CODES;
    if (ref.id === 'ConcreteMethod') return METHOD_CODES;
    if (ref.id === 'ConcreteReinforcement') return REINFORCEMENT_CODES;
    return null;
  }

  reviewZoom(): ReviewZoom {
    return this.draft.reviewZoom;
  }

  /** The review zoom of the walk is a view setting: it changes the draft and nothing is classified again. */
  setReviewZoom(z: ReviewZoom): void {
    if (this.draft.reviewZoom === z) return;
    this.draft = { ...this.draft, reviewZoom: z };
    this.emit();
  }

  /**
   * Put the facet values that a person decided in the review walk (the log's facet changes) into the facet and concrete results: source
   * `human`, no review (unsure: review stays), confidence 1 (unsure 0.75). A decision that the log no longer holds (a revert) puts the result
   * back that was there before. Called when the log changes and after every facet run, which rebuilds the results.
   */
  private overlayHuman(eff: ReadonlyMap<string, EffectiveFacet>): void {
    const touchedF: string[] = [];
    const touchedC: string[] = [];
    const setIn = (family: 'facet' | 'concrete', gid: string, facet: string, r: FacetResult | ConcreteFacetResult): void => {
      if (family === 'facet') {
        this.facetStore.set(gid, { ...(this.facetStore.get(gid) ?? {}), [facet]: r as FacetResult });
        touchedF.push(gid);
      } else {
        this.concreteStore.set(gid, { ...(this.concreteStore.get(gid) ?? {}), [facet]: r as ConcreteFacetResult });
        touchedC.push(gid);
      }
    };
    const get = (family: 'facet' | 'concrete', gid: string, facet: string): FacetResult | ConcreteFacetResult | undefined => (family === 'facet' ? this.facetStore.get(gid)?.[facet as FacetId] : this.concreteStore.get(gid)?.[facet as ConcreteFacetId]);
    for (const [key, prior] of [...this.humanPrior]) {
      if (eff.has(key)) continue;
      this.humanPrior.delete(key);
      const [gid, facet] = key.split('|') as [string, string];
      const family = isFacetId(facet) ? 'facet' : 'concrete';
      if (get(family, gid, facet)?.source === 'human') setIn(family, gid, facet, prior);
    }
    const m = this.model;
    for (const [key, e] of eff) {
      const { globalId: gid, facet } = e.change;
      const family: 'facet' | 'concrete' = isFacetId(facet) ? 'facet' : 'concrete';
      const cur = get(family, gid, facet);
      if (!cur || cur.source === 'manual') continue; // a choice made by hand later wins over a review decision
      const unsure = e.change.unsure === true;
      const a = e.change.after;
      if (cur.source === 'human' && cur.code === a.code && cur.confidence === a.confidence && cur.needsReview === unsure) continue;
      if (cur.source !== 'human') this.humanPrior.set(key, cur);
      let base: FacetResult | ConcreteFacetResult = cur;
      if (cur.code !== a.code) {
        try {
          if (family === 'facet') base = makeManualFacet(this.facetDefs(), facet as FacetId, { code: a.code }, cur as FacetResult, m?.elements[m.byGlobalId.get(gid) ?? -1]?.ifcClass);
          else base = makeManualConcrete(facet as 'ConcreteElement' | 'ConcreteMethod' | 'ConcreteReinforcement', a.code, cur as ConcreteFacetResult);
        } catch { continue; } // a code that the list does not have any more
        base = { ...base, ...(cur.probabilities ? { probabilities: cur.probabilities } : {}) };
      }
      const { model: _model, ...rest } = base;
      setIn(family, gid, facet, { ...rest, confidence: a.confidence, source: 'human', needsReview: unsure, rationale: `${e.change.action === 'correct' ? 'corrected' : 'confirmed'} in the review walk${unsure ? ' (unsure)' : ''}` } as FacetResult);
    }
    if (touchedF.length && this.draft.writePset) this.writeFacetsToModel([...new Set(touchedF)]);
    if (touchedC.length && this.draft.writePset) this.writeConcreteToModel([...new Set(touchedC)]);
  }

  /** The facet definitions of the schema in use (code lists, thresholds). */
  facetDefs(): FacetDefs {
    return facetDefs(this.schema);
  }

  /** The facets that are on, in order. */
  facetIds(): FacetId[] {
    return FACET_IDS.filter((f) => this.facetOn[f]);
  }

  anyFacetOn(): boolean {
    return FACET_IDS.some((f) => this.facetOn[f]);
  }

  private loadFacetSwitches(): void {
    const defs = this.facetDefs();
    for (const f of FACET_IDS) this.facetOn[f] = defs[f].enabled;
    try {
      const st = this.env.storage;
      if (st) for (const f of FACET_IDS) { const v = readStored(facetSwitchPath(f), st); if (typeof v === 'boolean') this.facetOn[f] = v; }
    } catch {
      /* a broken entry keeps the schema's switches */
    }
  }

  /** Switch a facet on or off (a per-viewer convenience, kept in this browser). Off: its results and properties are removed; nothing is written for it. */
  setFacetEnabled(f: FacetId, on: boolean): void {
    if (this.facetOn[f] === on) return;
    this.facetOn[f] = on;
    try {
      const defs = this.facetDefs();
      const st = this.env.storage;
      if (st) for (const x of FACET_IDS) { if (this.facetOn[x] !== defs[x].enabled) writeStored(facetSwitchPath(x), this.facetOn[x], st); else removeStored(facetSwitchPath(x), st); }
    } catch {
      /* ignore */
    }
    if (!on) {
      for (const [id, set] of this.facetStore) {
        if (!set[f]) continue;
        const { [f]: _gone, ...rest } = set;
        if (Object.keys(rest).length) this.facetStore.set(id, rest);
        else this.facetStore.delete(id);
      }
      this.clearWrittenFacets();
      if (this.draft.writePset) this.writeFacetsToModel([...this.facetStore.keys()]);
    }
    this.emit();
  }

  private loadFacetManual(): void {
    this.facetManual = new Map();
    try {
      const t = this.env.storage?.getItem(`${FACET_MANUAL_PREFIX}${this.modelName}|${facetsHash(this.schema)}`);
      if (t) for (const [id, set] of JSON.parse(t) as Array<[string, FacetSet]>) if (id && set && typeof set === 'object') this.facetManual.set(id, set);
    } catch {
      /* a broken entry is no overrides */
    }
    this.facetStore = new Map(this.facetManual);
  }

  private persistFacetManual(): void {
    try {
      this.env.storage?.setItem(`${FACET_MANUAL_PREFIX}${this.modelName}|${facetsHash(this.schema)}`, JSON.stringify([...this.facetManual]));
    } catch {
      /* ignore */
    }
  }

  /** The facet values of the model on screen, by GlobalId. */
  facetResults(): ReadonlyMap<string, FacetSet> {
    return this.facetStore;
  }

  /** The facet values of one element. */
  facetsOf(id: number | string): FacetSet {
    const gid = typeof id === 'number' ? this.model?.elements[id]?.globalId : id;
    return (gid && this.facetStore.get(gid)) || {};
  }

  /** Ground level of the model in viewer coordinates: the lowest storey at or above -0.05 m (else 0). Elements whose top is at or below it are below ground. */
  private groundLevel(): number {
    const el = (this.model?.storeys ?? []).map((s) => s.elevation).filter((x) => x >= -0.05);
    // storey elevations are in the model's own frame; the element boxes are in the viewer frame, shifted by the origin shift (IFC Z is its third number)
    return (el.length ? Math.min(...el) : 0) - (this.model?.originShift?.[2] ?? 0);
  }

  private placementProbe(): PlacementProbe | null {
    const g = this.env.facetGeometry;
    const m = this.model;
    if (!g?.raycast || !m) return null;
    if (this.probe) return this.probe;
    const hostOf = new Map<number, number>();
    const hostedBy = new Map<number, number[]>();
    for (const [filler, host] of m.relations.hosts) {
      hostOf.set(filler, host);
      (hostedBy.get(host) ?? hostedBy.set(host, []).get(host)!).push(filler);
    }
    this.probe = createPlacementProbe({
      elements: m.elements.map((e) => ({ id: e.id, ifcClass: e.ifcClass, bounds: e.bounds as Box6, storey: e.storey, ...(typeof e.props?.['Attr.PredefinedType'] === 'string' ? { predefinedType: e.props['Attr.PredefinedType'] } : {}) })),
      castHits: g.raycast,
      hostOf: (id) => hostOf.get(id),
      hostedBy: (id) => hostedBy.get(id) ?? [],
      normalOf: (id) => {
        const me = this.measures.get(id);
        return me && me.shape === 'planar' && me.class === 'VERTICAL' ? [me.axis[0], -me.axis[1]] : null;
      },
    });
    return this.probe;
  }

  /** Measure the geometry of the given elements once per model (orientation; the envelope test of Placement), in slices so the page stays responsive. */
  private async prepareFacetGeometry(ids: readonly number[], signal: AbortSignal): Promise<void> {
    const g = this.env.facetGeometry;
    const m = this.model;
    if (!g || !m) return;
    const yieldNow = (): Promise<void> => new Promise<void>((r) => setTimeout(r, 0));
    let t0 = Date.now();
    for (const id of ids) {
      if (signal.aborted) return;
      if (this.measures.has(id)) continue;
      const e = m.elements[id];
      if (!e) continue;
      const mesh = g.mesh(id);
      try {
        this.measures.set(id, mesh ? measureOrientation(mesh, { hasTop: hasTop(e.ifcClass) }) : null);
      } finally {
        mesh?.dispose?.();
      }
      if (Date.now() - t0 > 12) {
        await yieldNow();
        t0 = Date.now();
      }
    }
    if (!this.facetOn.Placement) return;
    const probe = this.placementProbe();
    if (!probe) return;
    const todo = ids.filter((id) => !this.placementGeo.has(id));
    const got = await probe.probeAll(todo, { signal, yieldFn: yieldNow });
    for (const [id, r] of got) this.placementGeo.set(id, r);
  }

  private facetInfo(input: ClassifyInput): FacetElementInfo {
    const m = this.model;
    const idx = m?.byGlobalId.get(input.id);
    const e = idx === undefined ? undefined : m?.elements[idx];
    const info: FacetElementInfo = {};
    if (idx === undefined || !e) return info;
    if (this.measures.has(idx)) info.measure = this.measures.get(idx) ?? null;
    const pg = this.placementGeo.get(idx);
    if (pg) info.placementGeo = pg;
    const storey = e.storey === null ? undefined : m!.storeys.find((x) => x.id === e.storey);
    const basement = storey ? /basement|keller|untergeschoss|sub-?level|\bUG\b|\bKG\b/i.test(storey.name) : false;
    if (m && (m.storeys.length || basement)) info.belowGround = basement || e.bounds[4] <= this.groundLevel() + 0.05;
    const d = this.store.get(input.id)?.discipline.code;
    if (d) info.discipline = d;
    if (this.settings().geometryVector && this.env.shape) info.shape = () => this.env.shape?.(idx) ?? '';
    return info;
  }

  private facetOptions(inputs: readonly ClassifyInput[], signal?: AbortSignal): Parameters<typeof classifyFacets>[1] {
    const s = this.settings();
    const d3 = s.provider === 'd3';
    return {
      schema: this.schema,
      enabled: this.facetOn,
      provider: s.provider === 'off' ? null : this.provider(),
      info: (i) => this.facetInfo(i),
      cache: this.facetCache,
      manual: this.facetManual,
      temperatures: this.calibration().temperatures,
      concurrency: s.provider === 'jev' || (d3 && s.d3Backend === 'endpoint') ? s.concurrency : 1,
      maxStateBytes: s.provider === 'jev' ? s.maxStateBytes : d3 ? s.d3MaxStateBytes : DEFAULT_MAX_STATE_BYTES,
      ...(signal ? { signal } : {}),
    };
  }

  /** Run the facets for some elements now (Classify runs this after the discipline). Results are merged into the store and written when writePset is on. */
  async runFacets(inputs: readonly ClassifyInput[], signal: AbortSignal = new AbortController().signal): Promise<FacetRun | null> {
    const m = this.model;
    if (!m || (!this.anyFacetOn() && !this.concreteOn) || inputs.length === 0) return null;
    this.facetsRunning = true;
    this.emit();
    try {
      const ids = inputs.map((i) => m.byGlobalId.get(i.id)).filter((x): x is number => x !== undefined);
      await this.prepareFacetGeometry(ids, signal);
      const run = this.anyFacetOn() ? await classifyFacets(inputs, { ...this.facetOptions(inputs, signal), onProgress: () => this.emit() }) : null;
      if (run) {
        this.voteFacets(run.results, inputs);
        for (const [gid, set] of run.results) {
          if (Object.keys(set).length) this.facetStore.set(gid, set);
          else this.facetStore.delete(gid);
        }
        this.lastFacetStats = run.stats;
        if (this.draft.writePset) this.writeFacetsToModel([...run.results.keys()]);
        this.overlayHuman(this.review.facetEffective()); // the run rebuilt these results: what a person decided stays
      }
      if (this.concreteOn && !signal.aborted) {
        try {
          const c = await this.runConcrete(signal);
          // the requests of the concrete questions count with the facets' (one total for the run)
          if (run && c) {
            run.stats.calls += c.stats.calls;
            run.stats.signatures += c.stats.signatures;
            for (const e of c.stats.errors) if (run.stats.errors.length < 20 && !run.stats.errors.includes(e)) run.stats.errors.push(e);
            for (const [m, n] of Object.entries(c.stats.models)) run.stats.models[m] = (run.stats.models[m] ?? 0) + n;
            run.stats.usage.input_tokens += c.stats.usage.input_tokens;
            run.stats.usage.output_tokens += c.stats.usage.output_tokens;
          }
        } catch (e) { run?.stats.errors.push(`Concrete: ${e instanceof Error ? e.message : String(e)}`); }
      }
      if (run) this.noteRun({ kind: 'facets', scope: 'list', inputs: inputs.length, facetResults: run.results, concreteResults: new Map(this.concreteStore), stats: run.stats, settings: this.settings(), rules: true });
      return run;
    } finally {
      this.facetsRunning = false;
      this.emit();
    }
  }

  /** Run only the facets, for a target (the discipline results are used when they exist). */
  async classifyFacets(target: Target): Promise<FacetRun | null> {
    if (this.running) throw new Error('A classification is already running. Stop it first.');
    this.running = true;
    this.ctl = new AbortController();
    this.emit();
    try {
      return await this.runFacets(this.inputsFor(target), this.ctl.signal);
    } finally {
      this.running = false;
      this.ctl = null;
      this.emit();
    }
  }

  /** How many model requests the facets would need for a target now (rules and the cache applied). */
  async estimateFacets(target: Target): Promise<{ calls: number; signatures: number }> {
    const inputs = this.inputsFor(target);
    const { signal: _s, ...o } = this.facetOptions(inputs);
    return estimateFacetCalls(inputs, o);
  }

  /** Set one facet of one element by hand. Source `manual`; it wins over everything and is kept per model. Later facets are worked out again from it. */
  overrideFacet(id: string | number, facet: FacetId, partial: ManualFacetPartial): FacetResult {
    const m = this.model;
    const gid = typeof id === 'number' ? m?.elements[id]?.globalId : id;
    const idx = gid ? m?.byGlobalId.get(gid) : undefined;
    if (!gid || idx === undefined) throw new Error(`No element "${String(id)}" in the model.`);
    const r = makeManualFacet(this.facetDefs(), facet, partial, this.facetManual.get(gid)?.[facet] ?? this.facetStore.get(gid)?.[facet], m!.elements[idx]!.ifcClass);
    this.facetManual.set(gid, { ...(this.facetManual.get(gid) ?? {}), [facet]: r });
    this.facetStore.set(gid, { ...(this.facetStore.get(gid) ?? {}), [facet]: r });
    this.persistFacetManual();
    if (this.draft.writePset) this.writeFacetsToModel([gid]);
    this.emit();
    return r;
  }

  /** Drop a manual facet choice; the element's facets are worked out again. */
  async removeFacetOverride(id: string | number, facet: FacetId): Promise<void> {
    const m = this.model;
    const gid = typeof id === 'number' ? m?.elements[id]?.globalId : id;
    if (!gid) return;
    const cur = this.facetManual.get(gid);
    if (cur?.[facet]) {
      const { [facet]: _gone, ...rest } = cur;
      if (Object.keys(rest).length) this.facetManual.set(gid, rest);
      else this.facetManual.delete(gid);
      this.persistFacetManual();
    }
    const set = this.facetStore.get(gid);
    if (set?.[facet]?.source === 'manual') {
      const { [facet]: _g, ...rest } = set;
      if (Object.keys(rest).length) this.facetStore.set(gid, rest);
      else this.facetStore.delete(gid);
    }
    const input = this.buildInput(gid);
    if (input) await this.runFacets([input]);
    else this.emit();
  }

  // ------------------------------------------------------------ concrete (XR_Concrete* sets)

  /** The concrete sets of one element (empty for an element outside the concrete family). */
  concreteOf(id: number | string): ConcreteSet {
    const gid = typeof id === 'number' ? this.model?.elements[id]?.globalId : id;
    return (gid && this.concreteStore.get(gid)) || {};
  }

  concreteResults(): ReadonlyMap<string, ConcreteSet> {
    return this.concreteStore;
  }

  setConcreteEnabled(on: boolean): void {
    if (this.concreteOn === on) return;
    this.concreteOn = on;
    if (this.env.storage) writeStored(CONCRETE_SWITCH_PATH, on, this.env.storage);
    if (!on) { this.concreteStore = new Map(); this.clearWrittenConcrete(); }
    this.emit();
  }

  /** Use another cover table (the project's own); problems are returned. */
  setCoverTable(v: unknown): string[] {
    const errors: string[] = [];
    this.concreteCover = parseCoverTable(v, errors);
    return errors;
  }

  private loadConcreteManual(): void {
    this.concreteManual = new Map();
    try {
      const t = this.env.storage?.getItem(`${CONCRETE_MANUAL_PREFIX}${this.modelName}`);
      if (t) for (const [id, set] of JSON.parse(t) as Array<[string, ConcreteSet]>) if (id && set && typeof set === 'object') this.concreteManual.set(id, set);
      const on = this.env.storage ? readStored(CONCRETE_SWITCH_PATH, this.env.storage) : undefined;
      if (on !== undefined) this.concreteOn = on !== false;
    } catch { /* a broken entry is an empty store */ }
  }

  private persistConcreteManual(): void {
    try { this.env.storage?.setItem(`${CONCRETE_MANUAL_PREFIX}${this.modelName}`, JSON.stringify([...this.concreteManual])); } catch { /* quota or private mode */ }
  }

  /** The elements of the model that may be concrete, as decision inputs, with what the viewer lends (geometry, storey, level, facets). */
  private concreteItems(): ConcreteItem[] {
    const m = this.model;
    if (!m) return [];
    const g = this.env.facetGeometry;
    const order = [...m.storeys].sort((a, b) => a.elevation - b.elevation);
    const storeyIndex = new Map<number, number>(order.map((s, i) => [s.id, i]));
    const tendons = m.elements.filter((e) => /^IfcTendon/.test(e.ifcClass));
    const ids: number[] = [];
    for (const e of m.elements) if (mayBeConcrete(e.ifcClass)) ids.push(e.id);
    const out: ConcreteItem[] = [];
    for (const input of this.inputsFor(ids)) {
      const idx = m.byGlobalId.get(input.id);
      const e = idx === undefined ? undefined : m.elements[idx];
      if (idx === undefined || !e) continue;
      const fs = this.facetStore.get(input.id);
      const info = this.facetInfo(input);
      const item: ConcreteItem = { input, storey: e.storey === null ? null : storeyIndex.get(e.storey) ?? null };
      if (g) item.mesh = () => g.mesh(idx);
      if (info.belowGround !== undefined) item.belowGround = info.belowGround;
      const pl = fs?.Placement?.code;
      if (pl) item.placement = pl;
      const mat = fs?.Material?.code;
      if (mat) item.material = mat;
      const or = this.measures.get(idx)?.class;
      if (or) item.orientation = or;
      if (info.shape) item.shape = info.shape;
      if (tendons.some((t) => t.bounds[0] <= e.bounds[3] && t.bounds[3] >= e.bounds[0] && t.bounds[1] <= e.bounds[4] && t.bounds[4] >= e.bounds[1] && t.bounds[2] <= e.bounds[5] && t.bounds[5] >= e.bounds[2])) item.tendonNearby = true;
      out.push(item);
    }
    return out;
  }

  /**
   * The concrete sets of the whole model (marks and pour groups need every concrete element, so a run is never partial). Results are
   * merged into the store and written when writePset is on.
   */
  async runConcrete(signal: AbortSignal = new AbortController().signal): Promise<ConcreteRun | null> {
    const m = this.model;
    if (!m || !this.concreteOn) return null;
    const s = this.settings();
    const d3 = s.provider === 'd3';
    const yieldNow = (): Promise<void> => new Promise<void>((r) => setTimeout(r, 0));
    const run = await classifyConcrete(this.concreteItems(), {
      provider: s.provider === 'off' ? null : this.provider(),
      cache: this.facetCache,
      manual: this.concreteManual,
      cover: this.concreteCover,
      temperatures: this.calibration().temperatures,
      concurrency: s.provider === 'jev' || (d3 && s.d3Backend === 'endpoint') ? s.concurrency : 1,
      maxStateBytes: s.provider === 'jev' ? s.maxStateBytes : d3 ? s.d3MaxStateBytes : DEFAULT_MAX_STATE_BYTES,
      minConfidence: this.minConfidence(),
      ...(m.storeys.length ? { groundLevel: this.groundLevel() } : {}),
      signal,
      yieldFn: yieldNow,
      onProgress: () => this.emit(),
    });
    if (signal.aborted) return run;
    this.clearWrittenConcrete();
    this.concreteStore = run.results;
    this.lastConcreteStats = run.stats;
    this.overlayHuman(this.review.facetEffective());
    if (this.draft.writePset) this.writeConcreteToModel([...run.results.keys()]);
    return run;
  }

  /** Set the role, the method or the reinforcement type of one element by hand (source manual, kept per model); the concrete sets are worked out again. */
  async overrideConcrete(id: string | number, facet: Extract<ConcreteFacetId, 'ConcreteElement' | 'ConcreteMethod' | 'ConcreteReinforcement'>, code: string): Promise<void> {
    const m = this.model;
    const gid = typeof id === 'number' ? m?.elements[id]?.globalId : id;
    if (!m || !gid) throw new Error('No such element.');
    const r = makeManualConcrete(facet, code, this.concreteManual.get(gid)?.[facet] ?? this.concreteStore.get(gid)?.[facet]);
    this.concreteManual.set(gid, { ...(this.concreteManual.get(gid) ?? {}), [facet]: r });
    this.persistConcreteManual();
    await this.runConcrete();
    this.emit();
  }

  /** Write the concrete sets of some elements as `XR_Concrete<Set>.<Field>` properties. */
  writeConcreteToModel(gids: readonly string[]): void {
    const m = this.model;
    if (!m) return;
    for (const gid of gids) {
      const id = m.byGlobalId.get(gid);
      const e = id === undefined ? undefined : m.elements[id];
      if (!e) continue;
      const props = (e.props ??= {});
      for (const k of Object.keys(props)) if (isConcreteKey(k)) delete props[k];
      const set = this.concreteStore.get(gid);
      if (set) {
        const out = concreteSetProperties(set);
        for (const k of Object.keys(out)) props[k] = out[k]!;
        this.writtenConcrete.add(e.id);
      }
    }
    resetModelTable(m);
  }

  /** Remove the written concrete properties. */
  clearWrittenConcrete(): void {
    const m = this.model;
    if (!m) return;
    for (const id of this.writtenConcrete) {
      const props = m.elements[id]?.props;
      if (!props) continue;
      for (const k of Object.keys(props)) if (isConcreteKey(k)) delete props[k];
    }
    this.writtenConcrete.clear();
    resetModelTable(m);
  }

  // ------------------------------------------------------------ EPD

  /** Load the book of this model; when it holds nothing, rebuild it from the XR_EPD sets the file carries (a model saved by this viewer). */
  private loadEpd(): void {
    this.epd.load(this.modelName);
    const m = this.model;
    if (m && !this.epd.hasData()) {
      const back = readEpdBack(m.elements as ReadonlyArray<{ globalId: string; props?: Record<string, string | number | boolean> }>);
      if (back.entries.length) this.epd.set(back, true);
    }
    this.syncEpdProps();
  }

  /** The Material facet code of an element (the key of the material-level link). */
  materialCodeOf(gid: string): string | undefined {
    return this.facetStore.get(gid)?.Material?.code;
  }

  /** The EPD of an element and the level it comes from. */
  epdOf(gid: string): import('./epd/model').EpdResolved | null {
    return this.epd.resolve(gid, this.materialCodeOf(gid));
  }

  /** The XR_EPD properties of every element that has an EPD, by GlobalId (what Save IFC writes). */
  epdPropertyMap(): Map<string, Record<string, string | number | boolean>> {
    const out = new Map<string, Record<string, string | number | boolean>>();
    if (!this.model || !this.epd.hasData()) return out;
    for (const e of this.model.elements) {
      const r = this.epdOf(e.globalId);
      if (r) out.set(e.globalId, epdProperties(r));
    }
    return out;
  }

  /** Write the resolved EPD of every element as `XR_EPD.<Field>` properties (the query engine sees them); elements without one lose them. */
  syncEpdProps(): void {
    const m = this.model;
    if (!m) return;
    let touched = false;
    for (const e of m.elements) {
      const props = e.props;
      if (props) for (const k of Object.keys(props)) if (k.startsWith(`${EPD_PSET}.`)) { delete props[k]; touched = true; }
    }
    if (this.epd.hasData()) {
      for (const e of m.elements) {
        const r = this.epdOf(e.globalId);
        if (!r) continue;
        const props = (e.props ??= {});
        Object.assign(props, epdProperties(r));
        touched = true;
      }
    }
    if (touched) resetModelTable(m);
  }

  /** Write the facet results of some elements as `XR_<Facet>.<Field>` properties. */
  writeFacetsToModel(gids: readonly string[]): void {
    const m = this.model;
    if (!m) return;
    for (const gid of gids) {
      const id = m.byGlobalId.get(gid);
      const e = id === undefined ? undefined : m.elements[id];
      if (!e) continue;
      const props = (e.props ??= {});
      for (const k of Object.keys(props)) if (isFacetKey(k)) delete props[k];
      const set = this.facetStore.get(gid);
      if (set) {
        const out = facetSetProperties(set);
        for (const k of Object.keys(out)) props[k] = out[k]!;
        this.writtenFacets.add(e.id);
      }
    }
    resetModelTable(m);
    if (this.epd.hasData()) this.syncEpdProps(); // a Material change can move an element to another EPD
  }

  /** Remove the written facet properties (all, or of the given GlobalIds). */
  clearWrittenFacets(only?: readonly string[]): void {
    const m = this.model;
    if (!m) return;
    const ids = only ? only.map((g) => m.byGlobalId.get(g)).filter((x): x is number => x !== undefined) : [...this.writtenFacets];
    for (const id of ids) {
      const props = m.elements[id]?.props;
      if (!props) continue;
      for (const k of Object.keys(props)) if (isFacetKey(k)) delete props[k];
      this.writtenFacets.delete(id);
    }
    resetModelTable(m);
    if (this.epd.hasData()) this.syncEpdProps();
  }

  // ------------------------------------------------------------ properties in the model

  /** Write results as `<psetName>.<Property>` into the element properties, so the query engine and the search bar see them. */
  writeToModel(results: readonly ClassifyResult[]): void {
    const m = this.model;
    if (!m) return;
    const pset = this.schema.psetName;
    if (this.writtenPset && this.writtenPset !== pset) this.clearWritten();
    this.writtenPset = pset;
    const n = propertyNames(this.schema);
    for (const r of results) {
      const id = m.byGlobalId.get(r.id);
      const e = id === undefined ? undefined : m.elements[id];
      if (!e) continue;
      const props = (e.props ??= {});
      const put = (k: string, v: string | number | boolean | undefined): void => {
        const key = `${pset}.${k}`;
        if (v === undefined || v === '') delete props[key];
        else props[key] = v;
      };
      put(n.discipline, r.discipline.code);
      put(n.subDiscipline, r.subDiscipline?.code);
      put(n.masterformatDivision, r.masterformat?.division);
      put(n.masterformatTitle, r.masterformat?.title);
      put(n.masterformatSection, r.masterformat?.section);
      put(n.confidence, overallConfidence(r));
      put(n.source, r.source);
      put(n.model, r.model);
      put(n.needsReview, r.needsReview);
      put(n.schemeVersion, FACETS_VERSION);
      put('AuthorCode', r.author?.code);
      put('AuthorSystem', r.author?.system);
      put('Conflict', r.author?.conflict);
      this.written.add(e.id);
    }
    resetModelTable(m);
  }

  /** Remove the written properties (all, or of the given GlobalIds). */
  clearWritten(only?: readonly string[]): void {
    const m = this.model;
    if (!m || !this.writtenPset) return;
    const prefix = `${this.writtenPset}.`;
    const ids = only ? only.map((g) => m.byGlobalId.get(g)).filter((x): x is number => x !== undefined) : [...this.written];
    for (const id of ids) {
      const props = m.elements[id]?.props;
      if (!props) continue;
      for (const k of Object.keys(props)) if (k.startsWith(prefix)) delete props[k];
      this.written.delete(id);
    }
    resetModelTable(m);
  }
}

