// The Node GeometrySource of xray-classify: triangles per element from the glb that the IFC reader built (tools/pack/reader), and a ray
// caster over one three-mesh-bvh tree per element, built when first asked. Positions are in the viewer frame (y up), as in the viewer.

import { BufferAttribute, BufferGeometry, DoubleSide, Ray } from 'three';
import { MeshBVH } from 'three-mesh-bvh';
import type { GeometrySource } from '../../src/classify/ports';

interface Accessor { bufferView: number; byteOffset?: number; count: number }
interface GltfJson {
  nodes: Array<{ mesh?: number; extras?: { id?: number } }>;
  meshes: Array<{ primitives: Array<{ attributes: { POSITION: number }; indices?: number }> }>;
  accessors: Accessor[];
  bufferViews: Array<{ byteOffset?: number; byteLength: number }>;
}

/** Positions and indices of every element of a glb written by writeGlb (one node per element, `extras.id` the element id). */
export function parseGlb(glb: Uint8Array): Map<number, { position: Float32Array; index: Uint32Array | null }> {
  const dv = new DataView(glb.buffer, glb.byteOffset, glb.byteLength);
  if (dv.getUint32(0, true) !== 0x46546c67) throw new Error('not a glb file');
  const jsonLen = dv.getUint32(12, true);
  const json = JSON.parse(new TextDecoder().decode(glb.subarray(20, 20 + jsonLen))) as GltfJson;
  const binStart = 20 + jsonLen + 8;
  const bin = glb.slice(binStart, binStart + dv.getUint32(20 + jsonLen, true)).buffer;
  const out = new Map<number, { position: Float32Array; index: Uint32Array | null }>();
  const view = (a: number): { off: number; count: number } => {
    const acc = json.accessors[a]!;
    return { off: (json.bufferViews[acc.bufferView]!.byteOffset ?? 0) + (acc.byteOffset ?? 0), count: acc.count };
  };
  for (const n of json.nodes) {
    if (n.mesh === undefined || n.extras?.id === undefined) continue;
    const prim = json.meshes[n.mesh]!.primitives[0]!;
    const p = view(prim.attributes.POSITION);
    const position = new Float32Array(bin.slice(p.off, p.off + p.count * 12));
    let index: Uint32Array | null = null;
    if (prim.indices !== undefined) {
      const i = view(prim.indices);
      index = new Uint32Array(bin.slice(i.off, i.off + i.count * 4));
    }
    out.set(n.extras.id, { position, index });
  }
  return out;
}

export function createGlbGeometry(glb: Uint8Array): GeometrySource {
  const meshes = parseGlb(glb);
  const trees = new Map<number, MeshBVH | null>();
  const ray = new Ray();
  const treeOf = (id: number): MeshBVH | null => {
    if (trees.has(id)) return trees.get(id) ?? null;
    const m = meshes.get(id);
    let t: MeshBVH | null = null;
    if (m && m.position.length >= 9) {
      const g = new BufferGeometry();
      g.setAttribute('position', new BufferAttribute(m.position, 3));
      if (m.index) g.setIndex(new BufferAttribute(m.index.slice(), 1));
      t = new MeshBVH(g);
    }
    trees.set(id, t);
    return t;
  };
  return {
    mesh: (id) => {
      const m = meshes.get(id);
      return m && m.position.length >= 9 ? { position: m.position, index: m.index } : null;
    },
    raycast: (origin, dir, maxDistance, candidates) => {
      ray.origin.set(origin[0], origin[1], origin[2]);
      ray.direction.set(dir[0], dir[1], dir[2]);
      const hits: Array<[number, number]> = [];
      for (const id of candidates) {
        const t = treeOf(id);
        const h = t?.raycastFirst(ray, DoubleSide, 0, maxDistance);
        if (h && h.distance <= maxDistance) hits.push([id, h.distance]);
      }
      return hits.sort((a, b) => a[1] - b[1] || a[0] - b[0]).map((h) => h[0]);
    },
  };
}

