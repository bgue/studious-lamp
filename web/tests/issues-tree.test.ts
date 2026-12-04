import { describe, expect, it } from 'vitest';
import { MAX_GROUP_LEVELS, ancestorsOf, buildIssueTree, eyeState, flattenIssueTree, groupKeys, groupPinRules, groupWhere, legendLabelOf, priorityMark, pruneCollapsed, statusAbbr } from '../src/issues/issueTree';
import type { GroupNode, TreeNode } from '../src/issues/issueTree';
import { GROUP_PRESETS, addLevel, breadcrumb, groupFields, groupingSig, levelLabel, loadCollapsed, loadState, moveLevel, normalizeState, presetFor, removeLevel, reorderLevel, saveCollapsed, saveState, unusedFields, usablePresets } from '../src/issues/issueTreeState';
import { EMPTY_TYPE_AHEAD, leftMove, moveActive, rightMove, typeAhead } from '../src/ui/treeKeys';
import { applyFilter } from '../src/issues/fieldFilter';
import { issueTable } from '../src/issues/issueTable';
import { pinMask } from '../src/issues/pinRules';
import { MemoryStorage } from '../src/selectionSets';
import type { FieldTopic } from '../src/issues/fieldTypes';
import { topic } from './field-helpers-a';

const L1 = { name: 'L1', elevation: 0, source: 'manual' as const };
const L2 = { name: 'L2', elevation: 3, source: 'manual' as const };
const pin = { position: [0, 0, 0] as [number, number, number] };

function sample(): FieldTopic[] {
  return [
    topic({ title: 'B pump', topicType: 'Punch', topicStatus: 'Open', pinNumber: 2, pin: pin as never }, { level: L2, psets: { Field: { Area: 'North', Specialty: 'Electrical' } } }),
    topic({ title: 'A valve', topicType: 'RFI', topicStatus: 'Closed', pinNumber: 1, priority: 'High', pin: pin as never }, { level: L1, psets: { Field: { Area: 'North', Specialty: 'Piping' } } }),
    topic({ title: 'C duct', topicType: 'Punch', topicStatus: 'Open', pinNumber: 3, assignedTo: 'Ann' }, { level: L1, psets: { Field: { Area: 'Pit', Specialty: 'Electrical' } } }),
    topic({ title: 'D rail', topicType: 'Punch', topicStatus: 'In progress', pinNumber: 4, pin: pin as never }),
  ];
}
const group = (n: TreeNode): GroupNode => n as GroupNode;
const labels = (ns: TreeNode[]): string[] => ns.map((n) => (n.kind === 'group' ? `${n.label} (${n.count})` : n.label));

describe('issue tree: grouping', () => {
  it('a shared table with more topics than the ones shown builds the tree of the shown ones only', () => {
    const t = sample();
    const table = issueTable(t, null);
    const roots = buildIssueTree(t.slice(0, 2), { levels: ['level'], table });
    expect(roots.reduce((n, g) => n + group(g).count, 0)).toBe(2);
    expect(labels(roots)).toEqual(['L1 (1)', 'L2 (1)']);
  });
  it('Level > Type: levels by elevation with "No level" last, then types, counts roll up', () => {
    const roots = buildIssueTree(sample(), { levels: ['level', 'type'] });
    expect(labels(roots)).toEqual(['L1 (2)', 'L2 (1)', 'No level (1)']);
    expect(labels(group(roots[0]!).children)).toEqual(['Punch (1)', 'RFI (1)']);
    expect(labels(group(group(roots[0]!).children[0]!).children)).toEqual(['C duct']);
    expect(group(roots[0]!).guids).toHaveLength(2);
  });
  it('a property level, bare or full name, and up to 3 levels', () => {
    const t = sample();
    const a = buildIssueTree(t, { levels: ['Area', 'Specialty'] });
    expect(labels(a)).toEqual(['North (2)', 'Pit (1)', 'None (1)']);
    expect(labels(group(a[0]!).children)).toEqual(['Electrical (1)', 'Piping (1)']);
    const three = buildIssueTree(t, { levels: ['type', 'status', 'level', 'priority'] });
    expect(MAX_GROUP_LEVELS).toBe(3);
    // the 4th level is dropped: issues sit under the 3rd
    expect(group(group(group(three[0]!).children[0]!).children[0]!).children[0]!.kind).toBe('issue');
  });
  it('a level no issue has is skipped', () => {
    const roots = buildIssueTree(sample(), { levels: ['nonesuch', 'type'] });
    expect(labels(roots)).toEqual(['Punch (3)', 'RFI (1)']);
  });
  it('flat mode: no groups, the issues in sort order', () => {
    const roots = buildIssueTree(sample(), { levels: [] });
    expect(roots.every((r) => r.kind === 'issue')).toBe(true);
    expect(labels(roots)).toEqual(['A valve', 'B pump', 'C duct', 'D rail']);
  });
  it('assignee is read from the topic', () => {
    const roots = buildIssueTree(sample(), { levels: ['assignee'] });
    expect(labels(roots)).toEqual(['Ann (1)', 'None (3)']);
  });
});

