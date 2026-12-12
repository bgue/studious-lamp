// `xm1`: the packed mini-model of a field page (docs/design/field-export-review.md section 5). One module writes and reads it; it is pure (no DOM, no three.js),
// so the exporter (src/issues/overheadModel3d.ts) and the page (src/field/view3d.ts) share it and the round trip is tested in node.
//
// Why not glb: the meshopt and Draco decoders are WebAssembly and would need 'wasm-unsafe-eval' in the page's CSP; this pack needs no decoder.
//
// Layout (all integers little-endian):
//   "XM1" 0x00 | u32 header length | header (JSON, utf-8) | payload
// Header: { v: 1, o: [x, y, z] origin, pins: [[n, x, y, z, cut], ...] (relative to the origin), cl: [{ b: [x0,y0,z0,x1,y1,z1], bt: [[rgb, hl, nv, ni, k?], ...] }, ...] }
//   A cluster is a box (relative to the origin); its batches share the box. A batch is one colour (rgb, 24 bit) and a highlight flag (1: the
//   anchored elements of the issues), `nv` vertices and `ni` indices (3 per triangle, at most 65,535 vertices). `k` (a fifth number, written only when
//   not 0) is the kind of the elements of the batch for the page's See through: 0 other, 1 exterior wall (and its windows and doors), 2 exterior
//   roof, slab or covering. It is a backwards-compatible addition, so `v` stays 1: a page from before reads a pack with kinds and ignores the fifth number,
//   and this page reads a pack without it as all 0 (it then has nothing to see through and its button stays out).
// Payload, per batch in header order: the positions as int16 steps of the cluster box (x, y, z per vertex; the first vertex absolute, every
// other the difference to the one before, zig-zag coded), split into a plane of low bytes and a plane of high bytes; then the indices the same
// way (each as the difference to "the next new vertex": vertices are numbered in order of first use, so a new vertex is 0). The two planes
// and the small numbers are what makes gzip (CompressionStream in the exporter, DecompressionStream in the page) reach 5 bytes a triangle.
// No normals (the page shades flat), no uv, no texture.

export type Box6 = [number, number, number, number, number, number];

export interface XmPin {
  n: number;
  /** Relative to the origin of the model, metres (x east, y north, z up). */
  x: number;
  y: number;
  z: number;
  /** The height of the cut of this issue (cutaway rule), same frame. */
  cut: number;
}

/** What a batch holds, for See through: the outside of the building is what a person looks through. */
export const KIND_OTHER = 0;
export const KIND_WALL = 1;
export const KIND_ROOF = 2;
export type XmKind = 0 | 1 | 2;

export interface XmBatch {
  /** 0xRRGGBB. */
  rgb: number;
  /** The kind of the elements (`KIND_*`); absent: 0. The anchored elements are always 0. */
  k?: XmKind;
  /** The anchored elements of the issues, drawn in the highlight colour. */
  hl: boolean;
  /** int16 steps of the cluster box, x y z per vertex. */
  positions: Int16Array;
  /** Three per triangle, into this batch. */
  indices: Uint16Array;
}

export interface XmCluster {
  box: Box6;
  batches: XmBatch[];
}

export interface Xm1 {
  origin: [number, number, number];
  pins: XmPin[];
  clusters: XmCluster[];
}

export const MAX_BATCH_VERTICES = 65535;

const MAGIC = [0x58, 0x4d, 0x31, 0x00];

export const triangleCount = (m: Xm1): number => m.clusters.reduce((a, c) => a + c.batches.reduce((b, x) => b + x.indices.length / 3, 0), 0);
export const vertexCount = (m: Xm1): number => m.clusters.reduce((a, c) => a + c.batches.reduce((b, x) => b + x.positions.length / 3, 0), 0);

// ---------------------------------------------------------------- quantisation

/** The step of a cluster box on each axis, metres. */
export const stepOf = (box: Box6): [number, number, number] => [(box[3] - box[0]) / 65535, (box[4] - box[1]) / 65535, (box[5] - box[2]) / 65535];

export const quantise = (v: number, lo: number, hi: number): number => {
  const span = hi - lo;
  if (!(span > 0)) return -32768;
  const q = Math.round(((v - lo) / span) * 65535) - 32768;
  return q < -32768 ? -32768 : q > 32767 ? 32767 : q;
};

/** The positions of a batch as metres relative to the origin (x y z per vertex). */
export function dequantise(box: Box6, q: Int16Array): Float32Array {
  const out = new Float32Array(q.length);
  const s = stepOf(box);
  for (let i = 0; i < q.length; i += 3) {
    out[i] = box[0] + (q[i]! + 32768) * s[0];
    out[i + 1] = box[1] + (q[i + 1]! + 32768) * s[1];
    out[i + 2] = box[2] + (q[i + 2]! + 32768) * s[2];
  }
  return out;
}

// ---------------------------------------------------------------- batches from float triangles

/**
 * Builds the batches of one cluster from triangles in metres relative to the origin. Equal quantised positions are welded (flat shading needs no
 * normals), vertices are numbered in order of first use, triangles that collapse are dropped, and a batch is closed before it passes 65,535 vertices.
 */
