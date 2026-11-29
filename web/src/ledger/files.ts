// Source file identity for the ledger: the sha256 of every IFC source, streamed from the user's File (a disk-backed handle) in chunks, so a
// large file is never copied whole. The hash is kept on the source (`IfcSource.sha256`) and survives a re-federation (the sources are reused).
// Shown in the Models list tooltip. See sha256.ts.

import type { IfcSource } from '../ifcsave/source';
import { sha256Blob } from './sha256';
import type { ModelSetEntry } from './types';

const inflight = new WeakMap<IfcSource, Promise<string>>();

/** The sha256 of a source: the stored one, or streamed now (once, however many callers ask). */
export function hashSource(s: IfcSource, onProgress?: (f: number) => void): Promise<string> {
  if (s.sha256) return Promise.resolve(s.sha256);
  let p = inflight.get(s);
  if (!p) {
    p = sha256Blob(s.blob, onProgress ? { onProgress } : {}).then((h) => { s.sha256 = h; return h; });
    inflight.set(s, p);
    p.catch(() => inflight.delete(s));
  }
  return p;
}

/** Hash every source (one after the other: one file in flight keeps the memory flat). */
export async function hashSources(sources: readonly IfcSource[]): Promise<string[]> {
  const out: string[] = [];
  for (const s of sources) out.push(await hashSource(s));
  return out;
}

/** The model set entries of sources whose hashes are known (`elementsOf` tells how many elements each file has now). */
export function entriesOf(sources: readonly IfcSource[], elementsOf: (file: string) => number): ModelSetEntry[] {
  return sources.map((s) => ({ file: s.fileName, sha256: s.sha256 ?? '', bytes: s.blob.size, schema: s.schema, elements: elementsOf(s.fileName) }));
}
