// See through on the field page: the kind of each batch in the pack (a backwards-compatible header addition), the slider, the targets, and what the page keeps.
import { describe, expect, it } from 'vitest';
import { ClusterBuilder, KIND_OTHER, KIND_ROOF, KIND_WALL, packXm1, unpackXm1 } from '../src/field/modelPack';
import type { Xm1 } from '../src/field/modelPack';
import { SEE_DEFAULT, SEE_MAX, SEE_START, desaturateOf, ghostRgb, hasKinds, isGhosted, opacityOf, parseSee } from '../src/field/seeThrough3d';
import { kindsOf } from '../src/issues/overheadModel3d';
import { EXPORT_SEE_THROUGH, exportSeeThrough, fadedElements } from '../src/issues/overheadSeeThrough';

const tri = (dx: number): [number[], number[]] => [[dx, 0, 0, dx + 1, 0, 0, dx, 1, 0], [0, 1, 2]];
const box: [number, number, number, number, number, number] = [0, 0, 0, 10, 10, 10];

function model(): Xm1 {
  const cb = new ClusterBuilder(box);
  for (const [rgb, hl, k, dx] of [[0xaaaaaa, false, KIND_WALL, 0], [0xaaaaaa, false, KIND_OTHER, 2], [0xbb3333, false, KIND_ROOF, 4], [0xe5322d, true, KIND_WALL, 6]] as const) {
    const [p, i] = tri(dx);
    cb.add(rgb, hl, p, i, k);
  }
  return { origin: [0, 0, 0], pins: [{ n: 1, x: 1, y: 1, z: 1, cut: 3 }], clusters: [cb.finish()] };
}

describe('the kind of a batch in the pack', () => {
  it('round trips: same colour with another kind is another batch; the highlighted one is always kind 0', () => {
    const m = model();
    expect(m.clusters[0]!.batches).toHaveLength(4);
    const back = unpackXm1(packXm1(m));
    expect(back.clusters[0]!.batches.map((b) => [b.rgb, b.hl, b.k ?? 0])).toEqual(m.clusters[0]!.batches.map((b) => [b.rgb, b.hl, b.k ?? 0]));
    const kinds = back.clusters[0]!.batches.map((b) => b.k ?? 0).sort();
    expect(kinds).toEqual([KIND_OTHER, KIND_OTHER, KIND_WALL, KIND_ROOF]);
    expect(back.clusters[0]!.batches.find((b) => b.hl)!.k).toBeUndefined();
    expect(hasKinds(back)).toBe(true);
  });
  it('is still version 1, and kind 0 writes no fifth number, so an old reader and an old pack both work', () => {
    const bytes = packXm1(model());
    const hl = new DataView(bytes.buffer, bytes.byteOffset).getUint32(4, true);
    const h = JSON.parse(new TextDecoder().decode(bytes.subarray(8, 8 + hl))) as { v: number; cl: Array<{ bt: number[][] }> };
    expect(h.v).toBe(1);
    expect(h.cl[0]!.bt.map((t) => t.length).sort()).toEqual([4, 4, 5, 5]);
    // a pack of before: batches of four numbers read as kind 0
    const cb = new ClusterBuilder(box);
    cb.add(0x888888, false, ...tri(0));
    const old = unpackXm1(packXm1({ origin: [0, 0, 0], pins: [], clusters: [cb.finish()] }));
    expect(old.clusters[0]!.batches[0]!.k).toBeUndefined();
    expect(hasKinds(old)).toBe(false);
  });
});

describe('the slider', () => {
  it('lowers opacity and raises colour loss together, from solid to the studio default at the start value', () => {
    expect(opacityOf(0)).toBe(1);
    expect(desaturateOf(0)).toBe(0);
    expect(opacityOf(SEE_START)).toBeCloseTo(0.2, 2);
    expect(desaturateOf(SEE_START)).toBeCloseTo(0.8, 2);
    expect(opacityOf(1)).toBeCloseTo(1 - SEE_MAX, 5);
    expect(desaturateOf(1)).toBeCloseTo(SEE_MAX, 5);
    for (let s = 0; s < 1; s += 0.1) { expect(opacityOf(s + 0.1)).toBeLessThan(opacityOf(s)); expect(desaturateOf(s + 0.1)).toBeGreaterThan(desaturateOf(s)); }
    expect(opacityOf(-3)).toBe(1);
    expect(opacityOf(9)).toBeCloseTo(1 - SEE_MAX, 5);
  });
  it('greys a colour out by the colour loss', () => {
    expect(ghostRgb(0xcc3333, 0)).toBe(0xcc3333);
    const g = ghostRgb(0xcc3333, 1);
    const [r, gg, b] = [(g >> 16) & 255, (g >> 8) & 255, g & 255];
    expect(Math.max(r, gg, b) - Math.min(r, gg, b)).toBeLessThan(12);
  });
});