export class ClusterBuilder {
  readonly box: Box6;
  private readonly open = new Map<string, { rgb: number; hl: boolean; k: XmKind; map: Map<number, number>; q: number[]; idx: number[] }>();
  private readonly done: XmBatch[] = [];
  /** Triangles that were dropped because they collapsed. */
  dropped = 0;

  constructor(box: Box6) {
    this.box = box;
  }

  /** `positions`: x y z per vertex; `indices`: three per triangle. */
  add(rgb: number, hl: boolean, positions: ArrayLike<number>, indices: ArrayLike<number>, kind: XmKind = 0): void {
    const k: XmKind = hl ? 0 : kind;
    const key = `${rgb}|${hl ? 1 : 0}|${k}`;
    const box = this.box;
    const nt = Math.floor(indices.length / 3);
    // a long element is added in pieces, so that a piece never needs more vertices than a batch holds
    const PIECE = 20000;
    for (let t0 = 0; t0 < nt; t0 += PIECE) {
      const t1 = Math.min(nt, t0 + PIECE);
      let b = this.open.get(key);
      if (b && b.q.length / 3 + (t1 - t0) * 3 > MAX_BATCH_VERTICES) { this.close(key); b = undefined; }
      if (!b) { b = { rgb, hl, k, map: new Map(), q: [], idx: [] }; this.open.set(key, b); }
      const local = new Map<number, number>();
      const ids: number[] = [];
      for (let t = t0; t < t1; t++) {
        const tri: number[] = [];
        for (let c = 0; c < 3; c++) {
          const v = indices[t * 3 + c]!;
          let id = local.get(v);
          if (id === undefined) {
            const qx = quantise(positions[v * 3]!, box[0], box[3]);
            const qy = quantise(positions[v * 3 + 1]!, box[1], box[4]);
            const qz = quantise(positions[v * 3 + 2]!, box[2], box[5]);
            const k = ((qx + 32768) * 65536 + (qy + 32768)) * 65536 + (qz + 32768);
            let g = b.map.get(k);
            if (g === undefined) { g = b.q.length / 3; b.map.set(k, g); b.q.push(qx, qy, qz); }
            id = g;
            local.set(v, id);
          }
          tri.push(id);
        }
        if (tri[0] === tri[1] || tri[1] === tri[2] || tri[0] === tri[2]) { this.dropped++; continue; }
        ids.push(tri[0]!, tri[1]!, tri[2]!);
      }
      for (const i of ids) b.idx.push(i);
    }
  }

  private close(key: string): void {
    const b = this.open.get(key);
    this.open.delete(key);
    if (!b || !b.idx.length) return;
    this.done.push(renumber(b.rgb, b.hl, b.k, b.q, b.idx));
  }

  finish(): XmCluster {
    for (const k of [...this.open.keys()]) this.close(k);
    return { box: this.box, batches: this.done.slice() };
  }
}

/** Number the vertices of a batch in order of first use and drop the ones no triangle uses. */
function renumber(rgb: number, hl: boolean, k: XmKind, q: number[], idx: number[]): XmBatch {
  const map = new Int32Array(q.length / 3).fill(-1);
  const out: number[] = [];
  const indices = new Uint16Array(idx.length);
  let n = 0;
  for (let i = 0; i < idx.length; i++) {
    const v = idx[i]!;
    let m = map[v]!;
    if (m < 0) { m = n++; map[v] = m; out.push(q[v * 3]!, q[v * 3 + 1]!, q[v * 3 + 2]!); }
    indices[i] = m;
  }
  return { rgb, hl, ...(k ? { k } : {}), positions: Int16Array.from(out), indices };
}

// ---------------------------------------------------------------- write

const zig = (d: number): number => ((d << 1) ^ (d >> 31)) & 0xffff;
const unzig = (z: number): number => (z >>> 1) ^ -(z & 1);
/** The difference of two 16-bit numbers as a signed 16-bit one (the sum wraps back). */
const wrap16 = (d: number): number => ((d + 32768) & 0xffff) - 32768;

const rd32 = (b: Uint8Array, at: number): number => (b[at]! | (b[at + 1]! << 8) | (b[at + 2]! << 16) | (b[at + 3]! << 24)) >>> 0;

const round3 = (v: number): number => Math.round(v * 1000) / 1000;

