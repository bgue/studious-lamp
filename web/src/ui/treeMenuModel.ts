// The context menu of the model tree and the 3D view: what it offers for a row, a group, a selection. Pure (no DOM), so the items, the
// counts and the disabled states are unit tested. The DOM side is `elementMenu.ts`.
//
// Acts (the strings `onPick` gets): new-form, new-type:<Type>, new-each, issues-on, select, frame, isolate, hide, show, copy-gid, copy-tag.

import type { BcfTopic } from '../bcf/model';
import { SEED_TYPES } from '../issues/fieldModel';
import type { ElementId, SceneModel } from '../types';
import type { MenuItem } from './popupMenu';
import type { TreeNode } from './treeModel';
import { typeOptions } from '../issues/typeWords';

export type TargetKind = 'element' | 'group' | 'selection';

export interface MenuTarget {
  kind: TargetKind;
  ids: ElementId[];
  /** Short name for the heading. */
  label: string;
}

/** At most this many project types are listed after the four seed types. */
export const MAX_PROJECT_TYPES = 12;

/**
 * What the menu acts on. With several elements selected and the row inside the selection it is the selection; a row of one element is an
 * element; any other row is a group (storey, class, system, classification group). Null: a row with no elements, no menu.
 */
export function targetOf(node: Pick<TreeNode, 'label' | 'ids' | 'elementId' | 'count'>, selection: readonly ElementId[]): MenuTarget | null {
  if (node.ids.length === 0) return null;
  if (selection.length > 1) {
    const sel = new Set(selection);
    if (node.ids.every((id) => sel.has(id))) return { kind: 'selection', ids: [...selection], label: `${selection.length} selected elements` };
  }
  if (node.elementId !== null || node.ids.length === 1) return { kind: 'element', ids: [...node.ids], label: node.label };
  return { kind: 'group', ids: [...node.ids], label: `${node.label} (${node.ids.length})` };
}

/** A target made of one picked element (the 3D view). */
export function elementTarget(id: ElementId, label: string): MenuTarget {
  return { kind: 'element', ids: [id], label };
}

/** The types of the "New issue" submenu: the four seed types, then the types the project's issues already use. */
export function menuIssueTypes(topics: readonly Pick<BcfTopic, 'topicType'>[]): string[] {
  const out: string[] = [...SEED_TYPES];
  const seen = new Set(out.map((t) => t.toLowerCase()));
  const generic = new Set(['issue', 'clash', 'request', 'remark', 'fault', 'inquiry']);
  let extra = 0;
  for (const t of topics) {
    const ty = t.topicType?.trim();
    if (!ty || seen.has(ty.toLowerCase()) || generic.has(ty.toLowerCase())) continue;
    if (extra >= MAX_PROJECT_TYPES) break;
    seen.add(ty.toLowerCase());
    out.push(ty);
    extra++;
  }
  return out;
}

/** How many issues are anchored (pin on an element) to any of these GlobalIds. A `~n` suffix of an element guid is ignored. */
export function issuesAnchoredTo(topics: readonly Pick<BcfTopic, 'pin'>[], globalIds: ReadonlySet<string>): number {
  let n = 0;
  for (const t of topics) {
    const g = t.pin?.elementGuid?.replace(/~\d+$/, '');
    if (g && globalIds.has(g)) n++;
  }
  return n;
}

export interface MenuInput {
  target: MenuTarget;
  /** The submenu types; null when the field issues are not installed (the issue items are then left out). */
  issueTypes: string[] | null;
  /** Issues anchored to the target's elements. */
  issueCount: number;
  /** Every element of the target is hidden: the item reads Show. */
  allHidden?: boolean;
  /** The viewer is there (Frame, Isolate, Hide); false in a bare host. */
  viewer?: boolean;
  /** Tag of the one element, when it has one. */
  tag?: string;
}

export interface MenuModel {
  heading: string;
  items: MenuItem[];
}

const plural = (n: number, one: string, many = `${one}s`): string => `${n} ${n === 1 ? one : many}`;

export function buildMenu(inp: MenuInput): MenuModel {
  const { target, issueTypes } = inp;
  const one = target.kind === 'element';
  const n = target.ids.length;
  const items: MenuItem[] = [];
  const scope = target.kind === 'group' ? 'group' : 'selection';
  if (issueTypes) {
    if (one) {
      items.push({ label: 'New issue on this element…', act: 'new-form', title: 'Open the quick create form for this element' });
      items.push({ label: 'New issue', act: 'new-type', sub: typeOptions(issueTypes).map(([t, label]) => ({ label, act: `new-type:${t}` })), title: 'Create an issue of a type at once, anchored to this element' });
      items.push({
        label: `Issues on this element (${inp.issueCount})`, act: 'issues-on', disabled: inp.issueCount === 0,
        title: inp.issueCount === 0 ? 'No issue is anchored to this element' : 'Filter the Issues list and the pins to the issues on this element',
      });
    } else {
      items.push({ label: `New issue on each of ${n} elements…`, act: 'new-each', title: 'Bulk create: one issue per element, with a confirm for a large count' });
      items.push({
        label: `Issues in this ${scope} (${inp.issueCount})`, act: 'issues-on', disabled: inp.issueCount === 0,
        title: inp.issueCount === 0 ? `No issue is anchored to an element of this ${scope}` : `Filter the Issues list and the pins to the issues on the elements of this ${scope}`,
      });
    }
  }
  const sep = items.length > 0;
  let first = true;
  const add = (it: MenuItem): void => {
    items.push(first && sep ? { ...it, sepBefore: true } : it);
    first = false;
  };
  add({ label: 'Select', act: 'select' });
  if (inp.viewer !== false) {
    add({ label: 'Frame', act: 'frame' });
    add({ label: 'Isolate', act: 'isolate' });
    add({ label: inp.allHidden ? 'Show' : 'Hide', act: inp.allHidden ? 'show' : 'hide' });
  }
  add({ label: one ? 'Copy GlobalId' : `Copy ${plural(n, 'GlobalId')}`, act: 'copy-gid' });
  if (one && inp.tag) add({ label: 'Copy tag', act: 'copy-tag', title: inp.tag });
  return { heading: target.label, items };
}

/** The tag of an element as the issue templates read it (`Attr.Tag`, else the name). */
export function tagOfElement(model: Pick<SceneModel, 'elements'>, id: ElementId): string | undefined {
  const e = model.elements[id];
  if (!e) return undefined;
  const t = e.props?.['Attr.Tag'];
  return typeof t === 'string' && t ? t : undefined;
}
