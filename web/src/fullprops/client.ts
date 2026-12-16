// Main-thread side of the property worker: start it, relay progress, cancel by terminating. There is no main-thread fallback: reading a large
// file on the page's own thread would freeze it, so when no worker can start the index is simply not built (the record answers, as before).

import { createPropsWorker } from './runtime';
import type { PropJob, PropsProgress, PropsResult } from './run';
import type { PropsWorkerOut } from './worker';

export class PropsCancelled extends Error {
  constructor() {
    super('Reading properties was cancelled');
    this.name = 'PropsCancelled';
  }
}

export interface PropsRun {
  promise: Promise<PropsResult>;
  cancel(): void;
}

export function startPropsRead(jobs: readonly PropJob[], onProgress?: (p: PropsProgress) => void): PropsRun {
  let worker: Worker | null = null;
  let fail: ((e: Error) => void) | null = null;
  const promise = new Promise<PropsResult>((resolve, reject) => {
    fail = reject;
    try {
      worker = createPropsWorker();
    } catch (e) {
      reject(new Error(`no background reader: ${e instanceof Error ? e.message : String(e)}`));
      return;
    }
    worker.onmessage = (ev: MessageEvent<PropsWorkerOut>): void => {
      const m = ev.data;
      if (m.type === 'progress') { onProgress?.(m.progress); return; }
      worker?.terminate();
      worker = null;
      if (m.type === 'error') reject(new Error(m.message));
      else resolve(m.result);
    };
    worker.onerror = (ev): void => {
      ev.preventDefault?.();
      worker?.terminate();
      worker = null;
      reject(new Error(ev.message || 'the background reader failed'));
    };
    worker.postMessage({ type: 'build', jobs });
  });
  return {
    promise,
    cancel(): void {
      worker?.terminate();
      worker = null;
      fail?.(new PropsCancelled());
    },
  };
}
