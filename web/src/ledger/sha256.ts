// SHA-256 for the activity ledger. Two ways in, same answer:
//   - `Sha256Stream`: incremental, plain JavaScript, so a file of hundreds of MB is hashed chunk by chunk from `Blob.stream()` and never held a
//     second time in memory (Web Crypto has no incremental digest).
//   - `sha256Hex`: Web Crypto (`crypto.subtle`, also in Node 20+) for text and small buffers, with the stream hasher as the fallback when it is
//     missing (an insecure context).
// Pure: no DOM. Checked against node:crypto in tests/ledger.test.ts.

const K = new Uint32Array([
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
  0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
  0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
  0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
]);

const rotr = (x: number, n: number): number => (x >>> n) | (x << (32 - n));

export class Sha256Stream {
  private readonly h = new Uint32Array([0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19]);
  private readonly block = new Uint8Array(64);
  private fill = 0;
  private total = 0;
  private readonly w = new Uint32Array(64);

  private compress(b: Uint8Array, off: number): void {
    const w = this.w;
    for (let i = 0; i < 16; i++) {
      const o = off + i * 4;
      w[i] = ((b[o]! << 24) | (b[o + 1]! << 16) | (b[o + 2]! << 8) | b[o + 3]!) >>> 0;
    }
    for (let i = 16; i < 64; i++) {
      const a = w[i - 15]!, c = w[i - 2]!;
      const s0 = rotr(a, 7) ^ rotr(a, 18) ^ (a >>> 3);
      const s1 = rotr(c, 17) ^ rotr(c, 19) ^ (c >>> 10);
      w[i] = (w[i - 16]! + s0 + w[i - 7]! + s1) >>> 0;
    }
    const h = this.h;
    let a = h[0]!, b0 = h[1]!, c0 = h[2]!, d = h[3]!, e = h[4]!, f = h[5]!, g = h[6]!, hh = h[7]!;
    for (let i = 0; i < 64; i++) {
      const S1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
      const ch = (e & f) ^ (~e & g);
      const t1 = (hh + S1 + ch + K[i]! + w[i]!) >>> 0;
      const S0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
      const maj = (a & b0) ^ (a & c0) ^ (b0 & c0);
      const t2 = (S0 + maj) >>> 0;
      hh = g; g = f; f = e; e = (d + t1) >>> 0; d = c0; c0 = b0; b0 = a; a = (t1 + t2) >>> 0;
    }
    h[0] = (h[0]! + a) >>> 0; h[1] = (h[1]! + b0) >>> 0; h[2] = (h[2]! + c0) >>> 0; h[3] = (h[3]! + d) >>> 0;
    h[4] = (h[4]! + e) >>> 0; h[5] = (h[5]! + f) >>> 0; h[6] = (h[6]! + g) >>> 0; h[7] = (h[7]! + hh) >>> 0;
  }

  update(data: Uint8Array): this {
    this.total += data.length;
    let i = 0;
    if (this.fill > 0) {
      const n = Math.min(64 - this.fill, data.length);
      this.block.set(data.subarray(0, n), this.fill);
      this.fill += n;
      i = n;
      if (this.fill === 64) { this.compress(this.block, 0); this.fill = 0; }
    }
    for (; i + 64 <= data.length; i += 64) this.compress(data, i);
    if (i < data.length) { this.block.set(data.subarray(i), 0); this.fill = data.length - i; }
    return this;
  }

  hex(): string {
    const bits = this.total * 8;
    const pad = new Uint8Array(((this.fill < 56 ? 56 : 120) - this.fill) + 8);
    pad[0] = 0x80;
    const dv = new DataView(pad.buffer);
    dv.setUint32(pad.length - 8, Math.floor(bits / 0x100000000), false);
    dv.setUint32(pad.length - 4, bits >>> 0, false);
    const keep = this.total;
    this.update(pad);
    this.total = keep;
    return [...this.h].map((x) => x.toString(16).padStart(8, '0')).join('');
  }
}

const enc = new TextEncoder();

/** SHA-256 of text (UTF-8) or bytes, as 64 lowercase hex characters. Web Crypto when there is one. */
export async function sha256Hex(data: string | Uint8Array): Promise<string> {
  const bytes = typeof data === 'string' ? enc.encode(data) : data;
  const subtle = (globalThis as { crypto?: { subtle?: SubtleCrypto } }).crypto?.subtle;
  if (subtle) {
    try {
      const d = await subtle.digest('SHA-256', bytes as BufferSource);
      return [...new Uint8Array(d)].map((x) => x.toString(16).padStart(2, '0')).join('');
    } catch { /* fall through to the plain version */ }
  }
  return new Sha256Stream().update(bytes).hex();
}

/** Same as `sha256Hex` for text, without a promise: for digests that are computed in one go (the stream hasher). */
export const sha256HexSync = (data: string | Uint8Array): string => new Sha256Stream().update(typeof data === 'string' ? enc.encode(data) : data).hex();

/**
 * SHA-256 of a Blob (a File), read in chunks of `chunk` bytes through `Blob.slice`/`stream`, so a large IFC is never copied whole.
 * `onProgress(fraction)` is called after each chunk.
 */
export async function sha256Blob(blob: Blob, o: { chunk?: number; onProgress?(f: number): void } = {}): Promise<string> {
  const h = new Sha256Stream();
  const chunk = o.chunk ?? 4 * 1024 * 1024;
  if (typeof blob.stream === 'function') {
    const reader = blob.stream().getReader();
    let done = 0;
    for (;;) {
      const r = await reader.read();
      if (r.done) break;
      h.update(r.value);
      done += r.value.length;
      o.onProgress?.(blob.size ? done / blob.size : 1);
      if (done % (16 * chunk) < r.value.length) await new Promise((res) => setTimeout(res, 0)); // let the page breathe now and then
    }
    return h.hex();
  }
  for (let off = 0; off < blob.size; off += chunk) {
    h.update(new Uint8Array(await blob.slice(off, off + chunk).arrayBuffer()));
    o.onProgress?.(Math.min(1, (off + chunk) / blob.size));
  }
  return h.hex();
}