describe('issue tree: sort', () => {
  it('by pin number (default), title, newest, status; distance wins', () => {
    const t = sample();
    t[0]!.creationDate = '2026-12-03T00:00:00Z';
    const ids = (o: Parameters<typeof buildIssueTree>[1]) => buildIssueTree(t, o).map((n) => (n.kind === 'issue' ? n.label : ''));
    expect(ids({ levels: [] })).toEqual(['A valve', 'B pump', 'C duct', 'D rail']);
    expect(ids({ levels: [], sort: 'title' })).toEqual(['A valve', 'B pump', 'C duct', 'D rail']);
    expect(ids({ levels: [], sort: 'newest' })[0]).toBe('B pump');
    expect(ids({ levels: [], sort: 'status' })[0]).toBe('A valve');
    const d = new Map([[t[3]!.guid, 1], [t[2]!.guid, 5]]);
    expect(ids({ levels: [], distances: d })).toEqual(['D rail', 'C duct', 'A valve', 'B pump']);
  });
  it('unnumbered issues come after numbered ones', () => {
    const a = topic({ title: 'x' });
    const b = topic({ title: 'y', pinNumber: 9 });
    expect(buildIssueTree([a, b], { levels: [] }).map((n) => n.label)).toEqual(['y', 'x']);
  });
});

describe('issue tree: collapse state and rows', () => {
  const topics = sample();
  const roots = buildIssueTree(topics, { levels: ['level', 'type'] });
  it('open by default: groups and issues in order, depth and flags', () => {
    const rows = flattenIssueTree(roots, new Set());
    expect(rows.map((r) => `${r.depth}${r.node.kind === 'group' ? 'g' : 'i'}`).join(' ')).toBe('0g 1g 2i 1g 2i 0g 1g 2i 0g 1g 2i');
    expect(rows[0]).toMatchObject({ expanded: true, hasChildren: true });
    expect(rows[2]).toMatchObject({ expanded: false, hasChildren: false });
  });
  it('a collapsed key hides its subtree, siblings stay', () => {
    const rows = flattenIssueTree(roots, new Set([roots[0]!.key]));
    expect(rows.map((r) => r.node.label)).toEqual(['L1', 'L2', 'Punch', 'B pump', 'No level', 'Punch', 'D rail']);
    expect(rows[0]).toMatchObject({ expanded: false, hasChildren: true });
  });
  it('collapse all / expand all / prune a stale key', () => {
    const all = groupKeys(roots);
    expect(all.size).toBe(3 + 4);
    expect(flattenIssueTree(roots, all).map((r) => r.node.label)).toEqual(['L1', 'L2', 'No level']);
    expect(flattenIssueTree(roots, new Set()).length).toBe(11);
    expect(pruneCollapsed(new Set([roots[0]!.key, 'g/gone=1']), roots)).toEqual(new Set([roots[0]!.key]));
  });
  it('the ancestors of an issue name the groups to open', () => {
    const g = topics[2]!.guid;
    expect(ancestorsOf(roots, g)).toEqual([roots[0]!.key, group(roots[0]!).children[0]!.key]);
    expect(ancestorsOf(roots, 'nope')).toEqual([]);
  });
  it('keys are stable for the same grouping and differ between values', () => {
    const again = buildIssueTree(sample().map((t, i) => ({ ...t, guid: sample()[i]!.guid })), { levels: ['level', 'type'] });
    expect(again.map((n) => n.key)).toEqual(roots.map((n) => n.key));
    expect(new Set(flattenIssueTree(roots, new Set()).map((r) => r.node.key)).size).toBe(11);
  });
});

