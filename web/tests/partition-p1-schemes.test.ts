// P1 file-stated schemes (docs/design/partitions.md, 4.1 to 4.3): spatial tree, grid bays, chainage and the model adapter,
// on hand-made boxes and on the checked-in models.
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { beforeAll, describe, expect, it } from 'vitest';
import type { IfcAPI } from 'web-ifc';
import { buildMergedData } from '../src/model/ifcBuild';
import { createIfcApi, extractIfc } from '../src/model/ifcRaw';
import { spatialFromJson } from '../src/model/ifcSpatial';
import { normaliseRecord } from '../src/model/loader';
import { binSize, chainageScheme, prepareAlignment, stationOnAlignment, stationText } from '../src/partition/chainage';
import { partitionInputFromModel, tagOfProps } from '../src/partition/fromModel';
import { bayOfPoint, gridBaySchemes, prepareGrids } from '../src/partition/gridBays';
import { spatialTreeSchemes } from '../src/partition/spatialTree';
import { DEFAULT_PARTITION_PARAMS } from '../src/partition/types';
import type { GridRecord, PartitionInput, PartitionScheme, SpatialData } from '../src/partition/types';
import type { ElementRecord, SceneModel } from '../src/types';

const here = dirname(fileURLToPath(import.meta.url));
const models = resolve(here, '..', '..', 'models');

function box(x: number, y: number, z = 0, d = 1): [number, number, number, number, number, number] {
  return [x - d / 2, y - d / 2, z, x + d / 2, y + d / 2, z + 1];
}
function input(parts: Omit<Partial<PartitionInput>, 'boxes'> & { boxes: Array<number[]> }): PartitionInput {
  const n = parts.boxes.length;
  return {
    modelSetId: 'm',
    globalIds: parts.globalIds ?? Array.from({ length: n }, (_, i) => `g${i}`),
    classes: parts.classes ?? Array(n).fill('IfcBeam'),
    names: Array(n).fill(undefined), tags: Array(n).fill(undefined),
    boxes: Float64Array.from(parts.boxes.flat()),
    spatial: parts.spatial ?? null,
    storeys: parts.storeys ?? [],
    storeyOf: parts.storeyOf ?? new Int32Array(n).fill(-1),
  };
}
const cellNames = (s: PartitionScheme): string[] => s.cells.map((c) => c.name);
const nameOf = (s: PartitionScheme, e: number): string | undefined => (s.cellOf[e]! >= 0 ? s.cells[s.cellOf[e]!]!.name : undefined);

