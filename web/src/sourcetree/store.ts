// The linked source trees of the model on screen: nodes, their elements, paths, and the lookups the query columns, the panel and the
// scripts use. Pure. A node is addressed as one number, `tree * NODE_STRIDE + node`.

import { pathOf } from './read';
import type { TreeLink } from './link';
import type { PropVal, SourceTree } from './types';

export const NODE_STRIDE = 4_194_304;

export interface LinkedTree {
  tree: SourceTree;
  link: TreeLink;
}

export interface NodeRef {
  t: number;
  n: number;
}
export const refOf = (t: number, n: number): number => t * NODE_STRIDE + n;
export const unref = (ref: number): NodeRef => ({ t: Math.floor(ref / NODE_STRIDE), n: ref % NODE_STRIDE });

const lower = (s: string): string => s.toLowerCase();

export class SourceIndex {
  private readonly paths: Array<Array<string | undefined>>;
  private readonly belowCache = new Map<number, number[]>();
  private byPathMap: Map<string, number[]> | null = null;
  private byNameMap: Map<string, number[]> | null = null;
  private byKeyMap: Map<string, number[]> | null = null;
  private propNamesCache: string[] | null = null;
  /** Element id -> the first node (tree, node) that links it, as a ref; -1 for none. */
  readonly firstRef: Float64Array;

  constructor(readonly trees: readonly LinkedTree[], elementCount: number) {
    this.paths = trees.map((t) => new Array<string | undefined>(t.tree.count));
    this.firstRef = new Float64Array(elementCount).fill(-1);
    for (let t = trees.length - 1; t >= 0; t--) {
      const f = trees[t]!.link.firstNode;
      for (let r = 0; r < f.length && r < elementCount; r++) if (f[r]! >= 0) this.firstRef[r] = refOf(t, f[r]!);
    }
  }

  get empty(): boolean {
    return this.trees.length === 0;
  }

  tree(ref: number): SourceTree {
    return this.trees[Math.floor(ref / NODE_STRIDE)]!.tree;
  }

  nodeOf(ref: number): number {
    return ref % NODE_STRIDE;
  }

  path(ref: number): string {
    const { t, n } = unref(ref);
    const cache = this.paths[t]!;
    let p = cache[n];
    if (p === undefined) cache[n] = p = pathOf(this.trees[t]!.tree, n);
    return p;
  }

  name(ref: number): string {
    const { t, n } = unref(ref);
    return this.trees[t]!.tree.name[n]!;
  }
  kind(ref: number): string {
    const { t, n } = unref(ref);
    return this.trees[t]!.tree.kind[n]!;
  }
  id(ref: number): string {
    const { t, n } = unref(ref);
    return this.trees[t]!.tree.id[n]!;
  }
  key(ref: number): string | null {
    const { t, n } = unref(ref);
    return this.trees[t]!.tree.key[n]!;
  }
  /** The name of the root of the node's tree part: the file. */
  file(ref: number): string {
    const { t, n } = unref(ref);
    const tree = this.trees[t]!.tree;
    let c = n;
    while (tree.parent[c]! !== -1) c = tree.parent[c]!;
    return tree.name[c]!;
  }
  prop(ref: number, name: string): PropVal | null {
    const { t, n } = unref(ref);
    return this.trees[t]!.tree.props[n]?.[name] ?? null;
  }
  parent(ref: number): number {
    const { t, n } = unref(ref);
    const p = this.trees[t]!.tree.parent[n]!;
    return p < 0 ? -1 : refOf(t, p);
  }
  children(ref: number): number[] {
    const { t, n } = unref(ref);
    const tree = this.trees[t]!.tree;
    const out: number[] = [];
    for (let c = tree.childStart[n]!; c < tree.childStart[n + 1]!; c++) out.push(refOf(t, tree.children[c]!));
    return out;
  }

  /** Every node, tree by tree in file order. */
  allRefs(): number[] {
    const out: number[] = [];
    this.trees.forEach((lt, t) => {
      for (let n = 0; n < lt.tree.count; n++) out.push(refOf(t, n));
    });
    return out;
  }

  /** Every prop name of every node, in order of first use. */
  propNames(): string[] {
    if (this.propNamesCache) return this.propNamesCache;
    const seen = new Set<string>();
    for (const lt of this.trees) for (const p of lt.tree.props) if (p) for (const k in p) seen.add(k);
    this.propNamesCache = [...seen];
    return this.propNamesCache;
  }

  /** The node of an element (the first, when it is under several), or -1. */
  nodeOfElement(id: number): number {
    return id >= 0 && id < this.firstRef.length ? this.firstRef[id]! : -1;
  }

  /** The nodes an element is linked from, in order. */
  nodesOfElement(id: number): number[] {
    const out: number[] = [];
    this.trees.forEach((lt, t) => {
      const els = lt.link.nodeEls;
      for (let n = 0; n < els.length; n++) {
        const e = els[n];
        if (e && e.includes(id)) out.push(refOf(t, n));
      }
    });
    return out;
  }

  /** The element ids of a node and everything below it, each once. */
  elementsBelow(ref: number): number[] {
    const hit = this.belowCache.get(ref);
    if (hit) return hit;
    const { t, n } = unref(ref);
    const lt = this.trees[t]!;
    const seen = new Set<number>();
    const out: number[] = [];
    const stack = [n];
    while (stack.length > 0) {
      const x = stack.pop()!;
      const e = lt.link.nodeEls[x];
      if (e) for (const id of e) if (!seen.has(id)) { seen.add(id); out.push(id); }
      for (let c = lt.tree.childStart[x]!; c < lt.tree.childStart[x + 1]!; c++) stack.push(lt.tree.children[c]!);
    }
    out.sort((a, b) => a - b);
    if (this.belowCache.size < 5000) this.belowCache.set(ref, out);
    return out;
  }

  /** The element ids a node links itself. */
  ownElements(ref: number): ArrayLike<number> {
    const { t, n } = unref(ref);
    return this.trees[t]!.link.nodeEls[n] ?? [];
  }

  private ensureMaps(): void {
    if (this.byPathMap) return;
    this.byPathMap = new Map();
    this.byNameMap = new Map();
    this.byKeyMap = new Map();
    const add = (m: Map<string, number[]>, k: string, ref: number): void => {
      const l = m.get(k);
      if (l) l.push(ref);
      else m.set(k, [ref]);
    };
    this.trees.forEach((lt, t) => {
      for (let n = 0; n < lt.tree.count; n++) {
        const ref = refOf(t, n);
        add(this.byPathMap!, lower(this.path(ref)), ref);
        add(this.byNameMap!, lower(lt.tree.name[n]!.trim()), ref);
        const k = lt.tree.key[n];
        if (k !== null && k !== undefined) add(this.byKeyMap!, k, ref);
      }
    });
  }

  /** Nodes with this path (any case), most often one. */
  byPath(path: string): number[] {
    this.ensureMaps();
    return this.byPathMap!.get(lower(path.trim())) ?? [];
  }
  byName(name: string): number[] {
    this.ensureMaps();
    return this.byNameMap!.get(lower(name.trim())) ?? [];
  }
  byKey(key: string): number[] {
    this.ensureMaps();
    return this.byKeyMap!.get(key.trim()) ?? [];
  }
}
