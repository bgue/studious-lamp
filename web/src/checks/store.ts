// The results of the last run that had a `check` block, kept in the page for the Script tab and for `report.write`. In memory only: never in
// params, share links, views, presets, packed pages or storage. It holds no import apart from a type, so a manifest may poll it.

import type { CheckRun } from './results';

let last: CheckRun | null = null;
const listeners = new Set<(run: CheckRun | null) => void>();

export const lastCheckRun = (): CheckRun | null => last;

export function setLastCheckRun(run: CheckRun | null): void {
  last = run;
  for (const l of [...listeners]) {
    try {
      l(run);
    } catch {
      /* a listener must not break the run */
    }
  }
}

export function onCheckRun(cb: (run: CheckRun | null) => void): () => void {
  listeners.add(cb);
  return () => listeners.delete(cb);
}
