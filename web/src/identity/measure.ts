// The geometry behind an element id: the exact box in micrometres and the facts of the shape key, from the triangles of one element.
// Pure (typed arrays in): `docs/design/concrete-v2.md` sections 2.1 and 2.3.
//
// Frame: IFC project coordinates in metres, float64. The viewer's arrays are in viewer axes (Y up) with the model's origin shift taken off:
// IFC = (x + sx, -z + sy, y + sz), the shift added back here in float64. No map conversion. The viewer stores float32, so each vertex is
// off by at most half a float32 step of its shifted value (about 1 um at 10 m, 4 um at 100 m from the shift); the 370 um phase leaves
// 130 um of margin to the nearest value that anyone models, so that noise never moves a cell.
//
// "Openings subtracted": the mesh is the one web-ifc tessellated with the IfcRelVoidsElement openings already cut from it (the opening
// elements themselves are not in the geometry). The box and the shape key are measured on that cut mesh. Where web-ifc could not cut a
// void, the element keeps its uncut body and the id follows that.

import { computeClosedFlags } from '../model/closedMesh';
import type { Range } from '../model/closedMesh';
import { covSign, um } from './scheme';
import type { Box6Um, ShapeFacts } from './scheme';

export interface MeshSource {
  /** xyz per vertex, viewer axes, origin shifted (Float32 in the viewer). */
  position: ArrayLike<number>;
  /** Triangle list into `position` (global vertex numbers). */
  index: ArrayLike<number>;
  /** Index range (start, count in indices) of each element. */
  ranges: ReadonlyArray<Range>;
  /** Vertex range of each element (for the closed test). */
  vertexRanges: ReadonlyArray<Range>;
}

export interface Measured {
  /** The exact box, integer micrometres: min x y z, max x y z. */
  boxUm: Box6Um;
  facts: ShapeFacts;
}

/** The closed-surface flag of every element (the viewer's own test, `src/model/closedMesh.ts`). */
export const closedFlagsOf = (s: MeshSource): Uint8Array => computeClosedFlags(s.position, s.index, s.ranges, s.vertexRanges);

/**
 * The box and the shape facts of element `e`, or null when it has no triangles. `shift` is the model's origin shift (IFC frame).
 * Accumulation is in float64 relative to the first vertex.
 */
