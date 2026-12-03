// P1 readers (docs/design/partitions.md, sections 2 and 8): what the IFC reader keeps of the spatial structure, checked on the
// checked-in models, the sidecar round trip and the pure helpers of model/ifcSpatial.ts.
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { beforeAll, describe, expect, it } from 'vitest';
import type { IfcAPI } from 'web-ifc';
import { buildMergedData } from '../src/model/ifcBuild';
import { createIfcApi, extractIfc } from '../src/model/ifcRaw';
import {
  arcPoints, indexedPolyCurvePoints, isStraight, joinPieces, mergeSpatial, planLength, spatialFromJson, straightAxis, transformPoints,
} from '../src/model/ifcSpatial';
import type { RawSpatial } from '../src/model/ifcSpatial';
import { normaliseRecord, parseModel } from '../src/model/loader';
import type { RawModel } from '../src/model/ifcShared';

const here = dirname(fileURLToPath(import.meta.url));
const models = resolve(here, '..', '..', 'models');
let api: IfcAPI;
beforeAll(async () => {
  api = await createIfcApi({ url: resolve(here, '..', 'node_modules/web-ifc/web-ifc-node.wasm') });
}, 60000);

const read = (f: string): Promise<RawModel> => extractIfc(api, new Uint8Array(readFileSync(resolve(models, f))), f);

describe('reader on Linear-Bridge.ifc (IFC4X3)', () => {
  let raw: RawModel;
  beforeAll(async () => { raw = await read('Linear-Bridge.ifc'); }, 60000);

  it('keeps the nodes with their parents (bridge, parts, space)', () => {
    const s = raw.spatial!;
    const by = (name: string) => s.nodes.findIndex((n) => n.name === name);
    expect(s.nodes.map((n) => n.ifcClass).filter((c) => c === 'IfcBridgePart')).toHaveLength(13);
    const bridge = s.nodes[by('Bridge 1')]!;
    expect(bridge.ifcClass).toBe('IfcBridge');
    expect(bridge.predefinedType).toBe('GIRDER');
    expect(bridge.parent).toBe(by('Bridge site'));
    expect(s.nodes[by('Deck span 2')]!.parent).toBe(by('Bridge 1'));
    expect(s.nodes[by('Inspection chamber')]!.parent).toBe(by('Deck span 3'));
    expect(s.nodes[by('Bridge site')]!.parent).toBe(-1);
  });

  it('ties elements to nodes: contained, aggregate, referenced', () => {
    const s = raw.spatial!;
    const nameOf = new Map(raw.elements.map((e) => [e.expressId, e.name]));
    const find = (name: string) => s.contained.find(([e]) => nameOf.get(e) === name)!;
    const node = (name: string) => s.nodes.findIndex((n) => n.name === name);
    expect(find('Girder 1.1')).toEqual([expect.any(Number), node('Bridge 1'), 'contained']); // contained in the bridge itself
    expect(find('Girder 2.3')).toEqual([expect.any(Number), node('Deck span 2'), 'contained']);
    expect(find('Bearing beam')).toEqual([expect.any(Number), node('Deck span 2'), 'aggregate']); // child of an assembly in span 2
    expect(find('Signal gantry')).toEqual([expect.any(Number), node('Bridge 1'), 'referenced']);
    expect(s.contained).toHaveLength(raw.elements.length);
  });

  it('reads the grid through its placement (a grid placed at x = -5)', () => {
    const [g] = raw.spatial!.grids;
    expect(g!.name).toBe('Pier grid');
    expect(g!.u.map((a) => a.tag)).toEqual(['A', 'B', 'C', 'D', 'E', 'F', 'G']);
    expect(g!.u[1]).toEqual({ tag: 'B', a: [40, -8], b: [40, 8] });
    expect(g!.v.map((a) => a.tag)).toEqual(['1', '2', '3']);
    expect(g!.v[0]).toEqual({ tag: '1', a: [-5, -6], b: [245, -6] });
    expect(g!.curved).toBeUndefined();
  });

  it('reads the alignment axis and the start station of its stationing referent', () => {
    const [a] = raw.spatial!.alignments;
    expect(a!.name).toBe('Axis 1');
    expect(a!.startStation).toBe(1000);
    expect(a!.points).toEqual([-20, 0, 0, 260, 0, 0, 300, 2.8, 0]);
  });

  it('keeps zones and systems with their GlobalId and class', () => {
    const g = raw.spatial!.groups;
    const zone = g.find((x) => x.ifcClass === 'IfcZone')!;
    expect(zone.name).toBe('Inspection zone');
    expect(zone.nodes).toEqual([raw.spatial!.nodes.findIndex((n) => n.name === 'Inspection chamber')]);
    expect(zone.guid).toMatch(/^[0-9A-Za-z_$]{22}$/);
    const sys = g.find((x) => x.ifcClass === 'IfcSystem')!;
    expect(sys.elements).toHaveLength(24);
    expect(raw.systems.find((x) => x.name === 'Girder system')?.elements).toHaveLength(24); // relations.systems is unchanged
  });

  it('round trips through the sidecar head as JSON (what the worker hands over)', () => {
    const b = buildMergedData([raw], { edges: 'none' });
    const head = JSON.parse(JSON.stringify(b.head)) as typeof b.head;
    const els = b.records.map(normaliseRecord);
    const sp = spatialFromJson(head.spatial, els.map((e) => e.globalId))!;
    expect(sp.nodes).toHaveLength(raw.spatial!.nodes.length);
    expect(sp.containers.size).toBe(els.length);
    const girder = els.find((e) => e.name === 'Bearing beam')!;
    const c = sp.containers.get(girder.globalId)!;
    expect(sp.nodes[c.node]!.name).toBe('Deck span 2');
    expect(c.how).toBe('aggregate');
    expect(sp.grids[0]!.u).toHaveLength(7);
    expect(sp.alignments[0]!.startStation).toBe(1000);
    expect(sp.groups.find((x) => x.name === 'Girder system')!.elements).toHaveLength(24);
    // a part of the bridge is stated, not guessed: no storeys in this model
    expect(b.head.storeys).toEqual([]);
  });
});

