import { describe, expect, it } from 'vitest';
import {
  DAY_MS, axisTicks, buildRows, fitScale, followDate, filmGantt, filmWindowDays, ganttActivities, groupKeys, hitTest, panBy, presetScale, rowAt, rowsForCodes,
  rowsRange, scrollToRow, scalePxPerDay, timeAt, visibleWindow, xOf, zoomAt, MAX_PX_PER_DAY, MIN_PX_PER_DAY,
} from '../src/schedule/gantt';
import type { GanttActivity } from '../src/schedule/gantt';
import type { FourDPlan, PlanTask, Schedule, ScheduleTask } from '../src/schedule/types';
import { DEFAULT_STYLE } from '../src/schedule/types';

const D = (s: string): number => Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10));
const act = (code: string, a: string, b: string, o: Partial<GanttActivity> = {}): GanttActivity => ({ code, name: `Work ${code}`, wbsPath: ['A', 'L1'], start: D(a), end: D(b), milestone: false, critical: false, elements: 2, ...o });

describe('rows by WBS', () => {
  const acts = [
    act('A10', '2027-03-01', '2027-03-10'),
    act('A20', '2027-03-05', '2027-03-20', { critical: true }),
    act('B10', '2027-02-01', '2027-02-10', { wbsPath: ['A', 'L0'], elements: 0 }),
    act('C10', '2027-04-01', '2027-04-02', { wbsPath: [], milestone: true }),
  ];
  it('groups by WBS path, earliest group first, activities by start inside', () => {
    const rows = buildRows(acts);
    expect(rows.map((r) => `${r.kind}:${r.depth}:${r.key}`)).toEqual([
      'group:0:wbs:A', 'group:1:wbs:A/L0', 'task:2:task:B10', 'group:1:wbs:A/L1', 'task:2:task:A10', 'task:2:task:A20', 'group:0:wbs:No WBS', 'task:1:task:C10',
    ]);
    expect(rows[0]).toMatchObject({ count: 3, start: D('2027-02-01'), end: D('2027-03-20') });
  });
  it('collapsed groups hide their content', () => {
    const rows = buildRows(acts, { collapsed: new Set(['wbs:A']) });
    expect(rows.map((r) => r.key)).toEqual(['wbs:A', 'wbs:No WBS', 'task:C10']);
    expect(rows[0]!.collapsed).toBe(true);
  });
  it('filters by text over code and name, and by critical / with elements; a filter opens collapsed groups', () => {
    expect(buildRows(acts, { filter: 'a2' }).filter((r) => r.kind === 'task').map((r) => r.act!.code)).toEqual(['A20']);
    expect(buildRows(acts, { filter: 'work b' }).filter((r) => r.kind === 'task').length).toBe(1);
    expect(buildRows(acts, { onlyCritical: true }).filter((r) => r.kind === 'task').map((r) => r.act!.code)).toEqual(['A20']);
    expect(buildRows(acts, { onlyWithElements: true }).filter((r) => r.kind === 'task').map((r) => r.act!.code)).toEqual(['A10', 'A20', 'C10']);
    const forced = buildRows(acts, { filter: 'A20', collapsed: new Set(['wbs:A', 'wbs:A/L1']) });
    expect(forced.map((r) => r.key)).toEqual(['wbs:A', 'wbs:A/L1', 'task:A20']);
  });
  it('lists every group key, and the range of the rows', () => {
    expect(groupKeys(acts).sort()).toEqual(['wbs:A', 'wbs:A/L0', 'wbs:A/L1', 'wbs:No WBS']);
    expect(rowsRange(buildRows(acts))).toEqual([D('2027-02-01'), D('2027-04-02')]);
    expect(rowsRange([])).toBeNull();
  });
  it('finds the rows of some activity codes', () => {
    const rows = buildRows(acts);
    expect(rowsForCodes(rows, new Set(['A20', 'C10', 'nope']))).toEqual([5, 7]);
  });
});

