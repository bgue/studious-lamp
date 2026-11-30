// A review package element as the classifier's own results: the Discipline value as a ClassifyResult, the facets as FacetResult and
// ConcreteFacetResult. Used by the viewer (a package opens as proposals) and by `xray-classify apply --write-ifc` (the same properties
// the viewer would save). Pure, no DOM. Design: classification-offline.md sections 5 and 7.1.

import { CONCRETE_FACET_IDS, CONCRETE_FIELDS, METHOD_CODES, REINFORCEMENT_CODES, ROLE_CODES, labelOf } from './concrete/defs';
import type { ConcreteFacetId, ConcreteSet } from './concrete/defs';
import { FACET_IDS, facetLabel } from './facets/defs';
import type { FacetDefs, FacetId, FacetSet, FacetSource } from './facets/defs';
import { divisionTitle, findDiscipline, findSub, propertyNames } from './schema';
import type { XrcElement, XrcFacetValue } from './xrcPackage';
import type { ClassificationSchema, ClassifyResult, ResultSource } from './types';

const SOURCES: ReadonlySet<string> = new Set<FacetSource>(['rule', 'model', 'geometry', 'ifc', 'manual', 'batch-learned', 'human']);
const facetSource = (s: string): FacetSource => (SOURCES.has(s) ? (s as FacetSource) : 'rule');

/** The result source of a Discipline value: a package value that a person decided is `manual`; the rest keep the machine's source. */
function resultSource(s: string): ResultSource {
  return s === 'manual' || s === 'confirmed' || s === 'corrected' || s === 'model' || s === 'cache' ? (s as ResultSource) : 'rules';
}

const concreteLabel = (facet: ConcreteFacetId, code: string): string =>
  labelOf(facet === 'ConcreteElement' ? ROLE_CODES : facet === 'ConcreteMethod' ? METHOD_CODES : facet === 'ConcreteReinforcement' ? REINFORCEMENT_CODES : [], code);

const probs = (v: XrcFacetValue): Record<string, number> => ({ [v.code]: v.confidence, ...Object.fromEntries(v.alternatives) });

/** The Discipline value of a package element as a result of the schema, or null when the element has none or its code is not in the schema. */
export function disciplineResult(el: XrcElement, schema: ClassificationSchema): ClassifyResult | null {
  const v = el.facets['Discipline'];
  if (!v) return null;
  const d = findDiscipline(schema, v.code);
  if (!d) return null;
  const n = propertyNames(schema);
  const subCode = v.fields[n.subDiscipline];
  const s = typeof subCode === 'string' ? findSub(d, subCode) : undefined;
  const div = v.fields[n.masterformatDivision];
  const title = typeof div === 'string' ? (typeof v.fields[n.masterformatTitle] === 'string' ? (v.fields[n.masterformatTitle] as string) : divisionTitle(schema, div)) : undefined;
  const section = v.fields[n.masterformatSection];
  return {
    id: el.globalId,
    discipline: { code: d.code, label: d.label, confidence: v.confidence, probabilities: probs(v) },
    subDiscipline: s ? { code: s.code, label: s.label, confidence: v.confidence, probabilities: { [s.code]: v.confidence } } : null,
    masterformat: typeof div === 'string' && title ? { division: div, title, confidence: v.confidence, probabilities: { [div]: v.confidence }, ...(typeof section === 'string' ? { section } : {}) } : null,
    buildingElement: typeof div === 'string' ? 1 : 0,
    source: resultSource(v.source),
    needsReview: v.needsReview,
    ...(v.rationale ? { rationale: v.rationale } : {}),
  };
}

/** The facet and concrete values of a package element. */
export function facetSets(el: XrcElement, defs: FacetDefs): { facets: FacetSet; concrete: ConcreteSet } {
  const facets: FacetSet = {};
  for (const f of FACET_IDS) {
    const v = el.facets[f];
    if (!v) continue;
    facets[f] = {
      facet: f as FacetId, code: v.code, label: facetLabel(defs[f], v.code), confidence: v.confidence, source: facetSource(v.source), needsReview: v.needsReview,
      fields: { ...v.fields }, ...(v.alternatives.length ? { probabilities: probs(v) } : {}), ...(v.rationale ? { rationale: v.rationale } : {}),
    };
  }
  const concrete: ConcreteSet = {};
  for (const f of CONCRETE_FACET_IDS) {
    const v = el.facets[f];
    if (!v) continue;
    const known = new Set(CONCRETE_FIELDS[f].map(([k]) => k));
    concrete[f] = {
      facet: f, code: v.code, label: concreteLabel(f, v.code), confidence: v.confidence, source: facetSource(v.source), needsReview: v.needsReview,
      fields: Object.fromEntries(Object.entries(v.fields).filter(([k]) => known.has(k))), ...(v.rationale ? { rationale: v.rationale } : {}),
    };
  }
  return { facets, concrete };
}
