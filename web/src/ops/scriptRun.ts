// The `run <operator>(...)` cue of a script (docs/design/operators.md section 3): runs a read or view operator once, with via 'script'.
// A refusal or failure shows as a toast; the score goes on.

import type { ViewerApp } from '../app';
import { showToast } from '../ui/keymapView';
import { registerBuiltinOps } from './builtin';
import { opRegistry } from './default';
import type { OpParams } from './types';
import { viewerContext } from './viewerContext';

export async function runScriptOp(app: ViewerApp, id: string, params: OpParams): Promise<void> {
  registerBuiltinOps(opRegistry);
  const op = opRegistry.get(id);
  if (!op || !op.surfaces.includes('script')) { showToast(`The script cannot run "${id}".`, 3000); return; }
  const r = await opRegistry.run(id, params, viewerContext(app, 'script'));
  if (r.ok) { if (r.summary) showToast(r.summary); } else showToast(r.error.message, 3000);
}
