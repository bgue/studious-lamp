// Reflective field descriptors: one description of a value (type, default, range, unit, help) that the settings registry
// (src/settings) and the shot registry (src/shots) both use. From it come validation, reading from text (scripts, the CLI, a
// form), the JSON Schema of an operator (OpSchema), the docs page and the "did you mean" of an unknown path.
// Pure: no DOM, no three.js, no storage.

import { nearest } from '../anim/script/diagnostics';
import type { OpSchema, OpValue } from '../ops/types';

export type FieldKind = 'number' | 'integer' | 'boolean' | 'text' | 'enum' | 'colour' | 'angle' | 'vec3' | 'list' | 'json';

/** Where a value lives. `user`: this browser, every model. `project`: the configuration file. `model`: per model. `session`: not stored. */
export type FieldScope = 'user' | 'project' | 'model' | 'session';

export interface FieldDef<V = unknown> {
  /** Dotted path, lower camelCase segments: `view.xray.alphaMax`. */
  path: string;
  kind: FieldKind;
  default: V;
  /** Short label for a form (sentence case). */
  label: string;
  /** One or two sentences: what it does. */
  help?: string;
  min?: number;
  max?: number;
  step?: number;
  /** Display unit: 'm', 'deg', 's', '%', 'px'. Angles are always degrees. */
  unit?: string;
  /** For `enum`, and the allowed items of a `list` of text. */
  values?: readonly string[];
  /** Text: at most this many characters. */
  maxLength?: number;
  scope?: FieldScope;
  /** A film (a compiled script) may change it; the value is restored when the film ends. Default false. */
  film?: boolean;
  /** A number a film may blend over time (`set ... to ... over 2 s`). Implies film. */
  blend?: boolean;
  /** Old paths and storage keys that mean this field; read on load, rewritten to `path`. */
  aliases?: readonly string[];
  /** Hidden from forms and docs (still validated). */
  hidden?: boolean;
  /** Since this version of the viewer (docs). */
  since?: string;
}

export type FieldResult<V> = { ok: true; value: V } | { ok: false; error: string };

const COLOUR = /^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/;
const PATH = /^[a-z][a-zA-Z0-9]*(\.[a-z0-9][a-zA-Z0-9]*)*$/;
const TRUE = new Set(['true', 'on', 'yes', '1']);
const FALSE = new Set(['false', 'off', 'no', '0']);

export const isFieldPath = (p: string): boolean => PATH.test(p);

/** Wrap an angle in degrees to (-180, 180]. */
export function wrapDegrees(d: number): number {
  const r = ((d % 360) + 360) % 360;
  return r > 180 ? r - 360 : r;
}

function rangeError(def: FieldDef, n: number): string | null {
  if (def.min !== undefined && n < def.min) return `${def.path}: must be at least ${def.min}${def.unit ? ` ${def.unit}` : ''}`;
  if (def.max !== undefined && n > def.max) return `${def.path}: must be at most ${def.max}${def.unit ? ` ${def.unit}` : ''}`;
  return null;
}

/** Check a typed value (JSON, a form, an operator). Numbers are clamped to nothing: out of range is an error. */
export function checkField<V>(def: FieldDef<V>, v: unknown): FieldResult<V> {
  const bad = (what: string): FieldResult<V> => ({ ok: false, error: `${def.path}: expected ${what}, got ${v === null ? 'null' : Array.isArray(v) ? 'a list' : typeof v === 'string' ? JSON.stringify(v) : typeof v}` });
  switch (def.kind) {
    case 'number':
    case 'angle':
    case 'integer': {
      if (typeof v !== 'number' || !Number.isFinite(v)) return bad(def.kind === 'integer' ? 'a whole number' : 'a number');
      if (def.kind === 'integer' && !Number.isInteger(v)) return bad('a whole number');
      const e = rangeError(def, v);
      return e ? { ok: false, error: e } : { ok: true, value: v as V };
    }
    case 'boolean':
      return typeof v === 'boolean' ? { ok: true, value: v as V } : bad('yes or no');
    case 'text':
      if (typeof v !== 'string') return bad('text');
      if (def.maxLength !== undefined && v.length > def.maxLength) return { ok: false, error: `${def.path}: longer than ${def.maxLength} characters` };
      return { ok: true, value: v as V };
    case 'enum': {
      if (typeof v !== 'string') return bad(`one of ${(def.values ?? []).join(', ')}`);
      const hit = (def.values ?? []).find((x) => x.toLowerCase() === v.toLowerCase());
      if (hit === undefined) {
        const near = nearest(v, def.values ?? [], 1);
        return { ok: false, error: `${def.path}: "${v}" is not one of ${(def.values ?? []).join(', ')}${near.length ? `. Did you mean "${near[0]}"?` : ''}` };
      }
      return { ok: true, value: hit as V };
    }
    case 'colour':
      return typeof v === 'string' && COLOUR.test(v) ? { ok: true, value: v.toLowerCase() as V } : bad('a colour like #aabbcc');
    case 'vec3':
      return Array.isArray(v) && v.length === 3 && v.every((x) => typeof x === 'number' && Number.isFinite(x)) ? { ok: true, value: [...v] as V } : bad('three numbers');
    case 'list': {
      if (!Array.isArray(v) || !v.every((x) => typeof x === 'string')) return bad('a list of text');
      if (def.values) { const off = v.find((x) => !def.values!.includes(x as string)); if (off !== undefined) return { ok: false, error: `${def.path}: "${off}" is not one of ${def.values.join(', ')}` }; }
      return { ok: true, value: [...v] as V };
    }
    case 'json':
      return v === undefined ? bad('a value') : { ok: true, value: v as V };
  }
}

