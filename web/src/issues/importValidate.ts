// A small JSON Schema validator for the subset the import schema uses (draft 2020-12): type, enum, const, required, properties,
// additionalProperties (true or a schema), items, minItems, maxItems, minLength, minimum, maximum, pattern, local $ref, and oneOf only at
// the root (handled by `validateImportDocument`). No runtime dependency. Pure.
// Problems are fixed phrases and carry no value of the file (the console log never holds one); pointers are RFC 6901.

import type { ImportValidation } from './fieldTypes';
import { ISSUE_IMPORT_FORMAT, buildSchema } from './importSchema';
import { ISSUE_IMPORT_FORMAT_2, buildSchema2 } from './importSchema2';
import { RECORD_FIELDS, checkLinkUrl } from './importLinks';
import { PERSON_SYNONYMS, cleanName, numOf } from './importMap';
import { declaredSources, issueSource } from './importSources';

type Schema = Record<string, unknown>;
export interface SchemaProblem {
  /** JSON pointer into the file: `/issues/3/lat`. Empty for the whole file. */
  pointer: string;
  /** Row of the file as the import counts them: the first issue is row 2; document level problems are row 1. */
  row: number;
  problem: string;
}

const esc = (k: string): string => k.replace(/~/g, '~0').replace(/\//g, '~1');
const kindOf = (v: unknown): string => (v === null ? 'null' : Array.isArray(v) ? 'array' : typeof v);
const isType = (v: unknown, t: string): boolean => {
  switch (t) {
    case 'integer': return typeof v === 'number' && Number.isInteger(v);
    case 'number': return typeof v === 'number' && Number.isFinite(v);
    case 'object': return v !== null && typeof v === 'object' && !Array.isArray(v);
    case 'array': return Array.isArray(v);
    case 'null': return v === null;
    default: return typeof v === t;
  }
};
const article = (t: string): string => (/^[aeiou]/.test(t) ? `an ${t}` : `a ${t}`);
const typePhrase = (ts: string[]): string => `must be ${ts.map(article).join(' or ')}`;

/** Check `value` against `schema`; `root` resolves `#/$defs/...`. Problems are added to `out` with their pointer. */
export function validateValue(value: unknown, schema: Schema, root: Schema, pointer: string, out: Array<{ pointer: string; problem: string }>): void {
  const add = (problem: string): void => { out.push({ pointer, problem }); };
  if (typeof schema.$ref === 'string') {
    const target = schema.$ref.startsWith('#/') ? schema.$ref.slice(2).split('/').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k.replace(/~1/g, '/').replace(/~0/g, '~')], root) : undefined;
    if (!target || typeof target !== 'object') { add('uses a reference this validator cannot follow'); return; }
    validateValue(value, target as Schema, root, pointer, out);
    return;
  }
  if ('const' in schema && value !== schema.const) { add(`must be ${JSON.stringify(schema.const)}`); return; }
  if (Array.isArray(schema.enum) && !schema.enum.includes(value)) { add(`must be one of ${(schema.enum as unknown[]).map((e) => JSON.stringify(e)).join(', ')}`); return; }
  const t = schema.type;
  if (t !== undefined) {
    const ts = Array.isArray(t) ? (t as string[]) : [t as string];
    if (!ts.some((x) => isType(value, x))) { add(typePhrase(ts)); return; }
  }
  if (typeof value === 'string') {
    if (typeof schema.minLength === 'number' && value.length < schema.minLength) add('must not be empty');
    if (typeof schema.maxLength === 'number' && value.length > schema.maxLength) add(`is longer than ${schema.maxLength} characters`);
    if (typeof schema.pattern === 'string' && !new RegExp(schema.pattern).test(value)) add('has the wrong form');
  } else if (typeof value === 'number') {
    if (typeof schema.minimum === 'number' && value < schema.minimum) add(`must be at least ${schema.minimum}`);
    if (typeof schema.maximum === 'number' && value > schema.maximum) add(`must be at most ${schema.maximum}`);
  } else if (Array.isArray(value)) {
    if (typeof schema.maxItems === 'number' && value.length > schema.maxItems) add(`has more than ${schema.maxItems} items`);
    if (typeof schema.minItems === 'number' && value.length < schema.minItems) add(`has fewer than ${schema.minItems} items`);
    const items = schema.items;
    if (items && typeof items === 'object') for (let i = 0; i < value.length; i++) validateValue(value[i], items as Schema, root, `${pointer}/${i}`, out);
  } else if (value !== null && typeof value === 'object') {
    const o = value as Record<string, unknown>;
    for (const k of (schema.required as string[] | undefined) ?? []) if (!(k in o) || o[k] === undefined) out.push({ pointer: `${pointer}/${esc(k)}`, problem: 'is required' });
    if (Array.isArray(schema.anyOf)) {
      const branches = schema.anyOf as Schema[];
      const ok = branches.some((b) => { const t: Array<{ pointer: string; problem: string }> = []; validateValue(value, b, root, pointer, t); return t.length === 0; });
      if (!ok) {
        const keys = branches.flatMap((b) => (Array.isArray(b.required) ? (b.required as string[]) : []));
        add(keys.length ? `needs ${keys.join(' or ')}` : 'matches none of the allowed forms');
      }
    }
    const props = (schema.properties ?? {}) as Record<string, Schema>;
    const extra = schema.additionalProperties;
    for (const [k, v] of Object.entries(o)) {
      const p = `${pointer}/${esc(k)}`;
      if (Object.hasOwn(props, k)) validateValue(v, props[k]!, root, p, out);
      else if (extra === false) out.push({ pointer: p, problem: 'is not allowed here' });
      else if (extra && typeof extra === 'object') validateValue(v, extra as Schema, root, p, out);
    }
  }
}