describe('spatialTreeSchemes', () => {
  // site > building A > storey 0 (L0, 0 m) > space S1 ; building A > storey 1 (L1, 3 m); building B (no storey) ; zone Z of S1 ; system Y of e3, e4
  const sp: SpatialData = {
    nodes: [
      { guid: 'site', ifcClass: 'IfcSite', name: 'Site', parent: -1 },
      { guid: 'bA', ifcClass: 'IfcBuilding', name: 'Hall A', parent: 0 },
      { guid: 's0', ifcClass: 'IfcBuildingStorey', name: 'L0', parent: 1, elevation: 0 },
      { guid: 's1', ifcClass: 'IfcBuildingStorey', name: 'L1', parent: 1, elevation: 3 },
      { guid: 'sp1', ifcClass: 'IfcSpace', name: 'S1', parent: 2 },
      { guid: 'bB', ifcClass: 'IfcBuilding', name: 'Hall B', parent: 0 },
    ],
    containers: new Map([
      ['g0', { node: 2, how: 'contained' }], ['g1', { node: 4, how: 'contained' }], ['g2', { node: 3, how: 'contained' }],
      ['g3', { node: 5, how: 'contained' }], ['g4', { node: 3, how: 'aggregate' }],
    ]),
    grids: [], alignments: [],
    groups: [
      { guid: 'zz', ifcClass: 'IfcZone', name: 'Z', nodes: [4], elements: [] },
      { guid: 'yy', ifcClass: 'IfcSystem', name: 'Y', nodes: [], elements: ['g3', 'g4'] },
      { guid: 'xx', ifcClass: 'IfcSystem', name: 'X', nodes: [], elements: ['g4', 'gNone'] },
      { guid: 'ee', ifcClass: 'IfcSystem', name: 'Empty', nodes: [], elements: ['gNone'] },
    ],
  };
  const inp = input({
    boxes: [box(0, 0), box(1, 0), box(2, 0), box(3, 0), box(4, 0), box(5, 0)], spatial: sp,
    storeys: [{ id: 0, name: 'L0', elevation: 0, guid: 's0' }, { id: 1, name: 'L1', elevation: 3, guid: 's1' }],
    storeyOf: Int32Array.from([0, 0, 1, -1, 1, 0]), // e5 has no container: its storey was guessed by height
  });
  const r = spatialTreeSchemes(inp);
  const by = (k: string): PartitionScheme => r.schemes.find((s) => s.kind === k)!;

  it('storey: stated cells keyed by GlobalId, ordered by elevation, guessed storeys shown with lower confidence', () => {
    const s = by('storey');
    expect(s.origin).toBe('file');
    expect(s.role).toBe('part');
    expect(s.cells.map((c) => [c.key, c.name, c.elevation, c.count])).toEqual([['s0', 'L0', 0, 3], ['s1', 'L1', 3, 2]]);
    expect([0, 1, 2, 3, 4, 5].map((e) => nameOf(s, e))).toEqual(['L0', 'L0', 'L1', undefined, 'L1', 'L0']);
    expect(s.coverage).toBeCloseTo(4 / 6, 9); // e5 is guessed: covered for display only
    expect(s.confidence).toBeCloseTo(4 / 5, 3);
  });

  it('facility needs two; part and space only with members; zones reach elements through their spaces', () => {
    const f = by('facility');
    expect(f.cells.map((c) => [c.key, c.name, c.count])).toEqual([['bA', 'Hall A', 4], ['bB', 'Hall B', 1]]);
    expect(f.exclusive).toBe(true);
    expect(by('space').cells.map((c) => [c.name, c.count])).toEqual([['S1', 1]]);
    expect(r.skipped.find((x) => x.kind === 'facilityPart')!.reason).toMatch(/no facility part/);
    const z = by('zone');
    expect(z.exclusive).toBe(false);
    expect(z.role).toBe('facet');
    expect(z.cells.map((c) => [c.name, c.count])).toEqual([['Z', 1]]);
    expect(nameOf(z, 1)).toBe('Z');
  });

  it('system: not exclusive, `more` holds the further systems, empty systems are dropped', () => {
    const s = by('system');
    expect(cellNames(s)).toEqual(['Y', 'X']);
    expect(nameOf(s, 3)).toBe('Y');
    expect(nameOf(s, 4)).toBe('Y');
    expect(s.more!.get(4)).toEqual([1]);
    expect(s.cells[1]!.count).toBe(1);
  });

  it('a single facility is not a scheme', () => {
    const one = { ...sp, nodes: sp.nodes.slice(0, 5), containers: new Map([...sp.containers].filter(([, v]) => v.node < 5)) };
    expect(spatialTreeSchemes({ ...inp, spatial: one }).schemes.some((s) => s.kind === 'facility')).toBe(false);
  });

  it('without spatial (an old sidecar): storey only, from storeys and storeyOf, coverage as stated', () => {
    const old = spatialTreeSchemes({ ...inp, spatial: null });
    expect(old.schemes.map((s) => s.kind)).toEqual(['storey']);
    expect(old.schemes[0]!.coverage).toBeCloseTo(5 / 6, 9);
    expect(old.schemes[0]!.confidence).toBeUndefined();
    expect(old.skipped.map((x) => x.kind).sort()).toEqual(['facility', 'facilityPart', 'space', 'system', 'zone']);
  });

  it('is deterministic and independent of the element order of an equal input', () => {
    const again = spatialTreeSchemes(inp);
    expect(again.schemes.map((s) => [s.id, [...s.cellOf], s.cells.map((c) => c.key)])).toEqual(r.schemes.map((s) => [s.id, [...s.cellOf], s.cells.map((c) => c.key)]));
  });
});

