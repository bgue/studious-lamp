// The mini-model of a field page, export side (src/issues/overheadModel3d.ts): which elements go in, the budget ladder, and the packed result.
import { describe, expect, it } from 'vitest';
import { CLUSTER_SPAN, MODEL3D_BUDGET, buildModel3d, clusterPins, makeModel3d, model3dLadder, selectNear, walkLadder } from '../src/issues/overheadModel3d';
import type { Model3dElement, Model3dInput, Model3dPin } from '../src/issues/overheadModel3d';
import { dequantise, triangleCount, unpackXm1, packXm1, unpackedText } from '../src/field/modelPack';
import type { GeometrySource } from '../src/cleanup/simplify/types';

/** A scene of boxes in the viewer frame (y up), each a grid of `sub` x `sub` quads a face (so a big one has many triangles to decimate). */
function scene(spec: Array<{ cls?: string; at: [number, number, number]; size?: [number, number, number]; sub?: number; color?: number[] }>): { elements: Model3dElement[]; geometry: GeometrySource } {
  const pos: number[] = [];
  const idx: number[] = [];
  const ranges: Array<{ start: number; count: number }> = [];
  const vranges: Array<{ start: number; count: number }> = [];
  const elements: Model3dElement[] = [];
  spec.forEach((s, id) => {
    const [x, y, z] = s.at; // viewer frame: x east, y up, z south
    const [sx, sy, sz] = s.size ?? [1, 1, 1];
    const sub = s.sub ?? 1;
    const v0 = pos.length / 3, i0 = idx.length;
    const face = (o: number[], u: number[], v: number[]): void => {
      const b = pos.length / 3 - v0;
      for (let j = 0; j <= sub; j++) for (let i = 0; i <= sub; i++) pos.push(o[0]! + (u[0]! * i + v[0]! * j) / sub, o[1]! + (u[1]! * i + v[1]! * j) / sub, o[2]! + (u[2]! * i + v[2]! * j) / sub);
      for (let j = 0; j < sub; j++) for (let i = 0; i < sub; i++) { const a = v0 + b + j * (sub + 1) + i; idx.push(a, a + 1, a + sub + 2, a, a + sub + 2, a + sub + 1); }
    };
    face([x, y, z], [sx, 0, 0], [0, sy, 0]); face([x, y, z + sz], [sx, 0, 0], [0, sy, 0]);
    face([x, y, z], [sx, 0, 0], [0, 0, sz]); face([x, y + sy, z], [sx, 0, 0], [0, 0, sz]);
    face([x, y, z], [0, sy, 0], [0, 0, sz]); face([x + sx, y, z], [0, sy, 0], [0, 0, sz]);
    ranges.push({ start: i0, count: idx.length - i0 }); vranges.push({ start: v0, count: pos.length / 3 - v0 });
    elements.push({ id, ifcClass: s.cls ?? 'IfcWall', globalId: `G${id}`, bounds: [x, y, z, x + sx, y + sy, z + sz], color: s.color ?? [0.7, 0.7, 0.72, 1] });
  });
  return { elements, geometry: { position: Float32Array.from(pos), normal: new Float32Array(pos.length), index: Uint32Array.from(idx), ranges, vertexRanges: vranges } };
}

// plan frame (x east, y north, z up) to the viewer frame (x, z up -> y, -y north -> z), shift 0
const at = (x: number, y: number, z: number): [number, number, number] => [x, z, -y];
const PIN: Model3dPin = { n: 1, x: 0, y: 0, z: 1, levelZ: 0 };

