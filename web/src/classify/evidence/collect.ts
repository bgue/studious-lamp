// Evidence collection: for one element, what each source in the file says about each question, and what the answer is once the sources
// have voted. Everything here is pure and reads only what is in the file (properties, material, author classification references) and
// what the run already measured; it makes no request. Used by the classify service (after the run, in both answer modes), by the batch
// core and the ledger's re-derive, and by the host that answers the By element card and the conflicts report.
// Design: docs/design/classification-consensus.md, "B. Consensus, step 1". Contract: ../evidenceTypes.ts.
import { classByRules, isBuildingContext, resolveRule } from '../rules';
import { divisionTitle, facetDefs } from '../schema';
import type { ClassificationSchema, ClassifyInput, ClassifyResult, PsetValue } from '../types';
import { facetLabel } from '../facets/defs';
import type { FacetFieldValue, FacetId, FacetResult, FacetSet, FacetSource } from '../facets/defs';
import type { FacetElementInfo } from '../facets/engine';
import { boolOf, ifcPlacement, loadBearingRule, materialRule, tradeRule } from '../facets/facetRules';
import type { FacetContext } from '../facets/facetRules';
import type { AnswerMode, ConflictRecord, Consensus, Evidence, EvidenceKind, QuestionId } from '../evidenceTypes';
import { DEFAULT_AUTHOR_MAP, mapAuthorRef } from './authorMap';
import type { AuthorMap, MappedRef, RawRefLike } from './authorMap';
import { consensusOf, TRUST_OWN_PROPERTY, topVoter, votes, voters, WEIGHT_MODEL_YES_NO } from './consensus';

/** What is known about one element: its input, the author's references (ours already left out), and what the run decided. */
export interface ElementFacts {
  input: ClassifyInput;
  refs: readonly RawRefLike[];
  /** The main code as the run gave it. */
  result?: ClassifyResult | null;
  /** The facets as the run gave them. */
  facets?: FacetSet;
  info?: Pick<FacetElementInfo, 'measure' | 'placementGeo' | 'belowGround' | 'discipline'>;
}

export interface EvidenceEnv {
  schema: ClassificationSchema;
  map?: AuthorMap;
}

/** The questions that have evidence of their own (the others of the contract are decided by the one source that exists for them). */
export const CONSENSUS_QUESTIONS: readonly QuestionId[] = ['Classification', 'Placement', 'LoadBearing', 'Material', 'Trade'];

/** The questions of the facets (the main code is applied on its own). */
const FACET_QUESTIONS: readonly QuestionId[] = ['Placement', 'LoadBearing', 'Material', 'Trade'];

const HUMAN: ReadonlySet<string> = new Set(['manual', 'confirmed', 'corrected', 'human']);
const r2 = (n: number): number => Math.round(n * 100) / 100;
const clamp = (n: number): number => Math.max(0, Math.min(1, n));

function findProp(i: ClassifyInput, name: string): { set: string; value: PsetValue } | undefined {
  for (const [set, props] of Object.entries(i.psets)) if (/^Pset_.*Common$/.test(set) && name in props) return { set, value: props[name]! };
  for (const [set, props] of Object.entries(i.psets)) if (name in props) return { set, value: props[name]! };
  return undefined;
}

const mappedOf = (refs: readonly RawRefLike[], map: AuthorMap): MappedRef[] => refs.map((r) => mapAuthorRef(r, map));
const refLabel = (r: RawRefLike): string => `${r.code}${r.name ? ` ${r.name}` : ''}`.trim();
const refOrigin = (r: RawRefLike): string => `${r.system || 'classification'} ${r.code}`.trim();

// ---------------------------------------------------------------- main code

function classificationEvidence(f: ElementFacts, env: EvidenceEnv, mapped: readonly MappedRef[]): Evidence[] {
  const out: Evidence[] = [];
  const schema = env.schema;
  const label = (code: string): string => schema.disciplines.find((d) => d.code === code)?.label ?? code;
  for (const m of mapped) {
    const d = m.rule?.discipline;
    if (m.rule && d && schema.disciplines.some((x) => x.code === d)) {
      out.push({ question: 'Classification', kind: 'author-ref', code: d, label: refLabel(m.ref), weight: m.weight, origin: refOrigin(m.ref) });
    } else {
      out.push({ question: 'Classification', kind: 'author-ref', code: null, label: refLabel(m.ref), weight: 0, origin: refOrigin(m.ref), unmapped: true });
    }
  }
  const hit = classByRules(f.input);
  const d = hit ? resolveRule(hit, schema, isBuildingContext(f.input)) : null;
  if (d) out.push({ question: 'Classification', kind: 'rule', code: d.discipline, label: label(d.discipline), weight: clamp(d.confidence), origin: `rule: ${d.rationale}` });
  const r = f.result;
  if (r && (r.source === 'model' || r.source === 'cache')) {
    out.push({ question: 'Classification', kind: r.source === 'cache' ? 'cache' : 'model', code: r.discipline.code, label: label(r.discipline.code), weight: clamp(r.discipline.confidence), origin: r.source === 'cache' ? 'cache' : `model${r.model ? ` ${r.model}` : ''}` });
  }
  return out;
}