describe('the targets', () => {
  it('never fade the elements of the issues; walls, shell and everything fade what they say', () => {
    for (const t of ['walls', 'shell', 'all'] as const) expect(isGhosted(t, KIND_WALL, true)).toBe(false);
    expect([KIND_OTHER, KIND_WALL, KIND_ROOF].map((k) => isGhosted('walls', k, false))).toEqual([false, true, false]);
    expect([KIND_OTHER, KIND_WALL, KIND_ROOF].map((k) => isGhosted('shell', k, false))).toEqual([false, true, true]);
    expect([KIND_OTHER, KIND_WALL, KIND_ROOF].map((k) => isGhosted('all', k, false))).toEqual([true, true, true]);
    expect(isGhosted('walls', undefined, false)).toBe(false);
  });
});

describe('what the page keeps', () => {
  it('is off by default and survives rubbish', () => {
    expect(parseSee(null)).toEqual(SEE_DEFAULT);
    expect(SEE_DEFAULT.on).toBe(false);
    expect(parseSee('{nope')).toEqual(SEE_DEFAULT);
    expect(parseSee(JSON.stringify({ on: true, target: 'shell', s: 0.5 }))).toEqual({ on: true, target: 'shell', s: 0.5 });
    expect(parseSee(JSON.stringify({ on: 'yes', target: 'roof', s: 7 }))).toEqual({ on: false, target: 'walls', s: 1 });
  });
});

describe('the export side', () => {
  const el = (id: number, ifcClass: string, bounds: [number, number, number, number, number, number], props?: Record<string, string | number | boolean>) => ({ id, ifcClass, bounds, storey: 0, ...(props ? { props } : {}) });
  // a 10 x 10 house of four walls (one tagged internal), a floor slab and a roof; viewer frame, y up
  const els = [
    el(0, 'IfcWall', [0, 0, 0, 10, 3, 0.2]), el(1, 'IfcWall', [0, 0, 9.8, 10, 3, 10]), el(2, 'IfcWall', [0, 0, 0, 0.2, 3, 10]), el(3, 'IfcWall', [9.8, 0, 0, 10, 3, 10]),
    el(4, 'IfcWall', [4, 0, 0, 4.2, 3, 10], { 'Pset_WallCommon.IsExternal': false }), el(5, 'IfcSlab', [0, -0.2, 0, 10, 0, 10]), el(6, 'IfcRoof', [0, 3, 0, 10, 3.4, 10]), el(7, 'IfcPump', [5, 0, 5, 6, 1, 6]),
  ];
  it('tags the outside walls and the roof, and nothing inside', () => {
    const k = kindsOf(els as never);
    expect(k.get(0)).toBe(KIND_WALL);
    expect(k.get(4)).toBeUndefined();
    expect(k.get(6)).toBe(KIND_ROOF);
    expect(k.get(7)).toBeUndefined();
  });
  it('fades by the target and never the protected element', () => {
    const walls = fadedElements(els as never, undefined, { ...EXPORT_SEE_THROUGH, target: 'outer-walls' }, new Set([1]));
    expect([...walls].sort()).toEqual([0, 2, 3]);
    const shell = fadedElements(els as never, undefined, { ...EXPORT_SEE_THROUGH, target: 'shell' }, new Set());
    expect(shell.has(6)).toBe(true);
    expect(shell.has(7)).toBe(false);
    const all = fadedElements(els as never, undefined, { ...EXPORT_SEE_THROUGH, target: 'all-but-selection' }, new Set([7]));
    expect(all.has(7)).toBe(false);
    expect(all.size).toBe(els.length - 1);
  });
  it('takes the studio values clamped, else the shell at 0.2 and 0.8', () => {
    expect(exportSeeThrough(null)).toEqual({ target: 'shell', opacity: 0.2, desaturate: 0.8 });
    expect(exportSeeThrough({ target: 'all-walls', opacity: 5, desaturate: -1 })).toEqual({ target: 'all-walls', opacity: 1, desaturate: 0 });
    expect(exportSeeThrough({ target: 'nope', opacity: 'x' })).toEqual({ target: 'shell', opacity: 0.2, desaturate: 0.8 });
  });
});