/** Read a value written as text (a script `set`, `--set path=value`, a form input), then check it. */
export function parseField<V>(def: FieldDef<V>, text: string): FieldResult<V> {
  const t = text.trim();
  switch (def.kind) {
    case 'number':
    case 'integer':
    case 'angle': {
      const m = /^(-?\d+(?:\.\d+)?|-?\.\d+)\s*(deg|degrees|°|%|m|s|px)?$/i.exec(t);
      if (!m) return { ok: false, error: `${def.path}: "${t}" is not a number` };
      return checkField(def, Number(m[1]));
    }
    case 'boolean': {
      const l = t.toLowerCase();
      if (TRUE.has(l)) return { ok: true, value: true as V };
      if (FALSE.has(l)) return { ok: true, value: false as V };
      return { ok: false, error: `${def.path}: "${t}" is not yes or no (on/off, true/false)` };
    }
    case 'vec3': {
      const parts = t.replace(/^\[|\]$/g, '').split(/[\s,]+/).filter(Boolean).map(Number);
      return checkField(def, parts);
    }
    case 'list':
      return checkField(def, t === '' ? [] : t.split(',').map((s) => s.trim()).filter(Boolean));
    case 'json':
      try { return checkField(def, JSON.parse(t)); } catch { return { ok: false, error: `${def.path}: not valid JSON` }; }
    default:
      return checkField(def, t.replace(/^"(.*)"$/s, '$1'));
  }
}

/** The JSON Schema of one field, for an operator's params or result. */
export function fieldSchema(def: FieldDef): OpSchema {
  const base: OpSchema = { description: def.help ?? def.label, default: def.default as OpValue };
  if (def.unit) base['x-unit'] = def.unit;
  switch (def.kind) {
    case 'number': case 'angle': return { ...base, type: 'number', ...(def.min !== undefined ? { minimum: def.min } : {}), ...(def.max !== undefined ? { maximum: def.max } : {}) };
    case 'integer': return { ...base, type: 'integer', ...(def.min !== undefined ? { minimum: def.min } : {}), ...(def.max !== undefined ? { maximum: def.max } : {}) };
    case 'boolean': return { ...base, type: 'boolean' };
    case 'text': return { ...base, type: 'string', ...(def.maxLength !== undefined ? { maxLength: def.maxLength } : {}) };
    case 'enum': return { ...base, type: 'string', enum: [...(def.values ?? [])] };
    case 'colour': return { ...base, type: 'string', format: 'colour' };
    case 'vec3': return { ...base, type: 'array', items: { type: 'number' }, maxItems: 3 };
    case 'list': return { ...base, type: 'array', items: def.values ? { type: 'string', enum: [...def.values] } : { type: 'string' } };
    case 'json': return base;
  }
}

/** A short form of the type for docs and `describe`: `number 0..1`, `one of a|b`, `yes/no`. */
export function fieldTypeText(def: FieldDef): string {
  const range = def.min !== undefined || def.max !== undefined ? ` ${def.min ?? ''}..${def.max ?? ''}` : '';
  const unit = def.unit ? ` ${def.unit}` : '';
  switch (def.kind) {
    case 'enum': return `one of ${(def.values ?? []).join('|')}`;
    case 'boolean': return 'yes/no';
    case 'angle': return `angle${range} deg`;
    case 'number': case 'integer': return `${def.kind}${range}${unit}`;
    case 'list': return def.values ? `list of ${def.values.join('|')}` : 'list of text';
    default: return def.kind;
  }
}

