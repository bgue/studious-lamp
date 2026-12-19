// The source tree: the upstream model's own tree (Revit, Navisworks, ...) read from a `*.tree.json` file (docs/design/source-tree.md).
// Columnar so that 100,000 nodes stay small. Never serialised: not in params, share links, saved views, presets, packed pages, field pages
// or the ledger.

export type PropVal = string | number;

export interface SourceTree {
  /** Name of the file the tree was read from. */
  file: string;
  source: { tool?: string; exported?: string };
  /** `link.field` of the file, when it gives one. */
  linkField: string | null;
  count: number;
  id: string[];
  name: string[];
  kind: string[];
  /** The upstream id as the IFC holds it, or null for a container. */
  key: Array<string | null>;
  /** The IFC GlobalId when the exporter knew it. */
  ifc: Array<string | null>;
  /** On a root: the IFC file its nodes link into. */
  ifcFile: Array<string | null>;
  /** Node index of the parent, -1 at a root. */
  parent: Int32Array;
  props: Array<Record<string, PropVal> | null>;
  /** Children of node i, in file order: `children[childStart[i] .. childStart[i + 1])`. */
  childStart: Int32Array;
  children: Int32Array;
  roots: number[];
}

export const FORMATS_READ = ['xray-tree/1'];
export const MAX_NODES = 2_000_000;
