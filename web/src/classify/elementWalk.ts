// The By element review: one walk item per element, one card with every question about it (the classification, the facets, the concrete
// sets). Pure, no DOM. The design is docs/design/classification-consensus.md, part A; the shared types are evidenceTypes.ts.
//
//   - `buildElementItems` makes the items (key `el:<globalId>`, `rows` on each) in the order `review`, `location` or `systems`.
//   - `cardRowsOf` makes the rows of one card, with their state, answer, confidence, source and rationale.
//   - `classRowState`, `facetRowState`: the state of one row. A card is verified (derived, stored nowhere) when the classification is
//     decided and no row is in doubt: reviewService.ts uses the same functions.
//   - `setEvidenceHost` / `getEvidenceHost`: the "who said" source of the card (re-exported from evidence/host.ts, where the service registers).

import type { CardRowRef, CardRowState, EvidenceHost, QuestionId } from './evidenceTypes';
import { getEvidenceHost as getHost, setEvidenceHost as setHost } from './evidence/host';
import { REVIEWED_FACETS, isHumanFacet } from './facetWalk';
import type { FacetEntry, FacetLike } from './facetWalk';
import { overallConfidence } from './review';
import { chainOrder, sweepOrder } from './reviewWalk';
import type { FacetRef, WalkElement, WalkItem, WalkOrder } from './reviewWalk';
import type { ReviewVia } from './reviewLog';
import type { ReviewManager } from './reviewService';
import type { ClassifyResult } from './types';

// ------------------------------------------------------------ the evidence host

// One registry for the whole viewer (src/classify/evidence/host.ts): the classify service registers itself there when a model is set.
export { getEvidenceHost } from './evidence/host';
/** Register the source of the "who said" cell (null removes it). Without a host the cell stays empty. */
export function setEvidenceHost(h: EvidenceHost | null): void {
  setHost(h);
}

// ------------------------------------------------------------ orders

export const ELEMENT_ORDERS = ['review', 'location', 'systems'] as const;
export type ElementOrder = (typeof ELEMENT_ORDERS)[number];

/** The walk order as the By element kind reads it: `type` is not offered and falls back to `review`. */
export const elementOrderOf = (o: WalkOrder): ElementOrder => (o === 'type' ? 'review' : o);

/** The key of an element item. */
export const elementItemKey = (globalId: string): string => `el:${globalId}`;
export const isElementItem = (it: { key: string; rows?: unknown }): boolean => it.rows !== undefined;

// ------------------------------------------------------------ row state

const isCommitted = (r: ClassifyResult): boolean => r.source === 'confirmed' || r.source === 'corrected';

/** The state of the classification row. Stale: the element changed since it was decided. */
export function classRowState(r: ClassifyResult, stale: boolean): CardRowState {
  if (stale) return 'doubt';
  if (isCommitted(r)) return r.unsure === true || r.needsReview ? 'doubt' : 'decided';
  return r.needsReview ? 'doubt' : 'auto';
}

/** The state of a facet or concrete row. A person's sure decision is decided; a guess of a person is still in doubt. */
export function facetRowState(f: FacetLike, stale: boolean): CardRowState {
  if (stale) return 'doubt';
  if (isHumanFacet(f)) return f.confidence < 1 ? 'doubt' : 'decided';
  return f.needsReview ? 'doubt' : 'auto';
}

/** Verified: the classification is decided and no row is in doubt (a stale element has a doubt row). */
export const isVerifiedRows = (rows: readonly CardRowRef[]): boolean => rows[0]?.family === 'class' && rows[0].state === 'decided' && !rows.some((r) => r.state === 'doubt');

// ------------------------------------------------------------ the source of the cards

/** What the cards need of the service. */
export interface ElementSource {
  resultOf(globalId: string): ClassifyResult | undefined;
  /** The facet and concrete results of an element (any order). */
  facetsOf(globalId: string): readonly FacetEntry[];
  /** The questions of the element whose decision is stale: `''` is the classification, else a facet id. Undefined or empty: none. */
  staleOf?(globalId: string): readonly string[] | undefined;
}

const facetOrder = new Map(REVIEWED_FACETS.map((id, i) => [id, i]));
const orderOf = (id: string): number => facetOrder.get(id) ?? REVIEWED_FACETS.length;

/** The facet entries in the order of the card. */
function sortedEntries(entries: readonly FacetEntry[]): readonly FacetEntry[] {
  if (entries.length < 2) return entries;
  let sorted = true;
  for (let i = 1; i < entries.length; i++) if (orderOf(entries[i - 1]!.ref.id) > orderOf(entries[i]!.ref.id)) { sorted = false; break; }
  return sorted ? entries : [...entries].sort((a, b) => orderOf(a.ref.id) - orderOf(b.ref.id));
}

