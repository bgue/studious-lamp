// Single-file bundle: the tree worker is inlined (`?worker&inline`). Same export as runtime.ts.
import TreeWorker from './worker?worker&inline';

export function createTreeWorker(): Worker {
  return new TreeWorker();
}
