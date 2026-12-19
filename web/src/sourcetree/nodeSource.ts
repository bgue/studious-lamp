// What the script language asks of the linked source trees (src/anim/script/objects.ts re-exports it).

/**
 * The nodes of the linked source trees, as the language sees them. A node is one number (its ref); the script keeps it as
 * the key of a `node` object. Pure: the viewer makes one over its `SourceIndex`, the tests over a small tree.
 */
export interface NodeSource {
  /** Every node, tree by tree in file order. */
  all(): number[];
  byPath(path: string): number[];
  byName(name: string): number[];
  byKey(key: string): number[];
  name(ref: number): string;
  kind(ref: number): string;
  id(ref: number): string;
  key(ref: number): string | null;
  path(ref: number): string;
  /** An upstream prop of the node, null when it has none. */
  prop(ref: number, name: string): string | number | null;
  /** The parent node, -1 at a root. */
  parent(ref: number): number;
  children(ref: number): number[];
  /** The GlobalIds of the elements of the node and everything below it. */
  elements(ref: number): string[];
  /** The first node that links an element, -1 for none. */
  nodeOf(gid: string): number;
}
