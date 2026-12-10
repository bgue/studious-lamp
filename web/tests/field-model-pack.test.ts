// `xm1`, the packed mini-model of the field page (src/field/modelPack.ts): pack and unpack give the same counts and positions within 2 mm, the
// bytes per triangle after gzip stay low, and what is not a model is refused with a sentence.
import { describe, expect, it } from 'vitest';
import { ClusterBuilder, dequantise, fromBase64, gunzipBytes, gzipBytes, packXm1, packedText, toBase64, triangleCount, unpackXm1, unpackedText, vertexCount } from '../src/field/modelPack';
import type { Box6, Xm1 } from '../src/field/modelPack';

/** A grid of boxes (12 triangles each, 8 shared vertices as 24 split ones, like an IFC mesh), `n` of them over `span` metres. */
function boxes(n: number, span: number, seed = 1): { pos: number[]; idx: number[]; box: Box6 } {
  let s = seed;
  const rnd = (): number => { s = (Math.imul(s, 1664525) + 1013904223) >>> 0; return s / 4294967296; };
  const pos: number[] = [];
  const idx: number[] = [];
  const faces = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]];
  for (let k = 0; k < n; k++) {
    const cx = rnd() * span, cy = rnd() * span, cz = rnd() * 12;
    const sx = 0.2 + rnd() * 3, sy = 0.2 + rnd() * 3, sz = 0.2 + rnd() * 3;
    const corner = (i: number): number[] => [cx + (i & 1 ? sx : 0), cy + (i & 2 ? sy : 0), cz + (i & 4 ? sz : 0)];
    for (const f of faces) {
      const b = pos.length / 3;
      for (const c of f) pos.push(...corner(c));
      idx.push(b, b + 1, b + 2, b, b + 2, b + 3);
    }
  }
  return { pos, idx, box: [0, 0, 0, span + 4, span + 4, 16] };
}

const model = (n: number, span: number): Xm1 => {
  const { pos, idx, box } = boxes(n, span);
  const cb = new ClusterBuilder(box);
  // two colours, half of the triangles each
  const half = Math.floor(idx.length / 6) * 3;
  cb.add(0xc8c8c8, false, pos, idx.slice(0, half));
  cb.add(0xe5322d, true, pos, idx.slice(half));
  return { origin: [1234, 5678, 90], pins: [{ n: 1, x: 1.5, y: 2.25, z: 0.5, cut: 2 }, { n: 12, x: 10, y: 20, z: 3.123, cut: 4.6 }], clusters: [cb.finish()] };
};