// ---------------------------------------------------------------- facets

const kindOfSource = (s: FacetSource): EvidenceKind | null => (s === 'model' || s === 'batch-learned' ? 'model' : null);

function authorFacetEvidence(question: 'Material' | 'Trade', mapped: readonly MappedRef[]): Evidence[] {
  const out: Evidence[] = [];
  for (const m of mapped) {
    const code = m.rule?.facet?.[question];
    if (m.rule && code) out.push({ question, kind: 'author-ref', code, label: refLabel(m.ref), weight: m.weight, origin: refOrigin(m.ref) });
  }
  return out;
}

function placementEvidence(f: ElementFacts): Evidence[] {
  const out: Evidence[] = [];
  const own = ifcPlacement(f.input).exposure;
  const geo = f.info?.placementGeo ?? null;
  if (own) {
    const p = findProp(f.input, 'IsExternal');
    // IsExternal true says "outside" (a wall on the envelope is BOUNDARY, anything else EXT): when the geometry also says "not inside", it names which
    const code = own !== 'INT' && geo && geo.exposure !== 'INT' ? geo.exposure : own;
    out.push({ question: 'Placement', kind: 'ifc-property', code, label: String(p?.value ?? ''), weight: TRUST_OWN_PROPERTY, origin: `${p?.set ?? 'Pset_*Common'}.IsExternal` });
  }
  if (geo) out.push({ question: 'Placement', kind: 'geometry', code: geo.exposure, label: geo.rationale, weight: clamp(geo.confidence), origin: 'geometry' });
  const res = f.facets?.Placement;
  if (res && (res.source === 'model' || res.source === 'batch-learned')) out.push({ question: 'Placement', kind: 'model', code: res.code, label: res.label, weight: clamp(res.confidence), origin: `model${res.model ? ` ${res.model}` : ''}` });
  return out;
}

const withoutProp = (i: ClassifyInput, name: string): ClassifyInput => ({ ...i, psets: Object.fromEntries(Object.entries(i.psets).map(([s, p]) => [s, Object.fromEntries(Object.entries(p).filter(([k]) => k !== name))])) });

function ctxOf(f: ElementFacts, input: ClassifyInput): FacetContext {
  const fs = f.facets;
  const discipline = f.info?.discipline ?? f.result?.discipline.code;
  return {
    input,
    ...(discipline ? { discipline } : {}),
    ...(f.info?.measure !== undefined ? { measure: f.info.measure } : {}),
    ...(f.info?.placementGeo !== undefined ? { placementGeo: f.info.placementGeo } : {}),
    ...(f.info?.belowGround !== undefined ? { belowGround: f.info.belowGround } : {}),
    ...(fs?.Material ? { material: fs.Material.code } : {}),
    ...(fs?.Placement ? { exposure: fs.Placement.code } : {}),
    ...(fs?.Trade ? { trade: fs.Trade.code } : {}),
  };
}

function loadBearingEvidence(f: ElementFacts): Evidence[] {
  const out: Evidence[] = [];
  const own = ifcPlacement(f.input).loadBearing;
  if (own !== undefined) {
    const p = findProp(f.input, 'LoadBearing');
    out.push({ question: 'LoadBearing', kind: 'ifc-property', code: String(own), label: String(p?.value ?? own), weight: TRUST_OWN_PROPERTY, origin: `${p?.set ?? 'Pset_*Common'}.LoadBearing` });
  }
  // the rule, as it would answer without the element's own property
  const rule = loadBearingRule(ctxOf(f, withoutProp(f.input, 'LoadBearing')));
  if (rule && rule.source === 'rule') out.push({ question: 'LoadBearing', kind: 'rule', code: String(rule.value), label: rule.rationale, weight: clamp(rule.confidence), origin: `rule: ${rule.rationale}` });
  const res = f.facets?.Placement;
  if (res && res.fields['LoadBearingSource'] === 'model' && typeof res.fields['LoadBearing'] === 'boolean') {
    out.push({ question: 'LoadBearing', kind: 'model', code: String(res.fields['LoadBearing']), label: String(res.fields['LoadBearing']), weight: WEIGHT_MODEL_YES_NO, origin: `model${res.model ? ` ${res.model}` : ''}` });
  }
  return out;
}