const loadBearingOf = (f: FacetLike): { value: boolean; source: string } | null => {
  const fields = (f as FacetLike & { fields?: Record<string, unknown> }).fields;
  const v = fields?.['LoadBearing'];
  if (typeof v !== 'boolean') return null;
  const s = fields?.['LoadBearingSource'];
  return { value: v, source: typeof s === 'string' ? s : '' };
};

const isStale = (stale: readonly string[] | undefined, q: string): boolean => !!stale && stale.length > 0 && stale.includes(q);

/** The refs of the rows of one element (no text), in card order, with the number of rows in doubt and the lowest confidence among them. */
function scanRows(src: ElementSource, globalId: string, r: ClassifyResult): { rows: CardRowRef[]; doubt: number; minConf: number } {
  const stale = src.staleOf?.(globalId);
  const cs = isStale(stale, '');
  const first = classRowState(r, cs);
  const rows: CardRowRef[] = [{ question: 'Classification', family: 'class', state: first }];
  let doubt = 0;
  let minConf = 1;
  if (first === 'doubt') { doubt++; minConf = cs ? 0 : overallConfidence(r); }
  for (const e of sortedEntries(src.facetsOf(globalId))) {
    const fs = isStale(stale, e.ref.id);
    const state = facetRowState(e.result, fs);
    rows.push({ question: e.ref.id as QuestionId, family: e.ref.family, state });
    if (state === 'doubt') { doubt++; const c = fs ? 0 : e.result.confidence; if (c < minConf) minConf = c; }
    if (e.ref.id === 'Placement' && loadBearingOf(e.result)) rows.push({ question: 'LoadBearing', family: 'field', state: 'auto' });
  }
  return { rows, doubt, minConf };
}

/** The refs of the rows of one element (no text), in card order. The first is always the classification. */
export const cardRowRefs = (src: ElementSource, globalId: string, r: ClassifyResult): CardRowRef[] => scanRows(src, globalId, r).rows;

// ------------------------------------------------------------ the items

export interface ElementFilters {
  /** Any row in doubt. */
  needsReview?: boolean;
  /** Not verified. */
  unconfirmed?: boolean;
  /** Only this discipline code. */
  discipline?: string;
  /** Any row committed or decided as a guess. */
  unsure?: boolean;
  onlySkipped?: boolean;
}

export interface ElementWalkInput extends ElementSource {
  elements: readonly WalkElement[];
  order: ElementOrder;
  filters?: ElementFilters;
  skipped?: { has(globalId: string): boolean };
}

const cmp = (a: string, b: string): number => (a < b ? -1 : a > b ? 1 : 0);

interface Entry {
  e: WalkElement;
  r: ClassifyResult;
  rows: CardRowRef[];
  doubt: number;
  minConf: number;
}

/**
 * One item per classified element, with the rows of its card.
 *   review    the elements with a row in doubt first: the lowest confidence over the rows in doubt, then more rows in doubt, then the
 *             location sweep; the elements with no row in doubt last, in the sweep
 *   location  storey by storey, a serpentine sweep inside each storey
 *   systems   per distribution system, along the run
 */
export function buildElementItems(input: ElementWalkInput): WalkItem[] {
  const f = input.filters ?? {};
  const scope: Entry[] = [];
  for (const e of input.elements) {
    const r = input.resultOf(e.globalId);
    if (!r) continue;
    if (f.discipline && r.discipline.code !== f.discipline) continue;
    if (f.onlySkipped && !(input.skipped?.has(e.globalId) ?? false)) continue;
    const { rows, doubt, minConf } = scanRows(input, e.globalId, r);
    if (f.needsReview && doubt === 0) continue;
    if (f.unconfirmed && isVerifiedRows(rows)) continue;
    if (f.unsure && !(r.unsure === true || (input.facetsOf(e.globalId).some((x) => isHumanFacet(x.result) && x.result.confidence < 1)))) continue;
    scope.push({ e, r, rows, doubt, minConf });
  }
  const byGid = new Map<string, Entry>();
  for (const x of scope) byGid.set(x.e.globalId, x);

  let ordered: Entry[];
  if (input.order === 'systems') {
    const groups = new Map<string, WalkElement[]>();
    for (const x of scope) (groups.get(x.e.system) ?? groups.set(x.e.system, []).get(x.e.system)!).push(x.e);
    const names = [...groups.keys()].sort((a, b) => (a === '' ? 1 : b === '' ? -1 : cmp(a, b)));
    ordered = [];
    for (const n of names) for (const e of chainOrder(groups.get(n)!)) ordered.push(byGid.get(e.globalId)!);
  } else {
    ordered = sweepOrder(scope.map((x) => x.e)).map((e) => byGid.get(e.globalId)!);
    if (input.order === 'review') {
      ordered = ordered.sort((a, b) => (a.doubt > 0 ? 0 : 1) - (b.doubt > 0 ? 0 : 1) || (a.doubt > 0 ? a.minConf - b.minConf || b.doubt - a.doubt : 0)); // Array.sort is stable: the sweep stays inside a tie
    }
  }
  return ordered.map((x): WalkItem => ({
    key: elementItemKey(x.e.globalId),
    title: `${x.e.ifcClass}: ${x.e.name || x.e.tag || x.e.globalId}`,
    ifcClass: x.e.ifcClass,
    storeyName: x.e.storeyName,
    system: x.e.system,
    discipline: x.r.discipline.code,
    elements: [x.e],
    rows: x.rows,
  }));
}

