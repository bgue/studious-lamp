// The `source` query namespace (docs-features/source-tree.md): source.key, source.id, source.name, source.kind, source.path, source.file and
// source.<property> over a linked tree, in the search bar, criteria sets and scripts. Without a tree the columns read as empty and say why.
import { describe, expect, it } from 'vitest';
import { runQuery } from '../src/query';
import { modelTable, resetModelTable } from '../src/query/table';
import { mentionsSource, splitUnknown } from '../src/query/unknown';
import { attachSourceColumns } from '../src/sourcetree/columns';
import { envOfModel } from '../src/sourcetree/env';
import { linkTree } from '../src/sourcetree/link';
import { SourceIndex } from '../src/sourcetree/store';
import { evaluateSet } from '../src/setsEdit';
import { addCriteriaSet } from '../src/selectionSets';
import { fzk, modelOfProducts, treeOf } from './sourcetree-helpers';
import { pathQuery } from '../src/sourcetree/queries';

function linked(o = {}) {
  const f = fzk({ props: true, ...o });
  const link = linkTree(f.tree, envOfModel(f.model, null));
  const index = new SourceIndex([{ tree: f.tree, link }], f.model.elements.length);
  return { ...f, link, index };
}

describe('source.* columns', () => {
  it('source.key finds the element by its upstream id', () => {
    const { model, products, index } = linked();
    attachSourceColumns(model, index);
    const p = products.find((x) => x.tag)!;
    const r = runQuery(model, `source.key = '${p.tag}'`);
    expect(r.error).toBeNull();
    expect(r.unknown).toEqual([]);
    expect(r.ids.map((i) => model.elements[i]!.globalId)).toContain(p.globalId);
    const two = products.filter((x) => x.tag).slice(0, 2);
    const r2 = runQuery(model, `source.key IN ('${two[0]!.tag}', '${two[1]!.tag}')`);
    expect(r2.ids.length).toBeGreaterThanOrEqual(2);
  });
  it('source.path with LIKE, source.kind with class, source.file, source.name, source.id', () => {
    const { model, index, products } = linked();
    attachSourceColumns(model, index);
    const doors = runQuery(model, "source.path LIKE 'FZK.rvt/%/Doors/%'");
    const byClass = runQuery(model, "class = 'IfcDoor'");
    expect(doors.ids.length).toBe(byClass.ids.length);
    expect(doors.ids.length).toBeGreaterThan(0);
    const both = runQuery(model, "source.kind = 'instance' AND class = 'IfcDoor'");
    expect(both.ids.length).toBe(byClass.ids.length);
    expect(runQuery(model, "source.kind = 'level'").ids).toEqual([]);
    expect(runQuery(model, "source.file = 'FZK.rvt'").ids.length).toBe(index.firstRef.filter((x) => x >= 0).length);
    const p = products.find((x) => x.tag)!;
    expect(runQuery(model, `source.id = 'inst:${p.tag}'`).ids.length).toBeGreaterThan(0);
    expect(runQuery(model, `source.name LIKE '% [${p.tag}]'`).ids.length).toBeGreaterThan(0);
  });
  it('an upstream property is a column, quoted when it has a space', () => {
    const { model, index } = linked();
    attachSourceColumns(model, index);
    const a = runQuery(model, `"source.Fire Rating" = 'EI 30'`);
    const b = runQuery(model, `"source.Fire Rating" = 'EI 60'`);
    expect(a.unknown).toEqual([]);
    expect(a.ids.length).toBeGreaterThan(0);
    expect(a.ids.length + b.ids.length).toBe(index.firstRef.filter((x) => x >= 0).length);
    expect(runQuery(model, "source.Mark LIKE 'M-%'").ids.length).toBe(a.ids.length + b.ids.length);
  });
  it('an element with no node gives NULL', () => {
    const { model, index } = linked({ dropShare: 0.3 });
    attachSourceColumns(model, index);
    const none = runQuery(model, 'source.key IS NULL');
    const some = runQuery(model, 'source.key IS NOT NULL');
    expect(none.ids.length).toBeGreaterThan(0);
    expect(none.ids.length + some.ids.length).toBe(model.elements.length);
  });
  it('lists the columns in the table and drops them when the tree goes', () => {
    const { model, index } = linked();
    attachSourceColumns(model, index);
    const names = modelTable(model).columns().map((c) => c.name);
    for (const n of ['source.key', 'source.id', 'source.name', 'source.kind', 'source.path', 'source.file', 'source.Fire Rating', 'source.Mark']) expect(names).toContain(n);
    attachSourceColumns(model, null);
    expect(modelTable(model).columns().some((c) => c.name.startsWith('source.'))).toBe(false);
    expect(runQuery(model, "source.key = 'x'").unknown).toEqual(['source.key']);
  });
  it('without a tree the query says so, plainly', () => {
    const { model } = linked();
    resetModelTable(model);
    const r = runQuery(model, "source.key = '367888'");
    expect(r.ids).toEqual([]);
    expect(r.unknown).toEqual(['source.key']);
    const u = splitUnknown(model, r.unknown);
    expect(u.needsTree).toBe(true);
    expect(u.other).toEqual([]);
    expect(u.source).toMatch(/needs the source tree: drop its \.tree\.json/);
    const mixed = splitUnknown(model, ['Nope.x', 'source.key']);
    expect(mixed.other).toEqual(['Nope.x']);
  });
  it('with a tree an unknown source column is a different sentence', () => {
    const { model, index } = linked();
    attachSourceColumns(model, index);
    const u = splitUnknown(model, ['source.Nope']);
    expect(u.needsTree).toBe(false);
    expect(u.source).toMatch(/The source tree has no column "source\.Nope"/);
  });
  it('mentionsSource sees the namespace in any spelling of the column', () => {
    expect(mentionsSource("source.key = '1'")).toBe(true);
    expect(mentionsSource(`class = 'IfcDoor' AND "source.Fire Rating" = 'x'`)).toBe(true);
    expect(mentionsSource("class = 'IfcDoor'")).toBe(false);
  });
});