describe('which elements go in', () => {
  const s = scene([
    { at: at(1, 0, 0) },                                   // 0: beside the pin, on the level
    { at: at(2, -1, 0), size: [1, 2.5, 1] },               // 1: crosses the cut (floor 0, cut 1.5): stays whole
    { at: at(2, -1, 2.0) },                                // 2: starts above the cut (2.0 > 1.5): out
    { at: at(2, -1, -3), size: [1, 2, 1] },                // 3: ends 1 m under the floor, band starts 0.5 under it: out
    { at: at(30, 0, 0) },                                  // 4: beyond R
    { cls: 'IfcOpeningElement', at: at(1, 1, 0) },         // 5: an opening
    { cls: 'IfcSpace', at: at(1, 2, 0) },                  // 6: a space
    { at: at(1, 2, 0), size: [0.02, 0.02, 0.02] },         // 7: tiny
    { at: at(40, 40, 8), size: [0.02, 0.02, 0.02] },       // 8: tiny and far, but anchored
    { at: at(3, 3, -0.4), size: [1, 1, 0.5] },             // 9: the floor slab: top 0.1 over the band start (-0.5)
  ]);
  const pins: Model3dPin[] = [{ ...PIN, element: 'G8' }];

  it('takes the near parts on the band, the anchored one whole, and leaves out the rest', () => {
    const got = selectNear(s.elements, pins, [0, 0, 0], { radius: 5, cull: 0.05 });
    const ids = got.map((c) => c.id).sort((a, b) => a - b);
    expect(ids).toEqual([0, 1, 8, 9]);
    expect(got.find((c) => c.id === 8)!.anchored).toBe(true);
    expect(got.find((c) => c.id === 0)!.anchored).toBe(false);
  });

  it('a smaller radius takes fewer, a bigger cull size takes the small ones off', () => {
    expect(selectNear(s.elements, [{ ...PIN }], [0, 0, 0], { radius: 2.3, cull: 0.05 }).map((c) => c.id)).toEqual([0, 1]);
    expect(selectNear(s.elements, [{ ...PIN }], [0, 0, 0], { radius: 5, cull: 5 }).map((c) => c.id)).toEqual([]);
  });

  it('without a level the band starts a metre under the pin and the cut is 1.5 m over it', () => {
    const t = scene([{ at: at(1, 0, 2.2), size: [1, 1, 0.5] }, { at: at(1, 0, 2.6) }]);
    const got = selectNear(t.elements, [{ n: 1, x: 0, y: 0, z: 1 }], [0, 0, 0], { radius: 5, cull: 0.05 });
    expect(got.map((c) => c.id)).toEqual([0]);
  });

  it('the origin shift moves the viewer frame to the IFC frame', () => {
    const t = scene([{ at: at(1, 0, 0) }]);
    expect(selectNear(t.elements, [{ n: 1, x: 1001, y: 0, z: 1, levelZ: 0 }], [1000, 0, 0], { radius: 5, cull: 0.05 }).length).toBe(1);
  });

  it('clusters of pins stay within 100 m on both axes', () => {
    const pins2: Model3dPin[] = [0, 20, 96, 400].map((x, i) => ({ n: i + 1, x, y: 0, z: 0 }));
    const c = clusterPins(pins2, 5);
    expect(c[0]).toBe(0); expect(c[1]).toBe(0); expect(c[2]).not.toBe(0); expect(c[3]).not.toBe(c[2]);
    expect(CLUSTER_SPAN).toBe(100);
  });
});

