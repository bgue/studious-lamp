// Merged geometry: every element's triangles in one BufferGeometry, plus the
// tables needed to go from element id to buffer ranges and back.

import {
  Box3,
  BufferAttribute,
  BufferGeometry,
  EdgesGeometry,
  Matrix3,
  Matrix4,
  Sphere,
  Vector3,
} from 'three';
import { MeshBVH } from 'three-mesh-bvh';
import type { SerializedBVH } from 'three-mesh-bvh';
import type { ElementId } from '../types';
import { EDGE_THRESHOLD_DEG } from './ifcEdges';
import { mainBody } from '../cleanup/mainBody';
import type { MergedArrays } from './mergedArrays';

export interface IndexRange {
  start: number;
  count: number;
}

/** One source mesh (already a plain BufferGeometry) with its element-to-world matrix. */
export interface MeshPart {
  geometry: BufferGeometry;
  matrix: Matrix4;
}

export { EDGE_THRESHOLD_DEG };

/**
 * Layout guarantees:
 *  - Vertices are laid out element by element in id order, so each element owns a contiguous
 *    vertex range (`vertexRanges`) and a contiguous index range (`ranges`, in indices, 3 per triangle).
 *  - `geometry` has `position`, `normal`, `elementId` (float, one per vertex) and a Uint32 index.
 *    All positions are in world (viewer) space; the Mesh using it has an identity matrix.
 *  - `edges` is a non-indexed line-segment geometry (2 vertices per segment) with `position` and
 *    `elementId`; `edgeRanges` are vertex ranges into it.
 *  - Elements without geometry have `count: 0` ranges and an empty Box3.
 */
export class MergedGeometry {
  readonly geometry: BufferGeometry;
  readonly ranges: IndexRange[];
  readonly vertexRanges: IndexRange[];
  readonly bounds: Box3[];
  readonly edges: BufferGeometry;
  readonly edgeRanges: IndexRange[];
  readonly elementCount: number;

  private readonly rangeStarts: Uint32Array;
  private readonly rangeIds: Uint32Array;
  private bvhCache: MeshBVH | null = null;
  private readonly subCache = new Map<ElementId, BufferGeometry>();

