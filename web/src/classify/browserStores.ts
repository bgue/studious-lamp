// The browser implementations of the CacheStore seam. Browser-only: every access to window is inside a function and guarded, so
// importing this file in Node is harmless and calling it there answers null.

import type { CacheStore } from './ports';
import type { KeyStorages } from './keyStore';

const pick = (f: () => Storage | undefined): CacheStore | null => {
  try {
    return f() ?? null;
  } catch {
    return null; // blocked storage, private mode, or no window
  }
};

/** localStorage, or null when there is none. */
export const browserCacheStore = (): CacheStore | null => pick(() => (typeof window === 'undefined' ? undefined : window.localStorage));

/** sessionStorage and localStorage, for the secrets (keyStore.ts decides which one a key goes to). */
export function browserKeyStorages(): KeyStorages {
  return { session: pick(() => (typeof window === 'undefined' ? undefined : window.sessionStorage)), local: browserCacheStore() };
}
