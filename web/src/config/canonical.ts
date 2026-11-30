// Canonical JSON and the config hash (spec 4). No DOM APIs: the same bytes in the browser and in Node.

import { isPlainObject } from './registry';
import { type GuardOptions, stripSecrets } from './secrets';
import { sha256Hex } from './sha256';

/** Compact JSON, object keys sorted by UTF-16 code unit, undefined members dropped, -0 written as 0, non-finite numbers refused. */
export function canonicalJson(value: unknown): string {
  if (value === null) return 'null';
  switch (typeof value) {
    case 'string': return JSON.stringify(value);
    case 'boolean': return value ? 'true' : 'false';
    case 'number':
      if (!Number.isFinite(value)) throw new Error('Canonical JSON cannot hold NaN or Infinity.');
      return Object.is(value, -0) ? '0' : String(value);
    case 'object': {
      if (Array.isArray(value)) return '[' + value.map((v) => (v === undefined || typeof v === 'function' ? 'null' : canonicalJson(v))).join(',') + ']';
      if (!isPlainObject(value)) throw new Error('Canonical JSON holds plain data only.');
      const parts: string[] = [];
      for (const k of Object.keys(value).sort()) {
        const v = value[k];
        if (v === undefined) continue;
        parts.push(JSON.stringify(k) + ':' + canonicalJson(v));
      }
      return '{' + parts.join(',') + '}';
    }
    default: throw new Error(`Canonical JSON cannot hold a ${typeof value}.`);
  }
}

/** Top-level keys that are not part of the resolved settings. */
const NOT_HASHED = ['schema', 'meta', 'extends', 'versions'];

/** The hashed form: `meta` and file bookkeeping removed, and every `auth` member (environment-only values) removed at any depth. Secret-looking fields never reach the output. */
export function hashInput(config: Record<string, unknown>, guard?: GuardOptions): Record<string, unknown> {
  config = stripSecrets(config, guard);
  const strip = (v: unknown): unknown => {
    if (Array.isArray(v)) return v.map(strip);
    if (isPlainObject(v)) {
      const o: Record<string, unknown> = {};
      for (const [k, x] of Object.entries(v)) if (k !== 'auth') o[k] = strip(x);
      return o;
    }
    return v;
  };
  const top: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(config)) if (!NOT_HASHED.includes(k)) top[k] = strip(v);
  return top;
}

export const canonicalConfig = (config: Record<string, unknown>, guard?: GuardOptions): string => canonicalJson(hashInput(config, guard));

/** sha256 (lower-case hex, 64 characters) of the canonical JSON of the resolved configuration. */
export const configHash = (config: Record<string, unknown>, guard?: GuardOptions): string => sha256Hex(canonicalConfig(config, guard));

/** First 8 characters, for status lines. */
export const shortHash = (hash: string): string => hash.slice(0, 8);
