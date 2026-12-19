// The source tree, step 1 (docs/design/source-tree.md): reading the file, linking nodes to elements, the leftover groups, field detection.
import { describe, expect, it } from 'vitest';
import { envOfModel } from '../src/sourcetree/env';
import { FIELD_NAME_LAST, FIELD_TAG, describeRoot, linkTree } from '../src/sourcetree/link';
import { readTree, readTreeJson } from '../src/sourcetree/read';
import { SourceIndex, refOf } from '../src/sourcetree/store';
import { fzk, modelOfProducts, treeOf } from './sourcetree-helpers';

const small = (nodes: unknown[]): unknown => ({ format: 'xray-tree/1', nodes });

describe('read.ts', () => {
  it('reads a small tree: roots, children in file order, parents may come after children', () => {
    const t = treeOf(small([
      { id: 'c', parent: 'b', name: 'C', kind: 'instance', key: 7 },
      { id: 'a', name: 'A', kind: 'file' },
      { id: 'b', parent: 'a', name: 'B' },
      { id: 'd', parent: 'b', name: 'D', props: { Mark: 'D-1', Width: 900, Flag: true, Bad: { x: 1 } } },
    ]));
    expect(t.count).toBe(4);
    expect(t.roots).toEqual([1]);
    expect(Array.from(t.children.slice(t.childStart[2]!, t.childStart[3]!))).toEqual([0, 3]);
    expect(t.key[0]).toBe('7');
    expect(t.props[3]).toEqual({ Mark: 'D-1', Width: 900, Flag: 'Yes' });
  });
  it('refuses another format with the versions it reads', () => {
    const r = readTreeJson({ format: 'xray-tree/2', nodes: [] }, 'f.tree.json');
    expect(r.ok).toBe(false);
    expect(!r.ok && r.error).toMatch(/xray-tree\/2.*xray-tree\/1/);
    expect(readTreeJson({ nodes: [] }, 'f').ok).toBe(false);
  });
  it('names the node of each problem', () => {
    const err = (nodes: unknown[]): string => { const r = readTreeJson(small(nodes), 'f.tree.json'); return r.ok ? '' : r.error; };
    expect(err([{ id: 'a', name: 'A' }, { id: 'a', name: 'B' }])).toMatch(/"a" is used by node 1 and node 2/);
    expect(err([{ id: 'a', parent: 'zz', name: 'A' }])).toMatch(/"a" names the parent "zz"/);
    expect(err([{ id: 'a', parent: 'b', name: 'A' }, { id: 'b', parent: 'a', name: 'B' }])).toMatch(/cycle/);
    expect(err([{ id: 'a' }])).toMatch(/"a" has no "name"/);
    expect(err([{ name: 'x' }])).toMatch(/node 1 has no "id"/);
    expect(readTree('{ nope', 'f.tree.json').ok).toBe(false);
  });
});

