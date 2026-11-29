// Read-back from an IFC file: the XR_Classification and XR_<Facet> sets that our own save wrote, read from the element properties of the
// model as it was loaded (before the classifier writes anything into them). A classification whose Source is confirmed, corrected or
// human, and a facet whose Source is human, is a certified decision of an earlier review: it comes back as a decision with source "file".
// The saved time is Xray_Review.ReviewedAt when the file has it (the facet sets carry none; the element's ReviewedAt stands for them).
// The loader reads these sets in every props mode (model/ifcProps.ts, DECISION_PSET). No DOM.

import { CONCRETE_FACET_IDS } from './concrete/defs';
import { FACET_IDS } from './facets/defs';
import { propertyNames } from './schema';
import { HUMAN_FACET_SOURCE, UNSURE_CONFIDENCE } from './reviewLog';
import type { ReviewFacetState, ReviewState } from './reviewLog';
import type { ClassificationSchema } from './types';
import type { SceneModel } from '../types';

export const REVIEW_PSET = 'Xray_Review';

export interface FileClassification {
  globalId: string;
  state: ReviewState;
  unsure: boolean;
  /** ISO time from Xray_Review.ReviewedAt, or '' when the file has none. */
  time: string;
}

export interface FileFacet {
  globalId: string;
  facet: string;
  state: ReviewFacetState;
  unsure: boolean;
  time: string;
}

export interface FileDecisions {
  classification: Map<string, FileClassification>;
  /** Key `GlobalId|Facet`. */
  facets: Map<string, FileFacet>;
}

type Props = Record<string, string | number | boolean>;
const s = (v: unknown): string => (typeof v === 'string' ? v : '');

/** ReviewedAt as ISO: an IfcDateTime string, or the seconds of an IFC2X3 IfcTimeStamp. '' when it is neither. */
export function reviewedAtIso(v: unknown): string {
  if (typeof v === 'number' && Number.isFinite(v) && v > 0) return new Date(v * 1000).toISOString();
  if (typeof v === 'string' && v) {
    const t = Date.parse(/(?:Z|[+-]\d\d:?\d\d)$/.test(v) ? v : `${v}Z`);
    return Number.isNaN(t) ? '' : new Date(t).toISOString();
  }
  return '';
}

export const emptyFileDecisions = (): FileDecisions => ({ classification: new Map(), facets: new Map() });

export function readFileDecisions(model: Pick<SceneModel, 'elements'>, schema: ClassificationSchema): FileDecisions {
  const out = emptyFileDecisions();
  const pset = schema.psetName;
  const n = propertyNames(schema);
  const facetIds: readonly string[] = [...FACET_IDS, ...CONCRETE_FACET_IDS];
  for (const e of model.elements) {
    const p = e.props as Props | undefined;
    if (!p || !e.globalId) continue;
    let time: string | undefined;
    const timeOf = (): string => (time ??= reviewedAtIso(p[`${REVIEW_PSET}.ReviewedAt`]));
    const src = s(p[`${pset}.${n.source}`]);
    const disc = s(p[`${pset}.${n.discipline}`]);
    if ((src === 'confirmed' || src === 'corrected' || src === HUMAN_FACET_SOURCE) && disc) {
      const unsure = p[`${REVIEW_PSET}.Unsure`] === true;
      const conf = p[`${pset}.${n.confidence}`];
      out.classification.set(e.globalId, {
        globalId: e.globalId,
        state: { discipline: disc, subDiscipline: s(p[`${pset}.${n.subDiscipline}`]) || null, division: s(p[`${pset}.${n.masterformatDivision}`]) || null, source: src === 'corrected' ? 'corrected' : 'confirmed', confidence: unsure ? UNSURE_CONFIDENCE : typeof conf === 'number' && conf >= 1 ? conf : 1 },
        unsure,
        time: timeOf(),
      });
    }
    for (const f of facetIds) {
      if (s(p[`XR_${f}.Source`]) !== HUMAN_FACET_SOURCE) continue;
      const code = s(p[`XR_${f}.Code`]);
      if (!code) continue;
      const unsure = p[`XR_${f}.NeedsReview`] === true;
      out.facets.set(`${e.globalId}|${f}`, { globalId: e.globalId, facet: f, state: { code, source: HUMAN_FACET_SOURCE, confidence: unsure ? UNSURE_CONFIDENCE : 1 }, unsure, time: timeOf() });
    }
  }
  return out;
}

export const countFileDecisions = (d: FileDecisions): number => d.classification.size + d.facets.size;
