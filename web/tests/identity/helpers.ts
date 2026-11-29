// Synthetic geometry for the identity tests: boxes (and a few other solids) as indexed triangle meshes in the IFC frame, turned into the
// viewer's arrays (Y up, Float32, origin shifted) exactly as the importer lays them out.
import type { MeshSource } from '../../src/identity/measure';
import type { ElementLike } from '../../src/identity/compute';

export type V3 = [number, number, number];
export interface Solid { pos: number[]; idx: number[] }

/** A closed box, 8 shared vertices, 12 triangles, outward winding. */
export function box(lo: V3, hi: V3): Solid {
  const [x0, y0, z0] = lo, [x1, y1, z1] = hi;
  const pos = [x0, y0, z0, x1, y0, z0, x1, y1, z0, x0, y1, z0, x0, y0, z1, x1, y0, z1, x1, y1, z1, x0, y1, z1];
  const idx = [0, 2, 1, 0, 3, 2, 4, 5, 6, 4, 6, 7, 0, 1, 5, 0, 5, 4, 1, 2, 6, 1, 6, 5, 2, 3, 7, 2, 7, 6, 3, 0, 4, 3, 4, 7];
  return { pos, idx };
}

/** The same solid with every vertex mapped (a placement chain). */
export const mapSolid = (s: Solid, f: (p: V3) => V3): Solid => {
  const pos: number[] = [];
  for (let i = 0; i < s.pos.length; i += 3) pos.push(...f([s.pos[i]!, s.pos[i + 1]!, s.pos[i + 2]!]));
  return { pos, idx: s.idx };
};

/** A cylinder-like prism with `n` sides (a round column), closed. */
export function prism(cx: number, cy: number, r: number, z0: number, z1: number, n: number): Solid {
  const pos: number[] = [];
  for (const z of [z0, z1]) for (let k = 0; k < n; k++) pos.push(cx + r * Math.cos((2 * Math.PI * k) / n), cy + r * Math.sin((2 * Math.PI * k) / n), z);
  pos.push(cx, cy, z0, cx, cy, z1);
  const idx: number[] = [];
  const b = 2 * n, t = 2 * n + 1;
  for (let k = 0; k < n; k++) {
    const k2 = (k + 1) % n;
    idx.push(k, k2, n + k2, k, n + k2, n + k); // side
    idx.push(b, k2, k); // bottom
    idx.push(t, n + k, n + k2); // top
  }
  return { pos, idx };
}

/** An open sheet (one quad): not a closed surface. */
export const sheet = (lo: V3, hi: V3): Solid => ({ pos: [lo[0], lo[1], lo[2], hi[0], lo[1], lo[2], hi[0], hi[1], hi[2], lo[0], hi[1], hi[2]], idx: [0, 1, 2, 0, 2, 3] });

export interface Built {
  mesh: MeshSource;
  elements: ElementLike[];
}

/** Lay the solids out as a model: viewer axes (x, z, -y) with `shift` subtracted in float64 before the Float32 store. */
export function build(solids: readonly Solid[], shift: V3 = [0, 0, 0], names: Array<{ gid?: string; cls?: string; file?: string }> = []): Built {
  const pos: number[] = [], idx: number[] = [];
  const ranges: Array<{ start: number; count: number }> = [], vranges: Array<{ start: number; count: number }> = [];
  const elements: ElementLike[] = [];
  solids.forEach((s, i) => {
    const v0 = pos.length / 3, i0 = idx.length;
    for (let k = 0; k < s.pos.length; k += 3) {
      const x = s.pos[k]! - shift[0], y = s.pos[k + 1]! - shift[1], z = s.pos[k + 2]! - shift[2];
      pos.push(x, z, -y);
    }
    for (const j of s.idx) idx.push(v0 + j);
    vranges.push({ start: v0, count: s.pos.length / 3 });
    ranges.push({ start: i0, count: s.idx.length });
    elements.push({ index: i, globalId: names[i]?.gid ?? `G${String(i).padStart(5, '0')}`, ifcClass: names[i]?.cls ?? 'IfcColumn', storey: null, ...(names[i]?.file ? { file: names[i]!.file } : {}) });
  });
  return { mesh: { position: Float32Array.from(pos), index: Uint32Array.from(idx), ranges, vertexRanges: vranges }, elements };
}
