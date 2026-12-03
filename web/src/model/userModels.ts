// Models the user opened from a file picker or by drag and drop, in this session only. Kept out of app.ts so that modules
// the app loads (plugins, revision) can read the store without importing the app (that was a runtime import cycle).
import type { LoadedModel } from './loader';

const store = new Map<string, LoadedModel>();

/** The store itself (read-only use; add and remove through the functions below). */
export const USER_MODELS: ReadonlyMap<string, LoadedModel> = store;

export function setUserModel(name: string, loaded: LoadedModel): void {
  store.set(name, loaded);
}

/**
 * Forget an opened model and free its heavy caches (per-element BVHs). The geometry buffers are left to the garbage
 * collector: the model may still be the one on screen. Returns false when there was none.
 */
export function removeUserModel(name: string): boolean {
  const prev = store.get(name);
  if (!prev) return false;
  prev.geometry.releaseCaches();
  return store.delete(name);
}

/** Test support: forget everything without disposing. */
export function clearUserModels(): void {
  store.clear();
}
