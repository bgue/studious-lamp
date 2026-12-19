// Main-thread side of the tree worker. A small file (under 1 MB) is read on the page's thread; a bigger one in the worker, and on the page's
// thread when no worker can start (slower, but the tree still opens).

import { readTree } from './read';
import type { ReadResult } from './read';
import { createTreeWorker } from './runtime';
import type { TreeWorkerOut } from './worker';

export const WORKER_MIN_BYTES = 1_000_000;

export async function readTreeFile(file: Blob & { name?: string }, name = file.name ?? 'tree.json'): Promise<ReadResult> {
  if (file.size >= WORKER_MIN_BYTES && typeof Worker !== 'undefined') {
    try {
      return await new Promise<ReadResult>((resolve, reject) => {
        const w = createTreeWorker();
        w.onmessage = (ev: MessageEvent<TreeWorkerOut>): void => {
          w.terminate();
          if (ev.data.type === 'done') resolve(ev.data.result);
          else reject(new Error(ev.data.message));
        };
        w.onerror = (ev): void => {
          ev.preventDefault?.();
          w.terminate();
          reject(new Error(ev.message || 'the background reader failed'));
        };
        w.postMessage({ type: 'read', blob: file, file: name });
      });
    } catch (e) {
      console.info('[source-tree] no background reader, reading on the page:', e instanceof Error ? e.message : String(e));
    }
  }
  return readTree(await file.text(), name);
}
