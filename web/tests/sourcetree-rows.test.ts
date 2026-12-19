// The Source tree mode of the Model tab, as rows (src/sourcetree/rows.ts): counts, selection ids, leftovers, filter, reveal.
import { describe, expect, it } from 'vitest';
import { envOfModel } from '../src/sourcetree/env';
import { linkTree } from '../src/sourcetree/link';
import { buildSourceRows, nodeKey } from '../src/sourcetree/rows';
import { SourceIndex, refOf } from '../src/sourcetree/store';
import { normalizeState } from '../src/ui/classTreeState';
import { pathQuery } from '../src/sourcetree/queries';
import type { TreeNode } from '../src/ui/treeModel';
import { fzk } from './sourcetree-helpers';

const walk = (n: TreeNode, f: (n: TreeNode, depth: number) => void, d = 0): void => {
  f(n, d);
  n.children.forEach((c) => walk(c, f, d + 1));
};

function rowsOf(o = {}, q = '') {
  const f = fzk(o);
  const link = linkTree(f.tree, envOfModel(f.model, null));
  const index = new SourceIndex([{ tree: f.tree, link }], f.model.elements.length);
  return { ...f, link, index, rows: buildSourceRows(index, f.model, q) };
}

describe('buildSourceRows', () => {
  it('shows the upstream tree: file > level > category > family > type > instance, with counts', () => {
    const { rows, link } = rowsOf();
    const file = rows.roots[0]!;
    expect(file.label).toBe('FZK.rvt');
    expect(file.tag).toBe('file');
    expect(file.children.every((c) => c.tag === 'level')).toBe(true);
    const kinds = new Set<string>();
    walk(file, (n) => n.tag && kinds.add(n.tag));
    expect([...kinds].sort()).toEqual(['category', 'family', 'file', 'instance', 'level', 'type']);
    // a container's count is the count of everything under it; the file holds every linked element once
    const reached = new Set<number>();
    for (const e of link.nodeEls) if (e) for (const id of e) reached.add(id);
    expect(file.count).toBe(reached.size);
    expect(file.ids.length).toBe(reached.size);
    let leaves = 0;
    walk(file, (n) => { if (n.children.length === 0) { leaves++; expect(n.kind).toBe('source'); } });
    expect(leaves).toBeGreaterThan(30);
  });
  it('a parent never lists an element twice, and a node with one element is its row', () => {
    const { rows } = rowsOf();
    walk(rows.roots[0]!, (n) => {
      expect(new Set(n.ids).size).toBe(n.ids.length);
      if (n.children.length === 0 && n.ids.length === 1) expect(n.elementId).toBe(n.ids[0]);
    });
  });
  it('adds the two groups at the end, collapsed, only when not empty', () => {
    const none = rowsOf();
    expect(none.rows.roots.map((r) => r.kind)).toEqual(['source']); // everything is linked: no group
    const dropped = rowsOf({ dropShare: 0.1, extra: 3 });
    const labels = dropped.rows.roots.map((r) => r.label);
    expect(labels.at(-2)).toBe('Not in the IFC (3)');
    expect(labels.at(-1)).toMatch(/^Only in the IFC \(\d+\)$/);
    const lost = dropped.rows.roots.find((r) => r.label.startsWith('Not in'))!;
    expect(lost.children.map((c) => c.label)).toEqual(['Not exported [x-0]', 'Not exported [x-1]', 'Not exported [x-2]']);
    expect(lost.ids).toEqual([]);
    expect(dropped.rows.expand.has(lost.key)).toBe(false);
  });
  it('a click on a node selects its elements and everything below it', () => {
    const { rows, index } = rowsOf();
    const fam = (() => { let hit: TreeNode | null = null; walk(rows.roots[0]!, (n) => { if (!hit && n.tag === 'family' && n.ids.length > 1) hit = n; }); return hit!; })();
    expect(fam.ids.length).toBeGreaterThan(1);
    const ref = Number(fam.key.slice(4));
    expect([...fam.ids].sort((a, b) => a - b)).toEqual(index.elementsBelow(ref));
    expect(fam.key).toBe(nodeKey(ref));
  });
  it('the query of a node is the query of its path', () => {
    const { rows, index } = rowsOf();
    const n = rows.roots[0]!.children[0]!;
    expect(n.query).toBe(pathQuery(index.path(refOf(0, Number(n.key.slice(4)) % 4194304))));
    expect(n.srcPath).toBe('FZK.rvt/' + n.label);
  });
  it('the filter finds a name or an upstream id, keeps the ancestors and the subtree of a match', () => {
    const { rows, products } = rowsOf({}, 'door');
    const file = rows.roots[0]!;
    const seen: string[] = [];
    walk(file, (n) => seen.push(n.label.toLowerCase()));
    expect(seen.some((l) => l.includes('door'))).toBe(true);
    expect(file.count).toBeGreaterThan(0);
    expect(file.count).toBeLessThan(products.length);
    const tag = products.find((p) => p.tag)!.tag;
    const byKey = rowsOf({}, tag.toLowerCase());
    expect(byKey.rows.roots[0]!.count).toBeGreaterThanOrEqual(1);
    expect(byKey.rows.expand.size).toBeGreaterThan(1);
  });
  it('the panel state may be "source" and stays a plain word', () => {
    expect(normalizeState({ mode: 'source' }).mode).toBe('source');
    expect(normalizeState({ mode: 'weird' }).mode).toBe('model');
  });
});
