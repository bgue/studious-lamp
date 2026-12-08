// The extension registry (docs/design/script-extensions.md A.9). Every extension owns its words, sets, collections, columns,
// diagnostics, help and grammar fragment; the parser, the compiler, the help, the highlighter and the docs tests read them here.
// Pure: no DOM, no storage.

import { ScriptError } from '../diagnostics';
import type { ErrorExtras, FixEdit } from '../diagnostics';
import { resolvingOf } from '../trace';
import { CORE_DIAGNOSTICS } from './catalogue';
import type { CollectionDef, ColumnDef, DiagnosticTemplate, RelationDef, ScriptExtension, SetDef, StatementDef } from './types';
import type { Span } from '../ast';

const exts: ScriptExtension[] = [];
let version = 0;
const listeners = new Set<() => void>();

/** Add an extension; returns the function that removes it again. A namespace may be registered once. */
export function registerExtension(ext: ScriptExtension): () => void {
  if (!/^[a-z][a-z0-9]*$/.test(ext.ns)) throw new Error(`Extension namespace "${ext.ns}" must be one lower-case word.`);
  if (exts.some((e) => e.ns === ext.ns)) throw new Error(`The extension "${ext.ns}" is already registered.`);
  exts.push(ext);
  changed();
  return () => {
    const i = exts.indexOf(ext);
    if (i >= 0) exts.splice(i, 1);
    changed();
  };
}

function changed(): void {
  version++;
  cache = null;
  for (const l of listeners) l();
}

/** Call back when the registry changes (the help panel and the highlighter rebuild their tables). */
export function onRegistryChange(f: () => void): () => void {
  listeners.add(f);
  return () => listeners.delete(f);
}

export const registryVersion = (): number => version;
/** Every registered extension, in registration order (the kernel's `core` first). */
export const extensions = (): readonly ScriptExtension[] => exts;
export const extension = (ns: string): ScriptExtension | undefined => exts.find((e) => e.ns === ns.toLowerCase());
/** The extensions a person can name: not hidden ones. Sorted. */
export const userExtensions = (): ScriptExtension[] => exts.filter((e) => !e.hidden).sort((a, b) => (a.ns < b.ns ? -1 : 1));

/** For tests: replace the registry for the duration of `f` (the kernel's built-ins are not kept unless listed). Restores afterwards. */
export function withRegistry<T>(list: readonly ScriptExtension[], f: () => T): T {
  const saved = exts.splice(0, exts.length, ...list);
  changed();
  try {
    return f();
  } finally {
    exts.splice(0, exts.length, ...saved);
    changed();
  }
}

// ---------------------------------------------------------------- lookups

interface Tables {
  statements: Map<string, Array<{ ext: ScriptExtension; def: StatementDef }>>;
  sets: Array<{ ext: ScriptExtension; def: SetDef; words: string[] }>;
  relations: Array<{ ext: ScriptExtension; def: RelationDef }>;
  collections: Array<{ ext: ScriptExtension; def: CollectionDef }>;
  columns: Map<string, Array<{ ext: ScriptExtension; def: ColumnDef }>>;
}
let cache: { v: number; t: Tables } | null = null;

function tables(): Tables {
  if (cache && cache.v === version) return cache.t;
  const t: Tables = { statements: new Map(), sets: [], relations: [], collections: [], columns: new Map() };
  for (const ext of exts) {
    for (const def of ext.statements ?? []) {
      for (const key of [def.word.toLowerCase(), `${ext.ns}.${def.word.toLowerCase()}`]) {
        const l = t.statements.get(key) ?? [];
        l.push({ ext, def });
        t.statements.set(key, l);
      }
    }
    for (const def of ext.sets ?? []) t.sets.push({ ext, def, words: def.words.map((w) => w.toLowerCase()) });
    for (const def of ext.relations ?? []) t.relations.push({ ext, def });
    for (const def of ext.collections ?? []) t.collections.push({ ext, def });
    for (const def of ext.columns ?? []) {
      const keys = [`${ext.ns}.${def.name.toLowerCase()}`];
      if (def.short !== false) keys.push(def.name.toLowerCase());
      for (const key of keys) {
        const l = t.columns.get(key) ?? [];
        l.push({ ext, def });
        t.columns.set(key, l);
      }
    }
  }
  cache = { v: version, t };
  return t;
}

