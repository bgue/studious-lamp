// The seams of the classification core (docs/design/classification-offline.md, section 3). The core imports nothing from the DOM,
// the renderer or the app: whatever is browser-only sits behind these three interfaces.
//
//   ModelSource     what the classifier reads about a model. Viewer: the loaded scene model. Node: any reader that fills the same shape.
//   GeometrySource  world-space triangles per element and a ray caster. Viewer: the renderer's BVH. Node: reader meshes.
//   CacheStore      where decisions persist. Viewer: localStorage (browserStores.ts). Node: memory here, or a JSON file (nodeStores.ts).

import type { ElementRecord, SceneModel } from '../types';
import type { FacetGeometryEnv } from './service';

/** Elements with their properties and material, storeys, and the system and host relations. A SceneModel is one. */
export type ModelSource = Pick<SceneModel, 'elements' | 'storeys' | 'relations' | 'byGlobalId'> & Partial<Pick<SceneModel, 'authorRefs' | 'spatial'>>;

/** Build a ModelSource from plain element records (a reader that has no viewer). */
export function createModelSource(elements: ElementRecord[], parts: Partial<Pick<ModelSource, 'storeys' | 'relations' | 'authorRefs' | 'spatial'>> = {}): ModelSource {
  return {
    elements,
    storeys: parts.storeys ?? [],
    relations: parts.relations ?? { voids: [], fills: [], hosts: [], ports: [], systems: [] },
    byGlobalId: new Map(elements.map((e) => [e.globalId, e.id])),
    ...(parts.authorRefs ? { authorRefs: parts.authorRefs } : {}),
    ...(parts.spatial ? { spatial: parts.spatial } : {}),
  };
}

/** World-space triangles of one element and an optional ray caster. Absent geometry: the measured facets are not run. */
export type GeometrySource = FacetGeometryEnv;

/** Synchronous string storage. The same shape as the browser's Storage, so localStorage is one. Keys and formats are the callers'. */
export interface CacheStore {
  getItem(k: string): string | null;
  setItem(k: string, v: string): void;
  removeItem(k: string): void;
}

/** A CacheStore in memory: Node runs, tests, and any run that must leave nothing behind. */
export function createMemoryCacheStore(initial: Record<string, string> = {}): CacheStore & { entries(): Record<string, string> } {
  const m = new Map<string, string>(Object.entries(initial));
  return {
    getItem: (k) => m.get(k) ?? null,
    setItem: (k, v) => void m.set(k, v),
    removeItem: (k) => void m.delete(k),
    entries: () => Object.fromEntries([...m.entries()].sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))),
  };
}