const SCHEMA = buildSchema();
const defOf = (name: string): Schema => ((SCHEMA.$defs as Record<string, Schema>)[name]!);

/** Row of the import for a pointer into a document (`/issues/0/x` or `/0/x` of a bare array: row 2). */
export function rowOfPointer(pointer: string): number {
  const m = /^\/(?:issues\/)?(\d+)(?:\/|$)/.exec(pointer);
  return m ? Number(m[1]) + 2 : 1;
}

export interface ImportValidationResult {
  problems: SchemaProblem[];
  /** Zero-based indexes of the issues with at least one problem. */
  invalid: Set<number>;
  /** Problems that are not about one issue (the header of the document). */
  documentProblems: SchemaProblem[];
  summary: ImportValidation;
}

/** The format a parsed JSON declares: a string, or null when the document is a bare array or has no `format` key. */
export function declaredFormat(doc: unknown): string | null | undefined {
  if (doc === null || typeof doc !== 'object' || Array.isArray(doc) || !('format' in doc)) return undefined;
  const f = (doc as { format?: unknown }).format;
  return typeof f === 'string' ? f : null;
}

/** Validate a document against the schema (`format` declared) or a bare array of issues. */
export function validateImportDocument(doc: unknown): ImportValidationResult {
  const raw: Array<{ pointer: string; problem: string }> = [];
  const isArr = Array.isArray(doc);
  validateValue(doc, isArr ? defOf('issues') : defOf('document'), SCHEMA, '', raw);
  const problems = raw.map((p): SchemaProblem => ({ ...p, row: rowOfPointer(p.pointer) }));
  const invalid = new Set<number>();
  const documentProblems: SchemaProblem[] = [];
  for (const p of problems) {
    const m = /^\/(?:issues\/)?(\d+)(?:\/|$)/.exec(p.pointer);
    if (m) invalid.add(Number(m[1])); else documentProblems.push(p);
  }
  const list = isArr ? doc : (doc as { issues?: unknown } | null)?.issues;
  return {
    problems, invalid, documentProblems,
    summary: { format: isArr ? 'bare array' : ISSUE_IMPORT_FORMAT, issues: Array.isArray(list) ? list.length : 0, invalid: invalid.size, errors: problems.length },
  };
}


// ---------------------------------------------------------------- format 2

