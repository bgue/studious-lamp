// Module worker around read.ts: a big tree file is parsed off the page's thread.
//   main -> worker  { type: 'read', blob, file }
//   worker -> main  { type: 'done', result }
import { readTree } from './read';
import type { ReadResult } from './read';

export type TreeWorkerIn = { type: 'read'; blob: Blob; file: string };
export type TreeWorkerOut = { type: 'done'; result: ReadResult } | { type: 'error'; message: string };

interface Ctx {
  postMessage(message: unknown, transfer?: Transferable[]): void;
  onmessage: ((ev: MessageEvent<TreeWorkerIn>) => void) | null;
}
const ctx = self as unknown as Ctx;

ctx.onmessage = async (ev) => {
  const msg = ev.data;
  if (msg.type !== 'read') return;
  try {
    const result = readTree(await msg.blob.text(), msg.file);
    const transfer: Transferable[] = result.ok ? [result.tree.parent.buffer, result.tree.childStart.buffer, result.tree.children.buffer] : [];
    ctx.postMessage({ type: 'done', result } satisfies TreeWorkerOut, transfer);
  } catch (e) {
    ctx.postMessage({ type: 'error', message: e instanceof Error ? e.message : String(e) } satisfies TreeWorkerOut);
  }
};
