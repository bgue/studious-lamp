// CSV headers of format 2 (design: docs/design/issue-import-v2.md, section CSV). Pure.
//   `Set.Name`                      a property (text): version 1, left to importMap
//   `Set.Name [number]`             a typed property; words: number, date, yes/no, boolean, url, person, text, private. `[number, private]`, `[number EUR]` (a unit)
//   `link`, `link.<Label>`          a link; `link.A-201 [document]` gives the kind
//   `issue.<Label>`                 a link to another issue; the cell is `source:externalId`
// Header words are matched case and punctuation insensitively for the version 1 fields only; property and link headers keep their spelling.

import type { PropMetaType } from './fieldTypes';

export interface PropHeader { kind: 'prop'; set?: string; name: string; type?: PropMetaType; unit?: string; private: boolean }
export interface LinkHeader { kind: 'link'; label?: string; linkKind?: string }
export interface IssueLinkHeader { kind: 'issue'; label?: string; linkKind?: string }
export type V2Header = PropHeader | LinkHeader | IssueLinkHeader;

const TYPE_WORDS: Readonly<Record<string, PropMetaType>> = { text: 'text', number: 'number', date: 'date', 'yes/no': 'boolean', boolean: 'boolean', url: 'url', person: 'person' };
const BRACKET = /\s*\[([^\]]*)\]\s*$/;

/** Read the bracket of a header: type, unit, private and the remaining words (a link kind). Null when it has no bracket. */
function bracketOf(h: string): { base: string; type?: PropMetaType; unit?: string; private: boolean; others: string[] } | null {
  const m = BRACKET.exec(h);
  if (!m) return null;
  const base = h.slice(0, m.index).trim();
  let type: PropMetaType | undefined, unit: string | undefined, priv = false;
  const others: string[] = [];
  for (const part of m[1]!.split(',').map((x) => x.trim()).filter(Boolean)) {
    const [first = '', ...rest] = part.split(/\s+/);
    const w = first.toLowerCase();
    if (w === 'private') priv = true;
    else if (TYPE_WORDS[w] && type === undefined) { type = TYPE_WORDS[w]; if (rest.length) unit = rest.join(' ').slice(0, 20); }
    else others.push(part);
  }
  return { base, ...(type ? { type } : {}), ...(unit ? { unit } : {}), private: priv, others };
}

/** What a header is in format 2, or null for a header of version 1. */
export function parseV2Header(header: string): V2Header | null {
  const h = header.trim();
  const b = bracketOf(h);
  const base = b ? b.base : h;
  const lower = base.toLowerCase();
  // the work estimate of the issue (top-level `estimate` in JSON): a property, not a link to an issue called "estimate"
  if (lower === 'issue.estimate') return { kind: 'prop', set: 'Issue', name: 'Estimate', private: b?.private ?? false };
  if (lower === 'link' || lower.startsWith('link.')) {
    const label = lower === 'link' ? '' : base.slice(5).trim();
    const kind = (b?.others[0] ?? '').trim();
    return { kind: 'link', ...(label ? { label } : {}), ...(kind ? { linkKind: kind.slice(0, 40) } : {}) };
  }
  if (lower.startsWith('issue.') && base.length > 6) {
    const kind = (b?.others[0] ?? '').trim();
    return { kind: 'issue', label: base.slice(6).trim(), ...(kind ? { linkKind: kind.slice(0, 40) } : {}) };
  }
  // a typed property needs a bracket with a type or `private`; any other bracket is part of a version 1 header
  if (b && (b.type || b.private) && !b.others.length && base) {
    const dot = base.indexOf('.');
    const set = dot > 0 ? base.slice(0, dot).trim() : '';
    const name = (dot > 0 ? base.slice(dot + 1) : base).trim();
    if (!name) return null;
    return { kind: 'prop', ...(set ? { set } : {}), name, ...(b.type ? { type: b.type } : {}), ...(b.unit ? { unit: b.unit } : {}), private: b.private };
  }
  return null;
}

/** The v2 headers of a header row: column name -> what it is. */
export function v2Headers(columns: readonly string[]): Map<string, V2Header> {
  const out = new Map<string, V2Header>();
  for (const c of columns) {
    const h = parseV2Header(c);
    if (h) out.set(c, h);
  }
  return out;
}