describe('xm1', () => {
  it('round trip: same counts, same batches, positions within 2 mm of a 100 m cluster', () => {
    const { pos, idx, box } = boxes(300, 100);
    const cb = new ClusterBuilder(box);
    cb.add(0x445566, false, pos, idx);
    const m: Xm1 = { origin: [100.5, 200.25, 3], pins: [{ n: 3, x: 1, y: 2, z: 3, cut: 4.5 }], clusters: [cb.finish()] };
    const back = unpackXm1(packXm1(m));
    expect(back.origin).toEqual(m.origin);
    expect(back.pins).toEqual(m.pins);
    expect(back.clusters.length).toBe(1);
    expect(triangleCount(back)).toBe(triangleCount(m));
    expect(vertexCount(back)).toBe(vertexCount(m));
    expect(triangleCount(back)).toBe(300 * 12);
    const a = m.clusters[0]!.batches[0]!, b = back.clusters[0]!.batches[0]!;
    expect(Array.from(b.positions)).toEqual(Array.from(a.positions));
    expect(Array.from(b.indices)).toEqual(Array.from(a.indices));
    // the metres: every triangle corner of the source is found within 2 mm
    const f = dequantise(back.clusters[0]!.box, b.positions);
    const grid = new Map<string, number[]>();
    for (let i = 0; i < f.length; i += 3) { const k = `${Math.round(f[i]! * 50)},${Math.round(f[i + 1]! * 50)},${Math.round(f[i + 2]! * 50)}`; (grid.get(k) ?? grid.set(k, []).get(k)!).push(i); }
    let worst = 0;
    for (let v = 0; v < pos.length; v += 3) {
      let best = Infinity;
      for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) for (let dz = -1; dz <= 1; dz++) {
        for (const i of grid.get(`${Math.round(pos[v]! * 50) + dx},${Math.round(pos[v + 1]! * 50) + dy},${Math.round(pos[v + 2]! * 50) + dz}`) ?? []) best = Math.min(best, Math.hypot(f[i]! - pos[v]!, f[i + 1]! - pos[v + 1]!, f[i + 2]! - pos[v + 2]!));
      }
      worst = Math.max(worst, best);
    }
    expect(worst).toBeLessThan(0.002);
  });

  it('welds the split vertices of a flat-shaded mesh and numbers them in order of first use', () => {
    const { pos, idx, box } = boxes(1, 10);
    const cb = new ClusterBuilder(box);
    cb.add(0x888888, false, pos, idx);
    const c = cb.finish();
    expect(vertexCount({ origin: [0, 0, 0], pins: [], clusters: [c] })).toBe(8);
    const ix = Array.from(c.batches[0]!.indices);
    let next = 0;
    for (const v of ix) { expect(v).toBeLessThanOrEqual(next); if (v === next) next++; }
  });

  it('drops a triangle that collapses and splits a batch before 65,535 vertices', () => {
    const cb = new ClusterBuilder([0, 0, 0, 1, 1, 1]);
    cb.add(1, false, [0, 0, 0, 0, 0, 0, 1, 1, 1], [0, 1, 2]);
    expect(cb.dropped).toBe(1);
    const big = new ClusterBuilder([0, 0, 0, 100, 100, 1]);
    const pos: number[] = [];
    const idx: number[] = [];
    for (let t = 0; t < 30000; t++) { pos.push(t * 0.003, 0, 0, t * 0.003, 1, 0, t * 0.003, 0.5, 1); idx.push(t * 3, t * 3 + 1, t * 3 + 2); }
    big.add(7, false, pos, idx);
    const c = big.finish();
    expect(c.batches.length).toBeGreaterThan(1);
    for (const b of c.batches) expect(b.positions.length / 3).toBeLessThanOrEqual(65535);
    const m: Xm1 = { origin: [0, 0, 0], pins: [], clusters: [c] };
    expect(triangleCount(unpackXm1(packXm1(m)))).toBe(triangleCount(m));
  });

  it('gzip and base64 round trip, and a model of boxes costs at most 8 bytes a triangle', async () => {
    const m = model(2500, 80);
    const t = await packedText(m);
    const back = await unpackedText(t.text);
    expect(triangleCount(back)).toBe(triangleCount(m));
    expect(t.gz / triangleCount(m)).toBeLessThanOrEqual(8);
    expect(t.text).toMatch(/^[A-Za-z0-9+/=]+$/);
    const raw = packXm1(m);
    expect(Array.from(await gunzipBytes(await gzipBytes(raw)).then((x) => x.subarray(0, 64)))).toEqual(Array.from(raw.subarray(0, 64)));
    expect(Array.from(fromBase64(toBase64(raw)).subarray(0, 40))).toEqual(Array.from(raw.subarray(0, 40)));
  });

  it('refuses what is not a model, a model of another version and a cut file', () => {
    expect(() => unpackXm1(new Uint8Array([1, 2, 3]))).toThrow(/not a mini-model/);
    const ok = packXm1(model(5, 10));
    expect(() => unpackXm1(ok.subarray(0, ok.length - 10))).toThrow(/cut short/);
    const text = new TextDecoder().decode(ok.subarray(8, 20));
    expect(text).toContain('"v":1');
    const bad = new Uint8Array(ok);
    bad[8 + text.indexOf('1')] = 0x39;
    expect(() => unpackXm1(bad)).toThrow(/version/);
  });
});
