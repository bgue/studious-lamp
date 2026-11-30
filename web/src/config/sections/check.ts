// Small checks shared by the adapters. Each pushes issues with a dotted path; none repeats a value that could be a secret.

import { type ConfigIssue, isPlainObject, unknownKeyIssues } from '../registry';

export type Obj = Record<string, unknown>;

export const err = (path: string, message: string): ConfigIssue => ({ severity: 'error', path, message });
export const warn = (path: string, message: string): ConfigIssue => ({ severity: 'warning', path, message });
export const join = (p: string, k: string): string => `${p}.${k}`;
export const clone = <T>(v: T): T => (v === undefined ? v : (JSON.parse(JSON.stringify(v)) as T));

/** A map with only the `allowed` keys. Returns the map (or undefined when it is not one) and fills `out`. */
export function mapAt(v: unknown, path: string, allowed: readonly string[], out: ConfigIssue[]): Obj | undefined {
  if (!isPlainObject(v)) { out.push(err(path, 'must be a map')); return undefined; }
  out.push(...unknownKeyIssues(v, allowed, path));
  return v;
}

export function boolAt(o: Obj, key: string, path: string, out: ConfigIssue[]): void {
  if (o[key] !== undefined && typeof o[key] !== 'boolean') out.push(err(join(path, key), 'must be true or false'));
}

export function textAt(o: Obj, key: string, path: string, out: ConfigIssue[], max = 300): void {
  const v = o[key];
  if (v === undefined) return;
  if (typeof v !== 'string' || v.length > max) out.push(err(join(path, key), `must be text of at most ${max} characters`));
}

export function enumAt(o: Obj, key: string, allowed: readonly string[], path: string, out: ConfigIssue[]): void {
  const v = o[key];
  if (v !== undefined && !(typeof v === 'string' && allowed.includes(v))) out.push(err(join(path, key), `must be one of ${allowed.join(', ')}`));
}

export function numAt(o: Obj, key: string, lo: number, hi: number, path: string, out: ConfigIssue[], whole = false): void {
  const v = o[key];
  if (v === undefined) return;
  if (typeof v !== 'number' || !Number.isFinite(v) || v < lo || v > hi || (whole && !Number.isInteger(v))) out.push(err(join(path, key), `must be ${whole ? 'a whole number' : 'a number'} from ${lo} to ${hi}`));
}

/** `auth: { env: NAME }` (the only form a configuration may carry). */
export function authAt(o: Obj, path: string, out: ConfigIssue[]): void {
  if (o.auth === undefined) return;
  const p = join(path, 'auth');
  const a = mapAt(o.auth, p, ['env'], out);
  if (a && !(typeof a.env === 'string' && /^[A-Za-z_][A-Za-z0-9_]*$/.test(a.env))) out.push(err(join(p, 'env'), 'must be the name of an environment variable'));
}

/** Drop `undefined` and empty-string-free copies for canonical comparisons in adapters: removes keys whose value is undefined. */
export function compact<T extends Obj>(o: T): T {
  const out: Obj = {};
  for (const [k, v] of Object.entries(o)) if (v !== undefined) out[k] = v;
  return out as T;
}