describe('virtual window and scrolling', () => {
  it('draws only the visible rows plus overscan', () => {
    expect(visibleWindow(0, 100, 20, 1000)).toEqual({ first: 0, last: 7 });
    expect(visibleWindow(2000, 100, 20, 1000)).toEqual({ first: 98, last: 107 });
    expect(visibleWindow(99999, 100, 20, 1000).last).toBe(1000);
    expect(visibleWindow(0, 100, 20, 0)).toEqual({ first: 0, last: 0 });
  });
  it('a schedule of 20000 rows draws a few dozen', () => {
    const w = visibleWindow(123456, 400, 24, 20000);
    expect(w.last - w.first).toBeLessThan(25);
  });
  it('scrollToRow returns null when the row is in view and a clamped position when not', () => {
    expect(scrollToRow(5, 0, 200, 20, 100)).toBeNull();
    expect(scrollToRow(50, 0, 200, 20, 100)).toBe(50 * 20 + 20 + 20 - 200);
    expect(scrollToRow(0, 500, 200, 20, 100)).toBe(0);
    expect(scrollToRow(99, 0, 200, 20, 100)).toBe(100 * 20 - 200);
  });
  it('rowAt maps y to a row or -1', () => {
    expect(rowAt(45, 20, 10)).toBe(2);
    expect(rowAt(-1, 20, 10)).toBe(-1);
    expect(rowAt(200, 20, 10)).toBe(-1);
  });
});

describe('time scale', () => {
  const s = fitScale(D('2027-01-01'), D('2027-12-31'), 1000);
  it('fit puts both ends inside the width with a margin', () => {
    expect(xOf(s, D('2027-01-01'))).toBeCloseTo(12, 5);
    expect(xOf(s, D('2027-12-31'))).toBeCloseTo(988, 5);
  });
  it('xOf and timeAt are inverse', () => {
    expect(timeAt(s, xOf(s, D('2027-06-15')))).toBeCloseTo(D('2027-06-15'), 3);
  });
  it('zoom keeps the time under the cursor still, and stays within limits', () => {
    const t = timeAt(s, 400);
    const z = zoomAt(s, 400, 2);
    expect(timeAt(z, 400)).toBeCloseTo(t, 3);
    expect(scalePxPerDay(z)).toBeCloseTo(scalePxPerDay(s) * 2, 6);
    let w = s;
    for (let i = 0; i < 40; i++) w = zoomAt(w, 100, 2);
    expect(scalePxPerDay(w)).toBeCloseTo(MAX_PX_PER_DAY, 9);
    for (let i = 0; i < 60; i++) w = zoomAt(w, 100, 0.5);
    expect(scalePxPerDay(w)).toBeCloseTo(MIN_PX_PER_DAY, 9);
  });
  it('pan moves the content with the pointer', () => {
    const p = panBy(s, 50);
    expect(xOf(p, D('2027-03-01'))).toBeCloseTo(xOf(s, D('2027-03-01')) + 50, 6);
  });
  it('weeks and months presets centre on a date', () => {
    const w = presetScale('weeks', [D('2027-01-01'), D('2027-12-31')], 800, D('2027-05-01'));
    expect(timeAt(w, 400)).toBeCloseTo(D('2027-05-01'), 3);
    expect(scalePxPerDay(w)).toBe(24);
    expect(scalePxPerDay(presetScale('months', [0, DAY_MS], 800, 0))).toBe(4);
    expect(presetScale('fit', [D('2027-01-01'), D('2027-02-01')], 500, 0).ppms).toBeGreaterThan(0);
  });
  it('follow keeps the date in view and leaves the scale alone when it is', () => {
    expect(followDate(s, D('2027-06-01'), 1000)).toBe(s);
    const z = zoomAt(s, 0, 8);
    const f = followDate(z, D('2027-09-01'), 1000);
    expect(xOf(f, D('2027-09-01'))).toBeCloseTo(300, 4);
    expect(f.ppms).toBe(z.ppms);
  });
  it('axis ticks: days when zoomed in, weeks, months, years when zoomed out', () => {
    const days = axisTicks(presetScale('weeks', [0, 1], 800, D('2027-03-15')), 800);
    expect(days.filter((t) => t.label && !t.major).length).toBeGreaterThan(20);
    expect(days.some((t) => t.major && /Mar 2027/.test(t.label ?? ''))).toBe(true);
    const months = axisTicks(presetScale('months', [0, 1], 800, D('2027-03-15')), 800);
    expect(months.some((t) => t.label === 'Mar 2027')).toBe(true);
    expect(months.some((t) => !t.major && !t.label)).toBe(true);
    const far = axisTicks(zoomAt(presetScale('months', [0, 1], 800, D('2027-03-15')), 400, 0.12), 800);
    expect(far.every((t) => t.x > -50 && t.x < 850)).toBe(true);
    expect(far.some((t) => /^(Q\d|\d{4})$/.test(t.label ?? ''))).toBe(true);
  });
});

