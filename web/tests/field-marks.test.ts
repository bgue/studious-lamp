// The pure parts of the field marks, the Next bar and Send (src/field/marks.ts, nav.ts, send.ts) and the office merge of a return (src/bcf/fieldReturn.ts).
import { describe, expect, it } from 'vitest';
import { BOTH_LABEL, mergeFieldReturn, stableGuid } from '../src/bcf/fieldReturn';
import type { BcfTopic } from '../src/bcf/model';
import { addEvent, counts, doneText, emptyStore, fitSize, markOf, newGuid, noteOf, offerSend, parseStore, sendSummary, unsentText } from '../src/field/marks';
import type { Ev } from '../src/field/marks';
import { compareLevel, navOrder, navStep, navText } from '../src/field/nav';
import { returnName, topicsOf } from '../src/field/send';

const G = (n: number): string => `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`;
const ev = (n: number, g: number, k: Ev['k'], v: string): Ev => ({ id: G(100 + n), g: G(g), k, v, t: `2026-12-10T0${n % 10}:00:00.000Z` });

describe('marks log', () => {
  it('the status is the last mark; a repeated mark and a repeated note add nothing', () => {
    let s = emptyStore();
    s = addEvent(s, ev(1, 1, 'mark', 'done'));
    s = addEvent(s, ev(2, 1, 'mark', 'done'));
    s = addEvent(s, ev(3, 1, 'mark', 'cannot'));
    s = addEvent(s, ev(4, 1, 'note', 'wet'));
    s = addEvent(s, ev(5, 1, 'note', 'wet'));
    s = addEvent(s, ev(6, 2, 'note', ''));
    expect(s.ev).toHaveLength(3);
    expect(markOf(s.ev, G(1))).toBe('cannot');
    expect(noteOf(s.ev, G(1))).toBe('wet');
    expect(markOf(s.ev, G(2))).toBeNull();
  });
  it('counts, wording and the offer to send after every fifth change', () => {
    let s = emptyStore();
    s = addEvent(s, ev(1, 1, 'mark', 'done'));
    s = addEvent(s, ev(2, 2, 'mark', 'question'));
    s = addEvent(s, ev(3, 2, 'note', 'which door?'));
    s = addEvent(s, ev(4, 2, 'photo', ''));
    const c = counts(s);
    expect(c).toMatchObject({ marked: 2, done: 1, notes: 1, photos: 1, topics: 2, unsent: 4 });
    expect(sendSummary(c)).toBe('2 marks, 1 note, 1 photo in 2 issues');
    expect(doneText(1, 20)).toBe('1 of 20 done');
    expect(unsentText(5)).toBe('5 changes not sent');
    expect(unsentText(1)).toBe('1 change not sent');
    expect(unsentText(0)).toBe('');
    expect([4, 5, 9, 10].map(offerSend)).toEqual([false, true, false, true]);
    expect(counts({ ...s, sent: 4 }).unsent).toBe(0);
  });
  it('a stored value that is not well formed gives an empty store, and bad events are dropped', () => {
    expect(parseStore('{{')).toEqual(emptyStore());
    expect(parseStore(null)).toEqual(emptyStore());
    const s = parseStore(JSON.stringify({ v: 1, sent: 9, name: ' ', ev: [ev(1, 1, 'mark', 'done'), { id: 'x', g: 'y', k: 'mark', v: 'done', t: '' }, ev(2, 1, 'mark', 'nonsense')] }));
    expect(s.ev).toHaveLength(1);
    expect(s.sent).toBe(1);
    expect(s.name).toBeUndefined();
  });
  it('newGuid is a v4 GUID; fitSize never enlarges', () => {
    expect(newGuid()).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
    expect(fitSize(4000, 3000)).toEqual({ w: 1600, h: 1200 });
    expect(fitSize(800, 600)).toEqual({ w: 800, h: 600 });
  });
});

describe('Next bar', () => {
  const pins = [{ n: 1, lv: 'Level 2', open: true, d: null }, { n: 2, lv: 'Level 10', open: true, d: null }, { n: 3, lv: 'Level 2', open: false, d: null }, { n: 4, lv: '', open: true, d: null }];
  it('without a fix: level, then number, all issues', () => {
    expect(navOrder(pins)).toEqual([1, 3, 2, 4]);
    expect(compareLevel('Level 2', 'Level 10')).toBeLessThan(0);
  });
  it('with a fix: open issues nearest first, then the closed ones', () => {
    const d = [500, 20, 10, 70];
    expect(navOrder(pins.map((p, i) => ({ ...p, d: d[i]! })))).toEqual([2, 4, 1, 3]);
  });
  it('steps wrap, and from nothing go to the first or the last', () => {
    expect(navStep([5, 6, 7], null, 1)).toBe(5);
    expect(navStep([5, 6, 7], null, -1)).toBe(7);
    expect(navStep([5, 6, 7], 7, 1)).toBe(5);
    expect(navStep([5, 6, 7], 5, -1)).toBe(7);
    expect(navStep([], 1, 1)).toBeNull();
  });
  it('never a dead end: with nobody near it says the nearest and how far, 8,000 km included', () => {
    const t = navText({ sel: null, title: () => 'x', order: [3, 1], info: (n) => (n === 3 ? { d: 8000000, b: 40 } : null), fix: true });
    expect(t).toEqual({ main: 'Nearest: #3', sub: '8000 km' });
    expect(navText({ sel: 3, title: () => 'Crack', order: [3, 1], info: () => ({ d: 18, b: 45 }), fix: true })).toEqual({ main: '#3 Crack', sub: '18 m NE' });
    expect(navText({ sel: 3, title: () => 'Crack', order: [1, 3], info: () => null, fix: false })).toEqual({ main: '#3 Crack', sub: '2 of 2' });
    expect(navText({ sel: null, title: () => '', order: [], info: () => null, fix: false }).main).toBe('No issues to show');
  });
});

