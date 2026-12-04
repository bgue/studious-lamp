// A small JSON Schema validator for the subset the import schema uses (draft 2020-12): type, enum, const, required, properties,
// additionalProperties (true or a schema), items, minItems, maxItems, minLength, minimum, maximum, pattern, local $ref, and oneOf only at
// the root (handled by `validateImportDocument`). No runtime dependency. Pure.
// Problems are fixed phrases and carry no value of the file (the console log never holds one); pointers are RFC 6901.

import type { ImportValidation } from './fieldTypes';
import { ISSUE_IMPORT_FORMAT, buildSchema } from './importSchema';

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