const SCHEMA2 = buildSchema2();
const wordOf = (h: string): string => h.toLowerCase().replace(/[^a-z0-9]/g, '');
/** A property whose name is one of the person words of version 1 is a person unless the item gives another type. */
export const isPersonName = (name: string): boolean => PERSON_SYNONYMS.includes(wordOf(name));

const ISO_DATE = /^\d{4}-\d{2}-\d{2}([T ].*)?$/;
export const isIsoDate = (s: string): boolean => ISO_DATE.test(s.trim()) && !Number.isNaN(new Date(s.trim().length === 10 ? `${s.trim()}T00:00:00Z` : s.trim().replace(' ', 'T')).getTime());
const YES = /^(true|yes|ja|y|x|1|false|no|nein|n|0)$/i;

/** What a `value` of this declared type must be; null when fine. Phrases are fixed. */
export function valueProblem(value: unknown, type: string | undefined): string | null {
  if (value === null || value === undefined || value === '') return null;
  const t = type ?? (typeof value === 'number' ? 'number' : typeof value === 'boolean' ? 'boolean' : 'text');
  if (t === 'number') return typeof value === 'number' || (typeof value === 'string' && Number.isFinite(numOf(value))) ? null : 'is not a number';
  if (t === 'boolean') return typeof value === 'boolean' || (typeof value === 'string' && YES.test(value.trim())) ? null : 'is not yes or no';
  if (t === 'date') return typeof value === 'string' && isIsoDate(value) ? null : 'is not an ISO 8601 date (2027-01-15)';
  if (t === 'url') {
    if (typeof value !== 'string') return 'is not a link';
    const c = checkLinkUrl(value);
    return c.ok ? null : c.problem;
  }
  return null;
}

/** The record URL of a source (the top level one or an entry of `sources`): placeholders, link rules, https or http. */
function recordUrlProblem(ru: string): string | null {
  let bad: string | null = null;
  const probe = ru.replace(/\{([^{}]*)\}/g, (_m, name: string) => { if (!RECORD_FIELDS.includes(name)) bad = `uses {${name}}, which is not a field of an issue`; return 'x'; });
  if (bad) return bad;
  if (/[{}]/.test(probe)) return 'has a brace that is not a {field}';
  const c = checkLinkUrl(probe);
  if (!c.ok) return c.problem;
  return /^https?:/i.test(probe) ? null : 'must be an https: or http: address';
}

