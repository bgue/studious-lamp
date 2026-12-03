// Query columns of the partitions (docs/design/partitions.md, J1): unit, part, cell, facility, zone, system.
import { describe, expect, it } from 'vitest';
import { filterRows, freshTable } from '../src/query';
import { setModelPartitions, resetModelTable, modelTable } from '../src/query/table';
import { compute } from '../src/partition/compute';
import { partitionInputFromModel } from '../src/partition/fromModel';
import { DEFAULT_PARTITION_PARAMS } from '../src/partition/types';
import type { PartitionCell, PartitionScheme, PartitionSet, SchemeKind } from '../src/partition/types';
import type { ElementRecord, SceneModel } from '../src/types';

function model(n: number, props?: Record<string, string>): SceneModel {
  const elements: ElementRecord[] = Array.from({ length: n }, (_x, id) => ({
    id, globalId: `G${id}`, ifcClass: 'IfcPump', name: `P${id}`, storey: 0, color: [1, 1, 1, 1], bounds: [id, 0, 0, id + 1, 1, 1], ...(props ? { props } : {}),
  }));
  return {
    schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys: [{ id: 0, name: 'L0', elevation: 0 }], elements,
    relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map(elements.map((e) => [e.globalId, e.id])),
  };
}

const cells = (names: string[]): PartitionCell[] => names.map((name, i) => ({ key: String(i), name, naming: 'auto', count: 0 }));
function scheme(kind: SchemeKind, role: PartitionScheme['role'], names: string[], of: number[], inPath: boolean): PartitionScheme {
  return { id: kind, kind, role, origin: 'file', label: kind, exclusive: true, inPath, cells: cells(names), cellOf: Int32Array.from(of), coverage: 1 };
}
const set = (schemes: PartitionScheme[]): PartitionSet => ({ schema: 'xray-partitions/1', modelSetId: '', profile: 'plant', params: DEFAULT_PARTITION_PARAMS, schemes, skipped: [], hash: 'h' });

describe('partition columns', () => {
  it('are absent until partitions are attached, then unit, part and cell come from the path, facility, zone and system by kind', () => {
    const m = model(4);
    expect(freshTable(m).resolve('unit')).toBeNull();
    setModelPartitions(m, set([
      scheme('xyCluster', 'unit', ['North', 'South'], [0, 0, 1, -1], true),
      scheme('facility', 'unit', ['Hall'], [0, 0, 0, 0], false), // not in the path: still the `facility` column
      scheme('storey', 'part', ['L0', 'L1'], [0, 1, 1, 1], true),
      scheme('zone', 'facet', ['Wet'], [-1, 0, 0, -1], false),
    ]));
    const t = freshTable(m);
    expect(filterRows("unit = 'North'", t)).toEqual([0, 1]);
    expect(filterRows('unit IS NULL', t)).toEqual([3]);
    expect(filterRows("PART = 'L1' AND unit = 'South'", t)).toEqual([2]);
    expect(filterRows("facility = 'Hall'", t)).toEqual([0, 1, 2, 3]);
    expect(filterRows("zone = 'Wet'", t)).toEqual([1, 2]);
    expect(t.resolve('cell')).toBeNull(); // no cell scheme
    expect(t.resolve('system')).toBeNull();
    const cols = t.columns().filter((c) => ['unit', 'part', 'facility', 'zone'].includes(c.name));
    expect(cols.map((c) => [c.name, c.core, c.count])).toEqual([['unit', true, 3], ['part', true, 4], ['facility', true, 4], ['zone', true, 2]]);
    expect(t.distinct('unit').map((d) => [d.value, d.count])).toEqual([['North', 2], ['South', 1]]);
    expect(t.rowOf(2)).toMatchObject({ unit: 'South', part: 'L1', facility: 'Hall' });
    // survives a table reset, goes with a detach
    resetModelTable(m);
    expect(modelTable(m).resolve('unit')).toBe('unit');
    setModelPartitions(m, null);
    expect(modelTable(m).resolve('unit')).toBeNull();
  });

  it('a property key of the same name keeps the column', () => {
    const m = model(2, { unit: 'u1' });
    setModelPartitions(m, set([scheme('xyCluster', 'unit', ['North'], [0, 0], true)]));
    const t = freshTable(m);
    expect(filterRows("unit = 'u1'", t)).toEqual([0, 1]);
    expect(filterRows("unit = 'North'", t)).toEqual([]);
  });

  it('work on the output of compute', () => {
    const m = model(30);
    const input = partitionInputFromModel(m);
    const r = compute(input, DEFAULT_PARTITION_PARAMS);
    setModelPartitions(m, r.set);
    const t = freshTable(m);
    expect(t.resolve('part')).toBe('part');
    expect(filterRows("part = 'L0'", t)).toHaveLength(30);
  });
});