describe('reader on the building and plant samples', () => {
  it('FZK-Haus: site, building, storeys, spaces; every element contained', async () => {
    const raw = await read('AC20-FZK-Haus.ifc');
    const s = raw.spatial!;
    expect(s.nodes.map((n) => n.ifcClass).slice(0, 3)).toEqual(['IfcSite', 'IfcBuilding', 'IfcBuildingStorey']);
    const storeys = s.nodes.filter((n) => n.ifcClass === 'IfcBuildingStorey');
    expect(storeys.map((n) => n.name)).toEqual(['Erdgeschoss', 'Dachgeschoss']);
    expect(storeys.map((n) => n.elevation)).toEqual(raw.storeys.map((x) => x.elevation));
    expect(s.nodes.filter((n) => n.ifcClass === 'IfcSpace')).toHaveLength(7);
    expect(s.contained).toHaveLength(raw.elements.length);
    expect(s.grids).toEqual([]);
    expect(s.alignments).toEqual([]);
  }, 60000);

  it('Process-Plant: systems become groups with class and GlobalId; relations.systems is unchanged', async () => {
    const raw = await read('Process-Plant.ifc');
    const s = raw.spatial!;
    expect(s.nodes.filter((n) => n.ifcClass === 'IfcBuildingStorey')).toHaveLength(4);
    expect(s.groups.length).toBeGreaterThan(5);
    expect(new Set(s.groups.map((g) => g.ifcClass))).toEqual(new Set(['IfcDistributionSystem']));
    expect(s.groups.every((g) => g.guid.length === 22 && g.elements.length > 0)).toBe(true);
    expect(raw.systems.length).toBeGreaterThan(5);
    const b = buildMergedData([raw], { edges: 'none' });
    // storeys and element storey indices are what they were: StoreyRecord and ElementRecord.storey do not change
    expect(Object.keys(b.head.storeys![0]!).sort()).toEqual(['elevation', 'guid', 'id', 'name']);
  }, 60000);
});

