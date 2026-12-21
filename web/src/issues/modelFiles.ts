// The models of a federated scene: the files its elements come from. Several files loaded together (the command line's `a.ifc b.ifc`, the
// viewer's federation) are one scene; an element keeps the name of its file (`ElementRecord.file`). Pure. Tested in tests/issues-overhead-models.test.ts.

import type { SceneModel } from '../types';

const cache = new WeakMap<object, { n: number; list: readonly string[] }>();

/** The distinct file names of the elements, in the order they first occur; empty when the elements carry none. */
export function sceneModels(scene: Pick<SceneModel, 'elements'>): readonly string[] {
  const hit = cache.get(scene.elements);
  if (hit && hit.n === scene.elements.length) return hit.list;
  const seen = new Set<string>();
  for (const e of scene.elements) if (e.file) seen.add(e.file);
  const out = [...seen];
  cache.set(scene.elements, { n: scene.elements.length, list: out });
  return out;
}

/** The file of the element with this GlobalId (a `~n` suffix of a part is ignored), or null. */
export function modelOfElement(scene: Pick<SceneModel, 'elements' | 'byGlobalId'>, guid: string | null | undefined): string | null {
  if (!guid) return null;
  const id = scene.byGlobalId.get(guid.replace(/~\d+$/, ''));
  return (id !== undefined ? scene.elements[id]?.file : undefined) ?? null;
}

/** The name of the models for a title or a file name: one name, or `first and N more` for a federation. Names without the extension. */
export function modelsLabel(files: readonly string[]): string {
  const names = files.map((f) => f.replace(/^file:\s*/i, '').replace(/\.[a-z0-9]{1,5}$/i, ''));
  return names.length > 1 ? `${names[0]} and ${names.length - 1} more` : names[0] ?? 'model';
}
