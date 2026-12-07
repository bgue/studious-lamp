// Piece B, the fourd extension: late, ahead and not started (live, and at a date), the activities, the columns, the plan choice
// (docs/design/script-extensions.md C.6, D.2; catalogue cases 20 and 21).
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { buildDemoPlan } from '../src/anim/fourd/demoPlan';
import { clearPlans, registerPlan } from '../src/anim/fourd/plans';
import { Schedule4dRunner } from '../src/anim/fourd/runner';
import type { LookSink } from '../src/anim/fourd/runner';
import { compileScript } from '../src/anim/script/compiler';
import { DEFAULT_STYLE } from '../src/schedule/types';
import type { ElementTimeline, FourDPlan } from '../src/schedule/types';
import type { ElementRef } from '../src/anim/score';
import { codesOf, compileWithData, errorsOf } from './scriptb-helpers';
import { fzkModel, modelOptions } from './scriptk-helpers';

const scene = fzkModel();
const DAY = 86400000;
const D0 = Date.UTC(2027, 0, 4);

/** A variance-view plan: the first 10 elements are behind from day 10 to day 40, the next 5 ahead from day 5 to 30. */
function variancePlan(): FourDPlan {
  const gids = scene.elements.map((e) => e.globalId).filter(Boolean);
  const elements: ElementTimeline[] = gids.map((g, i) => {
    if (i < 10) return { globalId: g, intervals: [{ from: D0, to: D0 + 10 * DAY, state: 'active', task: 'T1' }, { from: D0 + 10 * DAY, to: D0 + 40 * DAY, state: 'behind', task: 'T1' }, { from: D0 + 40 * DAY, to: D0 + 400 * DAY, state: 'complete', task: 'T1' }] };
    if (i < 15) return { globalId: g, intervals: [{ from: D0, to: D0 + 5 * DAY, state: 'active', task: 'T2' }, { from: D0 + 5 * DAY, to: D0 + 30 * DAY, state: 'ahead', task: 'T2' }, { from: D0 + 30 * DAY, to: D0 + 400 * DAY, state: 'complete', task: 'T2' }] };
    return { globalId: g, intervals: [{ from: D0 + 100 * DAY, to: D0 + 120 * DAY, state: 'active', task: 'T3' }, { from: D0 + 120 * DAY, to: D0 + 400 * DAY, state: 'complete', task: 'T3' }] };
  });
  return {
    schema: 'xray-4d-plan/1', model: { identityKey: 'v', name: 'v' }, schedule: { project: 'V', dataDate: '2027-02-01', sourceHash: 'v' },
    style: { ...DEFAULT_STYLE, view: 'variance' }, window: { from: D0, to: D0 + 400 * DAY }, elements,
    tasks: [
      { code: 'T1', name: 'Frame', start: D0, end: D0 + 10 * DAY, critical: true, milestone: false, elements: 10 },
      { code: 'T2', name: 'Slab', start: D0, end: D0 + 30 * DAY, critical: false, milestone: false, elements: 5 },
      { code: 'T3', name: 'Fit-out', start: D0 + 100 * DAY, end: D0 + 120 * DAY, critical: false, milestone: false, elements: gids.length - 15 },
    ],
    milestones: [], timeMap: [[D0, 0], [D0 + 400 * DAY, 40]], progress: [],
  };
}

beforeEach(() => clearPlans());
afterEach(() => clearPlans());

describe('late, ahead and not started at a date', () => {
  it('count the elements in the state at that date', async () => {
    registerPlan('V', variancePlan());
    const text = 'use fourd plan "V"\ncaption (the count of (late at date "2027-01-20")) & "/" & (the count of (ahead at date "2027-01-10")) & "/" & (the count of (not started at date "2027-01-10")) for 1 seconds';
    const r = await compileWithData(text, scene);
    expect(errorsOf(r)).toEqual([]);
    const n = scene.elements.filter((e) => e.globalId).length;
    expect((r.score!.cues.find((c) => c.kind === 'caption') as unknown as { title: string }).title).toBe(`10/5/${n - 15}`);
  });

  it('a date before and after the window moves nothing', async () => {
    registerPlan('V', variancePlan());
    const r = await compileWithData('use fourd plan "V"\ncaption the count of (late at date "2027-06-01") for 1 seconds', scene);
    expect(errorsOf(r)).toEqual([]);
    expect((r.score!.cues.find((c) => c.kind === 'caption') as unknown as { title: string }).title).toBe('0');
  });

  it('`of plan` names the plan without a `use` line', async () => {
    registerPlan('V', variancePlan());
    registerPlan('W', variancePlan());
    const r = await compileWithData('caption the count of (late at date "2027-01-20" of plan "W") for 1 seconds', scene);
    expect(errorsOf(r)).toEqual([]);
  });

  it('a date that is not one is its own message', async () => {
    registerPlan('V', variancePlan());
    const r = await compileWithData('use fourd plan "V"\nput the count of (late at date "March") into n', scene);
    expect(codesOf(r)).toEqual(['fourd.bad-date']);
  });

  it('several plans and no choice is catalogue case 21; none at all is its own message', async () => {
    registerPlan('Tower A', variancePlan());
    registerPlan('Tower B', variancePlan());
    const r = await compileWithData('put the count of (late at date "2027-01-20") into n\nput the count of (ahead at date "2027-01-20") into m', scene);
    expect(r.errors.map((e) => `${e.code} ${e.line}`)).toEqual(['fourd.which-plan 1']);
    expect(r.errors[0]!.message).toBe('`late at date` needs one plan, and 2 are loaded ("Tower A", "Tower B").');
    expect(r.errors[0]!.hint).toBe('Say which at the top: use fourd plan "Tower A".');
    clearPlans();
    const none = await compileWithData('put the count of (late at date "2027-01-20") into n', scene);
    expect(codesOf(none)).toEqual(['fourd.no-plan']);
  });

  it('`use fourd plan` with an unknown plan says what is loaded', async () => {
    registerPlan('V', variancePlan());
    const r = await compileWithData('use fourd plan "X"\nput the count of (late at date "2027-01-20") into n', scene);
    expect(r.errors.map((e) => e.code)).toEqual(['ext.unavailable']);
    expect(r.errors[0]!.hint).toBe('The loaded plans are "V".');
  });
});

