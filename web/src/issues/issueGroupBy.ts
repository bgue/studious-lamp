// The "Group by" breadcrumb and its popover for the Issues tree: the same pattern and classes (ct-*) as the classification tree
// (ui/classTreePanel.ts): a breadcrumb button, preset chips, a list of up to 3 levels with move and remove, "+ Add level". On a
// phone the popover is a bottom sheet. The state is in issueTreeState.ts; the Issues panel draws again on every change, so the open
// flag lives in the caller (`GroupByView`).

import { el } from '../ui/dom';
import { openMenu } from '../ui/popupMenu';
import { MAX_GROUP_LEVELS, SORT_LABEL } from './issueTree';
import type { SortKey } from './issueTree';
import { addLevel, breadcrumb, levelLabel, moveLevel, presetFor, removeLevel, reorderLevel, unusedFields } from './issueTreeState';
import type { GroupPreset } from './issueTreeState';

export interface GroupByHost {
  levels(): string[];
  /** Every column that can be a level (assignee only when opted in). */
  fields(): Array<{ id: string; label: string }>;
  /** Every column name, to label a property by its short name. */
  columns(): string[];
  presets(): GroupPreset[];
  assignee(): boolean;
  setAssignee(on: boolean): void;
  setLevels(levels: string[]): void;
  sort(): SortKey;
  setSort(s: SortKey): void;
}

/** What the caller keeps between draws. */
export interface GroupByView {
  open: boolean;
}

let sheet: HTMLElement[] = [];
let outside: ((e: Event) => void) | null = null;
const dropSheet = (): void => {
  for (const n of sheet) n.remove();
  sheet = [];
};