function materialEvidence(f: ElementFacts, mapped: readonly MappedRef[], defsLabel: (c: string) => string): Evidence[] {
  const out: Evidence[] = [];
  const i = f.input;
  if (i.material) {
    // only the association: nothing else of the element, so that a class prior cannot pass for it
    const a = materialRule({ ...i, name: '', type: undefined, psets: {} });
    if (a && a.rationale.startsWith('IFC material')) out.push({ question: 'Material', kind: 'ifc-property', code: a.code, label: i.material, weight: clamp(a.confidence), origin: 'IfcMaterial association' });
  }
  const r = materialRule({ ...i, material: undefined });
  if (r) out.push({ question: 'Material', kind: 'rule', code: r.code, label: defsLabel(r.code), weight: clamp(r.confidence), origin: `rule: ${r.rationale}` });
  out.push(...authorFacetEvidence('Material', mapped));
  const res = f.facets?.Material;
  if (res && kindOfSource(res.source)) out.push({ question: 'Material', kind: 'model', code: res.code, label: res.label, weight: clamp(res.confidence), origin: `model${res.model ? ` ${res.model}` : ''}` });
  return out;
}

function tradeEvidence(f: ElementFacts, mapped: readonly MappedRef[], defsLabel: (c: string) => string): Evidence[] {
  const out: Evidence[] = [];
  const r = tradeRule(ctxOf(f, f.input));
  if (r) out.push({ question: 'Trade', kind: 'rule', code: r.code, label: defsLabel(r.code), weight: clamp(r.confidence), origin: `rule: ${r.rationale}` });
  out.push(...authorFacetEvidence('Trade', mapped));
  const res = f.facets?.Trade;
  if (res && kindOfSource(res.source)) out.push({ question: 'Trade', kind: 'model', code: res.code, label: res.label, weight: clamp(res.confidence), origin: `model${res.model ? ` ${res.model}` : ''}` });
  return out;
}

/** What every source says, by question. A question with no source is absent. */
export function collectEvidence(f: ElementFacts, env: EvidenceEnv, only: readonly QuestionId[] = CONSENSUS_QUESTIONS): Map<QuestionId, Evidence[]> {
  const map = env.map ?? DEFAULT_AUTHOR_MAP;
  const mapped = mappedOf(f.refs, map);
  const defs = facetDefs(env.schema);
  const out = new Map<QuestionId, Evidence[]>();
  const put = (q: QuestionId, e: Evidence[]): void => { if (e.length) out.set(q, e); };
  const want = (q: QuestionId): boolean => only.includes(q);
  if (want('Classification')) put('Classification', classificationEvidence(f, env, mapped));
  if (want('Placement')) put('Placement', placementEvidence(f));
  if (want('LoadBearing')) put('LoadBearing', loadBearingEvidence(f));
  if (want('Material')) put('Material', materialEvidence(f, mapped, (c) => facetLabel(defs.Material, c)));
  if (want('Trade')) put('Trade', tradeEvidence(f, mapped, (c) => facetLabel(defs.Trade, c)));
  return out;
}

/** The consensus of a question, or null when no source has anything to say. */
export function consensusFor(f: ElementFacts, env: EvidenceEnv, q: QuestionId): Consensus | null {
  const ev = collectEvidence(f, env).get(q);
  return ev && ev.length ? consensusOf(q, ev) : null;
}

// ---------------------------------------------------------------- conflicts

const isAuthor = (e: Evidence): boolean => (e.kind === 'ifc-property' || e.kind === 'author-ref') && votes(e);

/** The strongest author source of a question whose code differs from `ourCode`, or null. */
export function authorDisagreement(evidence: readonly Evidence[], ourCode: string): Evidence | null {
  let best: Evidence | null = null;
  for (const e of evidence) if (isAuthor(e) && e.code !== ourCode && (!best || e.weight > best.weight)) best = e;
  return best;
}