describe('ifcSpatial pure helpers', () => {
  it('arcPoints cuts a quarter circle at 5 degrees and ends on the end point', () => {
    const r = 10;
    const pts = arcPoints([r, 0, 0], [r * Math.SQRT1_2, r * Math.SQRT1_2, 0], [0, r, 0], 5);
    expect(pts).toHaveLength(18);
    expect(pts[pts.length - 1]).toEqual([0, r, 0]);
    for (const p of pts) expect(Math.hypot(p[0], p[1])).toBeCloseTo(r, 9);
    // clockwise as well
    const cw = arcPoints([0, r, 0], [r * Math.SQRT1_2, r * Math.SQRT1_2, 0], [r, 0, 0], 5);
    expect(cw).toHaveLength(18);
    expect(cw[0]![1]).toBeLessThan(r);
    expect(arcPoints([0, 0, 0], [1, 0, 0], [2, 0, 0])).toEqual([[2, 0, 0]]); // collinear: a line
  });

  it('indexedPolyCurvePoints: lines and arcs; bad index drops the curve', () => {
    const pts: Array<[number, number, number]> = [[0, 0, 0], [10, 0, 0], [20, 3, 0], [30, 10, 0], [40, 10, 0]];
    const out = indexedPolyCurvePoints(pts, [{ arc: false, idx: [1, 2] }, { arc: true, idx: [2, 3, 4] }, { arc: false, idx: [4, 5] }])!;
    expect(out[0]).toEqual([0, 0, 0]);
    expect(out[out.length - 1]).toEqual([40, 10, 0]);
    expect(out.length).toBeGreaterThan(5);
    expect(indexedPolyCurvePoints(pts, null)).toHaveLength(5);
    expect(indexedPolyCurvePoints(pts, [{ arc: false, idx: [1, 9] }])).toBeNull();
    expect(planLength(out.flat())).toBeGreaterThan(40);
  });

  it('straightness, joins, transforms', () => {
    expect(isStraight([[0, 0, 0], [5, 0.00001, 0], [10, 0, 0]])).toBe(true);
    expect(isStraight([[0, 0, 0], [5, 1, 0], [10, 0, 0]])).toBe(false);
    expect(isStraight([[0, 0, 0], [10, 0, 0], [5, 0, 0]])).toBe(false);
    expect(straightAxis('A', [[0, 0, 0], [10.0004, 0, 0]])).toEqual({ tag: 'A', a: [0, 0], b: [10, 0] });
    expect(joinPieces([[[0, 0, 0], [1, 0, 0]], [[2, 0, 0], [1, 0, 0]]], [false, true])).toEqual([[0, 0, 0], [1, 0, 0], [2, 0, 0]]);
    // translation (3, 4, 5) in millimetres of a file, scale 0.001
    const m = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 3000, 4000, 5000, 1];
    expect(transformPoints(m, 0.001, [[1000, 0, 0]])).toEqual([[4, 4, 5]]);
    expect(transformPoints(null, 0.001, [[1000, 0, 0]])).toEqual([[1, 0, 0]]);
  });

  it('mergeSpatial: shifts parents, names the file when there are two, merges a group of the same GlobalId, drops what is not exported', () => {
    const one = (guid: string, grp: string): RawSpatial => ({
      nodes: [
        { guid: `${guid}-site`, ifcClass: 'IfcSite', name: 'S', parent: -1 },
        { guid: `${guid}-b`, ifcClass: 'IfcBuilding', name: 'B', parent: 0 },
      ],
      contained: [[10, 1, 'contained'], [11, 1, 'contained'], [99, 1, 'contained']],
      grids: [], alignments: [],
      groups: [{ guid: grp, ifcClass: 'IfcSystem', name: 'Sys', nodes: [], elements: [10, 11] }],
    });
    const m = mergeSpatial([
      { spatial: one('a', 'G'), file: 'a.ifc', indexOf: new Map([[10, 0], [11, 1]]) },
      { spatial: one('b', 'G'), file: 'b.ifc', indexOf: new Map([[10, 2], [11, 3]]) },
    ])!;
    expect(m.nodes.map((n) => n.parent)).toEqual([-1, 0, -1, 2]);
    expect(m.nodes.map((n) => n.file)).toEqual(['a.ifc', 'a.ifc', 'b.ifc', 'b.ifc']);
    expect(m.containers).toEqual([[1, 'contained', [0, 1]], [3, 'contained', [2, 3]]]);
    expect(m.groups).toHaveLength(1);
    expect(m.groups[0]!.elements).toEqual([0, 1, 2, 3]);
    expect(mergeSpatial([{ spatial: { nodes: [], contained: [], grids: [], alignments: [], groups: [] }, file: 'x', indexOf: new Map() }])).toBeUndefined();
  });

  it('spatialFromJson is tolerant: junk is dropped, never thrown on', () => {
    expect(spatialFromJson(undefined, [])).toBeUndefined();
    expect(spatialFromJson({ nodes: 'x', containers: 7 }, [])).toBeUndefined();
    const sp = spatialFromJson({
      nodes: [{ guid: 'n0', ifcClass: 'IfcSite', name: 'S', parent: 5 }, null, { guid: 'n2', ifcClass: 'IfcBuildingStorey', name: 'L1', parent: 0, elevation: 3 }],
      containers: [[2, 'contained', [0, 1, 99]], [0, 'referenced', [0]], [9, 'contained', [1]], [2, 'bogus', [1]]],
      grids: [{ guid: 'g', name: 'G', u: [{ tag: 'A', a: [0, 0], b: [0, 1] }, { tag: 'B', a: ['x', 0], b: [0, 1] }], v: [] }],
      alignments: [{ guid: 'a', name: 'A', startStation: 'x', points: [0, 0, 0, 1, 1] }, { guid: 'a2', name: 'A2', startStation: 5, points: [0, 0, 0, 1, 1, 0] }],
      groups: [{ guid: 'z', ifcClass: 'IfcZone', name: 'Z', nodes: [2, 7], elements: [0, 99] }],
    }, ['e0', 'e1'])!;
    expect(sp.nodes[0]!.parent).toBe(-1); // parent out of range
    expect(sp.containers.get('e0')).toEqual({ node: 2, how: 'contained' }); // contained beats referenced
    expect(sp.containers.size).toBe(2); // element 99 and node 9 do not exist; the bogus kind is ignored
    expect(sp.grids[0]!.u).toHaveLength(1);
    expect(sp.alignments).toHaveLength(1);
    expect(sp.alignments[0]!.startStation).toBe(5);
    expect(sp.groups[0]).toEqual({ guid: 'z', ifcClass: 'IfcZone', name: 'Z', nodes: [2], elements: ['e0'] });
  });
});

