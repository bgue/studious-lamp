// The element context menu (DOM side): opens `popupMenu` for a target built by `treeMenuModel.ts` and runs the picked item. Used by the model
// tree and the By classification tree (treeView.ts rows) and by a right-click on an element in the 3D view (plugins/sidebar.ts).
// Issue items go through the `issues.createOn` operator and the field issues service; the element items through the existing operators.

import type { ViewerApp } from '../app';
import { runOp } from '../ops/actionBridge';
import type { ElementId } from '../types';
import { copyText } from './dom';
import { showToast } from './keymapView';
import { openMenu } from './popupMenu';
import { buildMenu, issuesAnchoredTo, menuIssueTypes, tagOfElement } from './treeMenuModel';
import type { MenuTarget } from './treeMenuModel';

export interface ElementMenuRequest {
  app: ViewerApp;
  target: MenuTarget;
  at: { x: number; y: number };
  /** Focus goes here when the menu closes with Escape or after an item (the tree row's scroller). */
  returnFocus?: HTMLElement | null;
  /** Select the target's elements first (a right-click on an unselected row or element). */
  select?: (ids: ElementId[]) => void;
  /** More items after the usual ones (the source tree's "Save as set" and "Save as search set"). */
  extra?: Array<{ label: string; title?: string; run(): void }>;
}

/** Open the menu. Returns the menu element, or null when nothing is loaded. */
export function openElementMenu(req: ElementMenuRequest): HTMLDivElement | null {
  const { app, target } = req;
  const model = app.loaded?.model;
  if (!model) return null;
  const guids = target.ids.map((id) => model.elements[id]?.globalId).filter((g): g is string => !!g);
  if (!guids.length) return null;
  const field = app.services.get('field');
  const topics = field ? field.host.topics() : [];
  const hides = app.controller.settings.overrides.userHides;
  const tag = target.kind === 'element' ? tagOfElement(model, target.ids[0]!) : undefined;
  const built = buildMenu({
    target,
    issueTypes: field ? menuIssueTypes(topics) : null,
    issueCount: field ? issuesAnchoredTo(topics, new Set(guids)) : 0,
    allHidden: target.ids.every((id) => hides.has(id)),
    ...(tag ? { tag } : {}),
  });
  const extra = req.extra ?? [];
  const items = [...built.items, ...extra.map((x, i) => ({ label: x.label, act: `x:${i}`, ...(x.title ? { title: x.title } : {}), ...(i === 0 ? { sepBefore: true } : {}) }))];
  const pick = (act: string): void => {
    if (act.startsWith('x:')) extra[Number(act.slice(2))]?.run();
    else void run(req, act, guids, tag);
  };
  return openMenu({
    at: req.at,
    heading: built.heading,
    label: target.kind === 'element' ? 'Element menu' : target.kind === 'group' ? 'Group menu' : 'Selection menu',
    items,
    onPick: pick,
    returnFocus: req.returnFocus ?? null,
  });
}

async function run(req: ElementMenuRequest, act: string, guids: string[], tag: string | undefined): Promise<void> {
  const { app, target } = req;
  const field = app.services.get('field');
  const select = (): void => {
    if (req.select) req.select(target.ids);
    else app.selectIds([...target.ids]);
  };
  if (act.startsWith('new-type:')) {
    const type = act.slice('new-type:'.length);
    const r = await runOp(app, 'issues.createOn', { globalIds: [guids[0]!], type }, 'ui');
    const g = r.ok ? (r.value as { guids?: string[] }).guids?.[0] : undefined;
    if (g) app.services.get('issues')?.controller.openIssue(g, { apply: false });
    return;
  }
  switch (act) {
    case 'new-form':
      field?.openQuick({ elementGuid: guids[0]! });
      return;
    case 'new-each':
      if (!field?.openBulk(guids)) showToast('Could not open the bulk create form', 2500);
      return;
    case 'issues-on': {
      const n = field?.filterAnchored(guids) ?? 0;
      showToast(`${n} issue${n === 1 ? '' : 's'} on ${target.kind === 'element' ? 'this element' : 'these elements'}`, 2000);
      return;
    }
    case 'select':
      select();
      return;
    case 'frame':
      select();
      await runOp(app, 'view.frameSelection', {}, 'ui');
      return;
    case 'isolate':
      select();
      await runOp(app, 'visibility.isolate', {}, 'ui');
      return;
    case 'hide':
      select();
      await runOp(app, 'visibility.hide', {}, 'ui');
      return;
    case 'show': {
      const ov = app.controller.settings.overrides;
      for (const id of target.ids) ov.userHides.delete(id);
      app.controller.refreshOverrides();
      app.runSightlinesNow();
      return;
    }
    case 'copy-gid': {
      const ok = await copyText(guids.join('\n'));
      showToast(ok ? (guids.length === 1 ? 'GlobalId copied' : `${guids.length} GlobalIds copied`) : 'Copy failed', 1800);
      return;
    }
    case 'copy-tag': {
      const ok = tag ? await copyText(tag) : false;
      showToast(ok ? 'Tag copied' : 'Copy failed', 1800);
      return;
    }
  }
}