describe('Send', () => {
  it('topics: only the touched issues, the new status, one comment per mark or note, no name unless set', () => {
    let s = emptyStore();
    s = addEvent(s, ev(1, 1, 'mark', 'done'));
    s = addEvent(s, ev(2, 1, 'note', 'patched'));
    s = addEvent(s, ev(3, 2, 'note', 'check'));
    const page = { id: 'p', exported: '2026-12-10T08:00:00Z', title: 'L2 walk', pins: [{ g: G(1), t: 'A', s: 'Open' }, { g: G(2), t: 'B', s: 'Resolved' }, { g: G(3), t: 'C', s: 'Open' }] };
    const t = topicsOf(s, page, () => null);
    expect(t.map((x) => [x.guid, x.status])).toEqual([[G(1), 'Done'], [G(2), 'Resolved']]);
    expect(t[0]!.comments.map((c) => [c.text, c.author])).toEqual([['Field mark: Done', 'Field'], ['patched', 'Field']]);
    expect(topicsOf({ ...s, name: 'Sam' }, page, () => null)[0]!.comments[0]!.author).toBe('Sam');
    expect(returnName('L2 walk', new Date('2026-12-10T10:00:00Z'))).toBe('L2-walk-field-2026-12-10.bcfzip');
  });
});

describe('office merge of a field return', () => {
  const topic = (g: number, status: string, extra: Partial<BcfTopic> = {}): BcfTopic => ({ guid: G(g), topicType: 'Punch', topicStatus: status, title: `T${g}`, labels: [], referenceLinks: [], creationDate: '2026-12-01T00:00:00Z', creationAuthor: 'Office', headerFiles: [], documentReferences: [], relatedTopics: [], comments: [], viewpoints: [], ...extra });
  const field = (g: number, status: string): BcfTopic => topic(g, status, { creationAuthor: 'Field', comments: [{ guid: G(500 + g), date: '2026-12-10T09:00:00Z', author: 'Field', text: 'Field mark' }] });
  const meta = { exported: '2026-12-10T08:00:00Z', sent: '2026-12-10T10:00:00Z' };
  const now = (): string => '2026-12-11T00:00:00.000Z';

  it('updates status and comments once; a second import changes nothing', () => {
    const office = [topic(1, 'Open'), topic(2, 'Open')];
    const r1 = mergeFieldReturn(office, [field(1, 'Done')], meta, now);
    expect(r1).toMatchObject({ updated: 1, added: 0, comments: 1, both: 0 });
    expect(office[0]!.topicStatus).toBe('Done');
    const r2 = mergeFieldReturn(office, [field(1, 'Done')], meta, now);
    expect(r2).toMatchObject({ updated: 0, comments: 0, photos: 0 });
    expect(office[0]!.comments).toHaveLength(1);
    // a later return with another status is the field's again, not a conflict with the first import
    expect(mergeFieldReturn(office, [{ ...field(1, 'Open'), comments: [] }], meta, now).updated).toBe(1);
    expect(office[0]!.topicStatus).toBe('Open');
  });
  it('an office change after the export time wins, is flagged once, and says both values', () => {
    const office = [topic(1, 'Resolved', { modifiedDate: '2026-12-10T12:00:00Z', modifiedAuthor: 'Office' })];
    const r = mergeFieldReturn(office, [field(1, 'Cannot reach')], meta, now);
    expect(r.both).toBe(1);
    expect(office[0]!.topicStatus).toBe('Resolved');
    expect(office[0]!.labels).toContain(BOTH_LABEL);
    expect(office[0]!.comments.some((c) => /Resolved/.test(c.text) && /Cannot reach/.test(c.text))).toBe(true);
    const again = mergeFieldReturn(office, [field(1, 'Cannot reach')], meta, now);
    expect(again).toMatchObject({ updated: 0, both: 0 });
    expect(office[0]!.comments).toHaveLength(2);
  });
  it('an office change before the export does not count; an unknown issue is added', () => {
    const office = [topic(1, 'Open', { modifiedDate: '2026-12-09T12:00:00Z', modifiedAuthor: 'Office' })];
    const r = mergeFieldReturn(office, [field(1, 'Done'), field(2, 'Question')], meta, now);
    expect(office[0]!.topicStatus).toBe('Done');
    expect(r).toMatchObject({ updated: 1, added: 1, both: 0 });
    expect(office).toHaveLength(2);
  });
  it('stableGuid is a GUID and the same every time', () => {
    expect(stableGuid('a')).toBe(stableGuid('a'));
    expect(stableGuid('a')).not.toBe(stableGuid('b'));
    expect(stableGuid('a')).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-8[0-9a-f]{3}-[0-9a-f]{12}$/);
  });
});