describe('hit testing', () => {
  const rows = buildRows([act('A10', '2027-03-01', '2027-03-10', { wbsPath: ['A'] }), act('M1', '2027-03-15', '2027-03-15', { milestone: true, wbsPath: ['A'] })]);
  const s = fitScale(D('2027-03-01'), D('2027-03-20'), 800);
  const g = { rowH: 24, barH: 11, barTop: 4 };
  it('a bar maps to its activity, a group row to its summary, the gap to the row', () => {
    const xm = (xOf(s, D('2027-03-01')) + xOf(s, D('2027-03-10'))) / 2;
    expect(hitTest(rows, s, xm, 1 * 24 + 8, g)).toEqual({ index: 1, part: 'bar', code: 'A10' });
    expect(hitTest(rows, s, xm, 8, g)).toEqual({ index: 0, part: 'group' });
    expect(hitTest(rows, s, xOf(s, D('2027-03-18')), 1 * 24 + 8, g)).toEqual({ index: 1, part: 'row', code: 'A10' });
    expect(hitTest(rows, s, xm, 1 * 24 + 22, g)).toEqual({ index: 1, part: 'row', code: 'A10' });
    expect(hitTest(rows, s, xm, 9999, g)).toBeNull();
  });
  it('a milestone is hit on its diamond', () => {
    expect(hitTest(rows, s, xOf(s, D('2027-03-15')) + 2, 2 * 24 + 8, g)).toEqual({ index: 2, part: 'milestone', code: 'M1' });
    expect(hitTest(rows, s, xOf(s, D('2027-03-15')) + 40, 2 * 24 + 8, g)?.part).toBe('row');
  });
  it('a one-day bar stays hittable', () => {
    const r = buildRows([act('X', '2027-03-05', '2027-03-05', { wbsPath: ['A'] })]);
    expect(hitTest(r, s, xOf(s, D('2027-03-05')) + 1, 24 + 8, g)?.part).toBe('bar');
  });
});

const task = (code: string, a: string, b: string, o: Partial<PlanTask> = {}): PlanTask => ({ code, name: `Task ${code}`, start: D(a), end: D(b), critical: false, milestone: false, elements: 1, ...o });
const planOf = (tasks: PlanTask[]): FourDPlan => ({
  schema: 'xray-4d-plan/1', model: { identityKey: 'k', name: 'm' }, schedule: { project: 'P', sourceHash: 'h' }, style: { ...DEFAULT_STYLE },
  window: { from: D('2027-01-01'), to: D('2027-12-31') }, elements: [], tasks, milestones: [], timeMap: [], progress: [],
});