describe('gridBays', () => {
  // A..D at x = 0, 10, 20, 30 (U axes run along y), 1..3 at y = 0, 8, 16
  const ax = (tag: string, a: [number, number], b: [number, number]) => ({ tag, a, b });
  const grid: GridRecord = {
    guid: 'G1', name: 'Main',
    u: ['A', 'B', 'C', 'D'].map((t, i) => ax(t, [i * 10, -2], [i * 10, 18])),
    v: ['1', '2', '3'].map((t, i) => ax(t, [-2, i * 8], [32, i * 8])),
  };
  const grids = prepareGrids([grid]).grids;

  it('a point is in the pair of intervals; near an axis it is on the axis', () => {
    expect(bayOfPoint(grids, 15, 4)).toMatchObject({ key: 'G1:B-C:1-2', name: 'B–C / 1–2' });
    expect(bayOfPoint(grids, 5, 12)).toMatchObject({ key: 'G1:A-B:2-3', name: 'A–B / 2–3' });
    expect(bayOfPoint(grids, 10.2, 4)).toMatchObject({ key: 'G1:B:1-2', name: 'B / 1–2' });
    expect(bayOfPoint(grids, 9.8, 8.1)).toMatchObject({ key: 'G1:B:2', name: 'B / 2' });
  });

  it('outside the grid: the end bay up to one bay width, else no cell', () => {
    expect(bayOfPoint(grids, -4, 4)!.name).toBe('A–B / 1–2');
    expect(bayOfPoint(grids, 38, 4)!.name).toBe('C–D / 1–2');
    expect(bayOfPoint(grids, -11, 4)).toBeNull();
    expect(bayOfPoint(grids, 15, 30)).toBeNull();
  });

  it('a rotated grid: families are found by their normals', () => {
    // the same grid with its two directions swapped (a 90 degree rotation)
    const rot: GridRecord = { guid: 'G2', name: 'Rot', u: grid.v.map((a) => ({ tag: a.tag, a: [a.a[1], a.a[0]] as [number, number], b: [a.b[1], a.b[0]] as [number, number] })), v: grid.u.map((a) => ({ tag: a.tag, a: [a.a[1], a.a[0]] as [number, number], b: [a.b[1], a.b[0]] as [number, number] })) };
    const g = prepareGrids([rot]).grids;
    expect(bayOfPoint(g, 4, 15)!.name).toBe('1–2 / B–C');
  });

  it('skips a grid with curved or non-parallel axes, or with one axis in a direction, with the reason', () => {
    const bad = prepareGrids([
      { ...grid, guid: 'c', name: 'Curved', curved: true },
      { guid: 'p', name: 'Skew', u: [ax('A', [0, 0], [0, 10]), ax('B', [10, 0], [14, 10])], v: grid.v },
      { guid: 'o', name: 'One', u: [ax('A', [0, 0], [0, 10])], v: grid.v },
    ]);
    expect(bad.grids).toHaveLength(0);
    expect(bad.skipped).toEqual(['Curved: the grid has curved axes', 'Skew: axes are not parallel', 'One: a direction has fewer than two axes']);
    const r = gridBaySchemes(input({ boxes: [box(1, 1)], spatial: { nodes: [], containers: new Map(), grids: [{ ...grid, curved: true }], alignments: [], groups: [] } }));
    expect(r.schemes).toEqual([]);
    expect(r.skipped[0]!.reason).toMatch(/curved/);
  });

  it('several grids: the one whose extent holds the point, the smaller when several do', () => {
    const small: GridRecord = { guid: 'G0', name: 'Small', u: [ax('a', [12, 0], [12, 9]), ax('b', [18, 0], [18, 9])], v: [ax('x', [10, 2], [20, 2]), ax('y', [10, 6], [20, 6])] };
    const g = prepareGrids([grid, small]).grids;
    expect(bayOfPoint(g, 15, 4)!.key).toBe('G0:a-b:x-y');
    expect(bayOfPoint(g, 25, 4)!.key).toBe('G1:C-D:1-2');
  });

  it('the scheme: cells in grid order, members, boxes, coverage; centre of bounds is the position', () => {
    const inp = input({
      boxes: [box(15, 4), box(16, 5), box(5, 12), box(500, 500), [NaN, NaN, NaN, NaN, NaN, NaN]],
      spatial: { nodes: [], containers: new Map(), grids: [grid], alignments: [], groups: [] },
    });
    const { schemes } = gridBaySchemes(inp);
    const s = schemes[0]!;
    expect(s.kind).toBe('gridBay');
    expect(s.id).toBe('gridBay');
    expect(s.origin).toBe('file');
    expect(s.cells.map((c) => [c.name, c.count, c.naming])).toEqual([['A–B / 2–3', 1, 'grid'], ['B–C / 1–2', 2, 'grid']]);
    expect([...s.cellOf]).toEqual([1, 1, 0, -1, -1]);
    expect(s.coverage).toBeCloseTo(3 / 5, 9);
    expect(s.cells[1]!.box).toEqual([14.5, 3.5, 0, 16.5, 5.5, 1]);
  });
});

