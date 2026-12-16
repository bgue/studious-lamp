// Module worker around run.ts: the full property index is built off the page's thread.
//   main -> worker  { type: 'build', jobs }
//   worker -> main  { type: 'progress', progress } ... { type: 'done', result }   or   { type: 'error', message }
// Blobs cross by reference. Cancel is `worker.terminate()` from the main thread.
import { runPropsRead, tableBuffers } from './run';
import type { PropJob, PropsProgress, PropsResult } from './run';

export type PropsWorkerIn = { type: 'build'; jobs: PropJob[] };
export type PropsWorkerOut =
  | { type: 'progress'; progress: PropsProgress }
  | { type: 'done'; result: PropsResult }
  | { type: 'error'; message: string };

interface Ctx {
  postMessage(message: unknown, transfer?: Transferable[]): void;
  onmessage: ((ev: MessageEvent<PropsWorkerIn>) => void) | null;
}
const ctx = self as unknown as Ctx;

ctx.onmessage = async (ev) => {
  const msg = ev.data;
  if (msg.type !== 'build') return;
  let last = 0;
  try {
    const result = await runPropsRead(msg.jobs, (progress) => {
      const now = performance.now();
      if (now - last < 150 && progress.done < 1) return;
      last = now;
      ctx.postMessage({ type: 'progress', progress } satisfies PropsWorkerOut);
    });
    ctx.postMessage({ type: 'done', result } satisfies PropsWorkerOut, tableBuffers(result.table));
  } catch (e) {
    ctx.postMessage({ type: 'error', message: e instanceof Error ? e.message : String(e) } satisfies PropsWorkerOut);
  }
};