// ------------------------------------------------------------ the card

/** One row of a card, with what the table shows. */
export interface CardRow extends CardRowRef {
  /** The question as the card says it ("Classification", "Placement", "Concrete Element", "Load-bearing"). */
  name: string;
  /** The facet or concrete set of the row; absent on the classification row and on a field. */
  ref?: FacetRef;
  /** The proposed code: on the classification row `discipline|subDiscipline|division`. */
  code: string;
  /** The answer as text: code and label (the classification row: the three codes with their labels). */
  answer: string;
  /** Null when the row has no confidence of its own (a field). */
  confidence: number | null;
  source: string;
  rationale: string;
  stale: boolean;
  unsure: boolean;
  needsReview: boolean;
}

const when = (iso: string): string => (iso.length >= 16 ? `${iso.slice(0, 10)} ${iso.slice(11, 16)}` : iso);

/** Where a classification result came from, as text. */
export function classSourceText(res: ClassifyResult): string {
  return res.source === 'model' ? `model ${res.model ?? ''}` : res.source === 'cache' ? `model ${res.model ?? ''} (cached)` : res.source === 'rules' ? 'rule' : res.source === 'manual' ? 'manual' : `${res.source}${res.unsure ? ' (unsure)' : ''} by ${res.confirmedBy ?? '?'}, ${when(res.confirmedAt ?? '')}`;
}

/** Where a facet result came from, as text. */
export function facetSourceText(r: FacetLike): string {
  return r.source === 'human' ? `human${r.confidence < 1 ? ' (unsure)' : ''}` : r.source === 'model' ? `model ${r.model ?? ''}` : r.source;
}

export const questionName = (q: string): string => (q === 'LoadBearing' ? 'Load-bearing' : q.replace(/^Concrete(?=[A-Z])/, 'Concrete '));

/** The rows of the card of one element, with their text. Empty when the element has no result. */
export function cardRowsOf(src: ElementSource, globalId: string): CardRow[] {
  const r = src.resultOf(globalId);
  if (!r) return [];
  const stale = src.staleOf?.(globalId);
  const cs = isStale(stale, '');
  const out: CardRow[] = [];
  const parts = [r.discipline, r.subDiscipline, r.masterformat ? { code: r.masterformat.division, label: r.masterformat.title } : null];
  out.push({
    question: 'Classification', family: 'class', state: classRowState(r, cs), name: 'Classification',
    code: `${r.discipline.code}|${r.subDiscipline?.code ?? ''}|${r.masterformat?.division ?? ''}`,
    answer: parts.filter((p): p is { code: string; label: string } => !!p).map((p) => `${p.code} ${p.label}`).join(' / '),
    confidence: overallConfidence(r), source: classSourceText(r), rationale: r.rationale ?? '', stale: cs, unsure: r.unsure === true, needsReview: r.needsReview,
  });
  for (const e of sortedEntries(src.facetsOf(globalId))) {
    const f = e.result;
    const fs = isStale(stale, e.ref.id);
    out.push({
      question: e.ref.id as QuestionId, family: e.ref.family, state: facetRowState(f, fs), name: questionName(e.ref.id), ref: e.ref,
      code: f.code, answer: `${f.code} ${f.label}`, confidence: f.confidence, source: facetSourceText(f), rationale: f.rationale ?? '', stale: fs,
      unsure: isHumanFacet(f) && f.confidence < 1, needsReview: f.needsReview,
    });
    const lb = e.ref.id === 'Placement' ? loadBearingOf(f) : null;
    if (lb) {
      out.push({
        question: 'LoadBearing', family: 'field', state: 'auto', name: questionName('LoadBearing'), code: String(lb.value), answer: lb.value ? 'Load-bearing' : 'Not load-bearing',
        confidence: null, source: lb.source, rationale: '', stale: false, unsure: false, needsReview: false,
      });
    }
  }
  return out;
}

