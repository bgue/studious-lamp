// Single-file bundle: the property worker is inlined (`?worker&inline`). Same export as runtime.ts.
import PropsWorker from './worker?worker&inline';

export function createPropsWorker(): Worker {
  return new PropsWorker();
}
