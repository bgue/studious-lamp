// Several sources in one list (format 2). Pure: no DOM. The declared sources of a document (`source`, then `sources`), the source an
// issue names, and the counting of rows per source. One place, used by the validator, the parser and the planner.

import type { SourceEntry } from './fieldTypes';

export const SOURCE_LIMITS = { maxSources: 50, nameChars: 80 } as const;

const lower = (s: string): string => s.trim().toLowerCase();
const isObj = (v: unknown): v is Record<string, unknown> => v !== null && typeof v === 'object' && !Array.isArray(v);
const text = (v: unknown): string | undefined => (typeof v === 'string' && v ? v : undefined);

function entryOf(v: unknown): SourceEntry | null {
  if (!isObj(v) || typeof v['name'] !== 'string' || !v['name'].trim()) return null;
  return {
    name: v['name'].trim(),
    ...(text(v['system']) ? { system: text(v['system'])! } : {}), ...(text(v['exported']) ? { exported: text(v['exported'])! } : {}),
    ...(text(v['recordUrl']) ? { recordUrl: text(v['recordUrl'])!.trim() } : {}), ...(v['complete'] === true ? { complete: true } : {}),
  };
}

export interface DeclaredSources {
  /** The source of an issue that names none: `source`, else the only entry of `sources`; undefined when the file declares several and no `source`. */
  fallback?: SourceEntry;
  /** Every declared source, `source` first. Names are unique case-insensitively (a repeat is dropped; the validator reports it). */
  all: SourceEntry[];
}

/** The sources a parsed document declares. Tolerant: a malformed entry is left out (the schema check reports it). */
export function declaredSources(doc: unknown): DeclaredSources {
  const all: SourceEntry[] = [];
  if (!isObj(doc)) return { all };
  const seen = new Set<string>();
  const add = (e: SourceEntry | null): SourceEntry | null => {
    if (!e || seen.has(lower(e.name))) return null;
    seen.add(lower(e.name));
    all.push(e);
    return e;
  };
  const top = add(entryOf(doc['source']));
  const list = Array.isArray(doc['sources']) ? doc['sources'] : [];
  for (const v of list) add(entryOf(v));
  const fallback = top ?? (all.length === 1 ? all[0] : undefined);
  return { ...(fallback ? { fallback } : {}), all };
}

export const findSource = (d: DeclaredSources, name: string): SourceEntry | undefined => d.all.find((e) => lower(e.name) === lower(name));

/** A name of the file shown in a problem: control characters out, cut to the name limit. */
const shown = (s: string): string => s.replace(/[\u0000-\u001f\u007f]/g, ' ').slice(0, SOURCE_LIMITS.nameChars);
const names = (d: DeclaredSources): string => d.all.map((e) => shown(e.name)).join(', ');

/** The source an issue of a format 2 document has: its declared spelling, or the problem that makes the issue invalid. */
export function issueSource(it: Record<string, unknown>, d: DeclaredSources): { name?: string; explicit?: boolean; problem?: string } {
  const v = it['source'];
  if (v !== undefined) {
    if (typeof v !== 'string' || !v.trim()) return { problem: 'must be the name of a declared source' };
    const e = findSource(d, v);
    if (!e) return { problem: `source "${shown(v)}" is not declared in source or sources (${names(d)})` };
    return { name: e.name, explicit: true };
  }
  if (d.fallback) return { name: d.fallback.name };
  if (d.all.length === 0) return {};
  return { problem: `names no source; the file declares several: ${names(d)}` };
}

/** Rows per source in order of first appearance, names case-folded to the first spelling. `of` gives the source of a row (empty: the default). */
export function countSources<R>(rows: readonly R[], of: (r: R) => string, fallback: string): Array<{ name: string; rows: number }> {
  const by = new Map<string, { name: string; rows: number }>();
  for (const r of rows) {
    const n = of(r).trim() || fallback;
    const e = by.get(lower(n));
    if (e) e.rows++; else by.set(lower(n), { name: n, rows: 1 });
  }
  return [...by.values()];
}

/** `rfi 4, punch 5` */
export const sourcesLine = (list: ReadonlyArray<{ name: string; rows: number }>): string => list.map((s) => `${s.name} ${s.rows}`).join(', ');
