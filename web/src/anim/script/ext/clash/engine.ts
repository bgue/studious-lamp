// The seam between the clash extension and the viewer's checks. The extension itself is pure; the host file
// (src/plugins/scriptExt/clash.ts) sets the engine, which runs the penetration analysis of the open model and reads the results the
// Clearance tool holds. Tests set a fake engine.

import type { Penetration } from '../../../../penetrations/analysis';
import type { ClashResult } from '../../../../issues/clash';

export interface ClashEngine {
  /** The penetration analysis of the open model in the scope the Penetrations tool is set to; null when the tool is not here. */
  penetrations(): Penetration[] | null;
  /** The results the Clearance tool holds from its latest run; null when it has not run. */
  clearance(): ClashResult[] | null;
}

let engine: ClashEngine | null = null;

/** Set the engine (the viewer, at start-up). Returns the function that takes it away again. */
export function setClashEngine(e: ClashEngine | null): () => void {
  engine = e;
  return () => {
    if (engine === e) engine = null;
  };
}
export const clashEngine = (): ClashEngine | null => engine;

/** For tests: run `f` with another engine. */
export function withClashEngine<T>(e: ClashEngine | null, f: () => T): T {
  const saved = engine;
  engine = e;
  try {
    return f();
  } finally {
    engine = saved;
  }
}
