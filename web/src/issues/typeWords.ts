// The word people see for an issue type. A site may not want to say "Work order": the setting `issues.typeWords` maps the stored type to another
// word ({ "Work order": "Task" }), or to nothing ({ "Work order": "" }), which shows as plain "Issue". Only what people read changes: the stored
// type, import files, BCF files and every saved filter keep working (a filter may use either word). Where the map comes from, first wins: a
// configuration (`issues.typeWords`, in the viewer or `--config` on the command line), what this browser keeps, the site's xray.config.json.
// Pure but for the browser storage; tested in tests/type-words.test.ts.

import { readStored, removeStored, writeStored } from '../settings/stored';

export type TypeWords = Readonly<Record<string, string>>;
export const TYPE_WORDS_PATH = 'issues.typeWords';
/** What a type without a word of its own reads as. */
export const PLAIN_WORD = 'Issue';
export const TYPE_WORD_MAX = 40;
const MAX_ENTRIES = 50;

/** What is wrong with a map, or null. */
export function typeWordsProblem(v: unknown): string | null {
  if (v === null || typeof v !== 'object' || Array.isArray(v)) return 'must be a map of issue type to the word to show, such as {"Work order": "Task"}';
  const e = Object.entries(v);
  if (e.length > MAX_ENTRIES) return `holds more than ${MAX_ENTRIES} types`;
  for (const [k, w] of e) {
    if (!k.trim() || k.length > 80) return 'has an empty or very long issue type';
    if (typeof w !== 'string' || w.length > TYPE_WORD_MAX || /[\u0000-\u001f<>]/.test(w)) return `"${k}" needs a word of at most ${TYPE_WORD_MAX} characters, or "" to show it as ${PLAIN_WORD}`;
  }
  return null;
}

const norm = (s: string): string => s.trim().toLowerCase();
let site: TypeWords = {};
let own: TypeWords | null | undefined; // undefined: not read from the storage yet; null: nothing kept
let byKey: Map<string, string> | null = null;
let rev = 0;
const listeners = new Set<() => void>();
const changed = (): void => { byKey = null; rev++; for (const l of [...listeners]) l(); };

function ownWords(): TypeWords | null {
  if (own === undefined) { const v = readStored(TYPE_WORDS_PATH); own = v !== undefined && typeWordsProblem(v) === null ? (v as TypeWords) : null; }
  return own;
}

/** The map in force. */
export const typeWords = (): TypeWords => ownWords() ?? site;
/** Goes up with every change: for caches. */
export const typeWordsRev = (): number => rev;
export function onTypeWords(cb: () => void): () => void { listeners.add(cb); return () => { listeners.delete(cb); }; }

/** Set the map and keep it in this browser; null forgets it (the site's map applies again). A bad map throws. */
export function setTypeWords(v: unknown): void {
  if (v === null) { own = null; removeStored(TYPE_WORDS_PATH); changed(); return; }
  const p = typeWordsProblem(v);
  if (p) throw new Error(`${TYPE_WORDS_PATH}: ${p}`);
  own = { ...(v as TypeWords) };
  writeStored(TYPE_WORDS_PATH, own);
  changed();
}

/** The map of the site's own file (xray.config.json next to the viewer, or packed into it). A bad map is left out. */
export function setSiteTypeWords(v: unknown): void {
  if (v === undefined || typeWordsProblem(v) !== null) return;
  site = { ...(v as TypeWords) };
  changed();
}

function lookup(): Map<string, string> {
  byKey ??= new Map(Object.entries(typeWords()).map(([k, w]) => [norm(k), w.trim() || PLAIN_WORD]));
  return byKey;
}

/** The word to show for a stored type. An empty type stays empty. */
export const typeLabel = (type: string): string => (type ? lookup().get(norm(type)) ?? type : type);

/** Pick-list entries [stored type, word], one for each word: a type that reads like an earlier one is left out. */
export function typeOptions(types: readonly string[]): Array<[string, string]> {
  const seen = new Set<string>();
  const out: Array<[string, string]> = [];
  for (const t of types) { const l = typeLabel(t); if (!l || seen.has(norm(l))) continue; seen.add(norm(l)); out.push([t, l]); }
  return out;
}

/** The entry of `typeOptions(types)` that stands for a stored type: itself, or the one with the same word. */
export function optionOf(types: readonly string[], type: string): string {
  const o = typeOptions(types);
  const l = norm(typeLabel(type));
  return (o.find(([k]) => k === type) ?? o.find(([, w]) => norm(w) === l))?.[0] ?? type;
}

/** The stored types a word may mean in a filter: itself, and every type that shows as this word. Null when nothing is renamed. */
export function storedTypesOf(word: string): string[] | null {
  const m = lookup();
  if (!m.size) return null;
  return [...new Set([norm(word), ...[...m].filter(([, w]) => norm(w) === norm(word)).map(([k]) => k)])];
}

/** The renamed types that show as `word`, in the spelling of the map. */
export const typesShownAs = (word: string): string[] => Object.keys(typeWords()).filter((k) => norm(typeLabel(k)) === norm(word));

/** Replace the renamed types inside a sentence of the program itself ("work-order list"): never used on text a person wrote. */
export function typeText(text: string): string {
  let out = text;
  for (const [k, w] of Object.entries(typeWords())) {
    const word = w.trim() || PLAIN_WORD;
    const re = new RegExp(`\\b${k.trim().replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/\s+/g, '[\\s-]')}(?=s?\\b)`, 'gi');
    out = out.replace(re, (m, at: number) => (/^[A-Z]/.test(m) || (w.trim() && /[A-Z]{2}/.test(word)) ? word : at === 0 ? word : word.toLowerCase()));
  }
  return out;
}

/** Tests only: as if nothing was read or set. */
export function resetTypeWords(): void { site = {}; own = undefined; changed(); }
