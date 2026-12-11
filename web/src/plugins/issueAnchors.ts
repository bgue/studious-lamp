// The elements the issues (BCF topics) name, as GlobalIds: for the `issueAnchored` fact of the Blender export groups. Lives in plugins/ because it
// reads the issues through the revision helpers (topicGuids), which only plugins may import (tests/revision-store.test.ts, the leak rule).

import type { ViewerApp } from '../app';
import { topicGuids } from '../revision/attachHost';

/** GlobalIds that the open issues (BCF topics) name. Empty with no issues plugin. */
export function issueAnchoredIds(app: ViewerApp | null | undefined): Set<string> {
  const out = new Set<string>();
  try {
    const topics = (app?.services.get('issues') as { controller?: { topics?(): Iterable<Parameters<typeof topicGuids>[0]> } } | undefined)?.controller?.topics?.();
    if (topics) for (const t of topics) for (const g of topicGuids(t)) out.add(g.replace(/~\d+$/, ''));
  } catch { /* no issues: nothing is anchored */ }
  return out;
}
