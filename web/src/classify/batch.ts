// Batch mode of the classification core: a whole model, or a filtered set, classified with no UI. The same steps that the viewer's
// "Classify all" takes (discipline, then the facets, then the concrete family), over the ModelSource and GeometrySource seams.
// No DOM, no storage of its own: caches come in through the options. Rules-only runs need nothing else; a decision model is optional
// and a failure of it never throws (the weak rule is kept and flagged, as in the viewer).
// Design: docs/design/classification-offline.md, sections 3 and 4.

import { buildInputs } from './build';
import { classifyConcrete } from './concrete/engine';
import { CONCRETE_FACET_IDS } from './concrete/defs';
import type { ConcreteFacetId, ConcreteSet } from './concrete/defs';
import { mayBeConcrete } from './concrete/rules';
import type { ConcreteItem } from './concrete/engine';
import { classifyFacets } from './facets/engine';
import type { FacetCache, FacetElementInfo } from './facets/engine';
import { FACET_IDS } from './facets/defs';
import type { FacetId, FacetSet } from './facets/defs';
import { hasTop, measureOrientation } from './facets/orientation';
import type { OrientationMeasure } from './facets/orientation';
import { createPlacementProbe } from './facets/placementGeometry';
import type { Box6, PlacementGeo } from './facets/placementGeometry';
import { MemoryCache } from './cache';
import { applyToFacets, applyToResult } from './evidence/collect';
import { authorRefsOf } from './evidence/authorMap';
import type { AnswerMode } from './evidenceTypes';
import type { SignatureCache } from './cache';
import { classifyInputs, SUB_STRATEGIES } from './pipeline';
import type { GeometrySource, ModelSource } from './ports';
import { DEFAULT_MAX_STATE_BYTES } from './state';
import type { Temperatures } from './calibrate';
import type { ClassificationSchema, ClassifyInput, ClassifyResult, DecisionModel } from './types';

/** What a batch run may compute: the discipline (always, the facets read it), the six facets and the concrete family. */
export type BatchFacet = 'discipline' | FacetId | 'concrete';
export const BATCH_FACETS: readonly BatchFacet[] = ['discipline', ...FACET_IDS, 'concrete'];

/** Which elements a package reports. `needs-review`: only those with a value that a person should look at. */
export type BatchScope = 'all' | 'unreviewed' | 'needs-review';

export interface BatchProgress {
  step: 'discipline' | 'geometry' | 'facets' | 'concrete';
  done: number;
  total: number;
  calls: number;
}

export interface BatchOptions {
  schema: ClassificationSchema;
  /** Facets to compute. Default: all. The discipline always runs. */
  facets?: readonly BatchFacet[];
  /** The decision model. Null or absent: rules only. */
  provider?: DecisionModel | null;
  /** Signature cache of the discipline decision and cache of the facet decisions. Default: memory. */
  cache?: SignatureCache;
  facetCache?: FacetCache;
  temperatures?: Temperatures;
  concurrency?: number;
  maxStateBytes?: number;
  /** Minimum confidence of a discipline result. Default: the schema's. */
  minConfidence?: number;
  /** Triangles and a ray caster. Absent: Orientation, Placement's geometric part and the concrete geometry are not measured. */
  geometry?: GeometrySource;
  /** Only these elements (indexes or GlobalIds) are classified and reported; the concrete family still reads the whole model. Default: all. */
  only?: readonly (number | string)[];
  /** The model's origin shift (the ground level is given in the viewer frame). Default: the model's own `originShift` when it is a SceneModel, else none. */
  originShift?: readonly number[];
  /** Stop after this many requests to the model; the run is then `aborted` and can be resumed from the cache. */
  maxCalls?: number;
  signal?: AbortSignal;
  onProgress?: (p: BatchProgress) => void;
  /**
   * How an answer is chosen where the file's own data and our sources differ (docs/design/classification-consensus.md). `first`: the first
   * reliable source, as before. `consensus`: the sources vote. The conflict fields are added in both. Absent: the chain of earlier versions with
   * no vote at all, so that packages, goldens and ledgers made without the setting stay as they were.
   */
  answerMode?: AnswerMode;
}

export interface BatchStats {
  /** Requests sent to the decision model (discipline, facets and concrete together). */
  calls: number;
  /** Distinct signatures that went to the model (all steps). */
  signatures: number;
  needsReview: number;
  elements: number;
  errors: string[];
  aborted: boolean;
  models: Record<string, number>;
}

