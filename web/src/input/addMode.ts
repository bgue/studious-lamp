// Add mode: a sticky "Add to selection" state. While it is on, a plain click, a tap, a tree click and a search result toggle
// the element in the selection, an empty click keeps the selection, and a selection box adds. Shift (add) and Ctrl or Cmd
// (toggle) work as before. The mode is per session: off at start, never saved, never in a share link.
// The pure rules live here (tested in node); the chip and the top bar button are in plugins/addMode.ts.

import type { SelectHow } from './pointerMode';

let on = false;
const listeners = new Set<() => void>();

export function isAddMode(): boolean {
  return on;
}

export function onAddModeChange(cb: () => void): () => void {
  listeners.add(cb);
  return () => listeners.delete(cb);
}

/** Turn the mode on or off. Returns true when the state changed. */
export function setAddMode(v: boolean): boolean {
  if (v === on) return false;
  on = v;
  for (const cb of [...listeners]) cb();
  return true;
}

/** How a click or a box combines with the selection. Ctrl or Cmd toggles, Shift adds, a plain click toggles while Add mode is on. */
export function selectHowFor(e: { shiftKey?: boolean; ctrlKey?: boolean; metaKey?: boolean }, add: boolean): SelectHow {
  if (e.ctrlKey || e.metaKey) return 'toggle';
  if (e.shiftKey) return 'add';
  return add ? 'toggle' : 'replace';
}

/** How a selection box combines with the selection: in Add mode a plain box adds (it never drops); Ctrl or Cmd still toggles. */
export function boxHowFor(e: { shiftKey?: boolean; ctrlKey?: boolean; metaKey?: boolean }, add: boolean): SelectHow {
  if (e.ctrlKey || e.metaKey) return 'toggle';
  return e.shiftKey || add ? 'add' : 'replace';
}

/** What a canvas click does: an empty click clears only when it would replace (not in Add mode, not with a modifier). */
export function clickAction(how: SelectHow, pickedId: number | null): 'clear' | 'select' | 'none' {
  if (pickedId !== null) return 'select';
  return how === 'replace' ? 'clear' : 'none';
}

/** The Escape key: Add mode ends first; the selection is cleared by the next press. */
export function escapeStep(add: boolean): 'leave-add' | 'clear' {
  return add ? 'leave-add' : 'clear';
}

/** Toggle a group (a tree node, a search hit): when every id is selected they all leave, otherwise the missing ones join. */
export function toggleGroup(current: Iterable<number>, ids: readonly number[]): number[] {
  const sel = new Set(current);
  const all = ids.length > 0 && ids.every((id) => sel.has(id));
  if (all) {
    const drop = new Set(ids);
    return [...sel].filter((id) => !drop.has(id));
  }
  for (const id of ids) sel.add(id);
  return [...sel];
}
