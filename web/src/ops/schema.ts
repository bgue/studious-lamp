// The JSON Schema subset of `OpSchema` (ops/types.ts): defaults, validation with the path of the first fault, canonical JSON and the
// registration check (no secret-named property). No dependency, no DOM, no Node.

import { SECRET_NAME } from '../ledger/privacy';
import type { OpParams, OpSchema, OpValue } from './types';

/** Params over this many characters of JSON are refused (`limit`). */
export const MAX_PARAMS_CHARS = 256 * 1024;

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const COLOUR = /^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/;

const typeOf = (v: unknown): string => (v === null ? 'null' : Array.isArray(v) ? 'array' : typeof v);

/** Type test of the subset: `integer` is a number with no fraction; an absent `type` accepts anything. */
function typeOk(t: NonNullable<OpSchema['type']>, v: unknown): boolean {
  switch (t) {
    case 'integer': return typeof v === 'number' && Number.isInteger(v);
    case 'number': return typeof v === 'number' && Number.isFinite(v);
    case 'array': return Array.isArray(v);
    case 'object': return isObj(v);
    case 'null': return v === null;
    default: return typeof v === t;
  }
}

const at = (path: string): string => (path === '' ? 'params' : path);

/** The first fault of `value` against `schema` as `path: message`, or null. Paths read `criteria`, `ids[2]`, `a.b`. */
export function validate(schema: OpSchema, value: unknown, path = ''): string | null {
  if (schema.type && !typeOk(schema.type, value)) return `${at(path)}: expected ${schema.type}, got ${typeOf(value)}`;
  if (schema.enum && !schema.enum.some((e) => e === value)) return `${at(path)}: must be one of ${schema.enum.map((e) => JSON.stringify(e)).join(', ')}`;
  if (typeof value === 'number') {
    if (schema.minimum !== undefined && value < schema.minimum) return `${at(path)}: must be at least ${schema.minimum}`;
    if (schema.maximum !== undefined && value > schema.maximum) return `${at(path)}: must be at most ${schema.maximum}`;
  }
  if (typeof value === 'string') {
    if (schema.maxLength !== undefined && value.length > schema.maxLength) return `${at(path)}: longer than ${schema.maxLength} characters`;
    if (schema.format === 'globalId' && (value.length === 0 || value.length > 80 || /\s/.test(value))) return `${at(path)}: not a GlobalId`;
    if (schema.format === 'criteria' && value.trim() === '') return `${at(path)}: the criteria are empty`;
    if (schema.format === 'colour' && !COLOUR.test(value)) return `${at(path)}: not a colour like #aabbcc`;
  }
  if (schema.format === 'file' && schema.type === 'object') {
    if (!isObj(value) || typeof value['$file'] !== 'string' || value['$file'] === '') return `${at(path)}: expected a file reference { "$file": "..." }`;
    return null;
  }
  if (Array.isArray(value)) {
    if (schema.maxItems !== undefined && value.length > schema.maxItems) return `${at(path)}: more than ${schema.maxItems} items`;
    if (schema.items) for (let i = 0; i < value.length; i++) { const f = validate(schema.items, value[i], `${path}[${i}]`); if (f) return f; }
  }
  if (isObj(value) && (schema.properties || schema.required)) {
    for (const k of schema.required ?? []) if (value[k] === undefined) return `${path ? `${path}.` : ''}${k}: required`;
    const props = schema.properties ?? {};
    for (const [k, v] of Object.entries(value)) {
      const p = props[k];
      const sub = path ? `${path}.${k}` : k;
      if (!p) { if (schema.additionalProperties !== true) return `${sub}: unknown parameter`; continue; }
      const f = validate(p, v, sub);
      if (f) return f;
    }
  }
  return null;
}

/** A copy of `params` with the schema's defaults filled in (objects recursively). */
export function applyDefaults(schema: OpSchema, value: unknown): OpValue | undefined {
  if (value === undefined) return schema.default === undefined ? undefined : (JSON.parse(JSON.stringify(schema.default)) as OpValue);
  if (isObj(value) && schema.properties) {
    const out: { [k: string]: OpValue } = {};
    for (const [k, v] of Object.entries(value)) out[k] = (schema.properties[k] ? applyDefaults(schema.properties[k]!, v) : (v as OpValue)) as OpValue;
    for (const [k, p] of Object.entries(schema.properties)) {
      if (out[k] !== undefined) continue;
      const d = applyDefaults(p, undefined);
      if (d !== undefined) out[k] = d;
    }
    return out;
  }
  return value as OpValue;
}

export type Checked = { ok: true; params: OpParams } | { ok: false; message: string };

/** Defaults, then validation. */
export function checkParams(schema: OpSchema, params: unknown): Checked {
  if (!isObj(params)) return { ok: false, message: 'params: expected an object' };
  const filled = applyDefaults(schema, params) as OpParams;
  const fault = validate(schema, filled);
  return fault ? { ok: false, message: fault } : { ok: true, params: filled };
}

/** JSON with the keys of every object sorted; `undefined` values left out. The same params always give the same text. */
export function canonicalJson(v: unknown): string {
  return JSON.stringify(canonical(v));
}

export function canonical(v: unknown): unknown {
  if (Array.isArray(v)) return v.map(canonical);
  if (isObj(v)) {
    const out: Record<string, unknown> = {};
    for (const k of Object.keys(v).sort()) if (v[k] !== undefined) out[k] = canonical(v[k]);
    return out;
  }
  return v;
}

/** Paths of the properties of a schema whose name looks like a key, token or secret. A manifest with one is refused at registration. */
export function secretProperties(schema: OpSchema, path = ''): string[] {
  const out: string[] = [];
  for (const [k, p] of Object.entries(schema.properties ?? {})) {
    const sub = path ? `${path}.${k}` : k;
    if (SECRET_NAME.test(k)) out.push(sub);
    out.push(...secretProperties(p, sub));
  }
  if (schema.items) out.push(...secretProperties(schema.items, `${path}[]`));
  return out;
}

/** Paths of the properties marked `x-private`. */
export function privatePaths(schema: OpSchema, path = ''): string[] {
  const out: string[] = [];
  for (const [k, p] of Object.entries(schema.properties ?? {})) {
    const sub = path ? `${path}.${k}` : k;
    if (p['x-private']) out.push(sub);
    out.push(...privatePaths(p, sub));
  }
  return out;
}
