// The linked source trees as the script language sees them (NodeSource of src/anim/script/objects.ts). A thin layer over `SourceIndex`.

import type { NodeSource } from './nodeSource';
import type { SceneModel } from '../types';
import type { SourceIndex } from './store';

export function nodeSourceOf(index: SourceIndex, model: SceneModel): NodeSource {
  const gids = (ids: ArrayLike<number>): string[] => {
    const out: string[] = [];
    for (let i = 0; i < ids.length; i++) {
      const g = model.elements[ids[i]!]?.globalId;
      if (g) out.push(g);
    }
    return out;
  };
  return {
    all: () => index.allRefs(),
    byPath: (p) => index.byPath(p),
    byName: (n) => index.byName(n),
    byKey: (k) => index.byKey(k),
    name: (r) => index.name(r),
    kind: (r) => index.kind(r),
    id: (r) => index.id(r),
    key: (r) => index.key(r),
    path: (r) => index.path(r),
    prop: (r, n) => {
      const v = index.prop(r, n);
      return v === null ? null : typeof v === 'number' ? v : String(v);
    },
    parent: (r) => index.parent(r),
    children: (r) => index.children(r),
    elements: (r) => gids(index.elementsBelow(r)),
    nodeOf: (g) => {
      const id = model.byGlobalId.get(g);
      return id === undefined ? -1 : index.nodeOfElement(id);
    },
  };
}