export interface BatchResult {
  /** The classifier input of every classified element, in model order. */
  inputs: ClassifyInput[];
  /** The discipline results, in the order of `inputs`. */
  results: ClassifyResult[];
  /** Facet values by GlobalId (only the requested facets). */
  facets: Map<string, FacetSet>;
  /** Concrete sets by GlobalId (empty without `concrete`). */
  concrete: Map<string, ConcreteSet>;
  stats: BatchStats;
}

const yieldNow = (): Promise<void> => new Promise<void>((r) => setTimeout(r, 0));

/** A provider that counts its requests and stops the run (through `stop`) when the limit is reached. */
function limited(provider: DecisionModel, max: number, stop: () => void, count: { n: number }): DecisionModel {
  return {
    provider: provider.provider,
    async decide(state, questions, signal, extra) {
      if (count.n >= max) {
        stop();
        throw new DOMException('Aborted', 'AbortError');
      }
      count.n++;
      return provider.decide(state, questions, signal, extra);
    },
  };
}

/** Classify a model (or the chosen elements of it) with no UI. Never throws for a model failure; a failed request is in `stats.errors`. */
export async function classifyModel(model: ModelSource, o: BatchOptions): Promise<BatchResult> {
  const on = new Set<BatchFacet>(o.facets ?? BATCH_FACETS);
  const ctl = new AbortController();
  const stop = (): void => ctl.abort();
  if (o.signal?.aborted) ctl.abort();
  else o.signal?.addEventListener('abort', stop, { once: true });
  const signal = ctl.signal;
  const counter = { n: 0 };
  const provider = o.provider ? (o.maxCalls !== undefined ? limited(o.provider, o.maxCalls, stop, counter) : o.provider) : null;
  const report = (step: BatchProgress['step'], done: number, total: number): void => o.onProgress?.({ step, done, total, calls: counter.n });

  const wanted = new Set<number>();
  if (o.only) for (const t of o.only) { const id = typeof t === 'number' ? t : model.byGlobalId.get(t); if (id !== undefined && model.elements[id]) wanted.add(id); }
  const ids = o.only ? model.elements.map((e) => e.id).filter((id) => wanted.has(id)) : model.elements.map((e) => e.id);
  const inputs = buildInputs(model, ids);
  const stats: BatchStats = { calls: 0, signatures: 0, needsReview: 0, elements: inputs.length, errors: [], aborted: false, models: {} };
  const addErrors = (es: readonly string[]): void => { for (const e of es) if (stats.errors.length < 20 && !stats.errors.includes(e)) stats.errors.push(e); };
  const addModels = (ms: Record<string, number>): void => { for (const [m, n] of Object.entries(ms)) stats.models[m] = (stats.models[m] ?? 0) + n; };

  const schema = o.schema;
  const cache = o.cache ?? new MemoryCache();
  const concurrency = o.concurrency ?? 1;
  const maxStateBytes = o.maxStateBytes ?? DEFAULT_MAX_STATE_BYTES;

  // 1. the discipline
  const run = await classifyInputs(inputs, {
    schema,
    provider,
    ...(o.minConfidence !== undefined ? { minConfidence: o.minConfidence } : {}),
    cache,
    concurrency,
    maxStateBytes,
    subDiscipline: SUB_STRATEGIES['top2-when-unsure'],
    ...(o.temperatures ? { temperatures: o.temperatures } : {}),
    signal,
    onProgress: (p) => report('discipline', p.done, p.total),
  });
  let results = run.results;
  const vote = o.answerMode !== undefined;
  const mode: AnswerMode = o.answerMode ?? 'first';
  const evidenceEnv = { schema };
  const refsOf = (gid: string) => authorRefsOf(model.authorRefs?.get(gid), schema);
  const inputOf = new Map(inputs.map((i) => [i.id, i]));
  // the author's classification references and the file's own data vote with the run's answer (a post-pass: nothing is cached)
  if (vote) results = results.map((r) => {
    const refs = refsOf(r.id);
    const input = inputOf.get(r.id);
    return refs.length && input ? applyToResult({ input, refs, result: r }, evidenceEnv, mode) ?? r : r;
  });
  stats.calls += run.stats.calls;
  stats.signatures += run.stats.signatures;
  addErrors(run.stats.errors);
  addModels(run.stats.models);
  const disciplineOf = new Map(results.map((r) => [r.id, r.discipline.code]));
  const resultOf = new Map(results.map((r) => [r.id, r]));

  const facetsOn = FACET_IDS.some((f) => on.has(f));
  const concreteOn = on.has('concrete');
  const facets = new Map<string, FacetSet>();
  let concrete = new Map<string, ConcreteSet>();

  if (!signal.aborted && (facetsOn || concreteOn)) {
    // 2. geometry, once per element: orientation, and the envelope test of Placement
    const measures = new Map<number, OrientationMeasure | null>();
    const placementGeo = new Map<number, PlacementGeo>();
    const g = o.geometry;
    const ground = groundLevel(model, o.originShift ?? (model as { originShift?: readonly number[] }).originShift);
    const prepare = async (list: readonly number[]): Promise<void> => {
      if (!g) return;
      let done = 0;
      for (const id of list) {
        if (signal.aborted) return;
        if (!measures.has(id)) {
          const e = model.elements[id];
          const mesh = e ? g.mesh(id) : null;
          try {
            measures.set(id, mesh && e ? measureOrientation(mesh, { hasTop: hasTop(e.ifcClass) }) : null);
          } finally {
            mesh?.dispose?.();
          }
        }
        if (++done % 200 === 0) report('geometry', done, list.length);
      }
      if (!on.has('Placement') || !g.raycast) return;
      const hostOf = new Map<number, number>();
      const hostedBy = new Map<number, number[]>();
      for (const [filler, host] of model.relations.hosts) {
        hostOf.set(filler, host);
        (hostedBy.get(host) ?? hostedBy.set(host, []).get(host)!).push(filler);
      }
      const probe = createPlacementProbe({
        elements: model.elements.map((e) => ({ id: e.id, ifcClass: e.ifcClass, bounds: e.bounds as Box6, storey: e.storey, ...(typeof e.props?.['Attr.PredefinedType'] === 'string' ? { predefinedType: e.props['Attr.PredefinedType'] } : {}) })),
        castHits: g.raycast,
        hostOf: (id) => hostOf.get(id),
        hostedBy: (id) => hostedBy.get(id) ?? [],
        normalOf: (id) => {
          const me = measures.get(id);
          return me && me.shape === 'planar' && me.class === 'VERTICAL' ? [me.axis[0], -me.axis[1]] : null;
        },
      });
      const got = await probe.probeAll(list.filter((id) => !placementGeo.has(id)), { signal, yieldFn: yieldNow });
      for (const [id, r] of got) placementGeo.set(id, r);
    };
    await prepare(ids);

    const info = (input: ClassifyInput): FacetElementInfo => {
      const idx = model.byGlobalId.get(input.id);
      const e = idx === undefined ? undefined : model.elements[idx];
      const out: FacetElementInfo = {};
      if (idx === undefined || !e) return out;
      if (measures.has(idx)) out.measure = measures.get(idx) ?? null;
      const pg = placementGeo.get(idx);
      if (pg) out.placementGeo = pg;
      const storey = e.storey === null ? undefined : model.storeys.find((x) => x.id === e.storey);
      const basement = storey ? /basement|keller|untergeschoss|sub-?level|\bUG\b|\bKG\b/i.test(storey.name) : false;
      if (model.storeys.length || basement) out.belowGround = basement || e.bounds[4] <= ground + 0.05;
      const d = disciplineOf.get(input.id);
      if (d) out.discipline = d;
      return out;
    };

    // 3. the facets
    if (facetsOn) {
      const fr = await classifyFacets(inputs, {
        schema,
        enabled: Object.fromEntries(FACET_IDS.map((f) => [f, on.has(f)])) as Record<FacetId, boolean>,
        provider,
        info,
        ...(o.facetCache ? { cache: o.facetCache } : {}),
        ...(o.temperatures ? { temperatures: o.temperatures } : {}),
        concurrency,
        maxStateBytes,
        signal,
        onProgress: (p) => report('facets', p.done, p.total),
      });
      for (const [gid, set] of fr.results) {
        if (!Object.keys(set).length) continue;
        const input = inputOf.get(gid);
        facets.set(gid, vote && input ? applyToFacets({ input, refs: refsOf(gid), result: resultOf.get(gid) ?? null, facets: set, info: info(input) }, evidenceEnv, mode) : set);
      }
      stats.calls += fr.stats.calls;
      stats.signatures += fr.stats.signatures;
      addErrors(fr.stats.errors);
      addModels(fr.stats.models);
    }

    // 4. the concrete family: marks and pour groups need every concrete element, so it reads the whole model
    if (concreteOn && !signal.aborted) {
      try {
        const all = o.only ? model.elements.map((e) => e.id) : ids;
        if (o.only) await prepare(all.filter((id) => !wanted.has(id)));
        const items = concreteItems(model, all, info, g, measures, facets);
        const cr = await classifyConcrete(items, {
          provider,
          ...(o.facetCache ? { cache: o.facetCache } : {}),
          ...(o.temperatures ? { temperatures: o.temperatures } : {}),
          concurrency,
          maxStateBytes,
          minConfidence: o.minConfidence ?? schema.minConfidence,
          ...(model.storeys.length ? { groundLevel: ground } : {}),
          signal,
          yieldFn: yieldNow,
          onProgress: (p) => report('concrete', p.done, p.total),
        });
        concrete = cr.results;
        stats.calls += cr.stats.calls;
        stats.signatures += cr.stats.signatures;
        addErrors(cr.stats.errors);
        addModels(cr.stats.models);
      } catch (e) {
        addErrors([`Concrete: ${e instanceof Error ? e.message : String(e)}`]);
      }
    }
  }

  stats.aborted = signal.aborted;
  if (o.only) {
    const keep = new Set(inputs.map((i) => i.id));
    for (const k of [...concrete.keys()]) if (!keep.has(k)) concrete.delete(k);
  }
  stats.needsReview = results.filter((r) => r.needsReview || [...FACET_IDS].some((f) => facets.get(r.id)?.[f]?.needsReview) || CONCRETE_FACET_IDS.some((f) => concrete.get(r.id)?.[f as ConcreteFacetId]?.needsReview)).length;
  return { inputs, results, facets, concrete, stats };
}

