// The model cache of the command line (opt-in: `--cache DIR` or XRAY_CACHE_DIR). A headless scene (the elements, relations, storeys, spatial data and the
// vertex positions the plan outlines need) is stored in one file: a short text head, a JSON part and then the typed arrays as they are in memory.
// Pure: the file system belongs to the caller (tools/xray/cache.mjs), which hands over a `SceneCachePort`. Nothing here reads or writes a file.
//
// The key says what the entry was made from: the bytes and names of the files, this format's version, the build of the extractor (the CLI passes a hash
// of its own bundle, so a new build never reads an old entry) and the geometry mode. An entry that does not read back (old, cut short, other key) is a
// miss, never an error.
// The entry holds the model's properties and geometry, as the IFC does: it is as private as the IFC file.

import type { SceneModel } from '../types';

/** Bump it when the extractor or the stored shape changes in a way the bundle's own hash would not show (it always shows a rebuild; this is for tests and tools). */
export const SCENE_CACHE_VERSION = 'xray-scene-cache/1';

/** Where entries live. `get` returns null for anything that is not there or not readable; `put` may throw or be a no-op (a failed store is not an error). */
export interface SceneCachePort {
  /** Identifies the build of the extractor (a hash of the CLI bundle). */
  buildId: string;
  get(key: string): Uint8Array | null;
  put(key: string, bytes: Uint8Array): void;
}

export interface SceneVertices { position: Float32Array; vertexRanges: Uint32Array }

const MAGIC = 'XRSC1\n';

export function sceneCacheKey(files: ReadonlyArray<{ name: string; sha256: string }>, buildId: string, geometry: string): string {
  return `${SCENE_CACHE_VERSION}\n${buildId}\n${geometry}\n${files.map((f) => `${f.sha256} ${f.name}`).join('\n')}`;
}

type TypedCtor = 'Float32Array' | 'Float64Array' | 'Uint32Array' | 'Int32Array' | 'Uint16Array' | 'Uint8Array';
const CTORS: Record<TypedCtor, { new (b: ArrayBufferLike, o: number, n: number): ArrayBufferView; BYTES_PER_ELEMENT: number }> = {
  Float32Array, Float64Array, Uint32Array, Int32Array, Uint16Array, Uint8Array,
};

/** The scene and its vertices as bytes. `keyText` is stored in the head so that a reader can check the entry is the one it asked for. */
export function encodeScene(scene: SceneModel, vertices: SceneVertices, keyText: string): Uint8Array {
  const blobs: ArrayBufferView[] = [];
  const replacer = function (this: unknown, k: string, v: unknown): unknown {
    // JSON has no -0, NaN or Infinity: a coordinate that is -0 must come back -0 (the cached scene equals a fresh one)
    if (typeof v === 'number' && (v === 0 || !Number.isFinite(v))) return Object.is(v, -0) ? { $num: '-0' } : Number.isFinite(v) ? v : { $num: String(v) };
    if (v instanceof Map) return { $map: [...v.entries()] };
    if (v instanceof Set) return { $set: [...v.values()] };
    if (ArrayBuffer.isView(v)) {
      const t = v.constructor.name as TypedCtor;
      if (!CTORS[t]) throw new Error(`cannot store ${t}`);
      blobs.push(v);
      return { $ta: t, n: v.byteLength / CTORS[t].BYTES_PER_ELEMENT, i: blobs.length - 1 };
    }
    void k;
    return v;
  };
  const { byGlobalId: _drop, ...rest } = scene; // rebuilt from the elements
  void _drop;
  const body = JSON.stringify({ scene: rest, vertices }, replacer);
  const offsets: number[] = [];
  const bodyBytes = new TextEncoder().encode(body);
  const headObj = (): string => JSON.stringify({ key: keyText, bodyLength: bodyBytes.length, blobs: offsets.map((o, i) => ({ o, l: blobs[i]!.byteLength })) });
  // layout: MAGIC, u32 head length, head (JSON), pad to 8, body, pad to 8, blobs each padded to 8
  const pad = (n: number): number => (n + 7) & ~7;
  let at = 0;
  // blob offsets are relative to the start of the blob area, which does not depend on the head: compute them first
  for (const b of blobs) { offsets.push(at); at = pad(at + b.byteLength); }
  const blobArea = at;
  const head = new TextEncoder().encode(headObj());
  const headStart = MAGIC.length + 4;
  const bodyStart = pad(headStart + head.length);
  const blobStart = pad(bodyStart + bodyBytes.length);
  const out = new Uint8Array(blobStart + blobArea);
  for (let i = 0; i < MAGIC.length; i++) out[i] = MAGIC.charCodeAt(i);
  new DataView(out.buffer).setUint32(MAGIC.length, head.length, true);
  out.set(head, headStart);
  out.set(bodyBytes, bodyStart);
  blobs.forEach((b, i) => out.set(new Uint8Array(b.buffer, b.byteOffset, b.byteLength), blobStart + offsets[i]!));
  return out;
}

