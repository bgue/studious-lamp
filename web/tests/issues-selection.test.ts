// The multi-selection model: Ctrl, Shift and plain clicks, ranges in list order, select all, a rectangle on the plan, what the selected issues
// share, and "within N m of issue N on the same level" (the same rule as the overhead export's near and sameLevel).
import { describe, expect, it } from 'vitest';
import { addTo, clickSelection, commonFields, nearRefOf, orderOf, pinsInRect, rangeBetween, selectAll, selectNear, selectionLabel } from '../src/issues/issueSelection';
import { subsetTopics } from '../src/issues/issueSubset';
import type { FieldTopic } from '../src/issues/fieldTypes';
import type { SceneModel } from '../src/types';
import { topic } from './field-helpers-a';

const order = ['a', 'b', 'c', 'd', 'e', 'f'];
const none = new Set<string>();

describe('clicks', () => {
  it('a plain click replaces the selection and sets the anchor', () => {
    expect(clickSelection(order, new Set(['a', 'b']), null, 'c', 'replace')).toEqual({ guids: ['c'], anchor: 'c' });
  });
  it('Ctrl-click toggles one row and keeps list order', () => {
    const r1 = clickSelection(order, new Set(['d']), 'd', 'b', 'toggle');
    expect(r1).toEqual({ guids: ['b', 'd'], anchor: 'b' });
    expect(clickSelection(order, new Set(r1.guids), r1.anchor, 'b', 'toggle').guids).toEqual(['d']);
  });
  it('Shift-click selects the range from the anchor, either direction, and keeps the anchor', () => {
    expect(clickSelection(order, none, 'b', 'e', 'range')).toEqual({ guids: ['b', 'c', 'd', 'e'], anchor: 'b' });
    expect(clickSelection(order, none, 'e', 'b', 'range').guids).toEqual(['b', 'c', 'd', 'e']);
    expect(clickSelection(order, none, null, 'c', 'range').guids).toEqual(['c']);
  });
  it('a click on a row that is not in the list changes nothing', () => {
    expect(clickSelection(order, new Set(['a']), 'a', 'zz', 'toggle').guids).toEqual(['a']);
  });
  it('rangeBetween, selectAll, addTo and orderOf', () => {
    expect(rangeBetween(order, 'd', 'b')).toEqual(['b', 'c', 'd']);
    expect(selectAll(order)).toEqual(order);
    expect(addTo(order, new Set(['e']), ['a', 'e', 'c'])).toEqual(['a', 'c', 'e']);
    // an issue the filter hides stays selected, after the visible ones
    expect(orderOf(order, new Set(['hidden', 'c', 'a']))).toEqual(['a', 'c', 'hidden']);
  });
  it('labels', () => {
    expect(selectionLabel(1)).toBe('1 issue selected');
    expect(selectionLabel(3)).toBe('3 issues selected');
    expect(nearRefOf(12)).toBe('#12');
  });
});

describe('a rectangle on the plan', () => {
  const pins = [{ guid: 'a', x: 0, y: 0 }, { guid: 'b', x: 5, y: 5 }, { guid: 'c', x: 10, y: 0 }, { guid: 'd', x: -3, y: 4 }];
  it('takes the pins inside, whichever corner is dragged first, edges included', () => {
    expect(pinsInRect(pins, [0, 0, 10, 5])).toEqual(['a', 'b', 'c']);
    expect(pinsInRect(pins, [10, 5, 0, 0])).toEqual(['a', 'b', 'c']);
    expect(pinsInRect(pins, [20, 20, 30, 30])).toEqual([]);
  });
});

