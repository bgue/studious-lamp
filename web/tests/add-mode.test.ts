import { afterEach, describe, expect, it } from 'vitest';
import { boxHowFor, clickAction, escapeStep, isAddMode, onAddModeChange, selectHowFor, setAddMode, toggleGroup } from '../src/input/addMode';
import { combineSelection } from '../src/input/pointerMode';

afterEach(() => setAddMode(false));

describe('Add mode selection rules', () => {
  it('is off at start and notifies on change only', () => {
    expect(isAddMode()).toBe(false);
    let n = 0;
    const off = onAddModeChange(() => n++);
    expect(setAddMode(true)).toBe(true);
    expect(setAddMode(true)).toBe(false);
    expect(n).toBe(1);
    off();
  });
  it('a plain click toggles in Add mode and replaces otherwise; Shift and Ctrl work as before', () => {
    expect(selectHowFor({}, false)).toBe('replace');
    expect(selectHowFor({}, true)).toBe('toggle');
    expect(selectHowFor({ shiftKey: true }, true)).toBe('add');
    expect(selectHowFor({ ctrlKey: true }, true)).toBe('toggle');
    expect(selectHowFor({ metaKey: true }, false)).toBe('toggle');
    expect(selectHowFor({ shiftKey: true }, false)).toBe('add');
  });
  it('toggling a click keeps the others, and picking the same element again drops it', () => {
    let sel = combineSelection([], [4], selectHowFor({}, true));
    sel = combineSelection(sel, [7], selectHowFor({}, true));
    expect(sel.sort()).toEqual([4, 7]);
    sel = combineSelection(sel, [4], selectHowFor({}, true));
    expect(sel).toEqual([7]);
  });
  it('an empty click clears only when it would replace', () => {
    expect(clickAction(selectHowFor({}, false), null)).toBe('clear');
    expect(clickAction(selectHowFor({}, true), null)).toBe('none');
    expect(clickAction(selectHowFor({ shiftKey: true }, false), null)).toBe('none');
    expect(clickAction(selectHowFor({}, true), 3)).toBe('select');
  });
  it('a box adds in Add mode', () => {
    expect(boxHowFor({}, true)).toBe('add');
    expect(boxHowFor({}, false)).toBe('replace');
    expect(boxHowFor({ ctrlKey: true }, true)).toBe('toggle');
  });
  it('Esc leaves the mode first and clears the selection on the next press', () => {
    setAddMode(true);
    expect(escapeStep(isAddMode())).toBe('leave-add');
    setAddMode(false);
    expect(escapeStep(isAddMode())).toBe('clear');
  });
  it('a group (tree node, search hit) toggles as a whole', () => {
    expect(toggleGroup([1], [2, 3]).sort()).toEqual([1, 2, 3]);
    expect(toggleGroup([1, 2, 3], [2, 3])).toEqual([1]);
    expect(toggleGroup([2], [2, 3]).sort()).toEqual([2, 3]);
    expect(toggleGroup([1], [])).toEqual([1]);
  });
});
