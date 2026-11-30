// Secret guard (spec 2.3). Configurations never contain keys, tokens or passwords.
// Messages name the path only; they never repeat the value.

import { type ConfigIssue, isPlainObject } from './registry';

const NAME_RE = /^(key|token|password|passwd|secret|apikey|api[-_]?key|access[-_]?token|auth[-_]?token|hf[-_]?token|authorization|bearer|credentials?)$/i;
const SUFFIX_RE = /[a-z0-9](Key|Token|Password|Secret)$|[-_](key|token|password|secret)$/;
const VALUE_RE = /\b(hf_[A-Za-z0-9]{16,}|sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|Bearer\s+[A-Za-z0-9._~+/=-]{8,})/;

export const isSecretName = (k: string): boolean => NAME_RE.test(k) || SUFFIX_RE.test(k);

export interface GuardOptions {
  /** Path prefixes whose content is never checked (for example a keymap, whose `key` fields are key names). */
  allowPaths?: readonly string[];
}

const allowed = (path: string, o?: GuardOptions): boolean => !!o?.allowPaths?.some((p) => path === p || path.startsWith(p + '.'));
const isLiteral = (v: unknown): boolean => (typeof v === 'string' && v !== '') || typeof v === 'number';

/** Paths of key-like fields with a literal value, and of string values that look like a token. */
export function findSecrets(value: unknown, opts?: GuardOptions, path = ''): string[] {
  const out: string[] = [];
  if (allowed(path, opts)) return out;
  if (Array.isArray(value)) value.forEach((v, i) => out.push(...findSecrets(v, opts, `${path}[${i}]`)));
  else if (isPlainObject(value)) {
    for (const [k, v] of Object.entries(value)) {
      const p = path ? `${path}.${k}` : k;
      if (isSecretName(k) && isLiteral(v) && !allowed(p, opts)) out.push(p);
      else out.push(...findSecrets(v, opts, p));
    }
  } else if (typeof value === 'string' && VALUE_RE.test(value)) out.push(path || '(root)');
  return out;
}

export const secretIssues = (value: unknown, opts?: GuardOptions): ConfigIssue[] =>
  findSecrets(value, opts).map((path) => ({ severity: 'error', path, message: 'a literal key, token or password is not allowed in a configuration; use auth: { env: NAME } or the key store' }));

/** A deep copy without secret fields and token-looking strings. Used by every writer. */
export function stripSecrets<T>(value: T, opts?: GuardOptions, path = ''): T {
  if (allowed(path, opts)) return value;
  if (Array.isArray(value)) return value.map((v, i) => stripSecrets(v, opts, `${path}[${i}]`)) as T;
  if (isPlainObject(value)) {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(value)) {
      const p = path ? `${path}.${k}` : k;
      if (isSecretName(k) && isLiteral(v) && !allowed(p, opts)) continue;
      if (typeof v === 'string' && VALUE_RE.test(v) && !allowed(p, opts)) continue;
      out[k] = stripSecrets(v, opts, p);
    }
    return out as T;
  }
  return value;
}
