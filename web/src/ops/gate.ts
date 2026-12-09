// The effect and via table of docs/design/operators.md section 3, cell by cell. Pure. The needs check (a viewer operator headless is
// `needs_viewer`) comes before this in the registry, so `view` on `cli` is allowed here: only operators without `viewer` get this far.

import type { OpEffect, OpError, OpReplay, OpVia } from './types';

export type Cell = 'run' | 'confirm' | 'refuse';

/** The table. `rerun` is for the replay column of `write`. */
export const GATE: Record<OpEffect, Record<OpVia, Cell>> = {
  read: { key: 'run', palette: 'run', ui: 'run', script: 'run', task: 'run', agent: 'run', cli: 'run', replay: 'run' },
  view: { key: 'run', palette: 'run', ui: 'run', script: 'run', task: 'run', agent: 'run', cli: 'run', replay: 'refuse' },
  write: { key: 'run', palette: 'run', ui: 'run', script: 'refuse', task: 'run', agent: 'run', cli: 'run', replay: 'run' },
  export: { key: 'run', palette: 'run', ui: 'run', script: 'refuse', task: 'refuse', agent: 'confirm', cli: 'run', replay: 'refuse' },
  destructive: { key: 'run', palette: 'run', ui: 'run', script: 'refuse', task: 'confirm', agent: 'confirm', cli: 'confirm', replay: 'refuse' },
};

/** Null when the run may go ahead; else why not. `confirmed` is the dialog, `--yes` or the agent chip. */
export function gate(effect: OpEffect, via: OpVia, o: { confirmed?: boolean; replay?: OpReplay; scriptExport?: boolean } = {}): OpError | null {
  const cell = GATE[effect][via];
  if (effect === 'write' && via === 'replay' && o.replay !== 'rerun') return { code: 'not_allowed', message: 'Replay only runs operators marked for rerun.' };
  if (cell === 'run') return null;
  // a script or a task may hand out a file, but only with the explicit `export` statement: it changes nothing that is stored
  if (effect === 'export' && (via === 'script' || via === 'task')) return o.scriptExport ? null : { code: 'not_allowed', message: `A ${via} hands out a file with an export statement: export <operator>(...), not run.` };
  if (cell === 'confirm') {
    if (o.confirmed) return null;
    return { code: 'confirm_required', message: via === 'cli' ? `This operator is ${effect}; pass --yes to run it.` : via === 'task' ? `This operator is ${effect}; the task asks you to confirm it.` : `This operator is ${effect}; the user has to confirm it.` };
  }
  return { code: 'not_allowed', message: `A ${effect} operator cannot run from ${via === 'script' ? 'a script' : via === 'task' ? 'a task' : via === 'replay' ? 'a replay' : via}.` };
}