describe('issue tree: the eye of a group row and the pin rules', () => {
  const t = sample();
  const table = issueTable(t, null);
  const roots = buildIssueTree(t, { levels: ['level', 'type'], table });
  const l1 = group(roots[0]!);
  const pinned = new Set(t.filter((x) => x.pin).map((x) => x.guid));

  it('the query of a group is its path; running it finds exactly the group', () => {
    const sub = group(l1.children[1]!);
    expect(groupWhere(l1)).toBe('level = \'L1\'');
    expect(groupWhere(sub)).toBe('level = \'L1\' AND type = \'RFI\'');
    expect(applyFilter(table, groupWhere(sub)).guids).toEqual(sub.guids);
    expect(groupWhere(group(roots[2]!))).toBe('level IS NULL');
    expect(applyFilter(table, groupWhere(group(roots[2]!))).guids).toEqual(group(roots[2]!).guids);
  });
  it('eye state: shown, some, hidden, none (no pins)', () => {
    expect(eyeState(l1, pinned, pinned)).toBe('shown');
    expect(eyeState(l1, pinned, new Set())).toBe('hidden');
    const all = group(roots[2]!); // D rail has a pin
    expect(eyeState(all, pinned, new Set(all.guids))).toBe('shown');
    expect(eyeState(group(l1.children[0]!), pinned, new Set())).toBe('none'); // C duct has no pin
    const mixed = buildIssueTree(t, { levels: ['type'], table });
    expect(eyeState(group(mixed[0]!), pinned, new Set([t[3]!.guid]))).toBe('some');
  });
  it('hide then show a group: rules, mask and cleanup', () => {
    let rules = groupPinRules([], groupWhere(l1), false);
    expect(rules).toEqual([{ op: 'hide', where: 'level = \'L1\'' }]);
    let mask = pinMask(table, rules)!;
    t.forEach((x, i) => expect(mask[i] === 0).toBe(l1.guids.includes(x.guid)));
    rules = groupPinRules(rules, groupWhere(l1), true);
    expect(rules).toEqual([]); // nothing else hides: no show rule needed
    expect(pinMask(table, rules)).toBeNull();
    // a broader hide stays; showing the inner group needs a show rule after it
    const outer = groupPinRules([], groupWhere(l1), false);
    const inner = group(l1.children[0]!);
    const r2 = groupPinRules(outer, groupWhere(inner), true);
    expect(r2.map((r) => r.op)).toEqual(['hide', 'show']);
    mask = pinMask(table, r2)!;
    const idx = (g: string): number => t.findIndex((x) => x.guid === g);
    expect(mask[idx(inner.guids[0]!)]).toBe(1);
    expect(mask[idx(group(l1.children[1]!).guids[0]!)]).toBe(0);
    // hiding the same group twice does not stack rules
    expect(groupPinRules(groupPinRules([], 'a = 1', false), 'a = 1', false)).toHaveLength(1);
  });
  it('the eye of a group on the colour key is the legend hide', () => {
    const byType = buildIssueTree(t, { levels: ['type', 'level'], table });
    const legend = [{ label: 'Punch', colour: '#000', count: 3, hidden: false }, { label: 'RFI', colour: '#111', count: 1, hidden: false }];
    expect(legendLabelOf(group(byType[0]!), 'type', legend)).toBe('Punch');
    expect(legendLabelOf(group(group(byType[0]!).children[0]!), 'level', legend)).toBeNull(); // a second level: rules
    expect(legendLabelOf(group(byType[0]!), 'status', legend)).toBeNull(); // not the colour key
    expect(legendLabelOf(group(byType[0]!), 'type', [])).toBeNull(); // a value in "Other"
  });
});

describe('issue tree: row bits', () => {
  it('status abbreviations and priority marks', () => {
    expect(['Open', 'In progress', 'Closed', 'Resolved', 'Draft', 'Weird', ''].map(statusAbbr)).toEqual(['O', 'IP', '✓', '✓', 'D', 'We', '']);
    expect(['Critical', 'High', 'Normal', 'Low', undefined].map(priorityMark)).toEqual(['!!', '!', '', '↓', '']);
  });
});