describe('linking the FZK-Haus', () => {
  it('finds Attr.Tag without a link field, and links every kept instance', () => {
    const { model, json, tree } = fzk({ link: false });
    expect(json['link']).toBeUndefined();
    const link = linkTree(tree, envOfModel(model, null));
    const r = link.roots[0]!;
    expect(r.field).toBe(FIELD_TAG);
    expect(r.how).toBe('found');
    expect(r.ifcFile).toBe('AC20-FZK-Haus.ifc');
    expect(r.keyed).toBe(r.found);
    expect(r.keyed).toBeGreaterThan(50);
    expect(link.notInIfc).toEqual([]);
    expect(describeRoot(r)).toMatch(/linked by Attr\.Tag: \d+ of \d+ found in AC20-FZK-Haus\.ifc/);
  });
  it('a tenth dropped gives the leftovers, extra nodes give "not in the IFC"', () => {
    const { model, tree, products } = fzk({ link: false, dropShare: 0.1, extra: 4 });
    const link = linkTree(tree, envOfModel(model, null));
    const r = link.roots[0]!;
    expect(r.keyed - 4).toBe(r.found);
    expect(link.notInIfc.length).toBe(4);
    const reached = new Set<number>();
    for (const e of link.nodeEls) if (e) for (const id of e) reached.add(id);
    expect(link.onlyInIfc.length).toBe(products.length - reached.size);
    expect(link.onlyInIfc.length).toBeGreaterThan(0);
    // the count lost is about a tenth of the products
    expect(link.onlyInIfc.length / products.length).toBeGreaterThan(0.02);
    expect(link.onlyInIfc.length / products.length).toBeLessThan(0.25);
  });
  it('the file names the field, the setting overrides it', () => {
    const { model, tree } = fzk();
    const env = envOfModel(model, null);
    expect(linkTree(tree, env).roots[0]!.how).toBe('file');
    const set = linkTree(tree, env, { linkField: 'Attr.Name' });
    expect(set.roots[0]!.how).toBe('setting');
    expect(set.roots[0]!.found).toBeLessThan(linkTree(tree, env).roots[0]!.found);
    expect(describeRoot(set.roots[0]!)).toMatch(/setting model\.sourceTree\.linkField/);
  });
  it('a node with a GlobalId wins over its key', () => {
    const { model, products } = fzk();
    const [a, b] = products;
    const tree = treeOf(small([{ id: 'r', name: 'R', kind: 'file' }, { id: 'n', parent: 'r', name: 'N', key: a!.tag, ifc: b!.globalId }]));
    const link = linkTree(tree, envOfModel(model, null));
    expect(Array.from(link.nodeEls[1]!)).toEqual([model.byGlobalId.get(b!.globalId)]);
  });
  it('one key can reach several elements, one element can sit under several nodes (the first wins)', () => {
    const model = modelOfProducts([
      { globalId: 'G1', ifcClass: 'IFCWALL', name: 'W:a:1', tag: '100', storey: 'L1' },
      { globalId: 'G2', ifcClass: 'IFCWALL', name: 'W:a:2', tag: '100', storey: 'L1' },
      { globalId: 'G3', ifcClass: 'IFCWALL', name: 'W:a:3', tag: '300', storey: 'L1' },
    ]);
    const tree = treeOf(small([
      { id: 'f', name: 'F', kind: 'file' },
      { id: 'n1', parent: 'f', name: 'N1', key: '100' },
      { id: 'n2', parent: 'f', name: 'N2', key: '300' },
      { id: 'n3', parent: 'f', name: 'N3', key: '300' },
    ]));
    const link = linkTree(tree, envOfModel(model, null));
    expect(Array.from(link.nodeEls[1]!)).toEqual([0, 1]);
    expect(link.firstNode[2]).toBe(2);
    const idx = new SourceIndex([{ tree, link }], 3);
    expect(idx.nodeOfElement(2)).toBe(refOf(0, 2));
    expect(idx.nodesOfElement(2)).toEqual([refOf(0, 2), refOf(0, 3)]);
    expect(idx.elementsBelow(refOf(0, 0))).toEqual([0, 1, 2]);
  });
  it('an upstream object whose parts are linked below it (a curtain wall) is found, not "Not in the IFC"', () => {
    const model = modelOfProducts([
      { globalId: 'P1', ifcClass: 'IFCPLATE', name: 'Panel:a:1', tag: '501', storey: 'L1' },
      { globalId: 'P2', ifcClass: 'IFCMEMBER', name: 'Mullion:a:2', tag: '502', storey: 'L1' },
    ]);
    const tree = treeOf(small([
      { id: 'f', name: 'F', kind: 'file' },
      { id: 'cw', parent: 'f', name: 'Curtain Wall [500]', key: '500' },
      { id: 'p1', parent: 'cw', name: 'Panel [501]', key: '501' },
      { id: 'p2', parent: 'cw', name: 'Mullion [502]', key: '502' },
      { id: 'gone', parent: 'f', name: 'Not exported [600]', key: '600' },
    ]));
    const link = linkTree(tree, envOfModel(model, null), { linkField: 'Attr.Tag' });
    expect(link.notInIfc).toEqual([4]);
    expect(link.roots[0]!.found).toBe(3);
    expect(link.roots[0]!.keyed).toBe(4);
  });
  it('finds the number at the end of a Revit name when Tag has no match', () => {
    const model = modelOfProducts([
      { globalId: 'G1', ifcClass: 'IFCDOOR', name: 'M_Door:1730 x 2134mm:1730 x 2134mm:367888', tag: '', storey: 'L1' },
      { globalId: 'G2', ifcClass: 'IFCDOOR', name: 'M_Door:1730 x 2134mm:1730 x 2134mm:367890', tag: '', storey: 'L1' },
    ]);
    const tree = treeOf(small([{ id: 'f', name: 'F' }, { id: 'a', parent: 'f', name: 'A', key: '367888' }, { id: 'b', parent: 'f', name: 'B', key: '367890' }]));
    const r = linkTree(tree, envOfModel(model, null)).roots[0]!;
    expect(r.field).toBe(FIELD_NAME_LAST);
    expect(r.found).toBe(2);
  });
  it('says plainly when nothing matches', () => {
    const { model } = fzk();
    const tree = treeOf(small([{ id: 'f', name: 'F.rvt' }, { id: 'a', parent: 'f', name: 'A', key: 'nope-1' }]));
    const link = linkTree(tree, envOfModel(model, null));
    expect(link.roots[0]!.found).toBe(0);
    expect(describeRoot(link.roots[0]!)).toMatch(/not linked/);
    expect(link.onlyInIfc).toEqual([]);
  });
});

describe('size', () => {
  it('parses and links 100,000 nodes in about a second', () => {
    const n = 100_000;
    const products = Array.from({ length: n }, (_v, i) => ({ globalId: `G${i}`, ifcClass: 'IFCWALL', name: `W:t${i % 50}:${i}`, tag: String(1_000_000 + i), storey: `L${i % 8}` }));
    const model = modelOfProducts(products);
    const nodes: unknown[] = [{ id: 'f', name: 'Big.rvt', kind: 'file' }];
    for (let l = 0; l < 8; l++) {
      nodes.push({ id: `l${l}`, parent: 'f', name: `L${l}`, kind: 'level' });
      for (let c = 0; c < 5; c++) nodes.push({ id: `c${l}.${c}`, parent: `l${l}`, name: `Cat ${c}`, kind: 'category' });
    }
    for (let i = 0; i < n; i++) nodes.push({ id: `i${i}`, parent: `c${i % 8}.${i % 5}`, name: `Wall [${1_000_000 + i}]`, kind: 'instance', key: String(1_000_000 + i) });
    const text = JSON.stringify({ format: 'xray-tree/1', nodes });
    const t0 = performance.now();
    const r = readTree(text, 'big.tree.json');
    if (!r.ok) throw new Error(r.error);
    const link = linkTree(r.tree, envOfModel(model, null));
    const ms = performance.now() - t0;
    expect(link.roots[0]!.found).toBe(n);
    expect(link.roots[0]!.field).toBe(FIELD_TAG);
    expect(ms).toBeLessThan(1500);
  });
});
