// The `node` object of the script language (docs-features/source-tree.md, "Scripts"): naming a node, its facts and relations, `the node of it`,
// `the nodes`, nodes in the places that take elements, and check blocks over nodes. Without a tree each of them says it needs one.
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import type { CompileOptions } from '../src/anim/script/compiler';
import { objectSourceOf } from '../src/anim/script/objects';
import { resetModelTable, modelTable } from '../src/query/table';
import { attachSourceColumns } from '../src/sourcetree/columns';
import { envOfModel } from '../src/sourcetree/env';
import { linkTree } from '../src/sourcetree/link';
import { nodeSourceOf } from '../src/sourcetree/nodes';
import { SourceIndex } from '../src/sourcetree/store';
import { G, checkSetup, runChecks } from './checks-helpers';
import { treeOf } from './sourcetree-helpers';

const N = (id: string, parent: string | undefined, name: string, kind: string, extra: Record<string, unknown> = {}): Record<string, unknown> => ({ id, ...(parent ? { parent } : {}), name, kind, ...extra });

/** A Revit-shaped tree over the check model: door 1 and 2 under Level 1 / Doors, door 3 under Level 2 / Doors, an instance with no element, a container with none. */
const TREE = {
  format: 'xray-tree/1',
  nodes: [
    N('f', undefined, 'Clinic.rvt', 'file', { ifcFile: 'arch.ifc' }),
    N('l1', 'f', 'Level 1', 'level'),
    N('c1', 'l1', 'Doors', 'category'),
    N('t1', 'c1', 'M_Single', 'type'),
    N('d1', 't1', 'M_Single [101]', 'instance', { key: '101', ifc: G.door1, props: { 'Fire Rating': 'EI 30', Mark: 'D-1' } }),
    N('d2', 't1', 'M_Single [102]', 'instance', { key: '102', ifc: G.door2, props: { Mark: 'D-2' } }),
    N('d9', 't1', 'M_Single [109]', 'instance', { key: '109', props: { 'Fire Rating': 'EI 60' } }),
    N('l2', 'f', 'Level 2', 'level'),
    N('c2', 'l2', 'Doors', 'category'),
    N('d3', 'c2', 'M_Double [103]', 'instance', { key: '103', ifc: G.door3 }),
  ],
};

function setup(withTree = true): { opts: CompileOptions; gids: (ids: Iterable<number>) => string[] } {
  const s = checkSetup();
  if (withTree) {
    const tree = treeOf(TREE);
    const link = linkTree(tree, envOfModel(s.m, null));
    const index = new SourceIndex([{ tree, link }], s.m.elements.length);
    resetModelTable(s.m);
    attachSourceColumns(s.m, index);
    const table = modelTable(s.m);
    s.opts.objects = objectSourceOf(s.m, { modelName: 'Test building', table, nodes: () => nodeSourceOf(index, s.m) });
  }
  return { opts: s.opts, gids: (ids) => [...ids].map((i) => String(i)) };
}

const errs = (text: string, o: CompileOptions): string[] => compileScript(`script task\n${text}`, o).errors.filter((e) => e.severity === 'error').map((e) => e.message);
const logOf = async (text: string, o: CompileOptions): Promise<string[]> => {
  const r = await runChecks(text, o);
  if (!r.r.ok) throw new Error(`${r.r.message} ${r.r.diagnostics.map((d) => d.message).join('; ')}`);
  return r.log;
};

