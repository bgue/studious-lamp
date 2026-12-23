// The word people see for an issue type (src/issues/typeWords.ts): labels, pick lists, filters with either word, phrases and pages.
import { afterEach, describe, expect, it } from 'vitest';
import { configRegistry } from '../src/config/sections';
import { applyFilter, groupIssues } from '../src/issues/fieldFilter';
import type { FieldTopic } from '../src/issues/fieldTypes';
import { issueTable } from '../src/issues/issueTable';
import { proformaTable } from '../src/issues/overheadRoute';
import { parseRelationPhrase } from '../src/issues/relationPhrase';
import { pickerLists } from '../src/issues/sampleLists';
import { onTypeWords, optionOf, resetTypeWords, setSiteTypeWords, setTypeWords, typeLabel, typeOptions, typeText, typeWords, typeWordsProblem } from '../src/issues/typeWords';
import { useStoredStorage } from '../src/settings/stored';

const topic = (guid: string, type: string): FieldTopic => ({ guid, topicType: type, topicStatus: 'Open', title: guid, labels: [], referenceLinks: [], creationDate: '', creationAuthor: '', comments: [], viewpoints: [] }) as unknown as FieldTopic;
const T = [topic('a', 'Work order'), topic('b', 'Punch'), topic('c', 'Issue'), topic('d', 'Task')];
const hits = (q: string): string => applyFilter(issueTable(T), q).guids.join('');

afterEach(() => { resetTypeWords(); useStoredStorage(undefined); });

describe('the word for an issue type', () => {
  it('changes nothing until it is set', () => {
    expect(typeLabel('Work order')).toBe('Work order');
    expect(hits("type = 'Work order'")).toBe('a');
    expect(typeText('a work-order list')).toBe('a work-order list');
  });
  it('renames in groups and lists; a filter takes either word', () => {
    setTypeWords({ 'Work order': 'Task' });
    expect(typeLabel('work order')).toBe('Task');
    expect(groupIssues(T, 'type').map((g) => `${g.label}:${g.guids.join('')}`)).toEqual(['Issue:c', 'Punch:b', 'Task:ad']);
    expect(hits("type = 'Work order'")).toBe('a');
    expect(hits("type = 'task'")).toBe('ad');
    expect(hits("TopicType != 'Task'")).toBe('bc');
    expect(hits("type IN ('Task', 'Punch')")).toBe('abd');
    expect(hits("NOT type LIKE '%order%'")).toBe('bcd');
    expect(hits("type LIKE 'ta%'")).toBe('ad');
    expect(typeOptions(['Issue', 'Work order', 'Task'])).toEqual([['Issue', 'Issue'], ['Work order', 'Task']]);
    expect(optionOf(['Work order', 'Task'], 'Task')).toBe('Work order');
  });
  it('an empty word shows plain Issue, and an old filter still means only the renamed type', () => {
    setTypeWords({ 'Work order': '' });
    expect(typeLabel('Work order')).toBe('Issue');
    expect(hits("type = 'Work order'")).toBe('a');
    expect(hits("type = 'Issue'")).toBe('ac');
    expect(typeOptions(['Issue', 'Punch', 'Work order']).map(([, l]) => l)).toEqual(['Issue', 'Punch']);
  });
  it('reads the new word in a search phrase and in the pro forma minutes, and says it in the sample lists', () => {
    setTypeWords({ 'Work order': 'Task' });
    const p = parseRelationPhrase('tasks same level as ABC-123')!;
    expect(p.spec.types).toEqual(['Work order']);
    expect(p.title).toBe('Tasks on the same level as ABC-123');
    expect(proformaTable('Task:30')['Work order']).toBe(30);
    const text = JSON.stringify(pickerLists('fzk-haus')) + JSON.stringify(pickerLists('process-plant'));
    expect(text).not.toMatch(/work.order/i);
    expect(text).toContain('RFI, inspection and task list');
  });
  it('keeps the choice in the browser; the site file applies until then; listeners hear of a change', () => {
    const m = new Map<string, string>();
    useStoredStorage({ getItem: (k) => m.get(k) ?? null, setItem: (k, v) => { m.set(k, v); }, removeItem: (k) => { m.delete(k); } });
    let n = 0;
    const off = onTypeWords(() => n++);
    setSiteTypeWords({ 'Work order': 'Job' });
    expect(typeLabel('Work order')).toBe('Job');
    setTypeWords({ 'Work order': 'Task' });
    resetTypeWords();
    expect(typeLabel('Work order')).toBe('Task');
    setTypeWords(null);
    setSiteTypeWords({ 'Work order': 5 });
    expect(typeWords()).toEqual({});
    off();
    expect(n).toBeGreaterThan(3);
  });
  it('is the issues section of a configuration, and refuses a bad map', () => {
    const s = configRegistry.get('issues')!;
    s.apply!({ typeWords: { 'Work order': 'Task' } });
    expect(s.collect!()).toEqual({ typeWords: { 'Work order': 'Task' } });
    expect(s.validate({ typeWords: { a: 1 } }, 'issues')).toHaveLength(1);
    for (const bad of [null, [], 'x', { a: 'x'.repeat(41) }, { a: '<b>' }, { '': 'x' }]) expect(typeWordsProblem(bad)).toBeTruthy();
    expect(() => setTypeWords({ a: '<b>' })).toThrow(/typeWords/);
  });
});