/** The "Group by" row: label, breadcrumb button and its popover. `redraw` asks the panel to draw again (after the open flag changed). */
export function buildGroupByRow(h: GroupByHost, view: GroupByView, redraw: () => void): HTMLElement {
  dropSheet();
  if (outside) document.removeEventListener('pointerdown', outside, true);
  outside = null;
  const levels = h.levels();
  const cols = h.columns();
  const row = el('div', 'ct-row', { 'data-role': 'groupby-row' });
  const crumb = el('button', 'ct-crumb', {
    type: 'button', 'data-role': 'groupby', 'aria-haspopup': 'dialog', 'aria-expanded': String(view.open), 'aria-label': 'Group by', 'data-keep': 'gb-crumb',
    title: `Group by ${breadcrumb(levels, cols)}`,
  });
  crumb.append(el('span', 'ct-crumb-t', undefined, breadcrumb(levels, cols)), el('span', 'ct-crumb-c', { 'aria-hidden': 'true' }, '▾'));
  row.append(el('span', 'ct-lbl', undefined, 'Group by'), crumb);

  const pop = el('div', 'ct-pop', { role: 'dialog', 'aria-label': 'Group by', 'data-role': 'groupby-pop' });
  const backdrop = el('div', 'ct-backdrop');
  pop.hidden = !view.open;
  backdrop.hidden = !view.open;
  const set = (next: string[]): void => h.setLevels(next.slice(0, MAX_GROUP_LEVELS));
  const close = (): void => { view.open = false; redraw(); };

  const presetBox = el('div', 'ct-chips', { role: 'radiogroup', 'aria-label': 'Group by preset' });
  const cur = presetFor(levels);
  for (const p of h.presets()) {
    const on = p.id === cur;
    const c = el('button', `ct-chip${on ? ' on' : ''}`, { type: 'button', role: 'radio', 'aria-checked': String(on), 'data-role': 'preset', 'data-preset': p.id, 'data-keep': `gb-preset-${p.id}` }, p.label);
    c.addEventListener('click', () => set(p.levels.slice()));
    presetBox.appendChild(c);
  }
  const levelBox = el('div', 'ct-lvls', { role: 'list', 'aria-label': 'Levels' });
  levels.forEach((id, i) => {
    const r = el('div', 'ct-lvl', { role: 'listitem', 'data-role': 'level', 'data-i': String(i), 'data-level': id, 'aria-label': `Level ${i + 1}: ${levelLabel(id, cols)}` });
    const grip = el('span', 'ct-grip', { draggable: 'true', title: 'Drag to reorder', 'aria-hidden': 'true' }, '⋮⋮');
    const mk = (act: string, text: string, label: string, disabled: boolean): HTMLButtonElement => {
      const b = el('button', 'ct-ib', { type: 'button', 'data-act': act, 'data-keep': `gb-${act}-${i}`, 'aria-label': label, title: label }, text);
      b.disabled = disabled;
      return b;
    };
    const up = mk('up', '↑', `Move ${levelLabel(id, cols)} up`, i === 0);
    const dn = mk('down', '↓', `Move ${levelLabel(id, cols)} down`, i === levels.length - 1);
    const rm = mk('remove', '×', `Remove ${levelLabel(id, cols)}`, false);
    up.addEventListener('click', () => set(moveLevel(levels, i, -1)));
    dn.addEventListener('click', () => set(moveLevel(levels, i, 1)));
    rm.addEventListener('click', () => set(removeLevel(levels, i)));
    r.append(grip, el('span', 'ct-idx', undefined, String(i + 1)), el('span', 'ct-fname', undefined, levelLabel(id, cols)), up, dn, rm);
    grip.addEventListener('dragstart', (e) => { e.dataTransfer?.setData('text/plain', String(i)); if (e.dataTransfer) e.dataTransfer.effectAllowed = 'move'; r.classList.add('drag'); });
    grip.addEventListener('dragend', () => r.classList.remove('drag'));
    r.addEventListener('dragover', (e) => { e.preventDefault(); r.classList.add('over'); });
    r.addEventListener('dragleave', () => r.classList.remove('over'));
    r.addEventListener('drop', (e) => {
      e.preventDefault();
      r.classList.remove('over');
      const from = Number(e.dataTransfer?.getData('text/plain'));
      if (Number.isInteger(from)) set(reorderLevel(levels, from, i));
    });
    levelBox.appendChild(r);
  });
  if (!levels.length) levelBox.appendChild(el('div', 'ct-note', undefined, 'No levels: a flat list.'));
  const addBtn = el('button', 'btn ct-add', { type: 'button', 'data-role': 'add-level', 'aria-haspopup': 'menu', 'data-keep': 'gb-add' }, '+ Add level');
  addBtn.hidden = levels.length >= MAX_GROUP_LEVELS;
  addBtn.addEventListener('click', () => {
    const items = unusedFields(levels, h.fields()).map((f) => ({ label: f.label, act: f.id }));
    if (!items.length) return;
    openMenu({ at: addBtn, items, label: 'Add level', returnFocus: addBtn, onPick: (id) => set(addLevel(levels, id)) });
  });

  const sortSel = el('select', 'is-in', { 'aria-label': 'Sort issues by', 'data-field': 'fi-sort' });
  for (const k of Object.keys(SORT_LABEL) as SortKey[]) sortSel.appendChild(el('option', undefined, { value: k }, SORT_LABEL[k]));
  sortSel.value = h.sort();
  sortSel.addEventListener('change', () => h.setSort(sortSel.value as SortKey));
  const sortRow = el('label', 'ct-row');
  sortRow.append(el('span', 'ct-lbl', undefined, 'Sort by'), sortSel);
  const asg = el('input', undefined, { type: 'checkbox', 'data-field': 'fi-assignee-optin' });
  asg.checked = h.assignee();
  asg.addEventListener('change', () => h.setAssignee(asg.checked));
  const asgRow = el('label', 'ct-row', { title: 'Assignee values are names of people. They are off the list of levels until you allow them here.' });
  asgRow.append(asg, document.createTextNode(' Allow Assignee as a level'));

  pop.append(el('div', 'ct-pop-h', undefined, 'Group by'), el('div', 'ct-sec', undefined, 'Presets'), presetBox, el('div', 'ct-sec', undefined, 'Levels'), levelBox, addBtn, sortRow, asgRow);
  const done = el('button', 'btn ct-add', { type: 'button', 'data-role': 'groupby-done' }, 'Done');
  done.addEventListener('click', close);
  pop.appendChild(done);
  row.appendChild(pop);

  crumb.addEventListener('click', () => { view.open = !view.open; redraw(); });
  crumb.addEventListener('keydown', (e) => { if (e.key === 'ArrowDown' && !view.open) { e.preventDefault(); view.open = true; redraw(); } });
  backdrop.addEventListener('click', close);
  pop.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !(e.target as HTMLElement).closest('.xm-menu')) { e.preventDefault(); e.stopPropagation(); close(); }
  });
  if (view.open) {
    // A press outside closes it without drawing the panel again (that would swallow the click that follows).
    outside = (e: Event): void => {
      const t = e.target as Node;
      if (pop.contains(t) || crumb.contains(t) || (t instanceof Element && t.closest('.xm-menu'))) return;
      view.open = false;
      pop.hidden = true;
      backdrop.hidden = true;
      crumb.setAttribute('aria-expanded', 'false');
      if (outside) document.removeEventListener('pointerdown', outside, true);
      outside = null;
    };
    document.addEventListener('pointerdown', outside, true);
    // The sidebar is overlapped by the rail on a phone: the sheet leaves it and sits on the page.
    if (window.matchMedia('(max-width: 600px)').matches) {
      document.body.append(backdrop, pop);
      sheet = [backdrop, pop];
    } else row.appendChild(backdrop);
  }
  return row;
}