describe('node objects', () => {
  it('names a node by its path, its name and its key', async () => {
    const { opts } = setup();
    const out = await logOf([
      'log the path of node "Clinic.rvt/Level 1/Doors"',
      'log the name of node "Level 2"',
      'log the name of node key "102"',
      'log the kind of node key "102"',
      'log the key of node key "102"',
    ].join('\n'), opts);
    expect(out).toEqual(['Clinic.rvt/Level 1/Doors', 'Level 2', 'M_Single [102]', 'instance', '102']);
  });
  it('says plainly when a name fits no node or several', () => {
    const { opts } = setup();
    expect(errs('log the name of node "Nowhere"', opts).join(' ')).toMatch(/There is no node with the path or name "Nowhere"/);
    expect(errs('log the name of node "Doors"', opts).join(' ')).toMatch(/2 nodes are called "Doors"/);
    expect(errs('log the name of node key "999"', opts).join(' ')).toMatch(/no node with the key "999"/);
  });
  it('reads the facts and relations of a node', async () => {
    const { opts } = setup();
    const out = await logOf([
      'put node key "101" into d',
      'log the parent of d',
      'log the number of items in the children of node "Clinic.rvt/Level 1/Doors"',
      'log the count of the elements of node "Clinic.rvt/Level 1"',
      'log property "Fire Rating" of d',
      'log property "Mark" of node key "102"',
      'log property "Fire Rating" of node key "102"',
      'log the file of d',
    ].join('\n'), opts);
    expect(out).toEqual(['Clinic.rvt/Level 1/Doors/M_Single', '1', '2', 'EI 30', 'D-2', '', 'Clinic.rvt']);
  });
  it('gives the node of an element, or empty', async () => {
    const { opts } = setup();
    const out = await logOf([
      `put the node of element "${G.door3}" into n`,
      'log the path of n',
      `if the node of element "${G.wall}" is empty then log "none"`,
    ].join('\n'), opts);
    expect(out[0]).toBe('Clinic.rvt/Level 2/Doors/M_Double [103]');
    expect(out[1]).toBe('none');
  });
  it('lists the nodes and walks them', async () => {
    const { opts } = setup();
    const out = await logOf([
      'put the nodes into all',
      'log the number of items in all',
      'put 0 into k',
      'repeat for each n in the nodes',
      '  if the kind of n = "instance" then put k + 1 into k',
      'end repeat',
      'log k',
    ].join('\n'), opts);
    expect(out).toEqual(['10', '4']);
  });
  it('a node is elements: select, count and loop over them', async () => {
    const { opts } = setup();
    const out = await logOf([
      'log the count of node "Clinic.rvt/Level 1/Doors"',
      'repeat for each element in node "Clinic.rvt/Level 2"',
      '  log the name of it',
      'end repeat',
      'select node key "101"',
    ].join('\n'), opts);
    expect(out.slice(0, 2)).toEqual(['2', 'D-003']);
  });
  it('without a tree every node form says it needs the source tree', () => {
    const { opts } = setup(false);
    for (const t of ['log the name of node "Level 1"', 'log the name of node key "1"', 'put the nodes into x', `log the path of the node of element "${G.door1}"`]) {
      expect(errs(t, opts).join(' '), t).toMatch(/needs the source tree: drop its \.tree\.json/);
    }
  });
  it('knows a fact a node does not have', () => {
    const { opts } = setup();
    expect(errs('log the colour of node "Level 1"', opts).join(' ')).toMatch(/A node has no `colour`/);
  });
});

describe('check blocks over nodes', () => {
  it('runs over the nodes with a where on the head and bare names', async () => {
    const { opts } = setup();
    const r = await runChecks([
      'check "Every upstream door reached the IFC" for each n in the nodes where kind = "instance"',
      '  expect the count of the elements of n > 0 else "Not exported"',
      'end check',
    ].join('\n'), opts);
    expect(r.r.ok, r.r.message).toBe(true);
    const rows = r.published[0]!.results;
    expect(rows).toHaveLength(4);
    const bad = rows.filter((x) => x.result === 'fail');
    expect(bad).toHaveLength(1);
    expect(bad[0]).toMatchObject({ name: 'Clinic.rvt/Level 1/Doors/M_Single/M_Single [109]', globalid: '109', class: 'instance', reason: 'Not exported' });
  });
  it('compares an upstream prop with the element property', async () => {
    const { opts } = setup();
    const r = await runChecks([
      'check "The export kept the fire rating" for each door in class IfcDoor',
      '  where the node of door is not empty',
      '  where property "Fire Rating" of the node of door is not empty',
      '  expect property "Pset_DoorCommon.FireRating" of door = property "Fire Rating" of the node of door else "Upstream says otherwise"',
      'end check',
    ].join('\n'), opts);
    expect(r.r.ok, r.r.message).toBe(true);
    const rows = r.published[0]!.results;
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({ globalid: G.door1, result: 'pass' });
  });
  it('checks the block once in the editor without running it', () => {
    const { opts } = setup();
    const text = 'check "R" for each n in the nodes where kind = "instance"\n  expect the key of n is not empty\nend check\n';
    expect(errs(text, opts)).toEqual([]);
  });
  it('a check over nodes without a tree says so', () => {
    const { opts } = setup(false);
    expect(errs('check "R" for each n in the nodes\n  expect 1 = 1\nend check\n', opts).join(' ')).toMatch(/needs the source tree/);
  });
});