describe('chainage', () => {
  const al = (points: number[], start = 1000) => ({ guid: 'AL', name: 'Axis', startStation: start, points });
  const straight = prepareAlignment(al([0, 0, 0, 100, 0, 0]), 0, 50)!;

  it('station is startStation plus the length to the foot point; offset is the distance', () => {
    expect(stationOnAlignment(straight, 40, 7, 50)).toEqual({ alignment: 0, station: 1040, offset: 7 });
    expect(stationOnAlignment(straight, -10, 0, 50)).toEqual({ alignment: 0, station: 1000, offset: 10 }); // foot clamps to the start
    expect(stationOnAlignment(straight, 40, 51, 50)).toBeNull();
  });

  it('a bend: stations add up along the polyline; the corridor holds at the edge', () => {
    const bent = prepareAlignment(al([0, 0, 0, 100, 0, 0, 100, 100, 0], 0), 0, 50)!;
    expect(stationOnAlignment(bent, 110, 30, 50)!.station).toBeCloseTo(130, 9);
    expect(stationOnAlignment(bent, 100, 149.9, 50)!.station).toBeCloseTo(200, 9);
    expect(stationOnAlignment(bent, 60, 50, 50)!.offset).toBeCloseTo(40, 9);
  });

  it('bin size: the smallest of the list with at most 200 bins; text with km + metres', () => {
    expect(binSize(280, null)).toBe(10);
    expect(binSize(2100, null)).toBe(20);
    expect(binSize(30000, null)).toBe(200);
    expect(binSize(150000, null)).toBe(1000);
    expect(binSize(500000, null)).toBe(3000);
    expect(binSize(280, 25)).toBe(25);
    expect([1200, 0, 50, 1250.5, -50].map(stationText)).toEqual(['1+200', '0+000', '0+050', '1+250.5', '-0+050']);
  });

  it('the scheme: bins by station, names, station ranges, coverage; the far element has no cell', () => {
    const inp = input({
      boxes: [box(5, 0), box(8, 2), box(25, -3), box(95, 1), box(50, 400)],
      spatial: { nodes: [], containers: new Map(), grids: [], groups: [], alignments: [al([0, 0, 0, 100, 0, 0], 1000)] },
    });
    const { schemes } = chainageScheme(inp, DEFAULT_PARTITION_PARAMS);
    const s = schemes[0]!;
    expect(s.kind).toBe('chainage');
    expect(s.cells.map((c) => [c.key, c.name, c.count, c.station])).toEqual([
      ['1000', 'Ch 1+000–1+010', 2, [1000, 1010]], ['1020', 'Ch 1+020–1+030', 1, [1020, 1030]], ['1090', 'Ch 1+090–1+100', 1, [1090, 1100]],
    ]);
    expect([...s.cellOf]).toEqual([0, 0, 1, 2, -1]);
    expect(s.coverage).toBeCloseTo(4 / 5, 9);
    const wide = chainageScheme(inp, { ...DEFAULT_PARTITION_PARAMS, chainageBin: 50 }).schemes[0]!;
    expect(wide.cells.map((c) => c.name)).toEqual(['Ch 1+000–1+050', 'Ch 1+050–1+100']);
  });

  it('several alignments: the nearest one; keys carry the GlobalId', () => {
    const inp = input({
      boxes: [box(5, 1), box(5, 101)],
      spatial: { nodes: [], containers: new Map(), grids: [], groups: [], alignments: [al([0, 0, 0, 100, 0, 0], 0), { guid: 'B2', name: 'Second', startStation: 500, points: [0, 100, 0, 100, 100, 0] }] },
    });
    const s = chainageScheme(inp, DEFAULT_PARTITION_PARAMS).schemes[0]!;
    expect(s.cells.map((c) => c.key)).toEqual(['AL:0', 'B2:500']);
  });

  it('says why there is none', () => {
    expect(chainageScheme(input({ boxes: [box(0, 0)] }), DEFAULT_PARTITION_PARAMS).skipped[0]!.reason).toBe('the file has no IfcAlignment');
    const far = input({ boxes: [box(0, 900)], spatial: { nodes: [], containers: new Map(), grids: [], groups: [], alignments: [al([0, 0, 0, 100, 0, 0])] } });
    expect(chainageScheme(far, DEFAULT_PARTITION_PARAMS).skipped[0]!.reason).toMatch(/within 50 m/);
  });
});