describe('issue tree state', () => {
  it('breadcrumb, presets, labels', () => {
    expect(breadcrumb(['level', 'type'])).toBe('Level › Type');
    expect(breadcrumb([])).toBe('No grouping');
    expect(levelLabel('Field.Specialty')).toBe('Specialty');
    expect(levelLabel('Field.Area', ['Field.Area', 'Other.Area'])).toBe('Field.Area');
    expect(presetFor(['level', 'type'])).toBe('level-type');
    expect(presetFor([])).toBe('none');
    expect(presetFor(['type', 'level'])).toBe('custom');
    expect(GROUP_PRESETS[0]!.levels).toEqual(['level', 'type']);
  });
  it('level edits: move, reorder, add up to 3, remove down to none', () => {
    expect(moveLevel(['a', 'b', 'c'], 0, 1)).toEqual(['b', 'a', 'c']);
    expect(moveLevel(['a', 'b'], 0, -1)).toEqual(['a', 'b']);
    expect(reorderLevel(['a', 'b', 'c'], 0, 2)).toEqual(['b', 'c', 'a']);
    expect(addLevel(['a', 'b'], 'c')).toEqual(['a', 'b', 'c']);
    expect(addLevel(['a', 'b', 'c'], 'd')).toEqual(['a', 'b', 'c']);
    expect(addLevel(['a'], 'a')).toEqual(['a']);
    expect(removeLevel(['a'], 0)).toEqual([]);
    expect(unusedFields(['a', 'b', 'c'], [{ id: 'd', label: 'D' }])).toEqual([]);
  });
  it('fields: core always, location and properties when some issue has them, assignee only when opted in', () => {
    const table = issueTable(sample(), null);
    const ids = (a: boolean) => groupFields(table.columns(), a).map((f) => f.id);
    expect(ids(false).slice(0, 4)).toEqual(['level', 'type', 'status', 'priority']);
    expect(ids(false)).not.toContain('assignee');
    expect(ids(true)).toContain('assignee');
    expect(ids(false)).toEqual(expect.arrayContaining(['Field.Specialty', 'Field.Area']));
    expect(ids(false).indexOf('Field.Specialty')).toBeLessThan(ids(false).indexOf('Field.Area'));
    expect(usablePresets((n) => !!table.accessor(n)).map((p) => p.id)).toContain('area-specialty');
    expect(usablePresets((n) => !!issueTable([topic()], null).accessor(n)).map((p) => p.id)).not.toContain('area-specialty');
  });
  it('stored state: defaults, bad values, flat kept, collapse per grouping', () => {
    expect(normalizeState(null).levels).toEqual(['level', 'type']);
    expect(normalizeState({ levels: [], sort: 'zzz', assignee: 'yes' })).toEqual({ levels: [], sort: 'number', assignee: false });
    expect(normalizeState({ levels: ['a', 'a', 'b', 'c', 'd'] }).levels).toEqual(['a', 'b', 'c']);
    const st = new MemoryStorage();
    expect(loadState(st).levels).toEqual(['level', 'type']);
    saveState(st, { levels: ['status'], sort: 'title', assignee: true });
    expect(loadState(st)).toEqual({ levels: ['status'], sort: 'title', assignee: true });
    expect(loadState(null).levels).toEqual(['level', 'type']);
    saveCollapsed(st, groupingSig(['level', 'type']), new Set(['g/level=1']));
    saveCollapsed(st, groupingSig([]), new Set(['x']));
    expect([...loadCollapsed(st, 'level>type')]).toEqual(['g/level=1']);
    expect([...loadCollapsed(st, 'flat')]).toEqual(['x']);
    expect([...loadCollapsed(st, 'status')]).toEqual([]);
    saveCollapsed(st, 'level>type', new Set());
    expect([...loadCollapsed(st, 'level>type')]).toEqual([]);
    expect([...loadCollapsed(st, 'flat')]).toEqual(['x']);
  });
});

describe('issue tree: keyboard model (shared with the model tree)', () => {
  const roots = buildIssueTree(sample(), { levels: ['level', 'type'] });
  const rows = flattenIssueTree(roots, new Set());
  // rows: L1, Punch, C duct, RFI, A valve, L2, Punch, B pump, No level, Punch, D rail
  it('up, down, home, end, page', () => {
    expect(moveActive(rows, 0, 'ArrowDown', 5)).toBe(1);
    expect(moveActive(rows, 0, 'ArrowUp', 5)).toBe(0);
    expect(moveActive(rows, 3, 'Home', 5)).toBe(0);
    expect(moveActive(rows, 3, 'End', 5)).toBe(rows.length - 1);
    expect(moveActive(rows, 1, 'PageDown', 4)).toBe(5);
  });
  it('left closes an open group, then goes to the parent; right opens, then enters', () => {
    expect(leftMove(rows, 1)).toEqual({ type: 'close', key: rows[1]!.node.key });
    expect(leftMove(rows, 2)).toEqual({ type: 'move', index: 1 });
    expect(leftMove(rows, 0)).toEqual({ type: 'close', key: rows[0]!.node.key });
    const closed = flattenIssueTree(roots, new Set([roots[0]!.key]));
    expect(rightMove(closed, 0)).toEqual({ type: 'open', key: roots[0]!.key });
    expect(rightMove(rows, 0)).toEqual({ type: 'move', index: 1 });
    expect(rightMove(rows, 2)).toEqual({ type: 'none' });
    expect(leftMove(closed, 0)).toEqual({ type: 'none' });
  });
  it('type-ahead matches titles and group names; repeating a letter cycles', () => {
    const r = typeAhead(rows, 0, EMPTY_TYPE_AHEAD, 'b', 1000);
    expect(rows[r.index]!.node.label).toBe('B pump');
    const p = typeAhead(rows, 0, EMPTY_TYPE_AHEAD, 'p', 1000);
    expect(rows[p.index]!.node.label).toBe('Punch');
    const p2 = typeAhead(rows, p.index, p.state, 'p', 1100);
    expect(p2.index).toBe(6);
    expect(rows[typeAhead(rows, 0, EMPTY_TYPE_AHEAD, 'n', 1000).index]!.node.label).toBe('No level');
  });
});
