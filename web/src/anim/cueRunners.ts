// The registry of cue runners for cue kinds the viewer does not know itself (docs/design/script-extensions.md A.9).
// Lives outside src/anim/script/ so the viewer can read it without importing the script modules.

import type { CueKind, Cue, ElementRef } from './score';
import type { CueRunner } from './player';

/** What a cue runner factory may use of the viewer (the pieces never import viewerHost.ts). */
export interface CueRunnerEnv {
  /** The element ids of a reference; same as the viewer's own cue runners use. Key: any text that is stable per cue and field. */
  resolve(ref: ElementRef, key: string): number[];
  /** The viewer app (the extension's host file knows its type) and the per-element look sink of the 4D layer. */
  app: unknown;
  sink: unknown;
  /** The seconds a visibility change fades by default (`fade new elements`). */
  warnOnce(key: string, message: string): void;
}

/** A factory: called once when a cue of the registered kind starts. Null skips the cue. */
export type CueRunnerFactory<K extends CueKind = CueKind> = (cue: Extract<Cue, { kind: K }>, index: number, env: CueRunnerEnv) => CueRunner | null;

const runners = new Map<string, CueRunnerFactory>();

/** The viewer starts a runner for every cue kind it does not know itself by asking here. Returns the function that removes it. */
export function registerCueRunner<K extends CueKind>(kind: K, runner: CueRunnerFactory<K>): () => void {
  runners.set(kind, runner as unknown as CueRunnerFactory);
  return () => {
    if (runners.get(kind) === (runner as unknown)) runners.delete(kind);
  };
}
export const cueRunnerFor = (kind: string): CueRunnerFactory | undefined => runners.get(kind);