export interface Hit<D> {
  ext: ScriptExtension;
  def: D;
}
export interface Ambiguous {
  ambiguous: Array<{ ext: ScriptExtension; written: string }>;
}

/** Choose among hits by the extensions the script names with a `use` line (A.4). */
function pick<D>(hits: Array<Hit<D>>, used: ReadonlySet<string>, written: (h: Hit<D>) => string): Hit<D> | Ambiguous | null {
  if (hits.length === 0) return null;
  if (hits.length === 1) return hits[0]!;
  const named = hits.filter((h) => used.has(h.ext.ns));
  if (named.length === 1) return named[0]!;
  return { ambiguous: hits.map((h) => ({ ext: h.ext, written: written(h) })) };
}
export const isAmbiguous = (x: unknown): x is Ambiguous => typeof x === 'object' && x !== null && 'ambiguous' in x;

/** A statement word of an extension: the first word of a line (short or `ns.word`). */
export function findStatement(word: string, used: ReadonlySet<string> = new Set()): Hit<StatementDef> | Ambiguous | null {
  const w = word.toLowerCase();
  return pick(tables().statements.get(w) ?? [], used, (h) => `${h.ext.ns}.${h.def.word}`);
}

/** A statement definition by its tree kind (`clash.check`). */
export function statementByKind(kind: string): Hit<StatementDef> | null {
  for (const e of exts) for (const def of e.statements ?? []) if (def.kind === kind) return { ext: e, def };
  return null;
}

/** The statement words of all extensions (short form), for the highlighter and "did you mean". */
export const statementWords = (): string[] => [...new Set([...tables().statements.keys()].filter((k) => !k.includes('.')))];

/** A set word at the start of `words` (lower case words of the tokens ahead); the longest match. `qualified`: `ns.word` form. */
export function findSet(words: readonly string[], used: ReadonlySet<string> = new Set()): { hit: Hit<SetDef> | Ambiguous; length: number } | null {
  let best = 0;
  let hits: Array<Hit<SetDef>> = [];
  for (const s of tables().sets) {
    const variants = [s.words, [`${s.ext.ns}.${s.words[0]}`, ...s.words.slice(1)]];
    for (const v of variants) {
      if (v.length > words.length) continue;
      if (!v.every((w, i) => words[i] === w)) continue;
      if (v.length > best) {
        best = v.length;
        hits = [];
      }
      if (v.length === best && !hits.some((h) => h.def === s.def)) hits.push({ ext: s.ext, def: s.def });
    }
  }
  if (best === 0) return null;
  const hit = pick(hits, used, (h) => `${h.ext.ns}.${h.def.words.join(' ')}`)!;
  return { hit, length: best };
}

/** The first words of all set words: the parser reads them as the start of an element base. */
export const setStartWords = (): Set<string> => new Set(tables().sets.flatMap((s) => [s.words[0]!, `${s.ext.ns}.${s.words[0]}`]));

/** A relation at the start of `words`: by its first word and, when it has one, its second. */
export function findRelations(first: string): Array<Hit<RelationDef>> {
  const f = first.toLowerCase();
  return tables().relations.filter((r) => r.def.words[0] === f || `${r.ext.ns}.${r.def.words[0]}` === f).map((r) => ({ ext: r.ext, def: r.def }));
}
export const relationWords = (): Set<string> => new Set(tables().relations.flatMap((r) => [r.def.words[0]!, `${r.ext.ns}.${r.def.words[0]}`]));

/** A collection by its item or plural word (short or `ns.plural`). */
export function findCollection(word: string): { hit: Hit<CollectionDef>; plural: boolean } | null {
  const w = word.toLowerCase();
  for (const c of tables().collections) {
    if (c.def.item === w || `${c.ext.ns}.${c.def.item}` === w) return { hit: { ext: c.ext, def: c.def }, plural: false };
    if (c.def.plural === w || `${c.ext.ns}.${c.def.plural}` === w) return { hit: { ext: c.ext, def: c.def }, plural: true };
  }
  return null;
}
export const collections = (): Array<Hit<CollectionDef>> => tables().collections.map((c) => ({ ext: c.ext, def: c.def }));

/** A column of an extension by name, qualified or short. */
export function findColumn(name: string, used: ReadonlySet<string> = new Set()): Hit<ColumnDef> | Ambiguous | null {
  return pick(tables().columns.get(name.toLowerCase()) ?? [], used, (h) => `${h.ext.ns}.${h.def.name}`);
}