export function measureElement(s: MeshSource, e: number, shift: readonly [number, number, number], closed: boolean): Measured | null {
  const r = s.ranges[e];
  if (!r || r.count < 3) return null;
  const { position: P, index: I } = s;
  const start = r.start, end = r.start + r.count - (r.count % 3);
  const sx = shift[0], sy = shift[1], sz = shift[2];
  let minX = Infinity, minY = Infinity, minZ = Infinity, maxX = -Infinity, maxY = -Infinity, maxZ = -Infinity;
  // reference vertex (IFC frame, float64)
  const i0 = I[start]! * 3;
  const rx = P[i0]! + sx, ry = -P[i0 + 2]! + sy, rz = P[i0 + 1]! + sz;
  let area = 0, vol6 = 0, gx = 0, gy = 0, gz = 0;
  let sxx = 0, syy = 0, szz = 0, sxy = 0, sxz = 0, syz = 0;
  for (let t = start; t < end; t += 3) {
    const a = I[t]! * 3, b = I[t + 1]! * 3, c = I[t + 2]! * 3;
    // absolute IFC coordinates
    const ax = P[a]! + sx, ay = -P[a + 2]! + sy, az = P[a + 1]! + sz;
    const bx = P[b]! + sx, by = -P[b + 2]! + sy, bz = P[b + 1]! + sz;
    const cx = P[c]! + sx, cy = -P[c + 2]! + sy, cz = P[c + 1]! + sz;
    if (ax < minX) minX = ax; if (bx < minX) minX = bx; if (cx < minX) minX = cx;
    if (ax > maxX) maxX = ax; if (bx > maxX) maxX = bx; if (cx > maxX) maxX = cx;
    if (ay < minY) minY = ay; if (by < minY) minY = by; if (cy < minY) minY = cy;
    if (ay > maxY) maxY = ay; if (by > maxY) maxY = by; if (cy > maxY) maxY = cy;
    if (az < minZ) minZ = az; if (bz < minZ) minZ = bz; if (cz < minZ) minZ = cz;
    if (az > maxZ) maxZ = az; if (bz > maxZ) maxZ = bz; if (cz > maxZ) maxZ = cz;
    // relative to the reference vertex
    const px = ax - rx, py = ay - ry, pz = az - rz;
    const qx = bx - rx, qy = by - ry, qz = bz - rz;
    const wx = cx - rx, wy = cy - ry, wz = cz - rz;
    const ux = qx - px, uy = qy - py, uz = qz - pz, vx = wx - px, vy = wy - py, vz = wz - pz;
    const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
    const ta = 0.5 * Math.sqrt(nx * nx + ny * ny + nz * nz);
    if (ta === 0) continue;
    vol6 += px * (qy * wz - qz * wy) + py * (qz * wx - qx * wz) + pz * (qx * wy - qy * wx);
    area += ta;
    const hx = px + qx + wx, hy = py + qy + wy, hz = pz + qz + wz;
    gx += ta * hx / 3; gy += ta * hy / 3; gz += ta * hz / 3;
    // integral of p p^T over the triangle: A/12 * (aa + bb + cc + ss), s = a + b + c
    const k = ta / 12;
    sxx += k * (px * px + qx * qx + wx * wx + hx * hx);
    syy += k * (py * py + qy * qy + wy * wy + hy * hy);
    szz += k * (pz * pz + qz * qz + wz * wz + hz * hz);
    sxy += k * (px * py + qx * qy + wx * wy + hx * hy);
    sxz += k * (px * pz + qx * qz + wx * wz + hx * hz);
    syz += k * (py * pz + qy * qz + wz * wy + hy * hz);
  }
  if (!Number.isFinite(minX)) return null;
  const boxUm: Box6Um = [um(minX), um(minY), um(minZ), um(maxX), um(maxY), um(maxZ)];
  const inv = area > 0 ? 1 / area : 0;
  const mx = gx * inv, my = gy * inv, mz = gz * inv; // centroid relative to the reference vertex
  const cxx = sxx - area * mx * mx, cyy = syy - area * my * my, czz = szz - area * mz * mz;
  const cxy = sxy - area * mx * my, cxz = sxz - area * mx * mz, cyz = syz - area * my * mz;
  const signs = covSign(cxy, cxx, cyy) + covSign(cxz, cxx, czz) + covSign(cyz, cyy, czz);
  const facts: ShapeFacts = {
    closed,
    volume: closed ? Math.abs(vol6) / 6 : 0,
    area,
    centroid: [rx + mx - minX, ry + my - minY, rz + mz - minZ],
    signs,
  };
  return { boxUm, facts };
}

export interface MeasureOptions {
  /** Elements to measure (model element indices). Default: every element with triangles. */
  only?: Iterable<number>;
  /** Called between slices with the number done; throw to stop. */
  onProgress?(done: number, total: number): void;
  /** Longest stretch of work without giving the page back, ms (default 30). */
  sliceMs?: number;
  /** Gives the page back (default: a macrotask). */
  yieldNow?(): Promise<void>;
}

const defaultYield = (): Promise<void> => new Promise((res) => setTimeout(res, 0));

/** Measure many elements, in slices so the interface is never blocked for more than `sliceMs`. Index in the result = element index. */
export async function measureAll(s: MeshSource, shift: readonly [number, number, number], o: MeasureOptions = {}): Promise<Array<Measured | null>> {
  const n = s.ranges.length;
  const out: Array<Measured | null> = new Array(n).fill(null);
  const list = o.only ? [...o.only] : Array.from({ length: n }, (_, i) => i);
  const slice = o.sliceMs ?? 30;
  const BLOCK = 128; // the closed test runs per block of elements, so one call never takes long
  let t0 = performance.now();
  for (let k0 = 0; k0 < list.length; k0 += BLOCK) {
    const block = list.slice(k0, k0 + BLOCK);
    const closed = computeClosedFlags(s.position, s.index, block.map((e) => s.ranges[e]!), block.map((e) => s.vertexRanges[e]!));
    for (let b = 0; b < block.length; b++) {
      const e = block[b]!;
      out[e] = measureElement(s, e, shift, closed[b] === 1);
      if (performance.now() - t0 > slice) {
        o.onProgress?.(k0 + b + 1, list.length);
        await (o.yieldNow ?? defaultYield)();
        t0 = performance.now();
      }
    }
  }
  o.onProgress?.(list.length, list.length);
  return out;
}