describe('the film panel rows', () => {
  const tasks: PlanTask[] = [];
  for (let i = 0; i < 40; i++) tasks.push(task(`T${String(i).padStart(2, '0')}`, `2027-${String(1 + Math.floor(i / 4)).padStart(2, '0')}-01`, `2027-${String(1 + Math.floor(i / 4)).padStart(2, '0')}-20`, { critical: i % 7 === 0 }));
  const plan = planOf(tasks);
  it('window length is a sixth of the job within 6 and 26 weeks', () => {
    expect(filmWindowDays(plan)).toBeCloseTo(60.8, 0);
    expect(filmWindowDays(planOf([task('a', '2027-01-01', '2027-01-02')]))).toBeLessThanOrEqual(364);
  });
  it('picks the running activities first, then the nearest, in start order, at most the limit', () => {
    const at = D('2027-05-10');
    const f = filmGantt(plan, at, 6);
    expect(f.rows.length).toBe(6);
    const running = plan.tasks.filter((k) => k.start <= at && at < k.end).map((k) => k.code);
    for (const c of running) expect(f.rows.map((r) => r.task.code)).toContain(c);
    for (const r of f.rows) expect(r.state === 'active').toBe(running.includes(r.task.code));
    const starts = f.rows.map((r) => r.task.start);
    expect(starts).toEqual([...starts].sort((a, b) => a - b));
    expect(at).toBeGreaterThan(f.from);
    expect((at - f.from) / (f.to - f.from)).toBeCloseTo(0.35, 6);
    expect(f.hidden).toBeGreaterThan(0);
  });
  it('rows move with the date: later dates pick later activities', () => {
    const a = filmGantt(plan, D('2027-02-10'), 5).rows.map((r) => r.task.code);
    const b = filmGantt(plan, D('2027-09-10'), 5).rows.map((r) => r.task.code);
    expect(a.filter((c) => b.includes(c))).toEqual([]);
  });
  it('nothing near: no rows, and milestones never take a row', () => {
    expect(filmGantt(planOf([task('m', '2027-05-01', '2027-05-01', { milestone: true })]), D('2027-05-01'), 5).rows).toEqual([]);
    expect(filmGantt(plan, D('2027-05-10'), 0).rows).toEqual([]);
  });
  it('critical running activities win when there are more than fit', () => {
    const p = planOf([task('c', '2027-05-01', '2027-06-01', { critical: true }), task('n1', '2027-05-01', '2027-06-01'), task('n2', '2027-05-01', '2027-06-01')]);
    expect(filmGantt(p, D('2027-05-10'), 1).rows.map((r) => r.task.code)).toEqual(['c']);
  });
});

describe('activities from a plan and a schedule', () => {
  const st = (code: string, o: Partial<ScheduleTask>): ScheduleTask => ({
    id: code, code, name: code, wbsId: 'w', wbsPath: ['Site', 'Slab'], calendarId: 'c', type: 'task', status: 'active', dates: {}, codes: {}, udfs: {}, ...o,
  });
  const schedule = {
    project: { id: 'p', shortName: 'P', dataDate: '2027-03-10T08:00' },
    tasks: [
      st('A', { percentComplete: 40, totalFloatHours: 16, dates: { earlyStart: '2027-03-01T08:00', earlyEnd: '2027-03-20T17:00', actualStart: '2027-03-02T08:00' } }),
      st('B', { status: 'complete', dates: { earlyStart: '2027-03-01T08:00', earlyEnd: '2027-03-05T17:00' } }),
    ],
  } as unknown as Schedule;
  const baseline = { project: { id: 'p', shortName: 'P' }, tasks: [st('A', { dates: { earlyStart: '2027-02-20T08:00', earlyEnd: '2027-03-10T17:00' } })] } as unknown as Schedule;
  it('adds WBS, percent, float and actual dates, and the baseline as a second span', () => {
    const plan = planOf([task('A', '2027-02-20', '2027-03-10'), task('B', '2027-03-01', '2027-03-05', { site: true })]);
    const a = ganttActivities(plan, schedule, baseline);
    expect(a[0]).toMatchObject({ code: 'A', wbsPath: ['Site', 'Slab'], percent: 40, floatHours: 16, baseStart: D('2027-02-20') + 8 * 3600000, actualStart: D('2027-03-02') + 8 * 3600000 });
    expect(a[0]!.start).toBe(D('2027-03-01') + 8 * 3600000);
    expect(a[0]!.end).toBe(D('2027-03-20') + 17 * 3600000);
    expect(a[1]).toMatchObject({ code: 'B', percent: 100, site: true });
    expect(a[1]!.baseStart).toBeUndefined();
  });
  it('without a schedule it falls back to the plan tasks', () => {
    const a = ganttActivities(planOf([task('A', '2027-02-20', '2027-03-10', { trade: 'CONC' })]), null);
    expect(a).toEqual([{ code: 'A', name: 'Task A', wbsPath: [], start: D('2027-02-20'), end: D('2027-03-10'), milestone: false, critical: false, elements: 1, trade: 'CONC' }]);
  });
});