/** The scene and vertices of an entry made for `keyText`, or null when it is not that, is damaged or is from another version. */
export function decodeScene(bytes: Uint8Array, keyText: string): { scene: SceneModel; vertices: SceneVertices } | null {
  try {
    if (bytes.length < MAGIC.length + 4) return null;
    for (let i = 0; i < MAGIC.length; i++) if (bytes[i] !== MAGIC.charCodeAt(i)) return null;
    const dv = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    const hl = dv.getUint32(MAGIC.length, true);
    const pad = (n: number): number => (n + 7) & ~7;
    const headStart = MAGIC.length + 4;
    if (headStart + hl > bytes.length) return null;
    const head = JSON.parse(new TextDecoder().decode(bytes.subarray(headStart, headStart + hl))) as { key: string; bodyLength: number; blobs: Array<{ o: number; l: number }> };
    if (head.key !== keyText) return null;
    const bodyStart = pad(headStart + hl);
    const blobStart = pad(bodyStart + head.bodyLength);
    let end = blobStart;
    for (const b of head.blobs) end = Math.max(end, blobStart + b.o + b.l);
    if (end !== bytes.length && pad(end) !== bytes.length) return null; // cut short or with something added
    // a view needs an aligned start: a file read into a pooled buffer may not have one, then the bytes are copied once
    const base = (bytes.byteOffset + blobStart) % 8 === 0 ? bytes : bytes.slice();
    const baseOff = base === bytes ? bytes.byteOffset : 0;
    const reviver = (_k: string, v: unknown): unknown => {
      if (v && typeof v === 'object') {
        const o = v as { $num?: string; $map?: unknown; $set?: unknown; $ta?: TypedCtor; n?: number; i?: number };
        if (typeof o.$num === 'string') return o.$num === '-0' ? -0 : Number(o.$num);
        if (Array.isArray(o.$map)) return new Map(o.$map as Array<[unknown, unknown]>);
        if (Array.isArray(o.$set)) return new Set(o.$set);
        if (typeof o.$ta === 'string' && typeof o.i === 'number' && typeof o.n === 'number') {
          const C = CTORS[o.$ta];
          const b = head.blobs[o.i];
          if (!C || !b || b.l !== o.n * C.BYTES_PER_ELEMENT) throw new Error('bad blob');
          return new C(base.buffer, baseOff + blobStart + b.o, o.n);
        }
      }
      return v;
    };
    const parsed = JSON.parse(new TextDecoder().decode(bytes.subarray(bodyStart, bodyStart + head.bodyLength)), reviver) as { scene: Omit<SceneModel, 'byGlobalId'>; vertices: SceneVertices };
    const scene = parsed.scene as SceneModel;
    if (!Array.isArray(scene.elements) || !Array.isArray(scene.storeys)) return null;
    const byGlobalId = new Map<string, number>();
    for (const e of scene.elements) if (!byGlobalId.has(e.globalId)) byGlobalId.set(e.globalId, e.id);
    scene.byGlobalId = byGlobalId;
    const v = parsed.vertices;
    if (!(v.position instanceof Float32Array) || !(v.vertexRanges instanceof Uint32Array)) return null;
    return { scene, vertices: v };
  } catch {
    return null;
  }
}