describe('the ladder', () => {
  it('raises the error and the cull size, then lowers the radius', () => {
    const l = model3dLadder(5);
    expect(l[0]).toMatchObject({ radius: 5, error: 0.02, cull: 0.05 });
    expect(l[1]!.error).toBeGreaterThan(l[0]!.error);
    expect(l[3]!.cull).toBeGreaterThan(l[0]!.cull);
    expect(l.slice(4).map((s) => s.radius)).toEqual([4, 3, 2]);
    expect(model3dLadder(3).slice(4).map((s) => s.radius)).toEqual([2]);
  });

  it('a model 10 times over the budget walks the steps until it fits, and reports the steps it tried', async () => {
    // triangles fall by half with each step; the first is 10 times over
    const make = async (s: ReturnType<typeof model3dLadder>[number]) => {
      const k = model3dLadder(5).findIndex((x) => x.radius === s.radius && x.error === s.error);
      const f = 10 / 2 ** k;
      return { triangles: MODEL3D_BUDGET.triangles * f, bytes: MODEL3D_BUDGET.bytes * f };
    };
    const r = await walkLadder(5, make);
    expect(r.tried.length).toBe(5);
    expect(r.fits).toBe(true);
    expect(r.tried[0]!.triangles).toBe(MODEL3D_BUDGET.triangles * 10);
    expect(r.step.radius).toBe(4);
  });

  it('nothing fits: the smallest is the result, and the hard cap says whether it is written', async () => {
    const r = await walkLadder(3, async () => ({ triangles: 1_000_000, bytes: 9e6 }));
    expect(r.fits).toBe(false);
    expect(r.withinCap).toBe(false);
    expect(r.tried.length).toBe(model3dLadder(3).length);
    const mid = await walkLadder(3, async () => ({ triangles: 200_000, bytes: 1.5e6 }));
    expect(mid.fits).toBe(false);
    expect(mid.withinCap).toBe(true);
  });

  it('makeModel3d walks the real ladder under a small budget and says what it did', async () => {
    const s = scene(Array.from({ length: 16 }, (_, i) => ({ at: at((i % 8) * 1.2, Math.floor(i / 8) * 1.2, 0), size: [1, 1, 1] as [number, number, number], sub: 24 })));
    const inp: Model3dInput = { elements: s.elements, geometry: s.geometry, shift: [0, 0, 0], pins: [{ n: 1, x: 4, y: 3, z: 1, levelZ: 0 }] };
    const big = await makeModel3d(inp, 10);
    expect(big.model).not.toBeNull();
    const tight = { triangles: Math.floor(big.model!.triangles / 10), bytes: MODEL3D_BUDGET.bytes, hardTriangles: 1e9, hardBytes: 1e9 };
    const r = await makeModel3d(inp, 10, undefined, tight);
    expect(r.tried.length).toBeGreaterThan(1);
    expect(r.notes.join(' ')).toMatch(/too big/);
    expect(r.model!.triangles).toBeLessThan(big.model!.triangles);
    const gone = await makeModel3d(inp, 10, undefined, { triangles: 10, bytes: 100, hardTriangles: 20, hardBytes: 200 });
    expect(gone.model).toBeNull();
    expect(gone.notes.join(' ')).toMatch(/left out/);
  });
});

describe('the built model', () => {
  const s = scene([
    { at: at(1, 0, 0), size: [2, 2, 3], sub: 30 },        // a big element with 10,800 triangles: decimated (a flat box has no error)
    { at: at(5, 0, 0), size: [1, 1, 1], sub: 1, color: [0.9, 0.2, 0.2, 1] },
    { at: at(-2, 1, 0), size: [1, 0.5, 1], sub: 2 },       // anchored
  ]);
  const pins: Model3dPin[] = [{ n: 7, x: 0, y: 0, z: 1, levelZ: 0, element: 'G2' }];
  const inp: Model3dInput = { elements: s.elements, geometry: s.geometry, shift: [10, 20, 3], pins: pins.map((p) => ({ ...p, x: p.x + 10, y: p.y + 20, z: p.z + 3, levelZ: 3 })) };

  it('decimates what has many triangles, keeps the anchored one and puts it in its own batch', async () => {
    const r = await buildModel3d(inp, model3dLadder(5)[0]!);
    expect(r.elements).toBe(3);
    expect(r.anchored).toBe(1);
    expect(r.decimated).toBe(1);
    expect(r.triangles).toBeLessThan(r.before / 4);
    const hl = r.xm1.clusters.flatMap((c) => c.batches).filter((b) => b.hl);
    expect(hl.length).toBe(1);
    expect(hl[0]!.rgb).toBe(0xe5322d);
    expect(r.xm1.pins[0]).toMatchObject({ n: 7 });
    expect(r.maxStep).toBeLessThan(0.002);
  });

  it('what is written is what is read, in metres of the IFC frame', async () => {
    const r = await buildModel3d(inp, model3dLadder(5)[0]!);
    const back = await unpackedText(r.text);
    expect(triangleCount(back)).toBe(r.triangles);
    // the anchored element: viewer (-2..-1, 0..0.5, 1..2 -> y -2..-1... ) is at IFC x = -2 + 10, y = -(z) + 20
    const hl = back.clusters.flatMap((c) => c.batches.map((b) => ({ c, b }))).find((x) => x.b.hl)!;
    const f = dequantise(hl.c.box, hl.b.positions);
    const xs = [...Array(f.length / 3).keys()].map((i) => f[i * 3]! + back.origin[0]);
    expect(Math.min(...xs)).toBeCloseTo(8 + 0, 2);
    expect(Math.max(...xs)).toBeCloseTo(9, 2);
    expect(unpackXm1(packXm1(back)).pins).toEqual(back.pins);
  });
});
