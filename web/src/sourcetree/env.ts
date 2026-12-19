// The element side of linking: a `LinkEnv` over a SceneModel and, when it is ready, the full property index.
// `Attr.Tag` and the other attributes are in the element record (they come first in the 24 kept properties, so the cap never cuts them);
// every other property comes from the full index, then the record.

import type { FullPropIndex } from '../fullprops/store';
import type { SceneModel } from '../types';
import { FIELD_NAME, FIELD_NAME_LAST } from './link';
import type { LinkEnv } from './link';

export function envOfModel(model: SceneModel, full: FullPropIndex | null): LinkEnv {
  const els = model.elements;
  let keyCache: ReturnType<LinkEnv['keys']> | null = null;
  return {
    count: els.length,
    globalId: (r) => els[r]!.globalId,
    file: (r) => els[r]!.file ?? null,
    rowOfGlobalId: (g) => model.byGlobalId.get(g),
    value(r, field) {
      const e = els[r]!;
      if (field === FIELD_NAME) return e.name;
      if (field === FIELD_NAME_LAST) {
        const n = e.name;
        if (!n) return undefined;
        const i = n.lastIndexOf(':');
        const t = i >= 0 ? n.slice(i + 1).trim() : '';
        return /^\d+$/.test(t) ? t : undefined;
      }
      const v = full?.get(r, field);
      if (v !== undefined) return v;
      return e.props?.[field];
    },
    keys() {
      if (keyCache) return keyCache;
      const out = new Map<string, { name: string; count: number; kind: 'string' | 'number' | 'boolean' | 'mixed' }>();
      if (full) for (const s of full.keyStats()) out.set(s.name, { name: s.name, count: s.count, kind: s.kind });
      else {
        for (const e of els) {
          if (!e.props) continue;
          for (const k in e.props) {
            const t = typeof e.props[k] as 'string' | 'number' | 'boolean';
            const hit = out.get(k);
            if (hit) {
              hit.count++;
              if (hit.kind !== t) hit.kind = 'mixed';
            } else out.set(k, { name: k, count: 1, kind: t });
          }
        }
      }
      keyCache = [...out.values()];
      return keyCache;
    },
  };
}