describe('criteria sets over source.*', () => {
  it('evaluates with the tree, and keeps its members without it', () => {
    const { model, index, products } = linked();
    attachSourceColumns(model, index);
    const p = products.find((x) => x.tag)!;
    const q = `source.key = '${p.tag}'`;
    const sets = addCriteriaSet([], 'By key', q, []);
    const withTree = evaluateSet(model, sets[0]!);
    expect(withTree.globalIds).toContain(p.globalId);
    attachSourceColumns(model, null);
    const without = evaluateSet(model, withTree);
    expect(without).toBe(withTree);
    expect(without.globalIds).toEqual(withTree.globalIds);
    // a set made without the tree has no members and says so through the unknown column, not through silence
    expect(runQuery(model, q).unknown).toEqual(['source.key']);
  });
});

describe('the query of a node', () => {
  it('is the path itself or the path and a slash, with LIKE wildcards escaped', () => {
    const q = pathQuery('Clinic.rvt/Level 1/Doors/100%_a');
    expect(q).toBe("(source.path = 'Clinic.rvt/Level 1/Doors/100%_a' OR source.path LIKE 'Clinic.rvt/Level 1/Doors/100\\%\\_a/%')");
    const model = modelOfProducts([]);
    expect(runQuery(model, q).error).toBeNull();
  });
  it('selects the node and everything below it, exactly', () => {
    const { model, index, tree } = linked();
    attachSourceColumns(model, index);
    // a family node: the query and the node agree on the elements
    const fam = Array.from({ length: tree.count }, (_v, i) => i).find((i) => tree.kind[i] === 'family' && index.elementsBelow(index.trees.length * 0 + i).length > 0)!;
    const path = index.path(fam);
    const got = runQuery(model, pathQuery(path)).ids.sort((a, b) => a - b);
    expect(got).toEqual(index.elementsBelow(fam));
    expect(got.length).toBeGreaterThan(0);
    // a sibling whose name starts the same does not match
    const prefix = runQuery(model, pathQuery(path.slice(0, -1)));
    expect(prefix.ids.length).toBe(0);
  });
  it('a name with a quote is exact', () => {
    const tree = treeOf({ format: 'xray-tree/1', nodes: [{ id: 'f', name: "O'Neil.rvt" }, { id: 'a', parent: 'f', name: 'A', key: '1' }] });
    const model = modelOfProducts([{ globalId: 'G1', ifcClass: 'IFCWALL', name: 'W', tag: '1', storey: 'L1' }]);
    const link = linkTree(tree, envOfModel(model, null));
    const index = new SourceIndex([{ tree, link }], 1);
    attachSourceColumns(model, index);
    expect(runQuery(model, pathQuery("O'Neil.rvt/A")).ids).toEqual([0]);
    expect(runQuery(model, pathQuery("O'Neil.rvt")).ids).toEqual([0]);
  });
});