/** Our answer to a question as it stands now (the code), or null when there is none. */
function ourCodeOf(f: ElementFacts, q: QuestionId): { code: string; confidence: number } | null {
  if (q === 'Classification') return f.result ? { code: f.result.discipline.code, confidence: f.result.discipline.confidence } : null;
  if (q === 'LoadBearing') {
    const lb = f.facets?.Placement?.fields['LoadBearing'];
    return typeof lb === 'boolean' ? { code: String(lb), confidence: f.facets?.Placement?.confidence ?? 0 } : null;
  }
  const r = f.facets?.[q as FacetId];
  return r ? { code: r.code, confidence: r.confidence } : null;
}

/** The places where the file's own data disagrees with our answer, for one element. */
export function conflictsOf(f: ElementFacts, env: EvidenceEnv, only: readonly QuestionId[] = CONSENSUS_QUESTIONS): ConflictRecord[] {
  const out: ConflictRecord[] = [];
  const all = collectEvidence(f, env, only);
  for (const q of only) {
    const ev = all.get(q);
    const ours = ourCodeOf(f, q);
    if (!ev || !ours) continue;
    const a = authorDisagreement(ev, ours.code);
    if (a) out.push({ globalId: f.input.id, question: q, authorValue: a.label, authorSource: a.origin, ourCode: ours.code, confidence: ours.confidence });
  }
  return out;
}

/** Author references of an element that no rule of the map maps (they show as text and never vote). */
export function unmappedRefs(refs: readonly RawRefLike[], map: AuthorMap = DEFAULT_AUTHOR_MAP): RawRefLike[] {
  return refs.filter((r) => { const m = mapAuthorRef(r, map); return !m.rule || !m.rule.discipline; });
}

// ---------------------------------------------------------------- applying the answer

function sourceOfKind(k: EvidenceKind): FacetSource {
  switch (k) {
    case 'ifc-property': return 'ifc';
    case 'geometry': return 'geometry';
    case 'model': case 'cache': return 'model';
    default: return 'rule';
  }
}

const sentence = (c: Consensus): string => `consensus of ${voters(c.evidence)} sources: ${Object.entries(c.support).sort((a, b) => b[1] - a[1]).map(([k, v]) => `${k} ${r2(v)}`).join(', ')}`;

/**
 * The facets after the sources have voted. Always adds the conflict fields where the file's own data disagrees with the answer
 * (`Conflict`, `AuthorValue`, `AuthorSource`; `LoadBearingConflict`, `LoadBearingAuthorValue`). In 'consensus' mode also takes the winner
 * where two or more sources vote; a facet a person decided is never voted on. Returns the set it was given when nothing changes.
 */
export function applyToFacets(f: ElementFacts, env: EvidenceEnv, mode: AnswerMode): FacetSet {
  const set = f.facets;
  if (!set) return {};
  const defs = facetDefs(env.schema);
  const all = collectEvidence(f, env, FACET_QUESTIONS);
  const next: FacetSet = { ...set };
  let changed = false;
  const isHuman = (r: FacetResult): boolean => HUMAN.has(r.source);

  // 1. the answers (consensus mode)
  const place = set.Placement;
  if (mode === 'consensus' && place && !isHuman(place)) {
    let r: FacetResult = place;
    const ex = all.get('Placement') ?? [];
    if (voters(ex) >= 2) {
      const c = consensusOf('Placement', ex);
      if (c.code && c.code !== r.code) {
        const top = topVoter(ex, c.code)!;
        const src = sourceOfKind(top.kind);
        r = { ...r, code: c.code, label: facetLabel(defs.Placement, c.code), confidence: r2(c.confidence), source: src, needsReview: c.conflict || c.confidence < defs.Placement.minConfidence, rationale: sentence(c), fields: { ...r.fields, Exposure: c.code, ExposureSource: src } };
        delete (r as { probabilities?: unknown }).probabilities;
        delete (r as { model?: unknown }).model;
      } else if (c.conflict && !r.needsReview) r = { ...r, needsReview: true, rationale: sentence(c) };
    }
    const lbev = all.get('LoadBearing') ?? [];
    if (voters(lbev) >= 2) {
      const c = consensusOf('LoadBearing', lbev);
      if (c.code !== null && c.code !== String(r.fields['LoadBearing'])) {
        const top = topVoter(lbev, c.code)!;
        r = { ...r, fields: { ...r.fields, LoadBearing: c.code === 'true', LoadBearingSource: sourceOfKind(top.kind) }, needsReview: r.needsReview || c.conflict };
      } else if (c.conflict && !r.needsReview) r = { ...r, needsReview: true };
    }
    if (r !== place) { next.Placement = r; changed = true; }
  }
  for (const q of ['Material', 'Trade'] as const) {
    const cur = next[q];
    if (mode !== 'consensus' || !cur || isHuman(cur)) continue;
    const ev = all.get(q) ?? [];
    if (voters(ev) < 2) continue;
    const c = consensusOf(q, ev);
    if (!c.code) continue;
    if (c.code !== cur.code) {
      const top = topVoter(ev, c.code)!;
      const r: FacetResult = { ...cur, code: c.code, label: facetLabel(defs[q], c.code), confidence: r2(c.confidence), source: sourceOfKind(top.kind), needsReview: c.conflict || c.confidence < defs[q].minConfidence, rationale: sentence(c) };
      delete (r as { probabilities?: unknown }).probabilities;
      delete (r as { model?: unknown }).model;
      next[q] = r;
      changed = true;
    } else if (c.conflict && !cur.needsReview) { next[q] = { ...cur, needsReview: true, rationale: sentence(c) }; changed = true; }
  }

  // 2. the conflict fields, against the answer as it now stands
  const facts: ElementFacts = { ...f, facets: next };
  const addFields = (facet: FacetId, fields: Record<string, FacetFieldValue>): void => {
    const cur = next[facet];
    if (!cur || isHuman(cur)) return;
    next[facet] = { ...cur, fields: { ...cur.fields, ...fields } };
    changed = true;
  };
  for (const c of conflictsOf(facts, env, FACET_QUESTIONS)) {
    if (c.question === 'LoadBearing') addFields('Placement', { LoadBearingConflict: true, LoadBearingAuthorValue: c.authorValue });
    else if (c.question === 'Placement' || c.question === 'Material' || c.question === 'Trade') addFields(c.question, { Conflict: true, AuthorValue: c.authorValue, AuthorSource: c.authorSource });
  }
  return changed ? next : set;
}

