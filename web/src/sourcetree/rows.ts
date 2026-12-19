// The rows of the Source tree mode of the Model tab: the upstream tree as `TreeNode`s for the shared TreeView. Containers the exporter made up
// (a node with no key) stay in the tree, since they are the upstream tree's own; the containers of the IFC never appear. Pure: no DOM.
// Two groups are added at the end of each tree, collapsed, only when not empty: "Not in the IFC" (nodes with an id and no element) and
// "Only in the IFC" (elements of the linked files that no node reaches).

import type { SceneModel } from '../types';
import type { TreeNode } from '../ui/treeModel';
import { pathQuery } from './queries';
import { refOf } from './store';
import type { SourceIndex } from './store';

const LABEL_MAX = 60;
const cut = (s: string): string => (s.length <= LABEL_MAX ? s : `${s.slice(0, LABEL_MAX - 1)}…`);

export const nodeKey = (ref: number): string => `src:${ref}`;
export const refOfKey = (key: string): number | null => (key.startsWith('src:') ? Number(key.slice(4)) : null);

export interface SourceRows {
  roots: TreeNode[];
  /** Keys to open on a new tree or filter. */
  expand: Set<string>;
  /** Nodes matched by the filter (all nodes when there is none). */
  matched: number;
}

const matches = (index: SourceIndex, ref: number, q: string): boolean => {
  const key = index.key(ref);
  return index.name(ref).toLowerCase().includes(q) || (key !== null && key.toLowerCase().includes(q)) || index.id(ref).toLowerCase() === q;
};

/** The tree for `q` (lower case, trimmed; empty: all). A node that matches keeps its whole subtree; its ancestors stay. */
export function buildSourceRows(index: SourceIndex, model: SceneModel, q = ''): SourceRows {
  const roots: TreeNode[] = [];
  const expand = new Set<string>();
  let matched = 0;
  const els = model.elements;
  const stamp = new Int32Array(els.length).fill(-1);
  let stampId = 0;
  index.trees.forEach((lt, t) => {
    const { tree, link } = lt;
    // children first: nodes in reverse pre-order
    const order: number[] = [];
    const stack = [...tree.roots].reverse();
    while (stack.length > 0) {
      const n = stack.pop()!;
      order.push(n);
      for (let c = tree.childStart[n + 1]! - 1; c >= tree.childStart[n]!; c--) stack.push(tree.children[c]!);
    }
    const nodes = new Map<number, TreeNode>();
    const keep = new Uint8Array(tree.count); // 1: shown
    const sub = new Uint8Array(tree.count); // 1: under a matching node
    if (q) {
      for (const n of order) {
        const p = tree.parent[n]!;
        const hit = matches(index, refOf(t, n), q);
        if (hit) matched++;
        sub[n] = hit || (p >= 0 && sub[p] === 1) ? 1 : 0;
      }
      for (let i = order.length - 1; i >= 0; i--) {
        const n = order[i]!;
        if (sub[n] === 1) keep[n] = 1;
        if (keep[n] === 1 && tree.parent[n]! >= 0) keep[tree.parent[n]!] = 1;
      }
    } else {
      keep.fill(1);
      matched += tree.count;
    }
    for (let i = order.length - 1; i >= 0; i--) {
      const n = order[i]!;
      if (keep[n] === 0) continue;
      const ref = refOf(t, n);
      const own = link.nodeEls[n];
      const ids: number[] = [];
      stampId++;
      const push = (id: number): void => {
        if (stamp[id] !== stampId) {
          stamp[id] = stampId;
          ids.push(id);
        }
      };
      if (own) for (const id of own) push(id);
      const children: TreeNode[] = [];
      for (let c = tree.childStart[n]!; c < tree.childStart[n + 1]!; c++) {
        const ch = nodes.get(tree.children[c]!);
        if (!ch) continue;
        children.push(ch);
        for (const id of ch.ids) push(id);
      }
      const path = index.path(ref);
      const key = tree.key[n];
      const name = tree.name[n]!;
      const node: TreeNode = {
        key: nodeKey(ref), kind: 'source', label: cut(name || tree.id[n]!),
        title: `${path}\n${tree.kind[n] || 'node'}${key ? `  ${key}` : ''}${own ? '' : key ? '  (not in the IFC)' : ''}`,
        count: ids.length, ids, elementId: children.length === 0 && ids.length === 1 ? ids[0]! : null, children, srcPath: path,
        ...(tree.kind[n] ? { tag: tree.kind[n]! } : {}), query: pathQuery(path),
      };
      nodes.set(n, node);
      if (q && keep[n] === 1 && children.length > 0 && sub[n] === 0) expand.add(node.key);
    }
    for (const r of tree.roots) {
      const node = nodes.get(r);
      if (!node) continue;
      roots.push(node);
      expand.add(node.key);
    }
    // the two leftover groups
    const lost = link.notInIfc.filter((n) => keep[n] === 1);
    if (lost.length > 0) {
      const kids: TreeNode[] = lost.map((n) => ({
        key: nodeKey(refOf(t, n)), kind: 'srcgroup' as const, label: cut(tree.name[n]! || tree.id[n]!), title: `${index.path(refOf(t, n))}\n${tree.kind[n] || 'node'}  ${tree.key[n] ?? ''}`,
        count: 0, ids: [], elementId: null, children: [], ...(tree.kind[n] ? { tag: tree.kind[n]! } : {}),
      }));
      roots.push({ key: `srcgroup:${t}:lost`, kind: 'srcgroup', label: `Not in the IFC (${lost.length.toLocaleString('en-US')})`, title: 'Nodes with an upstream id that no element of the IFC carries. Often fine: an object that was not exported.', count: 0, ids: [], elementId: null, children: kids });
    }
    const only = link.onlyInIfc.filter((id) => !q || (els[id]!.name ?? '').toLowerCase().includes(q) || els[id]!.ifcClass.toLowerCase().includes(q));
    if (only.length > 0) {
      const sorted = [...only].sort((a, b) => els[a]!.ifcClass.localeCompare(els[b]!.ifcClass) || (els[a]!.name ?? '').localeCompare(els[b]!.name ?? '') || a - b);
      const kids: TreeNode[] = sorted.map((id) => {
        const e = els[id]!;
        const full = e.name && e.name.trim() ? e.name : e.globalId;
        return { key: `srcgroup:${t}:only:${id}`, kind: 'element' as const, label: cut(full), title: `${full}\n${e.ifcClass}  ${e.globalId}`, count: 1, ids: [id], elementId: id, children: [], tag: e.ifcClass.replace(/^Ifc/, '') };
      });
      roots.push({ key: `srcgroup:${t}:only`, kind: 'srcgroup', label: `Only in the IFC (${only.length.toLocaleString('en-US')})`, title: 'Elements with geometry that no node of the source tree reaches.', count: only.length, ids: only, elementId: null, children: kids });
    }
  });
  return { roots, expand, matched };
}
