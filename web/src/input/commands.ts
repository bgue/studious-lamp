// Selection, visibility and utility actions. Camera actions are in navigation.ts; panel toggles are registered by
// the sidebar and the dock themselves; the cheat sheet, palette and editor actions by plugins/keymap.ts.

import type { ViewerApp } from '../app';
import type { ElementId } from '../types';
import { getAction, registerAction } from './actions';
import { bindOp } from '../ops/actionBridge';

/** Elements the user has not hidden: what "select all" means. */
export function visibleIds(app: ViewerApp): ElementId[] {
  const hides = app.controller.settings.overrides.userHides;
  const out: ElementId[] = [];
  const n = app.controller.model.elements.length;
  for (let i = 0; i < n; i++) if (!hides.has(i)) out.push(i);
  return out;
}

/** Ids of the visible elements that are not in `selection`. */
export function invertIds(visible: readonly ElementId[], selection: ReadonlySet<ElementId>): ElementId[] {
  return visible.filter((id) => !selection.has(id));
}

/** Visible elements whose IFC class is one of the classes of the selection. */
export function sameClassIds(
  elements: ReadonlyArray<{ ifcClass: string }>,
  selection: ReadonlySet<ElementId>,
  hidden: ReadonlySet<ElementId>,
): ElementId[] {
  const classes = new Set<string>();
  for (const id of selection) {
    const c = elements[id]?.ifcClass;
    if (c) classes.add(c);
  }
  const out: ElementId[] = [];
  for (let i = 0; i < elements.length; i++) if (classes.has(elements[i]!.ifcClass) && !hidden.has(i)) out.push(i);
  return out;
}

export function registerCommandActions(): void {
  bindOp({ op: 'select.all', keys: ['Ctrl+a'] });
  bindOp({ op: 'select.invert', keys: ['Ctrl+i'] });
  bindOp({ op: 'select.sameClass', keys: ['Alt+s'] });
  bindOp({ op: 'visibility.hide', keys: ['h'] });
  bindOp({ op: 'visibility.unhideAll', keys: ['Alt+h'] });
  bindOp({ op: 'visibility.isolate', keys: ['Shift+h'] });

  registerAction({
    id: 'sidebar.filter',
    label: 'Find in the model tree',
    group: 'Other',
    keys: ['/'],
    description: 'Open the sidebar and focus its filter box.',
    run(app) {
      if (document.body.classList.contains('sb-collapsed')) getAction('panel.left')?.run(app);
      const input = document.querySelector<HTMLInputElement>('.sb-filter input');
      if (!input) return;
      input.focus();
      input.select();
    },
  });

  // Placeholders: the presets plugin replaces them by id. Never overwrite a real registration.
  for (let n = 1; n <= 9; n++) {
    const id = `preset.${n}`;
    if (getAction(id)) continue;
    registerAction({ id, label: `Preset ${n}`, group: 'Presets', keys: [`code:Digit${n}`], run() { /* until the presets plugin replaces it */ } });
  }
}
