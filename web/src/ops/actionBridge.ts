// The viewer end of the operators: `bindOp` makes the key binding (an `XrayAction`) of an operator, `runOp` runs one from the app, and
// `installOpHooks` connects the registry to the ledger and to the own-undo list. Keys and palette go through here.

import type { ViewerApp } from '../app';
import { actionFromOp, registerAction } from '../input/actions';
import type { XrayAction } from '../input/actions';
import { record } from '../ledger/recorder';
import { showToast } from '../ui/keymapView';
import { registerBuiltinOps } from './builtin';
import { opRegistry } from './default';
import { ownUndoCount, popOwnUndo, pushOwnUndo } from './ownUndo';
import { askParams } from './paramDialog';
import type { IoPort, OpBinding, OpContext, OpOutcome, OpParams, OpVia, RunOptions } from './types';
import { viewerContext } from './viewerContext';

let hooked = false;
/** Idempotent. The ledger gets `op.run` events; `undo: 'own'` inverses go on the own-undo list; the dialog is the schema form. */
export function installOpHooks(): void {
  registerBuiltinOps(opRegistry);
  if (hooked) return;
  hooked = true;
  opRegistry.hooks.ledger = (rec) => record({ kind: 'op.run', data: rec as unknown as Record<string, unknown> });
  opRegistry.hooks.pushUndo = (label, undo) => { pushOwnUndo(label, undo); ensureUndoAction(); };
  opRegistry.hooks.askForm = (op, initial) => askParams(op, initial);
}

/** Run an operator from the viewer. Shows the summary (or the refusal) the way the old actions toasted. */
export async function runOp(app: ViewerApp, id: string, params: OpParams = {}, via: OpVia = 'key', o: RunOptions & { /** Progress lines of the run (the export dialog shows them). */ progress?: OpContext['progress']; /** Stops the run between steps (the export dialog's Stop). */ signal?: AbortSignal; /** The files of the run: the export dialog's own port (it keeps the files and reads the earlier export it was given). */ io?: IoPort } = {}): Promise<OpOutcome> {
  installOpHooks();
  const { progress, signal, io, ...ro } = o;
  const r = await opRegistry.run(id, params, viewerContext(app, via, signal, progress, io), ro);
  if (r.ok) { if (r.summary) showToast(r.summary); }
  else if (r.error.code !== 'cancelled') showToast(r.error.message, 3000);
  return r;
}

/** Register the action of a binding. Returns the unregister function. */
export function bindOp(b: OpBinding, extra?: { enabled?(app: ViewerApp): boolean; /** Runs first; true means the key was used and the operator does not run (Escape closes an overlay first). */ before?(app: ViewerApp): boolean }): () => void {
  installOpHooks();
  const a = actionFromOp(b, {
    describe: (id) => opRegistry.get(id),
    poll: (app, id) => { const r = opRegistry.poll(id, viewerContext(app, 'key')); if (r === null) opRegistry.preload(id); return r; },
    run: (app, binding) => { if (extra?.before?.(app)) return; void runOp(app, binding.op, binding.params ?? {}, 'key'); },
  });
  // a key press runs the operator inside the key event once its implementation is loaded: load the bound ones when the page is idle
  if (typeof window !== 'undefined') setTimeout(() => opRegistry.preload(b.op), 400);
  const act: XrayAction = extra?.enabled ? { ...a, enabled: (app) => extra.enabled!(app) && a.enabled!(app) } : a;
  return registerAction(act);
}

let undoAction = false;
/** The own-undo action appears with the first inverse, so the palette and the cheat sheet are unchanged until an operator returns one. */
function ensureUndoAction(): void {
  if (undoAction) return;
  undoAction = true;
  registerAction({
    id: 'ops.undoLast', label: 'Undo the last operator with its own undo', group: 'Other', keys: [],
    description: 'Puts back what the last operator changed that the undo stack does not cover, such as cleared measurements.',
    enabled: () => ownUndoCount() > 0,
    run: () => { void popOwnUndo().then((l) => showToast(l ? `Undid ${l}` : 'Nothing to undo here')); },
  });
}