  constructor(parts: MeshPart[][], prebuilt?: MergedArrays) {
    if (prebuilt) {
      // Direct path (see MergedGeometry.fromArrays): the arrays are already laid out as described above.
      const a = prebuilt;
      const n = a.elementCount;
      this.elementCount = n;
      const pairs = (u: Uint32Array): IndexRange[] => {
        const out: IndexRange[] = new Array(n);
        for (let e = 0; e < n; e++) out[e] = { start: u[e * 2]!, count: u[e * 2 + 1]! };
        return out;
      };
      this.ranges = pairs(a.ranges);
      this.vertexRanges = pairs(a.vertexRanges);
      this.edgeRanges = pairs(a.edgeRanges);
      this.bounds = new Array(n);
      for (let e = 0; e < n; e++) {
        const b = new Box3();
        if (a.ranges[e * 2 + 1]! > 0) b.set(new Vector3(a.bounds[e * 6]!, a.bounds[e * 6 + 1]!, a.bounds[e * 6 + 2]!), new Vector3(a.bounds[e * 6 + 3]!, a.bounds[e * 6 + 4]!, a.bounds[e * 6 + 5]!));
        this.bounds[e] = b;
      }
      const geometry = new BufferGeometry();
      geometry.setAttribute('position', new BufferAttribute(a.position, 3));
      geometry.setAttribute('normal', new BufferAttribute(a.normal, 3));
      geometry.setAttribute('elementId', new BufferAttribute(a.elementId, 1));
      geometry.setIndex(new BufferAttribute(a.index, 1));
      if (a.boundingBox && a.boundingSphere && a.position.length > 0) {
        // computed in the worker: the same numbers computeBoundingBox/Sphere would give, without a pass over every vertex here
        const bb = a.boundingBox, bs = a.boundingSphere;
        geometry.boundingBox = new Box3(new Vector3(bb[0], bb[1], bb[2]), new Vector3(bb[3], bb[4], bb[5]));
        geometry.boundingSphere = new Sphere(new Vector3(bs[0], bs[1], bs[2]), bs[3]);
      } else {
        geometry.computeBoundingBox();
        geometry.computeBoundingSphere();
      }
      this.geometry = geometry;
      const ids: number[] = [];
      for (let e = 0; e < n; e++) if (a.ranges[e * 2 + 1]! > 0) ids.push(e);
      this.rangeIds = Uint32Array.from(ids);
      this.rangeStarts = Uint32Array.from(ids, (e) => a.ranges[e * 2]!);
      const edges = new BufferGeometry();
      edges.setAttribute('position', new BufferAttribute(a.edgePosition, 3));
      edges.setAttribute('elementId', new BufferAttribute(a.edgeElementId, 1));
      if (a.edgePosition.length > 0) {
        edges.computeBoundingBox();
        edges.computeBoundingSphere();
      } else if (geometry.boundingBox && geometry.boundingSphere) {
        // no edges (skipped): keep a sane culling volume instead of an empty one
        edges.boundingBox = geometry.boundingBox.clone();
        edges.boundingSphere = geometry.boundingSphere.clone();
      }
      this.edges = edges;
      if (a.bvh) {
        // built off the main thread; install it so the lazy getter below never rebuilds. The index is already in place.
        this.bvhCache = MeshBVH.deserialize({ version: 1, roots: a.bvh.roots, index: null, indirectBuffer: a.bvh.indirectBuffer } as unknown as SerializedBVH, geometry, { setIndex: false });
      }
      return;
    }
    const n = parts.length;
    this.elementCount = n;

    // Pass 1: counts.
    let vTotal = 0;
    let iTotal = 0;
    const vCounts = new Uint32Array(n);
    const iCounts = new Uint32Array(n);
    for (let e = 0; e < n; e++) {
      for (const p of parts[e]!) {
        const pos = p.geometry.getAttribute('position');
        if (!pos) continue;
        const idx = p.geometry.getIndex();
        const triIdx = idx ? idx.count : pos.count;
        vCounts[e]! += pos.count;
        iCounts[e]! += triIdx - (triIdx % 3);
      }
      vTotal += vCounts[e]!;
      iTotal += iCounts[e]!;
    }

    const position = new Float32Array(vTotal * 3);
    const normal = new Float32Array(vTotal * 3);
    const elementId = new Float32Array(vTotal);
    const index = new Uint32Array(iTotal);

    this.ranges = [];
    this.vertexRanges = [];
    this.bounds = [];

    const v = new Vector3();
    const nrm = new Matrix3();
    let vOff = 0;
    let iOff = 0;

    // Pass 2: fill.
    for (let e = 0; e < n; e++) {
      const vStart = vOff;
      const iStart = iOff;
      const box = new Box3();
      for (const p of parts[e]!) {
        const g = p.geometry;
        const pos = g.getAttribute('position');
        if (!pos) continue;
        let nor = g.getAttribute('normal');
        if (!nor) {
          const tmp = g.clone();
          tmp.computeVertexNormals();
          nor = tmp.getAttribute('normal');
        }
        nrm.getNormalMatrix(p.matrix);
        const flip = p.matrix.determinant() < 0;

        for (let k = 0; k < pos.count; k++) {
          v.fromBufferAttribute(pos, k).applyMatrix4(p.matrix);
          const o = (vOff + k) * 3;
          position[o] = v.x;
          position[o + 1] = v.y;
          position[o + 2] = v.z;
          box.expandByPoint(v);
          v.fromBufferAttribute(nor as BufferAttribute, k).applyMatrix3(nrm).normalize();
          if (flip) v.negate();
          normal[o] = v.x;
          normal[o + 1] = v.y;
          normal[o + 2] = v.z;
          elementId[vOff + k] = e;
        }

        const idx = g.getIndex();
        const count = idx ? idx.count : pos.count;
        const tris = Math.floor(count / 3);
        for (let t = 0; t < tris; t++) {
          const a = idx ? idx.getX(t * 3) : t * 3;
          const b = idx ? idx.getX(t * 3 + 1) : t * 3 + 1;
          const c = idx ? idx.getX(t * 3 + 2) : t * 3 + 2;
          const o = iOff + t * 3;
          index[o] = vOff + a;
          index[o + 1] = vOff + (flip ? c : b);
          index[o + 2] = vOff + (flip ? b : c);
        }
        vOff += pos.count;
        iOff += tris * 3;
      }
      this.vertexRanges.push({ start: vStart, count: vOff - vStart });
      this.ranges.push({ start: iStart, count: iOff - iStart });
      this.bounds.push(box);
    }

    const geometry = new BufferGeometry();
    geometry.setAttribute('position', new BufferAttribute(position, 3));
    geometry.setAttribute('normal', new BufferAttribute(normal, 3));
    geometry.setAttribute('elementId', new BufferAttribute(elementId, 1));
    geometry.setIndex(new BufferAttribute(index, 1));
    geometry.computeBoundingBox();
    geometry.computeBoundingSphere();
    this.geometry = geometry;

    // Sorted table of non-empty ranges for binary search.
    const ids: number[] = [];
    for (let e = 0; e < n; e++) if (this.ranges[e]!.count > 0) ids.push(e);
    ids.sort((x, y) => this.ranges[x]!.start - this.ranges[y]!.start);
    this.rangeIds = Uint32Array.from(ids);
    this.rangeStarts = Uint32Array.from(ids.map((e) => this.ranges[e]!.start));

    // Edges.
    const edgeRanges: IndexRange[] = [];
    const chunks: Float32Array[] = [];
    let eTotal = 0;
    for (let e = 0; e < n; e++) {
      if (this.ranges[e]!.count === 0) {
        edgeRanges.push({ start: eTotal, count: 0 });
        continue;
      }
      const sub = this.makeSub(e);
      const eg = new EdgesGeometry(sub, EDGE_THRESHOLD_DEG);
      const arr = eg.getAttribute('position').array as Float32Array;
      chunks.push(arr);
      edgeRanges.push({ start: eTotal, count: arr.length / 3 });
      eTotal += arr.length / 3;
      eg.dispose();
      sub.dispose();
    }
    const ePos = new Float32Array(eTotal * 3);
    const eId = new Float32Array(eTotal);
    let off = 0;
    let ci = 0;
    for (let e = 0; e < n; e++) {
      if (this.ranges[e]!.count === 0) continue;
      const arr = chunks[ci++]!;
      ePos.set(arr, off * 3);
      eId.fill(e, off, off + arr.length / 3);
      off += arr.length / 3;
    }
    const edges = new BufferGeometry();
    edges.setAttribute('position', new BufferAttribute(ePos, 3));
    edges.setAttribute('elementId', new BufferAttribute(eId, 1));
    edges.computeBoundingBox();
    edges.computeBoundingSphere();
    this.edges = edges;
    this.edgeRanges = edgeRanges;
  }

