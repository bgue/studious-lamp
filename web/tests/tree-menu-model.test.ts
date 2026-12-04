// The context menu of the model tree: items per row kind, the counts and the disabled states (ui/treeMenuModel.ts).
import { describe, expect, it } from 'vitest';
import { buildMenu, elementTarget, issuesAnchoredTo, menuIssueTypes, targetOf } from '../src/ui/treeMenuModel';
import type { MenuItem } from '../src/ui/popupMenu';

const el = { label: 'Pump 1', ids: [4], elementId: 4, count: 1 };
const grp = { label: 'Level 1', ids: [1, 2, 3], elementId: null, count: 3 };
const acts = (items: MenuItem[]): string[] => items.map((i) => i.act);
const item = (items: MenuItem[], act: string): MenuItem => items.find((i) => i.act === act)!;

describe('targetOf', () => {
  it('an element row is an element, a row with several elements a group, an empty row nothing', () => {
    expect(targetOf(el, [])).toMatchObject({ kind: 'element', ids: [4], label: 'Pump 1' });
    expect(targetOf(grp, [])).toMatchObject({ kind: 'group', ids: [1, 2, 3], label: 'Level 1 (3)' });
    expect(targetOf({ label: 'x', ids: [], elementId: null, count: 0 }, [])).toBeNull();
    expect(targetOf({ label: 'One', ids: [7], elementId: null, count: 1 }, [])).toMatchObject({ kind: 'element' });
  });
  it('a row inside a selection of several acts on the selection; a row outside it does not', () => {
    expect(targetOf(el, [4, 9, 10])).toMatchObject({ kind: 'selection', ids: [4, 9, 10], label: '3 selected elements' });
    expect(targetOf(grp, [1, 2, 3, 8])).toMatchObject({ kind: 'selection', ids: [1, 2, 3, 8] });
    expect(targetOf(el, [9, 10])).toMatchObject({ kind: 'element', ids: [4] });
    expect(targetOf(el, [4])).toMatchObject({ kind: 'element' });
  });
});

describe('menuIssueTypes', () => {
  it('the four seed types, then the types the project uses, no generic ones or repeats', () => {
    const t = menuIssueTypes([{ topicType: 'Issue' }, { topicType: 'RFI' }, { topicType: 'Snag' }, { topicType: 'snag' }, { topicType: 'Safety' }, { topicType: '' }]);
    expect(t).toEqual(['RFI', 'Punch', 'Inspection', 'Work order', 'Snag', 'Safety']);
  });
  it('lists at most 12 project types', () => {
    const many = Array.from({ length: 30 }, (_, i) => ({ topicType: `Type${i}` }));
    expect(menuIssueTypes(many)).toHaveLength(4 + 12);
  });
});

describe('issuesAnchoredTo', () => {
  const pin = (g?: string) => ({ pin: g ? { position: [0, 0, 0] as [number, number, number], elementGuid: g } : undefined });
  it('counts the issues whose pin is on one of the elements; a ~n suffix is ignored; closed ones count too', () => {
    expect(issuesAnchoredTo([pin('A'), pin('A~2'), pin('B'), pin('C'), pin()], new Set(['A']))).toBe(2);
    expect(issuesAnchoredTo([pin('A'), pin('B'), pin('C')], new Set(['A', 'C']))).toBe(2);
    expect(issuesAnchoredTo([], new Set(['A']))).toBe(0);
  });
});

describe('buildMenu', () => {
  const types = ['RFI', 'Punch', 'Inspection', 'Work order', 'Snag'];
  it('an element: new issue form, the type submenu, issues on it, then the element actions', () => {
    const m = buildMenu({ target: elementTarget(4, 'Pump 1'), issueTypes: types, issueCount: 2, tag: 'P-101' });
    expect(m.heading).toBe('Pump 1');
    expect(acts(m.items)).toEqual(['new-form', 'new-type', 'issues-on', 'select', 'frame', 'isolate', 'hide', 'copy-gid', 'copy-tag']);
    expect(item(m.items, 'new-form').label).toBe('New issue on this element…');
    expect(item(m.items, 'new-type').sub!.map((s) => s.act)).toEqual(types.map((t) => `new-type:${t}`));
    expect(item(m.items, 'issues-on').label).toBe('Issues on this element (2)');
    expect(item(m.items, 'issues-on').disabled).toBe(false);
    expect(item(m.items, 'select').sepBefore).toBe(true);
    expect(m.items.filter((i) => i.sepBefore)).toHaveLength(1);
  });
  it('Issues on this element is disabled at zero; Copy tag only for an element with a tag; Show when all are hidden', () => {
    const m = buildMenu({ target: elementTarget(4, 'Pump 1'), issueTypes: types, issueCount: 0, allHidden: true });
    expect(item(m.items, 'issues-on')).toMatchObject({ label: 'Issues on this element (0)', disabled: true });
    expect(acts(m.items)).not.toContain('copy-tag');
    expect(acts(m.items)).toContain('show');
    expect(acts(m.items)).not.toContain('hide');
  });
  it('a group: new issue on each of N, issues in this group; no per-type submenu, no tag', () => {
    const t = targetOf(grp, [])!;
    const m = buildMenu({ target: t, issueTypes: types, issueCount: 5, tag: 'ignored' });
    expect(acts(m.items)).toEqual(['new-each', 'issues-on', 'select', 'frame', 'isolate', 'hide', 'copy-gid']);
    expect(item(m.items, 'new-each').label).toBe('New issue on each of 3 elements…');
    expect(item(m.items, 'issues-on')).toMatchObject({ label: 'Issues in this group (5)', disabled: false });
    expect(item(m.items, 'copy-gid').label).toBe('Copy 3 GlobalIds');
    expect(buildMenu({ target: t, issueTypes: types, issueCount: 0 }).items.find((i) => i.act === 'issues-on')!.disabled).toBe(true);
  });
  it('a selection says selection, and acts on every selected element', () => {
    const t = targetOf(el, [4, 9, 10])!;
    const m = buildMenu({ target: t, issueTypes: types, issueCount: 1 });
    expect(m.heading).toBe('3 selected elements');
    expect(item(m.items, 'new-each').label).toBe('New issue on each of 3 elements…');
    expect(item(m.items, 'issues-on').label).toBe('Issues in this selection (1)');
  });
  it('without the field issues only the element actions remain, with no leading rule', () => {
    const m = buildMenu({ target: elementTarget(4, 'Pump 1'), issueTypes: null, issueCount: 0 });
    expect(acts(m.items)).toEqual(['select', 'frame', 'isolate', 'hide', 'copy-gid']);
    expect(m.items.some((i) => i.sepBefore)).toBe(false);
  });
});
