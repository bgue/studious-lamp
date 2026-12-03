// Inverses returned by `undo: 'own'` operators (docs/design/operators.md section 3, step 8). The viewer's undo stack has fixed entry kinds
// (view, section, selection, setting); an operator that returns its own inverse puts it here, one entry per run, and `ops.undoLast` runs it.

interface OwnEntry { label: string; undo: () => void | Promise<void> }
const CAP = 20;
const stack: OwnEntry[] = [];

export function pushOwnUndo(label: string, undo: () => void | Promise<void>): void {
  stack.push({ label, undo });
  if (stack.length > CAP) stack.shift();
}

export const ownUndoLabel = (): string | null => stack[stack.length - 1]?.label ?? null;
export const ownUndoCount = (): number => stack.length;

/** Run the newest inverse. Returns its label, or null when there is none. */
export async function popOwnUndo(): Promise<string | null> {
  const e = stack.pop();
  if (!e) return null;
  await e.undo();
  return e.label;
}

export function clearOwnUndo(): void { stack.length = 0; }