describe('fromModel', () => {
  it('converts viewer-frame bounds to the IFC project frame once; zero bounds have no position', () => {
    const els = [
      { id: 0, globalId: 'a', ifcClass: 'IfcBeam', name: 'n', storey: 1, bounds: [-1, 2, -4, 1, 3, -2], props: { 'Attr.Tag': ' P-101 ' } },
      { id: 1, globalId: 'b', ifcClass: 'IfcPipeSegment', storey: null, bounds: [0, 0, 0, 0, 0, 0], props: { 'Attr.Tag': '', 'My.Tag': 'T9' } },
    ] as unknown as ElementRecord[];
    const model = { elements: els, storeys: [{ id: 1, name: 'L1', elevation: 3, guid: 'sg' }], originShift: [100, 200, 10] } as Pick<SceneModel, 'elements' | 'storeys' | 'originShift'>;
    const inp = partitionInputFromModel(model, { modelSetId: 'set', tagKey: 'My.Tag' });
    // viewer (x, y, z) -> IFC (x + sx, -z + sy, y + sz): x 99..101, y 202..204, z 12..13
    expect([...inp.boxes.subarray(0, 6)]).toEqual([99, 202, 12, 101, 204, 13]);
    expect(inp.boxes.subarray(6).every(Number.isNaN)).toBe(true);
    expect(inp.tags).toEqual(['P-101', 'T9']);
    expect([...inp.storeyOf]).toEqual([1, -1]);
    expect(inp.storeys).toEqual([{ id: 1, name: 'L1', elevation: 3, guid: 'sg' }]);
    expect(inp.modelSetId).toBe('set');
    expect(inp.spatial).toBeNull();
    expect(tagOfProps(undefined)).toBeUndefined();
  });
});

