// Issue relations: the phrase of the top-bar search ("inspections same level as ABC-123", "RFI within 5 m of #12") as a RelationSpec.
// Conservative: the whole text must fit one of two patterns, else null and the bar searches as usual. Pure.
// Design: docs/design/issue-relations.md section 5.

import type { RelationName, RelationSpec } from './relationQuery';
import { PLAIN_WORD, typeLabel, typeWords } from './typeWords';

const WORD = '(?:inspections?|rfis?|punch(?:es| items?| list items?| lists?)?|work orders?|issues?|items?)';
const TYPES = `${WORD}(?:\\s*(?:,|and|or|/|&)\\s*${WORD})*`;
const LEAD = '^(?:(?:show|list|find|all|any|every|me|the)\\s+)*';
const SAME = new RegExp(`${LEAD}(${TYPES})\\s+(?:(?:that|which)\\s+(?:are|is)\\s+)?(?:(?:on|at|in|of|with)\\s+)?(?:the\\s+)?same\\s+(level|storey|floor|unit|part|cell|zone|system)\\s+(?:as|with|than)\\s+(.+)$`, 'i');
const NEAR = new RegExp(`${LEAD}(${TYPES})\\s+(?:(?:that|which)\\s+(?:are|is)\\s+)?(?:within|inside|under|closer than|up to)\\s+(\\d+(?:\\.\\d+)?)\\s*(?:m|meters?|metres?)\\b(\\s+(?:in|on)\\s+(?:the\\s+)?plan(?:\\s+view)?)?\\s+(?:of|from|to|around)\\s+(.+)$`, 'i');
const REF_TAIL = /\s+(?:inspection|rfi|punch|work order|issue|item)$/i;

const TYPE_OF: Array<[RegExp, string | null]> = [
  [/^inspections?$/i, 'Inspection'],
  [/^rfis?$/i, 'RFI'],
  [/^punch(?:es| items?| list items?| lists?)?$/i, 'Punch'],
  [/^work orders?$/i, 'Work order'],
  [/^(?:issues?|items?)$/i, null],
];

/** The topic types named by a list of type words; empty when any word means "any issue". */
function typesOf(list: string): string[] {
  const out: string[] = [];
  for (const w of list.split(/\s*(?:,|\band\b|\bor\b|\/|&)\s*/i).map((x) => x.trim()).filter(Boolean)) {
    const hit = TYPE_OF.find(([re]) => re.test(w));
    if (!hit) return [];
    if (hit[1] === null) return [];
    if (!out.includes(hit[1])) out.push(hit[1]);
  }
  return out;
}

const unquote = (s: string): string => s.replace(/^\s*(['"“‘])(.*)(['"”’])\s*$/, '$2').trim();

export interface RelationPhrase {
  spec: RelationSpec;
  /** Other readings of the reference, when the text ends in a type word ("ABC-123 inspection"): try them after `spec.ref`. */
  refAlts: string[];
  /** The phrase as a title: "Inspections on the same level as ABC-123". */
  title: string;
}

const REL_OF: Record<string, RelationName> = { level: 'level', storey: 'level', floor: 'level', unit: 'unit', part: 'part', cell: 'cell', zone: 'zone', system: 'system' };

/** A renamed type in the search text ("tasks" for "work orders", typeWords.ts), read back as the stored one. */
function readShown(text: string): string {
  let out = text;
  for (const [k, w] of Object.entries(typeWords())) {
    const word = w.trim();
    if (word && word.toLowerCase() !== PLAIN_WORD.toLowerCase()) out = out.replace(new RegExp(`\\b${word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?=s?\\s)`, 'gi'), k);
  }
  return out;
}

/** Parse a search text as a relation phrase; null when it is not one. */
export function parseRelationPhrase(text: string): RelationPhrase | null {
  const t = readShown(text.trim().replace(/\s+/g, ' ').replace(/[.?!]+$/, ''));
  if (t.length < 8 || t.length > 200) return null;
  let types: string[];
  let relation: RelationName;
  let within: number | undefined;
  let refText: string;
  let how: string;
  const s = SAME.exec(t);
  const n = s ? null : NEAR.exec(t);
  if (s) {
    types = typesOf(s[1]!);
    relation = REL_OF[s[2]!.toLowerCase()]!;
    refText = s[3]!;
    how = `on the same ${s[2]!.toLowerCase() === 'storey' || s[2]!.toLowerCase() === 'floor' ? 'level' : s[2]!.toLowerCase()} as`;
  } else if (n) {
    types = typesOf(n[1]!);
    const d = Number(n[2]);
    if (!(d > 0) || d > 100000) return null;
    within = d;
    relation = n[3] ? 'planDistance' : 'distance';
    refText = n[4]!;
    how = `within ${d} m${n[3] ? ' in plan' : ''} of`;
  } else return null;
  const ref = unquote(refText);
  if (!ref || ref.length > 120) return null;
  const alt = ref.replace(REF_TAIL, '').trim();
  const refAlts = alt && alt !== ref ? [alt] : [];
  const noun = types.length ? types.map((x) => (x === 'RFI' ? 'RFIs' : x === 'Punch' ? 'Punch items' : `${typeLabel(x)}s`)).join(' and ') : 'Issues';
  return { spec: { ref, relation, ...(within !== undefined ? { within } : {}), types }, refAlts, title: `${noun} ${how} ${ref}` };
}
