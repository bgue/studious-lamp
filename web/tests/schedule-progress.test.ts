import { describe, expect, it } from 'vitest';
import { applyProgress, mergeRecords, newestPerTarget, parseProgress, readRecord, serializeProgress } from '../src/schedule/progress';
import type { ProgressRecord } from '../src/schedule/progress';
import { buildPlan } from '../src/schedule/plan';
import { buildReport } from '../src/schedule/report';
import type { FourDLinks } from '../src/schedule/types';
import { buildConfig, buildModel, buildSchedule } from './fourd-fixtures';

// data date of the fixture: 2027-01-20T08:00
const rec = (target: string, state: ProgressRecord['state'], date: string, extra: Partial<ProgressRecord> & { kind?: 'activity' | 'element'; at?: string } = {}): ProgressRecord => {
  const { kind, at, ...rest } = extra;
  return { id: `${target}-${state}-${date}-${at ?? '1'}`, target: { kind: kind ?? (target.startsWith('A') ? 'activity' : 'element'), id: target }, state, date, recordedAt: at ?? `${date}T10:00:00Z`, ...rest };
};
const links = (): FourDLinks => ({
  id: 'l', model: { identity_key: 'x' },
  links: [
    { id: '1', activity: 'A310', role: 'build', elements: ['WALLA2', 'WALLB2'], status: 'accepted' },
    { id: '2', activity: 'A410', role: 'build', elements: ['WALLA3', 'WALLB3', 'DOOR3', 'WIN3'], status: 'accepted' },
    { id: '3', activity: 'A400', role: 'build', elements: ['SLAB3'], status: 'proposed' },
  ],
});
const sched = buildSchedule();
const task = (s: typeof sched, code: string) => s.tasks.find((t) => t.code === code)!;

describe('progress records: merge rule', () => {
  it('the newest record per target wins, by date then by time recorded', () => {
    const a = rec('A310', 'started', '2027-01-25');
    const b = rec('A310', 'percent', '2027-01-26', { percent: 40 });
    const c = rec('A310', 'percent', '2027-01-26', { percent: 50, at: '2027-01-26T15:00:00Z' });
    expect(newestPerTarget([a, b, c]).get('activity:A310')).toBe(c);
    expect(newestPerTarget([c, a, b]).get('activity:A310')).toBe(c);
  });
  it('merges lists by id, the later recording winning', () => {
    const a = rec('A310', 'started', '2027-01-25');
    const a2 = { ...a, note: 'later', recordedAt: '2027-01-26T00:00:00Z' };
    const out = mergeRecords([a], [a2], [rec('A410', 'started', '2027-01-26')]);
    expect(out).toHaveLength(2);
    expect(out.find((r) => r.id === a.id)!.note).toBe('later');
  });
  it('turns percent 100 into installed and refuses bad records', () => {
    const r = readRecord({ target: { kind: 'activity', id: 'A310' }, state: 'percent', percent: 100, date: '2027-01-25' });
    expect('record' in r && r.record.state).toBe('installed');
    expect('problem' in readRecord({ target: { kind: 'activity', id: 'A1' }, state: 'percent', date: '2027-01-25' })).toBe(true);
    expect('problem' in readRecord({ target: { kind: 'activity', id: 'A1' }, state: 'started', date: '2027-02-30' })).toBe(true);
    expect('problem' in readRecord({ state: 'started', date: '2027-01-25' })).toBe(true);
  });
});

describe('overlay', () => {
  it('sets actuals and percent from an activity record and never touches the source', () => {
    const before = JSON.stringify(sched);
    const r = applyProgress(sched, links(), [rec('A310', 'started', '2027-01-25'), rec('A310', 'percent', '2027-01-26', { percent: 40 })]);
    expect(JSON.stringify(sched)).toBe(before);
    const t = task(r.schedule, 'A310');
    expect(t.status).toBe('active');
    expect(t.percentComplete).toBe(40);
    expect(t.dates.actualStart).toBe('2027-01-25T08:00');
    expect(t.dates.actualEnd).toBeUndefined();
    expect(r.schedule.project.dataDate).toBe('2027-01-26T17:00');
    expect(r.applied.map((a) => a.code)).toEqual(['A310']);
    expect(r.applied[0]!.source).toBe('activity');
    expect(task(sched, 'A310').status).toBe('notStarted');
    expect(r.schedule.tasks.find((x) => x.code === 'A200')).toBe(sched.tasks.find((x) => x.code === 'A200'));
  });
  it('installed completes the activity with its end date', () => {
    const r = applyProgress(sched, links(), [rec('A310', 'started', '2027-01-25'), rec('A310', 'installed', '2027-01-27')]);
    const t = task(r.schedule, 'A310');
    expect([t.status, t.percentComplete, t.dates.actualStart, t.dates.actualEnd]).toEqual(['complete', 100, '2027-01-25T08:00', '2027-01-27T17:00']);
  });
  it('rolls element records up by element count through accepted links only', () => {
    const r = applyProgress(sched, links(), [rec('WALLA3', 'installed', '2027-01-26'), rec('WALLB3', 'percent', '2027-01-27', { percent: 50 }), rec('SLAB3', 'installed', '2027-01-27')]);
    const t = task(r.schedule, 'A410');
    expect(t.percentComplete).toBe(Math.round((100 + 50) / 4));
    expect(t.status).toBe('active');
    expect(t.dates.actualStart).toBe('2027-01-26T08:00');
    expect(r.applied[0]!.source).toBe('rollup');
    // SLAB3 only has a proposed link: listed
    expect(r.conflicts.map((c) => [c.kind, c.target.id])).toEqual([['unlinked-element', 'SLAB3']]);
    // everything installed completes it
    const all = applyProgress(sched, links(), ['WALLA3', 'WALLB3', 'DOOR3', 'WIN3'].map((g, i) => rec(g, 'installed', `2027-01-2${6 + (i % 2)}`)));
    const d = task(all.schedule, 'A410');
    expect([d.status, d.percentComplete, d.dates.actualEnd]).toEqual(['complete', 100, '2027-01-27T17:00']);
  });
  it('an explicit activity record beats the roll-up', () => {
    const r = applyProgress(sched, links(), [rec('WALLA3', 'installed', '2027-01-26'), rec('A410', 'percent', '2027-01-25', { percent: 10 })]);
    expect(task(r.schedule, 'A410').percentComplete).toBe(10);
    expect(r.applied[0]!.source).toBe('activity');
  });
  it('lists, and does not apply, a field record older than the data date that says more than the schedule', () => {
    const r = applyProgress(sched, links(), [rec('A310', 'installed', '2027-01-15')]);
    expect(r.applied).toEqual([]);
    expect(r.schedule).toBe(sched);
    expect(r.conflicts).toHaveLength(1);
    expect(r.conflicts[0]!.kind).toBe('older-than-schedule');
    expect(r.conflicts[0]!.message).toMatch(/A310/);
  });
  it('does not undo work the schedule has complete, and lists unknown activities', () => {
    const r = applyProgress(sched, links(), [rec('A200', 'percent', '2027-01-25', { percent: 30 }), rec('A999', 'started', '2027-01-25')]);
    expect(r.applied).toEqual([]);
    expect(r.conflicts.map((c) => c.kind).sort()).toEqual(['schedule-complete', 'unknown-activity']);
  });
  it('a record that agrees with the schedule is skipped quietly', () => {
    const r = applyProgress(sched, links(), [rec('A200', 'installed', '2027-01-08')]);
    expect(r.applied).toEqual([]);
    expect(r.conflicts).toEqual([]);
    expect(r.skipped).toBe(1);
  });
});