/**
 * The main code after the sources have voted. When an author reference maps to our codes the result gets `author` (the best reference, and
 * whether it disagrees with the discipline). In 'consensus' mode the winner replaces the answer where two or more sources vote; a result a
 * person decided is never voted on. Returns the result it was given when nothing changes.
 */
export function applyToResult(f: ElementFacts, env: EvidenceEnv, mode: AnswerMode): ClassifyResult | null {
  const r0 = f.result ?? null;
  if (!r0) return null;
  const map = env.map ?? DEFAULT_AUTHOR_MAP;
  const mapped = mappedOf(f.refs, map).filter((m) => m.rule?.discipline && env.schema.disciplines.some((d) => d.code === m.rule!.discipline));
  if (mapped.length === 0) return r0;
  if (HUMAN.has(r0.source)) return r0;
  let r: ClassifyResult = r0;
  const ev = classificationEvidence(f, env, mappedOf(f.refs, map));
  if (mode === 'consensus' && voters(ev) >= 2) {
    const c = consensusOf('Classification', ev);
    if (c.code && c.code !== r.discipline.code) {
      const top = topVoter(ev, c.code)!;
      const disc = env.schema.disciplines.find((d) => d.code === c.code)!;
      const via = mapped.find((m) => m.rule!.discipline === c.code && top.kind === 'author-ref' && refOrigin(m.ref) === top.origin)?.rule ?? null;
      const sub = via?.subDiscipline ? disc.subDisciplines.find((s) => s.code === via.subDiscipline) : disc.subDisciplines.length === 1 ? disc.subDisciplines[0] : undefined;
      const div = via?.division && divisionTitle(env.schema, via.division) ? via.division : null;
      const conf = r2(c.confidence);
      r = {
        id: r.id,
        discipline: { code: disc.code, label: disc.label, confidence: conf, probabilities: { [disc.code]: conf } },
        subDiscipline: sub ? { code: sub.code, label: sub.label, confidence: conf, probabilities: { [sub.code]: conf } } : null,
        masterformat: div ? { division: div, title: divisionTitle(env.schema, div)!, confidence: conf, probabilities: { [div]: conf } } : null,
        buildingElement: r.buildingElement,
        source: top.kind === 'model' ? 'model' : top.kind === 'cache' ? 'cache' : 'rules',
        needsReview: true,
        rationale: sentence(c),
        ...(r.signature ? { signature: r.signature } : {}),
      };
    } else if (c.conflict && !r.needsReview) r = { ...r, needsReview: true, rationale: sentence(c) };
  }
  const best = [...mapped].sort((a, b) => b.weight - a.weight)[0]!;
  const author = { code: best.ref.code, system: best.ref.system, conflict: best.rule!.discipline !== r.discipline.code };
  return { ...r, author };
}