  /**
   * Wrap flat arrays that were laid out like the constructor lays them out (see `buildMergedData` in ifcBuild.ts): no
   * glTF, no per-element copies. Takes ownership of the arrays. `arrays.bvh`, when present, is installed as `bvh`.
   */
  static fromArrays(arrays: MergedArrays): MergedGeometry {
    return new MergedGeometry([], arrays);
  }

  /** Element owning triangle `tri` (index into the merged index buffer / 3), or -1. */
  elementOfTriangle(tri: number): ElementId {
    const target = tri * 3;
    const starts = this.rangeStarts;
    let lo = 0;
    let hi = starts.length - 1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (starts[mid]! <= target) lo = mid + 1;
      else hi = mid - 1;
    }
    if (hi < 0) return -1;
    const id = this.rangeIds[hi]!;
    const r = this.ranges[id]!;
    return target < r.start + r.count ? id : -1;
  }

  /**
   * BVH over the whole merged geometry. Built with `indirect: true` so the index buffer is NOT
   * reordered (the range table and the draw call keep working). `faceIndex` of hits is therefore
   * the true triangle index into the merged index buffer.
   */
  get bvh(): MeshBVH {
    if (!this.bvhCache) {
      this.bvhCache = new MeshBVH(this.geometry, { indirect: true });
    }
    return this.bvhCache;
  }

  hasGeometry(id: ElementId): boolean {
    return (this.ranges[id]?.count ?? 0) > 0;
  }

  private makeSub(id: ElementId): BufferGeometry {
    const vr = this.vertexRanges[id]!;
    const r = this.ranges[id]!;
    const srcPos = this.geometry.getAttribute('position').array as Float32Array;
    const srcNor = this.geometry.getAttribute('normal').array as Float32Array;
    const srcIdx = this.geometry.getIndex()!.array as Uint32Array;
    const g = new BufferGeometry();
    g.setAttribute('position', new BufferAttribute(srcPos.slice(vr.start * 3, (vr.start + vr.count) * 3), 3));
    g.setAttribute('normal', new BufferAttribute(srcNor.slice(vr.start * 3, (vr.start + vr.count) * 3), 3));
    const idx = new Uint32Array(r.count);
    for (let k = 0; k < r.count; k++) idx[k] = srcIdx[r.start + k]! - vr.start;
    g.setIndex(new BufferAttribute(idx, 1));
    return g;
  }

  /** A compact, world-space copy of one element's triangles without a BVH (cheap): for drawing a preview. Null without triangles. The caller disposes it. */
  elementMesh(id: ElementId): BufferGeometry | null {
    return this.hasGeometry(id) ? this.makeSub(id) : null;
  }

  /**
   * Compact, world-space sub-geometry of one element with its own BVH
   * (`geometry.boundsTree` is set, which three-mesh-bvh uses for geometry-vs-geometry queries).
   * Built lazily and cached. Returns null for elements without triangles. Note the BVH build
   * reorders this geometry's own (copied) index buffer; the merged buffers are untouched.
   */
  subGeometry(id: ElementId): BufferGeometry | null {
    if (!this.hasGeometry(id)) return null;
    let g = this.subCache.get(id);
    if (!g) {
      g = this.makeSub(id);
      const bvh = new MeshBVH(g);
      g.boundsTree = bvh;
      g.computeBoundingBox();
      this.subCache.set(id, g);
    }
    return g;
  }

  /** Union of all element bounds; empty Box3 for an empty model. */
  totalBounds(): Box3 {
    const b = new Box3();
    for (const e of this.bounds) if (!e.isEmpty()) b.union(e);
    return b;
  }

  private mainCache: Box3 | null = null;

  /** The box of the main body: `totalBounds` without the few distant strays (cleanup/mainBody.ts); the same box when there are none. Cached. */
  mainBounds(): Box3 {
    if (this.mainCache) return this.mainCache.clone();
    const n = this.bounds.length;
    const flat = new Float64Array(n * 6);
    for (let i = 0; i < n; i++) {
      const e = this.bounds[i]!;
      flat.set(e.isEmpty() ? [NaN, NaN, NaN, NaN, NaN, NaN] : [e.min.x, e.min.y, e.min.z, e.max.x, e.max.y, e.max.z], i * 6);
    }
    const m = mainBody(flat, n);
    this.mainCache = m.box ? new Box3(new Vector3(m.box[0], m.box[1], m.box[2]), new Vector3(m.box[3], m.box[4], m.box[5])) : this.totalBounds();
    return this.mainCache.clone();
  }

  /**
   * Free the heavy lazy caches (the whole-model BVH and every per-element sub-geometry with its BVH). Both are rebuilt on
   * demand, so the model stays usable and can be opened again; the vertex buffers are kept.
   */
  releaseCaches(): void {
    for (const g of this.subCache.values()) g.dispose();
    this.subCache.clear();
    this.bvhCache = null;
  }

  dispose(): void {
    this.geometry.dispose();
    this.edges.dispose();
    for (const g of this.subCache.values()) g.dispose();
    this.subCache.clear();
    this.bvhCache = null;
  }
}