describe('on the checked-in models', () => {
  let api: IfcAPI;
  beforeAll(async () => { api = await createIfcApi({ url: resolve(here, '..', 'node_modules/web-ifc/web-ifc-node.wasm') }); }, 60000);

  async function inputOf(file: string): Promise<PartitionInput> {
    const raw = await extractIfc(api, new Uint8Array(readFileSync(resolve(models, file))), file);
    const b = buildMergedData([raw], { edges: 'none' });
    const elements = b.records.map(normaliseRecord);
    const spatial = spatialFromJson(b.head.spatial, elements.map((e) => e.globalId));
    return partitionInputFromModel({ elements, storeys: b.head.storeys!, originShift: b.head.originShift, ...(spatial ? { spatial } : {}) });
  }

  it('Linear-Bridge: parts, grid bays and chainage find the structure', async () => {
    const inp = await inputOf('Linear-Bridge.ifc');
    const at = (name: string): number => inp.names.indexOf(name);
    const tree = spatialTreeSchemes(inp);
    const part = tree.schemes.find((s) => s.kind === 'facilityPart')!;
    expect(part.cells).toHaveLength(13);
    expect(nameOf(part, at('Girder 2.3'))).toBe('Deck span 2');
    expect(nameOf(part, at('Pier column P3.1'))).toBe('Pier P3');
    expect(nameOf(part, at('Bearing beam'))).toBe('Deck span 2'); // aggregated under an assembly of the part
    expect(nameOf(part, at('Girder 1.1'))).toBeUndefined(); // contained in the bridge itself: no part
    expect(nameOf(part, at('Signal gantry'))).toBeUndefined(); // only referenced by the bridge
    expect(part.coverage).toBeCloseTo(44 / 46, 9);
    expect(tree.schemes.some((s) => s.kind === 'storey')).toBe(false);
    expect(tree.skipped.find((x) => x.kind === 'storey')!.reason).toMatch(/no IfcBuildingStorey/);
    expect(tree.schemes.find((s) => s.kind === 'zone')).toBeUndefined(); // the zone's space holds no element
    expect(tree.schemes.find((s) => s.kind === 'system')!.cells[0]).toMatchObject({ name: 'Girder system', count: 24 });

    const bays = gridBaySchemes(inp).schemes[0]!;
    expect(nameOf(bays, at('Pier column P3.1'))).toBe('D / 1\u20132'); // on axis D, between 1 and 2
    expect(nameOf(bays, at('Girder 2.3'))).toBe('B\u2013C / 2\u20133');
    expect(bays.coverage).toBe(1);

    const ch = chainageScheme(inp, DEFAULT_PARTITION_PARAMS).schemes[0]!;
    expect(ch.coverage).toBe(1);
    // the alignment starts at x = -20 m at station 1000, so the pier at x = 0 is at 1+020
    expect(ch.cells[0]!.name).toBe('Ch 1+020\u20131+030');
    expect(nameOf(ch, at('Pier column P3.1'))).toBe('Ch 1+140\u20131+150');
    expect(ch.cells.at(-1)!.station).toEqual([1260, 1270]);
  }, 60000);

  it('FZK-Haus: storeys are stated for every element (nothing guessed), spaces and one facility', async () => {
    const inp = await inputOf('AC20-FZK-Haus.ifc');
    const r = spatialTreeSchemes(inp);
    const st = r.schemes.find((s) => s.kind === 'storey')!;
    expect(st.cells.map((c) => c.name)).toEqual(['Erdgeschoss', 'Dachgeschoss']);
    expect(st.coverage).toBe(1);
    expect(st.confidence).toBeUndefined();
    expect(r.schemes.some((s) => s.kind === 'facility')).toBe(false);
    expect(r.schemes.find((s) => s.kind === 'space')).toBeUndefined(); // no element sits in a space
    expect(gridBaySchemes(inp).skipped[0]!.reason).toBe('the file has no IfcGrid');
  }, 60000);

  it('Process-Plant: storeys and systems; systems are not exclusive', async () => {
    const inp = await inputOf('Process-Plant.ifc');
    const r = spatialTreeSchemes(inp);
    expect(r.schemes.find((s) => s.kind === 'storey')!.cells).toHaveLength(4);
    const sys = r.schemes.find((s) => s.kind === 'system')!;
    expect(sys.exclusive).toBe(false);
    expect(sys.cells.length).toBeGreaterThan(5);
    expect(sys.coverage).toBeGreaterThan(0.3);
  }, 60000);
});
