// The vote: sources give a code and a weight, the codes' support is combined, the winner and the conflict follow. Pure, no DOM.
//   S(c) = 1 - product(1 - w) over the sources that vote c;  winner = highest S;  confidence = S(win) x (1 - S(second));
//   conflict = S(second) >= 0.5.  One source alone gives its own weight. A source with weight 0 or no code (an unmapped value) never votes.
// Design: docs/design/classification-consensus.md, "B. Consensus, step 1".
import type { Consensus, Evidence, QuestionId } from '../evidenceTypes';

/** Fixed trust of the sources (the rest report their own confidence): the file's own property, and the weight of a source that guesses. */
export const TRUST_OWN_PROPERTY = 0.9;
/** The load-bearing answer of the decision model carries no probability of its own: it votes with this weight. */
export const WEIGHT_MODEL_YES_NO = 0.65;

const r4 = (n: number): number => Math.round(n * 1e4) / 1e4;

/** Does this evidence vote? */
export const votes = (e: Evidence): boolean => e.code !== null && e.weight > 0 && !e.unmapped;

/** Support per code: S(c) = 1 - product(1 - w). */
export function supportOf(evidence: readonly Evidence[]): Record<string, number> {
  const miss = new Map<string, number>();
  for (const e of evidence) if (votes(e)) miss.set(e.code!, (miss.get(e.code!) ?? 1) * (1 - Math.min(1, e.weight)));
  const out: Record<string, number> = {};
  for (const [c, m] of miss) out[c] = r4(1 - m);
  return out;
}

/** The consensus of the evidence of one question. Ties go to the code that was voted first (the order of the evidence). */
export function consensusOf(question: QuestionId, evidence: readonly Evidence[]): Consensus {
  const support = supportOf(evidence);
  const ranked = Object.entries(support).sort((a, b) => b[1] - a[1]);
  const win = ranked[0];
  const second = ranked[1];
  return {
    question,
    code: win ? win[0] : null,
    confidence: win ? r4(win[1] * (1 - (second ? second[1] : 0))) : 0,
    support,
    conflict: !!second && second[1] >= 0.5,
    evidence: [...evidence],
  };
}

/** How many sources vote for something. */
export const voters = (evidence: readonly Evidence[]): number => evidence.filter(votes).length;

/** The voting source with the highest weight among those that gave `code`. */
export function topVoter(evidence: readonly Evidence[], code: string): Evidence | undefined {
  let best: Evidence | undefined;
  for (const e of evidence) if (votes(e) && e.code === code && (!best || e.weight > best.weight)) best = e;
  return best;
}