describe('Python converter parity (tools/ifc2glb.py)', () => {
  const py = (() => {
    try { execFileSync('python3', ['-c', 'import ifcopenshell, numpy'], { stdio: 'ignore' }); return true; } catch { return false; }
  })();

  it.skipIf(!py)('writes the same spatial block as the browser reader, and the loader reads it from the sidecar', async () => {
    const dir = mkdtempSync(join(tmpdir(), 'xr-spatial-'));
    try {
      const base = join(dir, 'lb');
      execFileSync('python3', [resolve(here, '..', '..', 'tools', 'ifc2glb.py'), resolve(models, 'Linear-Bridge.ifc'), '-o', base], { stdio: 'ignore' });
      const side = JSON.parse(readFileSync(`${base}.json`, 'utf8')) as { spatial: unknown; elements: Array<{ globalId: string }> };
      const raw = await read('Linear-Bridge.ifc');
      const b = buildMergedData([raw], { edges: 'none' });
      expect(side.elements.map((e) => e.globalId)).toEqual(b.records.map((r) => r.globalId));
      expect(side.spatial).toEqual(JSON.parse(JSON.stringify(b.head.spatial)));
      const glb = readFileSync(`${base}.glb`);
      const { model } = await parseModel(glb.buffer.slice(glb.byteOffset, glb.byteOffset + glb.byteLength) as ArrayBuffer, side);
      expect(model.spatial!.nodes.map((n) => n.name)).toContain('Pier P3');
      expect(model.spatial!.containers.size).toBe(46);
      expect(model.spatial!.alignments[0]!.startStation).toBe(1000);
    } finally { rmSync(dir, { recursive: true, force: true }); }
  }, 120000);

  it('a sidecar without the block (written before this build) gives a model without spatial', async () => {
    const raw = await read('AC20-FZK-Haus.ifc');
    const b = buildMergedData([raw], { edges: 'none' });
    const head = { ...b.head } as { spatial?: unknown };
    delete head.spatial;
    const els = b.records.map(normaliseRecord);
    const { assembleLoaded } = await import('../src/model/loader');
    const geometry = { bounds: els.map(() => ({ isEmpty: () => true, set: () => undefined })) } as never;
    expect(assembleLoaded(head, els, geometry).model.spatial).toBeUndefined();
    expect(assembleLoaded(b.head, els, geometry).model.spatial!.nodes.length).toBe(11);
  }, 60000);
});