/** The rows that take a decision (not the display-only fields). */
export const decidingRows = (rows: readonly CardRow[]): CardRow[] => rows.filter((r) => r.family !== 'field');

/** The row to focus first: the first one in doubt, else the first row. */
export function firstFocus(rows: readonly CardRow[]): string | null {
  const d = decidingRows(rows);
  return (d.find((r) => r.state === 'doubt') ?? d[0])?.question ?? null;
}

/** The answers of the rows that take a decision, as one string: two elements with the same string are "like this". */
export const answersKey = (rows: readonly CardRow[]): string => decidingRows(rows).map((r) => `${r.question}=${r.code}`).join('|');

/** "Who said" of one row as one line, from the evidence host. Empty when there is no host or no evidence. Never throws. */
export function whoSaid(globalId: string, question: string): string {
  const h = getHost();
  if (!h) return '';
  try {
    const ev = h.evidenceOf(globalId, question as QuestionId);
    if (!ev || ev.length === 0) return '';
    const shown = ev.slice(0, 3).map((e) => `${e.origin}${e.label ? `: ${e.label}` : ''}${e.unmapped ? ' (unmapped)' : ''}`);
    const more = ev.length > 3 ? ` +${ev.length - 3}` : '';
    const conflict = h.consensusOf(globalId, question as QuestionId)?.conflict ? ' [conflict]' : '';
    return `${shown.join('; ')}${more}${conflict}`;
  } catch {
    return '';
  }
}

/** The text of the fold line on a phone: "5 automatic: CONC, INT, …" (the codes of the rows that need no decision). */
export function autoFoldText(rows: readonly CardRow[]): string {
  const a = decidingRows(rows).filter((r) => r.state === 'auto');
  if (a.length === 0) return '';
  const codes = a.map((r) => (r.family === 'class' ? r.code.split('|')[0]! : r.code));
  return `${a.length} automatic: ${codes.slice(0, 4).join(', ')}${codes.length > 4 ? ', …' : ''}`;
}

// ------------------------------------------------------------ accept

/** A row of the card changed by hand and waiting for Accept: the codes of the class row, or the code of a facet row. */
export interface CardEdit {
  codes?: { discipline?: string; subDiscipline?: string | null; masterformat?: string | null };
  code?: string;
  via?: ReviewVia;
  /** What the card shows for the edit. */
  text: string;
}

/**
 * One element's card into the pending set. The classification row always (confirm, or its edit); a facet or concrete row when it is in
 * doubt or was edited; automatic rows are not committed unless edited; fields never. Everything shares the item `el:<GlobalId>`, so
 * `undoPending` takes the whole card back, and a commit holds 1 change and n facet changes. Returns the number of rows it proposed.
 * On an error nothing of this element stays pending and the error is thrown again.
 */
export function acceptCardRows(review: Pick<ReviewManager, 'propose' | 'proposeFacet' | 'undoPending'>, globalId: string, rows: readonly CardRow[], edits: ReadonlyMap<string, CardEdit>, o: { comment?: string; unsure?: boolean } = {}): number {
  const item = elementItemKey(globalId);
  const base = { item, ...(o.comment ? { comment: o.comment } : {}), ...(o.unsure ? { unsure: true as const } : {}) };
  let n = 0;
  try {
    for (const row of rows) {
      if (row.family === 'field') continue;
      const edit = edits.get(row.question);
      if (row.family === 'class') {
        if (edit?.codes) n += review.propose([globalId], { ...base, action: 'correct', codes: edit.codes, ...(edit.via ? { via: edit.via } : {}) }).length;
        else n += review.propose([globalId], { ...base, action: 'confirm' }).length;
      } else if (row.ref && (row.state === 'doubt' || edit)) {
        const code = edit?.code;
        if (review.proposeFacet(row.ref, globalId, { ...base, action: code !== undefined ? 'correct' : 'confirm', ...(code !== undefined ? { code } : {}), ...(edit?.via ? { via: edit.via } : {}) })) n++;
      }
    }
  } catch (e) {
    review.undoPending(item);
    throw e;
  }
  return n;
}