/** The raw (not yet gzipped) bytes of a model. */
export function packXm1(m: Xm1): Uint8Array {
  const header = JSON.stringify({
    v: 1,
    o: m.origin.map(round3),
    pins: m.pins.map((p) => [p.n, round3(p.x), round3(p.y), round3(p.z), round3(p.cut)]),
    cl: m.clusters.map((c) => ({ b: c.box.map((v) => Math.round(v * 1e6) / 1e6), bt: c.batches.map((b) => (b.k ? [b.rgb, b.hl ? 1 : 0, b.positions.length / 3, b.indices.length, b.k] : [b.rgb, b.hl ? 1 : 0, b.positions.length / 3, b.indices.length])) })),
  });
  const hb = new TextEncoder().encode(header);
  let size = 8 + hb.length;
  for (const c of m.clusters) for (const b of c.batches) size += b.positions.length * 2 + b.indices.length * 2;
  const out = new Uint8Array(size);
  out.set(MAGIC, 0);
  out[4] = hb.length & 255; out[5] = (hb.length >> 8) & 255; out[6] = (hb.length >> 16) & 255; out[7] = (hb.length >> 24) & 255;
  out.set(hb, 8);
  let at = 8 + hb.length;
  for (const c of m.clusters) {
    for (const b of c.batches) {
      const p = b.positions;
      const n = p.length;
      for (let i = 0; i < n; i++) {
        const prev = i < 3 ? 0 : p[i - 3]!;
        const z = zig(wrap16(p[i]! - prev));
        out[at + i] = z & 255;
        out[at + n + i] = z >> 8;
      }
      at += n * 2;
      const x = b.indices;
      const k = x.length;
      let next = 0;
      for (let i = 0; i < k; i++) {
        const v = x[i]!;
        const z = zig(wrap16(v - next));
        out[at + i] = z & 255;
        out[at + k + i] = z >> 8;
        if (v >= next) next = v + 1;
      }
      at += k * 2;
    }
  }
  return out;
}

/** Reads what `packXm1` wrote. Throws a sentence for anything else. */
export function unpackXm1(bytes: Uint8Array): Xm1 {
  if (bytes.length < 8 || MAGIC.some((v, i) => bytes[i] !== v)) throw new Error('This is not a mini-model (xm1).');
  const hl = rd32(bytes, 4);
  if (8 + hl > bytes.length) throw new Error('The mini-model is cut short.');
  const h = JSON.parse(new TextDecoder().decode(bytes.subarray(8, 8 + hl))) as { v: number; o: number[]; pins: number[][]; cl: Array<{ b: number[]; bt: number[][] }> };
  if (h.v !== 1) throw new Error(`This mini-model has version ${String(h.v)}; this page reads version 1.`);
  let at = 8 + hl;
  const clusters: XmCluster[] = [];
  for (const c of h.cl) {
    const batches: XmBatch[] = [];
    for (const [rgb, hi, nv, ni, kk] of c.bt as [number, number, number, number, number?][]) {
      const n = nv * 3;
      if (at + (n + ni) * 2 > bytes.length) throw new Error('The mini-model is cut short.');
      const positions = new Int16Array(n);
      for (let i = 0; i < n; i++) {
        const z = bytes[at + i]! | (bytes[at + n + i]! << 8);
        positions[i] = wrap16((i < 3 ? 0 : positions[i - 3]!) + unzig(z));
      }
      at += n * 2;
      const indices = new Uint16Array(ni);
      let next = 0;
      for (let i = 0; i < ni; i++) {
        const z = bytes[at + i]! | (bytes[at + ni + i]! << 8);
        const v = (next + unzig(z)) & 0xffff;
        indices[i] = v;
        if (v >= next) next = v + 1;
      }
      at += ni * 2;
      batches.push({ rgb, hl: hi === 1, ...(kk === 1 || kk === 2 ? { k: kk as XmKind } : {}), positions, indices });
    }
    clusters.push({ box: c.b as Box6, batches });
  }
  return { origin: h.o as [number, number, number], pins: h.pins.map((p) => ({ n: p[0]!, x: p[1]!, y: p[2]!, z: p[3]!, cut: p[4]! })), clusters };
}

// ---------------------------------------------------------------- gzip and base64 (CompressionStream: the exporter; DecompressionStream: the page)

async function pipe(bytes: Uint8Array, t: { readable: ReadableStream<Uint8Array>; writable: WritableStream<Uint8Array> }): Promise<Uint8Array> {
  const w = t.writable.getWriter();
  void w.write(bytes as Uint8Array<ArrayBuffer>);
  void w.close();
  const parts: Uint8Array[] = [];
  const r = t.readable.getReader();
  let total = 0;
  for (;;) { const { done, value } = await r.read(); if (done) break; parts.push(value); total += value.length; }
  const out = new Uint8Array(total);
  let at = 0;
  for (const p of parts) { out.set(p, at); at += p.length; }
  return out;
}

export const gzipBytes = (b: Uint8Array): Promise<Uint8Array> => pipe(b, new CompressionStream('gzip') as never);
export const gunzipBytes = (b: Uint8Array): Promise<Uint8Array> => pipe(b, new DecompressionStream('gzip') as never);

export function toBase64(b: Uint8Array): string {
  let s = '';
  for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, Array.from(b.subarray(i, i + 0x8000)));
  return btoa(s);
}

export function fromBase64(t: string): Uint8Array {
  const s = atob(t.replace(/\s+/g, ''));
  const out = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i);
  return out;
}

/** The text a page stores: gzip, then base64. */
export async function packedText(m: Xm1): Promise<{ text: string; raw: number; gz: number }> {
  const raw = packXm1(m);
  const gz = await gzipBytes(raw);
  return { text: toBase64(gz), raw: raw.length, gz: gz.length };
}

export async function unpackedText(text: string): Promise<Xm1> {
  return unpackXm1(await gunzipBytes(fromBase64(text)));
}
