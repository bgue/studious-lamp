// Which operators a task (`script task`, src/anim/script/task.ts) may run. The rule, in one place:
//   - the operator has the `script`, `palette` or `mcp` surface (a person, a script or an agent can already start it);
//   - not one of TASK_REFUSED, which replace or reset whole stores or are the task machinery itself;
//   - then the effect gate decides (src/ops/gate.ts, column `task`): read, view and write run; export runs only behind the `export`
//     statement; destructive asks first (a dialog in the viewer, --yes on the command line, the agent's confirmation over MCP).
// Pure.

import type { OpManifest } from './types';

/** Operators a task never runs, with the reason it gives. */
export const TASK_REFUSED: Readonly<Record<string, string>> = {
  'config.reset': 'it puts the whole configuration back to the defaults, which would undo the task itself; use settings.reset on one group',
  'config.load': 'it replaces the whole configuration; use settings.import for the settings a file holds',
  'config.restore': 'it replaces the whole configuration; use settings.import for the settings a file holds',
};

const SURFACES = ['script', 'palette', 'mcp'] as const;

export interface TaskCheck { ok: boolean; why?: string }

/** Whether a task may run the operator (by its manifest), and if not, one sentence why. `exporting`: the statement was `export`. */
export function taskAllows(op: Pick<OpManifest, 'id' | 'effect' | 'surfaces'>, exporting: boolean): TaskCheck {
  const refused = TASK_REFUSED[op.id];
  if (refused) return { ok: false, why: `A task cannot run ${op.id}: ${refused}.` };
  if (!op.surfaces.some((s) => (SURFACES as readonly string[]).includes(s))) return { ok: false, why: `${op.id} is not offered to scripts, the palette or agents, so a task cannot run it.` };
  if (op.effect === 'export' && !exporting) return { ok: false, why: `${op.id} hands out a file: write export ${op.id}(...), the explicit statement for an export.` };
  if (op.effect !== 'export' && exporting) return { ok: false, why: `${op.id} does not hand out a file: write run ${op.id}(...).` };
  return { ok: true };
}
