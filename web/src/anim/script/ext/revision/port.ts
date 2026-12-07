// The seam between the revision extension and the viewer's revision tools. The extension is pure; the host file
// (src/plugins/scriptExt/revision.ts) sets the port, which reads stored earlier models, asks for a file, and snapshots the model on
// screen. Every method is read only (nothing is stored). Tests set a port over snapshots read from IFC files.

import type { ModelSnapshot } from '../../../../revision/types';
import type { ExtHost } from '../types';

export interface RevisionPort {
  /** The stored earlier model a name means, and the names of all stored ones (for the message when there is none). */
  stored(name: string): Promise<{ snap: ModelSnapshot | null; names: string[] }>;
  /** Ask for an IFC file (the picker of the viewer; it needs the click of Run). Null: none was given or the host cannot ask. */
  pick(host: ExtHost): Promise<ModelSnapshot | null>;
  /** The snapshot of the open model, in memory. */
  head(host: ExtHost): Promise<ModelSnapshot | null>;
}

let port: RevisionPort | null = null;

export function setRevisionPort(p: RevisionPort | null): () => void {
  port = p;
  return () => {
    if (port === p) port = null;
  };
}
export const revisionPort = (): RevisionPort | null => port;

export function withRevisionPort<T>(p: RevisionPort | null, f: () => T): T {
  const saved = port;
  port = p;
  try {
    return f();
  } finally {
    port = saved;
  }
}