/** Ground level in the viewer frame: the lowest storey at or above -0.05 m (else 0), less the origin shift (the viewer's own rule). */
function groundLevel(model: ModelSource, originShift?: readonly number[]): number {
  const el = model.storeys.map((s) => s.elevation).filter((x) => x >= -0.05);
  const shift = originShift?.[2] ?? 0;
  return (el.length ? Math.min(...el) : 0) - shift;
}

function concreteItems(model: ModelSource, ids: readonly number[], info: (i: ClassifyInput) => FacetElementInfo, g: GeometrySource | undefined, measures: ReadonlyMap<number, OrientationMeasure | null>, facets: ReadonlyMap<string, FacetSet>): ConcreteItem[] {
  const order = [...model.storeys].sort((a, b) => a.elevation - b.elevation);
  const storeyIndex = new Map<number, number>(order.map((s, i) => [s.id, i]));
  const tendons = model.elements.filter((e) => /^IfcTendon/.test(e.ifcClass));
  const cand = ids.filter((id) => { const e = model.elements[id]; return !!e && mayBeConcrete(e.ifcClass); });
  const out: ConcreteItem[] = [];
  for (const input of buildInputs(model, cand)) {
    const idx = model.byGlobalId.get(input.id);
    const e = idx === undefined ? undefined : model.elements[idx];
    if (idx === undefined || !e) continue;
    const fs = facets.get(input.id);
    const inf = info(input);
    const item: ConcreteItem = { input, storey: e.storey === null ? null : storeyIndex.get(e.storey) ?? null };
    if (g) item.mesh = () => g.mesh(idx);
    if (inf.belowGround !== undefined) item.belowGround = inf.belowGround;
    const pl = fs?.Placement?.code;
    if (pl) item.placement = pl;
    const mat = fs?.Material?.code;
    if (mat) item.material = mat;
    const or = measures.get(idx)?.class;
    if (or) item.orientation = or;
    if (tendons.some((t) => t.bounds[0] <= e.bounds[3] && t.bounds[3] >= e.bounds[0] && t.bounds[1] <= e.bounds[4] && t.bounds[4] >= e.bounds[1] && t.bounds[2] <= e.bounds[5] && t.bounds[5] >= e.bounds[2])) item.tendonNearby = true;
    out.push(item);
  }
  return out;
}