function semanticProblems(doc: unknown, out: Array<{ pointer: string; problem: string }>): void {
  if (!doc || typeof doc !== 'object' || Array.isArray(doc)) return;
  const d = doc as Record<string, unknown>;
  const src = d['source'];
  if (src && typeof src === 'object' && !Array.isArray(src)) {
    const ru = (src as Record<string, unknown>)['recordUrl'];
    if (typeof ru === 'string' && ru) { const p = recordUrlProblem(ru); if (p) out.push({ pointer: '/source/recordUrl', problem: p }); }
  }
  const srcs = d['sources'];
  if (Array.isArray(srcs)) {
    const first = new Map<string, string>();
    const topName = src && typeof src === 'object' && !Array.isArray(src) && typeof (src as { name?: unknown }).name === 'string' ? (src as { name: string }).name.trim().toLowerCase() : '';
    if (topName) first.set(topName, '/source/name');
    srcs.forEach((e, i) => {
      if (!e || typeof e !== 'object' || Array.isArray(e)) return;
      const o = e as Record<string, unknown>;
      const at = `/sources/${i}`;
      if (typeof o['name'] === 'string' && o['name'].trim()) {
        const k = o['name'].trim().toLowerCase();
        const was = first.get(k);
        if (was) out.push({ pointer: `${at}/name`, problem: `repeats the name of ${was}; a source name is unique, letter case does not count` });
        else first.set(k, `${at}/name`);
        if (/[\u0000-\u001f]/.test(o['name'])) out.push({ pointer: `${at}/name`, problem: 'has a control character' });
      }
      const ru = o['recordUrl'];
      if (typeof ru === 'string' && ru) { const p = recordUrlProblem(ru); if (p) out.push({ pointer: `${at}/recordUrl`, problem: p }); }
    });
  }
  const decl = declaredSources(doc);
  const list = d['issues'];
  if (!Array.isArray(list)) return;
  list.forEach((issue, i) => {
    if (!issue || typeof issue !== 'object' || Array.isArray(issue)) return;
    const it = issue as Record<string, unknown>;
    const base = `/issues/${i}`;
    const is = issueSource(it, decl);
    if (is.problem) {
      // a malformed source (not a string) is already a schema problem at the same pointer
      if (it['source'] === undefined || (typeof it['source'] === 'string' && it['source'])) out.push({ pointer: `${base}/source`, problem: is.problem });
    }
    const dset = cleanName(is.name ?? decl.fallback?.name ?? '', 80);
    const props = it['properties'];
    if (Array.isArray(props)) {
      const seen = new Map<string, number>();
      props.forEach((p, j) => {
        if (!p || typeof p !== 'object' || Array.isArray(p)) return;
        const o = p as Record<string, unknown>;
        const at = `${base}/properties/${j}`;
        if (typeof o['name'] === 'string') {
          if (/[\u0000-\u001f]/.test(o['name'])) out.push({ pointer: `${at}/name`, problem: 'has a control character' });
          if (!cleanName(o['name'], 80)) out.push({ pointer: `${at}/name`, problem: 'has no letter or digit' });
        }
        const t = o['type'];
        const vp = valueProblem(o['value'], typeof t === 'string' ? t : undefined);
        if (vp) out.push({ pointer: `${at}/value`, problem: vp });
        if (typeof o['name'] === 'string') {
          const set = cleanName(typeof o['set'] === 'string' ? o['set'] : '', 80) || dset;
          const key = `${set}\u0000${cleanName(o['name'], 80)}`;
          const first = seen.get(key);
          if (first !== undefined) out.push({ pointer: at, problem: `repeats the set and name of /issues/${i}/properties/${first}; one issue has each property once` });
          else seen.set(key, j);
        }
      });
    }
    const links = it['links'];
    if (Array.isArray(links)) {
      links.forEach((l, j) => {
        if (!l || typeof l !== 'object' || Array.isArray(l)) return;
        const o = l as Record<string, unknown>;
        const at = `${base}/links/${j}`;
        const hasUrl = o['url'] !== undefined, hasIssue = o['issue'] !== undefined;
        if (hasUrl === hasIssue) { out.push({ pointer: at, problem: 'needs exactly one of url and issue' }); return; }
        if (hasUrl && typeof o['url'] === 'string') {
          const c = checkLinkUrl(o['url']);
          if (!c.ok) out.push({ pointer: `${at}/url`, problem: c.problem });
        }
      });
    }
  });
}

/** Validate a format 2 document: the schema, then what a schema cannot say (links, value types, repeated properties, the record URL). */
export function validateImportDocumentV2(doc: unknown): ImportValidationResult {
  const raw: Array<{ pointer: string; problem: string }> = [];
  validateValue(doc, defOf2('document'), SCHEMA2, '', raw);
  semanticProblems(doc, raw);
  const problems = raw.map((p): SchemaProblem => ({ ...p, row: rowOfPointer(p.pointer) }));
  const invalid = new Set<number>();
  const documentProblems: SchemaProblem[] = [];
  for (const p of problems) {
    const m = /^\/issues\/(\d+)(?:\/|$)/.exec(p.pointer);
    if (m) invalid.add(Number(m[1])); else documentProblems.push(p);
  }
  const list = (doc as { issues?: unknown } | null)?.issues;
  return { problems, invalid, documentProblems, summary: { format: ISSUE_IMPORT_FORMAT_2, issues: Array.isArray(list) ? list.length : 0, invalid: invalid.size, errors: problems.length } };
}
function defOf2(name: string): Schema { return (SCHEMA2.$defs as Record<string, Schema>)[name]!; }

/** The version a declared format names: 1, 2, or null when this viewer does not read it. */
export function versionOfFormat(declared: string): 1 | 2 | null {
  return declared === ISSUE_IMPORT_FORMAT ? 1 : declared === ISSUE_IMPORT_FORMAT_2 ? 2 : null;
}