// ------------------------------------------------------------------ a registry of fields

export interface FieldRegistry<D extends FieldDef = FieldDef> {
  /** Add fields; a duplicate path or alias, or a path that is not lower camelCase dotted, throws (a programming error). */
  define(...defs: D[]): void;
  /** The field of a path or of an alias of it. */
  get(pathOrAlias: string): D | undefined;
  /** The canonical path of a path or alias. */
  canonical(pathOrAlias: string): string | undefined;
  /** All fields, in path order; with a prefix (`view` or `view.xray`) only those under it. */
  list(prefix?: string): D[];
  /** The direct children of a node: segment names, a field or a group. */
  children(prefix?: string): Array<{ name: string; path: string; field?: D }>;
  /** "Did you mean" paths for an unknown one (empty when nothing is close). */
  suggest(path: string, max?: number): string[];
  /** The default of every field as a nested object. */
  defaults(): Record<string, unknown>;
}

export function createFieldRegistry<D extends FieldDef = FieldDef>(what = 'field'): FieldRegistry<D> {
  const byPath = new Map<string, D>();
  const alias = new Map<string, string>();
  const under = (p: string, prefix: string): boolean => prefix === '' || p === prefix || p.startsWith(`${prefix}.`);
  return {
    define(...defs) {
      for (const d of defs) {
        if (!isFieldPath(d.path)) throw new Error(`${what} path "${d.path}" is not lower camelCase dotted`);
        if (byPath.has(d.path) || alias.has(d.path)) throw new Error(`${what} "${d.path}" is defined twice`);
        for (const p of byPath.keys()) if (p.startsWith(`${d.path}.`) || d.path.startsWith(`${p}.`)) throw new Error(`${what} "${d.path}" and "${p}": a field cannot also be a group`);
        const c = checkField(d, d.default);
        if (!c.ok) throw new Error(`default of ${c.error}`);
        byPath.set(d.path, d);
        for (const a of d.aliases ?? []) {
          if (alias.has(a) || byPath.has(a)) throw new Error(`alias "${a}" of ${what} "${d.path}" is used twice`);
          alias.set(a, d.path);
        }
      }
    },
    get: (p) => byPath.get(p) ?? byPath.get(alias.get(p) ?? ''),
    canonical: (p) => (byPath.has(p) ? p : alias.get(p)),
    list: (prefix = '') => [...byPath.values()].filter((d) => under(d.path, prefix)).sort((a, b) => (a.path < b.path ? -1 : 1)),
    children(prefix = '') {
      const out = new Map<string, { name: string; path: string; field?: D }>();
      for (const d of byPath.values()) {
        if (!under(d.path, prefix) || d.path === prefix) continue;
        const rest = prefix === '' ? d.path : d.path.slice(prefix.length + 1);
        const name = rest.split('.')[0]!;
        const path = prefix === '' ? name : `${prefix}.${name}`;
        if (!out.has(name)) out.set(name, path === d.path ? { name, path, field: d } : { name, path });
      }
      return [...out.values()].sort((a, b) => (a.name < b.name ? -1 : 1));
    },
    suggest: (p, max = 3) => nearest(p, [...byPath.keys()], max),
    defaults() {
      const root: Record<string, unknown> = {};
      for (const d of byPath.values()) setPath(root, d.path, d.default);
      return root;
    },
  };
}

/** Read a dotted path from a nested object. */
export function getPath(obj: unknown, path: string): unknown {
  let cur: unknown = obj;
  for (const k of path.split('.')) {
    if (!cur || typeof cur !== 'object') return undefined;
    cur = (cur as Record<string, unknown>)[k];
  }
  return cur;
}

/** Write a dotted path into a nested object, making the groups on the way. */
export function setPath(obj: Record<string, unknown>, path: string, v: unknown): void {
  const keys = path.split('.');
  let cur = obj;
  for (const k of keys.slice(0, -1)) {
    const next = cur[k];
    if (!next || typeof next !== 'object' || Array.isArray(next)) cur[k] = {};
    cur = cur[k] as Record<string, unknown>;
  }
  cur[keys[keys.length - 1]!] = v;
}