describe('late, ahead and not started while the schedule plays', () => {
  it('are live sets of the cue: they reach the runner as behind, ahead and future', () => {
    registerPlan('V', variancePlan());
    const r = compileScript('schedule "V" over 5 seconds\ntint late red\ntint ahead green\nselect not started', { ...modelOptions(scene), plans: () => variancePlan(), planNames: () => ['V'] });
    expect(r.errors.filter((e) => e.severity === 'error')).toEqual([]);
    const refs = r.score!.cues.filter((c) => c.kind !== 'schedule4d').map((c) => JSON.stringify((c as unknown as { elements: ElementRef }).elements));
    expect(refs).toEqual(['{"schedule":"behind"}', '{"schedule":"ahead"}', '{"schedule":"future"}']);
  });

  it('cannot be counted without a date: the kernel says how', () => {
    const r = compileScript('put the count of late into n', modelOptions(scene));
    expect(r.errors[0]!.message).toContain('`late` is known only while the schedule plays, so it cannot be counted here.');
  });

  it('the runner lists the behind and ahead elements of the plan', () => {
    const plan = variancePlan();
    const calls: number[] = [];
    const sink: LookSink = { setHidden: () => undefined, setAlpha: () => undefined, setTint: () => undefined, setGlow: () => undefined, setFocus: (ids) => calls.push(ids.length), commit: () => undefined, reset: () => undefined };
    const ids = plan.elements.map((_e, i) => i);
    const run = new Schedule4dRunner({ plan, ids, sink, cueDur: 1 });
    run.update(15 / 400); // plan day 15: the first ten are behind, the next five ahead
    expect(run.idsIn('behind')).toHaveLength(10);
    expect(run.idsIn('ahead')).toHaveLength(5);
    expect(run.idsIn('future')).toHaveLength(plan.elements.length - 15);
  });
});

describe('activities and columns', () => {
  it('loops over the activities earliest first, `it` is their elements', async () => {
    registerPlan('V', variancePlan());
    const r = await compileWithData('use fourd plan "V"\nrepeat for each activity in activities\n  caption the code of it & " " & the percent of it & " " & the status of it for 1 seconds\n  select it\nend repeat', scene);
    expect(errorsOf(r)).toEqual([]);
    const caps = r.score!.cues.filter((c) => c.kind === 'caption').map((c) => (c as unknown as { title: string }).title);
    expect(caps).toEqual(['T1 100 complete', 'T2 93.3 in progress', 'T3 0 not started']);
  });

  it('`use fourd date` moves the date the columns and activities are read at', async () => {
    registerPlan('V', variancePlan());
    const r = await compileWithData('use fourd plan "V" date "2027-01-24"\nrepeat for each activity in activities where status = "in progress"\n  caption the code of it & " " & the percent of it for 1 seconds\nend repeat', scene);
    expect(errorsOf(r)).toEqual([]);
    const caps = r.score!.cues.filter((c) => c.kind === 'caption').map((c) => (c as unknown as { title: string }).title);
    expect(caps).toEqual(['T2 66.7']);
  });

  it('the columns are in the query: state, percent, critical', async () => {
    registerPlan('V', variancePlan());
    const r = await compileWithData('use fourd plan "V" date "2027-01-20"\ncaption (the count of (where fourd.state = "behind")) & "," & (the count of (where fourd.critical)) & "," & (the count of (where fourd.percent = 100)) for 1 seconds', scene);
    expect(errorsOf(r)).toEqual([]);
    const caps = (r.score!.cues.find((c) => c.kind === 'caption') as unknown as { title: string }).title;
    expect(caps).toBe('10,10,5');
  });

  it('the demo plan builds columns for a real model and the date defaults to its data date', async () => {
    registerPlan('Demo', buildDemoPlan(scene));
    const r = await compileWithData('use fourd plan "Demo"\ncaption the count of (where fourd.percent > 0) for 1 seconds', scene);
    expect(errorsOf(r)).toEqual([]);
    expect(Number((r.score!.cues.find((c) => c.kind === 'caption') as unknown as { title: string }).title)).toBeGreaterThan(0);
  });

  it('is only a check until it is prepared', () => {
    registerPlan('V', variancePlan());
    const r = compileScript('put the count of (late at date "2027-01-20") into n', modelOptions(scene));
    expect(r.errors.map((e) => `${e.severity} ${e.code}`)).toEqual(['info fourd.pending']);
  });
});
