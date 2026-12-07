// Small helpers the data-set extensions (clash, revision, fourd, scan, plant) share.

import type { CompileCtx } from '../types';

/** Causes already reported in a compile (R4: once per cause). The compile facade is one object per compile. */
const reported = new WeakMap<object, Set<string>>();

/**
 * Report a cause the first time (throws the error `make` builds) and answer null for every later use of the same cause in the same
 * compile, so forty lines that use an unavailable thing give one message.
 */
export function once(c: CompileCtx, key: string, make: () => Error): null {
  let s = reported.get(c);
  if (!s) reported.set(c, (s = new Set()));
  if (s.has(key)) return null;
  s.add(key);
  throw make();
}

export const quoted = (names: readonly string[]): string => names.map((n) => `"${n}"`).join(', ');
export const natural = (a: string, b: string): number => a.localeCompare(b, 'en', { numeric: true, sensitivity: 'base' });

/** Run `f` (a warning) the first time a cause comes up in a compile; later uses of the same cause do nothing. */
export function warnOnce(c: CompileCtx, key: string, f: () => void): void {
  let s = reported.get(c);
  if (!s) reported.set(c, (s = new Set()));
  if (s.has(`warn:${key}`)) return;
  s.add(`warn:${key}`);
  f();
}
