// The full property read over Blobs, shared by the worker and the tests (node). One file after another: read the bytes, index the STEP text,
// read the properties. Memory of one file at a time is about three times its size; a file over MAX_FILE_BYTES is skipped (its elements get
// "unknown" for every property that the 24-property record does not hold) rather than freezing or crashing the page.

import { indexStep } from '../ifcsave/stepIndex';
import { PropTableBuilder, ReadCancelled, readFileProps } from './read';
import type { PropTable } from './read';

export interface PropJob {
  fileName: string;
  blob: Blob;
  /** Express ids of the elements of the model in this file; only these (and their types) are read. */
  wanted?: Uint32Array;
}

export interface PropsResult {
  table: PropTable;
  /** Files read in full. */
  read: string[];
  skipped: Array<{ file: string; reason: string }>;
  ms: { read: number; index: number; props: number };
  objects: number;
  entries: number;
}

/** A file over this size is not read (the bytes, their index and the working data need about four times the file size: 1.6 GB for this limit). */
export const MAX_FILE_BYTES = 400 * 1024 * 1024;

export interface PropsProgress { done: number; file: string; phase: 'read' | 'index' | 'props' }

export async function runPropsRead(jobs: readonly PropJob[], onProgress?: (p: PropsProgress) => void, cancelled?: () => boolean, maxBytes = MAX_FILE_BYTES): Promise<PropsResult> {
  const table = new PropTableBuilder();
  const read: string[] = [];
  const skipped: PropsResult['skipped'] = [];
  const ms = { read: 0, index: 0, props: 0 };
  const total = jobs.reduce((a, j) => a + Math.min(j.blob.size, maxBytes), 0) || 1;
  let before = 0;
  for (const j of jobs) {
    if (cancelled?.()) throw new ReadCancelled();
    if (j.blob.size > maxBytes) {
      skipped.push({ file: j.fileName, reason: `the file is over ${Math.round(maxBytes / 1048576)} MB` });
      continue;
    }
    const share = (f: number, phase: PropsProgress['phase']): void => onProgress?.({ done: (before + f * j.blob.size) / total, file: j.fileName, phase });
    share(0, 'read');
    let t = performance.now();
    let bytes: Uint8Array | null;
    try {
      bytes = new Uint8Array(await j.blob.arrayBuffer());
    } catch (e) {
      skipped.push({ file: j.fileName, reason: e instanceof Error ? e.message : 'the file could not be read' });
      before += j.blob.size;
      continue;
    }
    ms.read += performance.now() - t;
    share(0.05, 'index');
    t = performance.now();
    const ix = indexStep(bytes, (d, n) => {
      if (cancelled?.()) throw new ReadCancelled();
      share(0.05 + 0.4 * (d / n), 'index');
    });
    ms.index += performance.now() - t;
    t = performance.now();
    readFileProps(bytes, j.fileName, table, { index: ix, ...(j.wanted ? { wanted: j.wanted } : {}), ...(cancelled ? { cancelled } : {}), onProgress: (f) => share(0.45 + 0.55 * f, 'props') });
    ms.props += performance.now() - t;
    bytes = null;
    read.push(j.fileName);
    before += j.blob.size;
  }
  const out = table.finish();
  return { table: out, read, skipped, ms, objects: out.objExpress.length, entries: out.entKey.length };
}

/** The buffers of a table, for a transfer list. */
export const tableBuffers = (t: PropTable): ArrayBuffer[] => [t.objFile.buffer, t.objExpress.buffer, t.start.buffer, t.entKey.buffer, t.entVal.buffer] as ArrayBuffer[];
