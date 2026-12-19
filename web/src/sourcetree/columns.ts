// The query columns of a linked source tree, in the namespace `source` (docs-features/source-tree.md): `source.key`, `source.id`,
// `source.name`, `source.kind`, `source.path`, `source.file` and one `source.<prop>` per upstream property. They join the query table of the
// model (query/table.ts registerExtColumns), so the search bar, criteria sets and scripts read them like any other column. An element that is
// under several nodes gives the first node's values; an element with no node gives NULL.

import { clearExtColumns, registerExtColumns } from '../query/table';
import type { ExtColumnDef } from '../query/table';
import type { SceneModel } from '../types';
import type { SourceIndex } from './store';

export const SOURCE_NS = 'source';
const FIXED = ['key', 'id', 'name', 'kind', 'path', 'file'] as const;
/** More property columns than this are not made (a tree with thousands of distinct property names). */
export const MAX_PROP_COLUMNS = 400;

export interface ColumnsResult {
  columns: string[];
  /** Property names that got no column, with the reason. */
  skipped: string[];
}

export function sourceColumns(model: SceneModel, index: SourceIndex): ExtColumnDef[] {
  const defs: ExtColumnDef[] = [];
  const els = model.byGlobalId;
  const refOf = (gid: string): number => {
    const id = els.get(gid);
    return id === undefined ? -1 : index.nodeOfElement(id);
  };
  const text = (name: string, describe: string, f: (ref: number) => string | null): ExtColumnDef => ({
    name, kind: 'text', describe, short: false,
    get: (gid) => {
      const r = refOf(gid);
      return r < 0 ? null : f(r);
    },
  });
  defs.push(
    text('key', 'Upstream id of the element (the key of its source tree node)', (r) => index.key(r)),
    text('id', 'Id of the source tree node', (r) => index.id(r)),
    text('name', 'Name of the source tree node', (r) => index.name(r)),
    text('kind', 'Kind of the source tree node (file, level, category, family, type, instance, ...)', (r) => index.kind(r) || null),
    text('path', 'Path of the node: names joined by /, from the root', (r) => index.path(r)),
    text('file', 'Name of the upstream file (the root of the tree)', (r) => index.file(r)),
  );
  const taken = new Set<string>(FIXED);
  let made = 0;
  for (const name of index.propNames()) {
    if (made >= MAX_PROP_COLUMNS) break;
    const l = name.toLowerCase();
    // a property named like a fixed column is `source.prop.<name>`
    const col = taken.has(l) ? `prop.${name}` : name;
    if (taken.has(col.toLowerCase())) continue;
    taken.add(col.toLowerCase());
    let numeric = true;
    scan: for (const lt of index.trees) {
      for (const p of lt.tree.props) {
        if (p && typeof p[name] === 'string') {
          numeric = false;
          break scan;
        }
      }
    }
    defs.push({
      name: col, kind: numeric ? 'number' : 'text', describe: `Upstream property ${name}`, short: false,
      get: (gid) => {
        const r = refOf(gid);
        return r < 0 ? null : index.prop(r, name);
      },
    });
    made++;
  }
  return defs;
}

/** Give the query table of the model the `source.*` columns of the index; null removes them. */
export function attachSourceColumns(model: SceneModel, index: SourceIndex | null): void {
  if (!index || index.empty) {
    clearExtColumns(model, SOURCE_NS);
    return;
  }
  registerExtColumns(model, SOURCE_NS, sourceColumns(model, index), {});
}
