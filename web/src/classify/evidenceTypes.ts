// Evidence, consensus and the By element review card: the shared contract between the element walk (src/classify/elementWalk.ts,
// src/plugins/classifyReview.ts) and the evidence collection (src/classify/evidence/*, src/classify/service.ts).
// docs/design/classification-consensus.md. Types only.
import type { FacetId } from './facets/defs';
import type { ConcreteFacetId } from './concrete/defs';

/** A question the card asks about one element. 'Classification' is the main code (discipline, sub-discipline, division). */
export type QuestionId = 'Classification' | FacetId | 'LoadBearing' | ConcreteFacetId;

/** Where one opinion came from. */
export type EvidenceKind = 'ifc-property' | 'author-ref' | 'rule' | 'geometry' | 'model' | 'cache';

/** One source's opinion on one question for one element. */
export interface Evidence {
  question: QuestionId;
  kind: EvidenceKind;
  /** The code in our scheme, or null when the source has a value that maps to nothing (then `unmapped` is true). */
  code: string | null;
  /** Human text: the code's label, or the author's own value as written (e.g. "Ss_25_10_30 Timber framed walls"). */
  label: string;
  /** 0..1: the source's confidence times its fixed trust. 0 for an unmapped value (it never votes). */
  weight: number;
  /** Where exactly: e.g. "Pset_WallCommon.IsExternal", "Uniclass 2015 Ss_25_10_30", "rule: class IfcWall", "geometry". */
  origin: string;
  unmapped?: true;
}

/** The outcome of the evidence for one question of one element. */
export interface Consensus {
  question: QuestionId;
  /** The winning code (highest support), or null when no source voted. */
  code: string | null;
  /** S(win) × (1 − S(second)). */
  confidence: number;
  /** Support per code: S(c) = 1 − Π(1 − w) over the sources voting c. */
  support: Record<string, number>;
  /** S(second) ≥ 0.5: two sources disagree strongly. */
  conflict: boolean;
  evidence: Evidence[];
}

/** A disagreement between the file's own data (an IFC property or the author's classification) and our answer. */
export interface ConflictRecord {
  globalId: string;
  question: QuestionId;
  /** The author's value as written. */
  authorValue: string;
  /** E.g. "Pset_WallCommon.IsExternal" or "Uniclass 2015". */
  authorSource: string;
  ourCode: string;
  confidence: number;
}

/** A classification reference the author put in the IFC (IfcRelAssociatesClassification). Never one our own save wrote. */
export interface AuthorRef {
  /** The classification system's name or source, e.g. "Uniclass 2015". */
  system: string;
  /** The identification, e.g. "Ss_25_10_30". */
  code: string;
  /** The reference's name, e.g. "Timber framed wall systems"; may be empty. */
  name: string;
}

/** How a row of the By element card stands. */
export type CardRowState = 'doubt' | 'auto' | 'decided';

/** One row of the By element card. */
export interface CardRowRef {
  question: QuestionId;
  /** class: the main code; facet: a classification facet; concrete: a concrete facet; field: a field shown under a facet (LoadBearing). */
  family: 'class' | 'facet' | 'concrete' | 'field';
  state: CardRowState;
}

/** Answers the question "who said what" for the card. Registered by the classify service when evidence is available. */
export interface EvidenceHost {
  evidenceOf(globalId: string, question: QuestionId): Evidence[];
  consensusOf(globalId: string, question: QuestionId): Consensus | null;
}

/** How each answer is chosen. 'first': the first reliable source (the chain of today). 'consensus': all sources vote. */
export type AnswerMode = 'first' | 'consensus';