/** The extension an operator alias belongs to (`picture` -> `film.picture`). */
export function opAlias(name: string): string | null {
  for (const e of exts) {
    const hit = e.opAliases?.[name];
    if (hit) return hit;
  }
  return null;
}

/** The compile-time argument check an extension gives for an operator id, if any. */
export function opCheck(id: string): NonNullable<ScriptExtension['opChecks']>[string] | null {
  for (const e of exts) {
    const hit = e.opChecks?.[id];
    if (hit) return hit;
  }
  return null;
}

// ---------------------------------------------------------------- diagnostics

/** The template of a code: the core catalogue first, then every registered extension (also a hidden one). */
export function template(code: string): DiagnosticTemplate | undefined {
  return CORE_DIAGNOSTICS[code] ?? exts.map((e) => e.diagnostics[code]).find((t) => t !== undefined);
}

/** Every code with its template, the core ones first (the docs page and the invariants read this). */
export function allDiagnostics(): Array<{ code: string; ns: string; template: DiagnosticTemplate }> {
  return [
    ...Object.entries(CORE_DIAGNOSTICS).map(([code, t]) => ({ code, ns: 'core', template: t })),
    ...exts.flatMap((e) => Object.entries(e.diagnostics).map(([code, t]) => ({ code, ns: e.ns, template: t }))),
  ];
}

const THIN = ' ';
/** A count over 999 is written with a thin space. */
export const fmtCount = (n: number): string => (Math.abs(n) > 999 ? String(Math.trunc(n)).replace(/\B(?=(\d{3})+(?!\d))/g, THIN) : String(n));

/** A list cut at 6 with "and N more", joined with commas and "and". */
export function listText(items: readonly string[], max = 6): string {
  const shown = items.slice(0, max).map((x) => x);
  const more = items.length - shown.length;
  if (more > 0) return `${shown.join(', ')} and ${more} more`;
  if (shown.length <= 1) return shown.join('');
  return `${shown.slice(0, -1).join(', ')} and ${shown[shown.length - 1]}`;
}

export function fill(text: string, args: Record<string, string | number> = {}, dym = ''): string {
  return text
    .replace(/\{dym\}/g, dym)
    .replace(/\{(\w+)\}/g, (m, k: string) => (k in args ? (typeof args[k] === 'number' ? fmtCount(args[k] as number) : String(args[k])) : m))
    .replace(/\s{2,}/g, ' ')
    .trim();
}

export interface DiagOpts {
  suggestions?: string[];
  expected?: string[];
  fix?: FixEdit[];
  related?: ErrorExtras['related'];
}

/** An error from a catalogue code. The text comes only from the template (B.1). */
export function makeError(code: string, args: Record<string, string | number>, at: Span, opts: DiagOpts = {}): ScriptError {
  const t = template(code);
  if (!t) throw new Error(`Unknown diagnostic code "${code}".`);
  const sugg = opts.suggestions ?? [];
  const dym = sugg.length ? sentence(sugg) : '';
  const message = fill(t.message, args);
  const hint = t.hint ? fill(t.hint, args, dym) : '';
  const owner = exts.find((e) => e.diagnostics[code] !== undefined);
  const extras: ErrorExtras = { code };
  if (sugg.length) extras.suggestions = sugg.slice(0, 3);
  if (opts.expected?.length) extras.expected = opts.expected.slice(0, 8);
  if (opts.fix && t.fix) extras.fix = { title: fill(t.fix, args), edits: opts.fix };
  if (owner && !owner.hidden) extras.extension = owner.ns;
  if (opts.related) extras.related = opts.related;
  const resolving = resolvingOf(code, args);
  if (resolving) extras.resolving = resolving;
  return new ScriptError(message, at.line, at.col, Math.max(at.end, at.col + 1), hint || undefined, extras);
}

/** "Did you mean `a`, `b` or `c`?" */
export function sentence(candidates: readonly string[]): string {
  const q = candidates.slice(0, 3).map((n) => `\`${n}\``);
  return `Did you mean ${q.length === 1 ? q[0] : `${q.slice(0, -1).join(', ')} or ${q[q.length - 1]}`}?`;
}

export const severityOf = (code: string): 'error' | 'warning' | 'info' => template(code)?.severity ?? 'error';