const scene = {
  schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0],
  storeys: [{ id: 0, name: 'Grade', elevation: 0 }, { id: 1, name: 'Deck', elevation: 4 }],
  elements: [], relations: [], byGlobalId: new Map(),
} as unknown as SceneModel;
const mk = (n: number, level: string, x: number, y: number, over: Partial<FieldTopic> = {}): FieldTopic =>
  topic({ pinNumber: n, title: `Issue ${n}`, pin: { position: [x, y, level === 'Deck' ? 4.5 : 0.5] }, ...over },
    { level: { name: level, elevation: level === 'Deck' ? 4 : 0, source: 'import' } });
const topics = [mk(1, 'Grade', 0, 0), mk(2, 'Grade', 6, 0), mk(3, 'Deck', 3, 0), mk(4, 'Grade', 40, 0), mk(5, 'Deck', 8, 0, { topicStatus: 'Closed' })];
const nums = (g: string[]): number[] => g.map((x) => topics.find((t) => t.guid === x)!.pinNumber!).sort((a, b) => a - b);

describe('near an issue', () => {
  it('selects the issues within the radius of issue N in plan, the issue itself included', () => {
    expect(nums(selectNear(topics, scene, { near: '#1', radius: 10 }).guids)).toEqual([1, 2, 3, 5]);
    expect(nums(selectNear(topics, scene, { near: '#1', radius: 4 }).guids)).toEqual([1, 3]);
  });
  it('same level keeps the level of the reference only', () => {
    expect(nums(selectNear(topics, scene, { near: '#1', radius: 10, sameLevel: true }).guids)).toEqual([1, 2]);
    expect(nums(selectNear(topics, scene, { near: '#3', radius: 10, sameLevel: true }).guids)).toEqual([3, 5]);
  });
  it('is the same rule as the export subset (near, radius, sameLevel)', () => {
    const a = selectNear(topics, scene, { near: '#1', radius: 10, sameLevel: true });
    const b = subsetTopics(topics, scene, { near: '#1', radius: 10, sameLevel: true });
    expect(a.guids).toEqual(b.topics.map((t) => t.guid));
    expect(a.text).toBe(b.text);
    expect(a.text).toContain('level Grade');
  });
  it('narrows with a query', () => {
    expect(nums(selectNear(topics, scene, { near: '#1', radius: 10, where: "Status = 'Open'" }).guids)).toEqual([1, 2, 3]);
  });
  it('says what is wrong', () => {
    expect(() => selectNear(topics, scene, { near: '#99', radius: 10 })).toThrow(/near/);
    expect(() => selectNear(topics, scene, { near: '#1', radius: 0 })).toThrow(/radius/);
  });
  it('ids choose issues by number', () => {
    expect(nums(subsetTopics(topics, scene, { ids: ['2', '#4'] }).topics.map((t) => t.guid))).toEqual([2, 4]);
    expect(() => subsetTopics(topics, scene, { ids: [] })).toThrow(/ids/);
  });
});

describe('what the selected issues share', () => {
  const a = topic({ topicType: 'Punch', topicStatus: 'Open', priority: 'High', labels: ['wet', 'urgent'], pin: { position: [0, 0, 0] } }, { level: { name: 'Grade', elevation: 0, source: 'import' } });
  const b = topic({ topicType: 'Punch', topicStatus: 'Closed', priority: 'High', labels: ['wet'] });
  const c = topic({ topicType: 'RFI', topicStatus: 'Open', priority: 'High', labels: ['wet'] });
  it('lists the fields all of them have, and the values that differ', () => {
    const r = commonFields([a, b, c]);
    expect(r.count).toBe(3);
    expect(r.priority).toBe('High');
    expect(r.type).toBeUndefined();
    expect(r.status).toBeUndefined();
    expect(r.mixed.type).toEqual(['Punch', 'RFI']);
    expect(r.mixed.status).toEqual(['Open', 'Closed']);
    expect(r.labels).toEqual(['wet']);
    expect(r.withPin).toBe(1);
  });
  it('one issue shares everything with itself; none shares nothing', () => {
    expect(commonFields([a]).type).toBe('Punch');
    expect(commonFields([]).count).toBe(0);
  });
});