describe('the plan uses the overlay', () => {
  const model = buildModel();
  const config = buildConfig({ view: 'actual' });
  const l: FourDLinks = { ...links(), links: [{ id: '1', activity: 'A310', role: 'build', elements: ['WALLA2', 'WALLB2'], status: 'accepted' }] };
  it('moves the actual view and marks the activity', () => {
    const plain = buildPlan(sched, l, model, config.style, { config });
    const over = buildPlan(sched, l, model, config.style, { config, progress: [rec('A310', 'started', '2027-01-26'), rec('A310', 'installed', '2027-01-28')] });
    expect(plain.siteProgress).toBeUndefined();
    expect(over.siteProgress).toEqual({ records: 1, activities: 1, conflicts: 0 });
    expect(over.schedule.dataDate).toBe('2027-01-28T17:00');
    const k = over.tasks.find((t) => t.code === 'A310')!;
    expect(k.site).toBe(true);
    expect(plain.tasks.find((t) => t.code === 'A310')!.start).not.toBe(k.start);
    expect(new Date(k.end).toISOString().slice(0, 10)).toBe('2027-01-28');
  });
  it('the link report gets a Site progress section', () => {
    const r = buildReport(sched, l, model, { config, progress: [rec('A310', 'installed', '2027-01-15'), rec('A310', 'started', '2027-01-26', { at: '2027-01-26T09:00:00Z' })] });
    expect(r.siteProgress?.applied.map((a) => a.code)).toEqual(['A310']);
  });
});

describe('the file', () => {
  it('round trips and keeps what is wrong out with a reason', () => {
    const rs = [rec('A310', 'percent', '2027-01-26', { percent: 40, note: 'north bay', label: 'L2 masonry', photoIds: ['p1'] }), rec('WALLA3', 'installed', '2027-01-27')];
    const text = serializeProgress(rs, { model: { name: 'fixture.ifc' }, schedule: { project: 'TOWER' } }, new Date('2027-02-01T00:00:00Z'));
    const back = parseProgress(text);
    expect(back.problems).toEqual([]);
    expect(back.file.records).toEqual(mergeRecords(rs));
    expect(back.file.schedule?.project).toBe('TOWER');
    const bad = parseProgress(JSON.stringify({ schema: 'xray-progress/1', records: [rs[0], { state: 'nope' }] }));
    expect(bad.file.records).toHaveLength(1);
    expect(bad.problems).toHaveLength(1);
    expect(() => parseProgress('{"schema":"other"}')).toThrow(/not a progress file/);
    expect(() => parseProgress('nope')).toThrow(/not a progress file/);
  });
});

describe('script data', () => {
  it('the activities carry site, and the column reads it from the plan task', async () => {
    const { PlanView, activityRows } = await import('../src/anim/script/ext/fourd/data');
    const model = buildModel();
    const config = buildConfig({ view: 'actual' });
    const l: FourDLinks = { id: 'l', model: { identity_key: 'x' }, links: [{ id: '1', activity: 'A310', role: 'build', elements: ['WALLA2', 'WALLB2'], status: 'accepted' }] };
    const plan = buildPlan(sched, l, model, config.style, { config, progress: [rec('A310', 'started', '2027-01-26')] });
    const view = new PlanView('p', plan);
    const rows = activityRows(view, view.defaultDate());
    expect(rows.find((r) => r.code === 'A310')!.site).toBe(true);
    expect(rows.find((r) => r.code === 'A200')!.site).toBe(false);
    expect(view.taskOf('WALLA2', view.defaultDate())!.site).toBe(true);
  });
});
