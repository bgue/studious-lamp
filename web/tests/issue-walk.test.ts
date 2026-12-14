// Issue rounds in animation scripts: the statements (parser, compiler), the order of a round, the time of a walk, the trail, and the
// simulated statuses with their counter and their restore (issues/walkMath.ts, walkSim.ts).
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import { parseScript } from '../src/anim/script/parser';
import { WALK_CAP_SECONDS, WALK_SPEED, SimStatuses, headingOf, isClosed, orderIssues, pushTrail, simColour, trailAlpha, walkTime } from '../src/issues/walkMath';
import type { IssueRef } from '../src/issues/walkMath';
import { WalkSim } from '../src/issues/walkSim';
import type { WalkHost } from '../src/issues/walkSim';
import type { Cue } from '../src/anim/score';
import { demoSource } from './issue-walk-helpers';
import { CUT_HEIGHT, cutExtent, cutPass, fitView, inInner } from '../src/issues/walkCut';
import type { PreparedPlan } from '../src/issues/overheadFootprints';
import { EXAMPLES } from '../src/anim/script/examples';

const { topics, source } = demoSource([0, 0]);
const guidOf = (n: number): string => topics[n - 1]!.guid;
const compile = (text: string, src = source) => compileScript(text, { issues: src });
const kinds = (cues: Cue[]): string[] => cues.map((c) => c.kind);
const errs = (text: string, src = source): string[] => compile(text, src).errors.filter((e) => e.severity === 'error').map((e) => e.message);

describe('parser: the issue statements', () => {
  const stmt = (text: string) => parseScript(text).program.body[0] as unknown as Record<string, unknown>;
  it('repeat for each issue with a filter and an order', () => {
    const r = parseScript(`repeat for each issue in issues where "Type = 'Inspection'" in order of nearest\n  wait 1\nend repeat`);
    expect(r.errors).toEqual([]);
    expect(r.program.body[0]).toMatchObject({ kind: 'forEachIssue', order: 'nearest', where: { parts: [{ k: 'text', v: "Type = 'Inspection'" }] } });
  });
  it('the short forms', () => {
    expect(parseScript('repeat for each issue\n  wait 1\nend repeat').errors).toEqual([]);
    expect(parseScript('repeat for each issue in issues in order of priority\n  wait 1\nend repeat').program.body[0]).toMatchObject({ kind: 'forEachIssue', order: 'priority' });
  });
  it('walk to issue: pace or time', () => {
    expect(stmt('walk to issue it')).toMatchObject({ kind: 'issueWalk' });
    expect(stmt('walk to issue it at 1.4 metres per second')).toMatchObject({ kind: 'issueWalk', speed: { k: 'num', v: 1.4 } });
    expect(stmt('walk to issue 3 over 6 seconds')).toMatchObject({ kind: 'issueWalk', over: { k: 'num', v: 6 } });
    expect(stmt('walk to issue it at 2 m/s')).toMatchObject({ kind: 'issueWalk', speed: { k: 'num', v: 2 } });
  });
  it('fly to issue, examine, set status, complete', () => {
    expect(stmt('fly to issue it over 3 seconds')).toMatchObject({ kind: 'issueFly', over: { k: 'num', v: 3 } });
    expect(stmt('fly to class IfcPump')).toMatchObject({ kind: 'flyTo' });
    expect(stmt('examine issue it for 4 seconds')).toMatchObject({ kind: 'issueExamine', for: { k: 'num', v: 4 } });
    expect(stmt('set status of issue it to "Closed"')).toMatchObject({ kind: 'issueStatus' });
    expect(stmt('complete issue it')).toMatchObject({ kind: 'issueStatus', complete: true });
    expect(stmt('set cinematic.glowStrength to 1')).toMatchObject({ kind: 'set' });
  });
  it('says what is wrong', () => {
    const msg = (t: string): string => parseScript(t).errors[0]!.message;
    expect(msg('walk issue it')).toMatch(/Expected `to`/);
    expect(msg('walk to it')).toMatch(/Expected `issue`/);
    expect(msg('walk to issue it at 1 over 2')).toMatch(/either/);
    expect(msg('walk to issue it at 2 knots')).toMatch(/did not expect/);
    expect(msg('repeat for each issue in order of fastest\nend repeat')).toMatch(/nearest/);
    expect(msg('repeat for each issue where\nend repeat')).toMatch(/Expected the filter after/);
    expect(msg('examine issue it for 2 seconds for 3 seconds')).toMatch(/twice/);
  });
});

describe('compiler: issue rounds', () => {
  it('a round compiles to walk, examine and caption cues, and shows the pins', () => {
    const r = compile(`repeat for each issue in issues where "Type = 'Inspection'" in order of number\n  walk to issue it\n  examine issue it for 2 seconds\nend repeat`);
    expect(r.errors).toEqual([]);
    const cues = r.score!.cues;
    expect(cues[0]).toMatchObject({ kind: 'overlays', issues: true, at: 0 });
    expect(kinds(cues).filter((k) => k === 'issueWalk')).toHaveLength(4);
    expect(kinds(cues).filter((k) => k === 'issueExamine')).toHaveLength(4);
    const walks = cues.filter((c) => c.kind === 'issueWalk') as Array<Extract<Cue, { kind: 'issueWalk' }>>;
    expect(walks.map((w) => w.guid)).toEqual([1, 2, 4, 6].map(guidOf));
    // each walk starts where the one before ended; the first from the camera
    expect(walks[0]!.from).toEqual([0, 0]);
    expect(walks[1]!.from).toEqual(walks[0]!.to);
    // walks and examinations follow one another
    const ex = cues.filter((c) => c.kind === 'issueExamine');
    expect(ex[0]!.at).toBeCloseTo(walks[0]!.dur, 6);
    expect(walks[1]!.at).toBeCloseTo(walks[0]!.dur + 2, 6);
  });

  it('nearest order walks to the nearest pin first, then on from there', () => {
    const r = compile(`repeat for each issue in issues in order of nearest\n  walk to issue it\nend repeat`);
    const walks = r.score!.cues.filter((c) => c.kind === 'issueWalk') as Array<Extract<Cue, { kind: 'issueWalk' }>>;
    // from (0,0): #5 (5,5), #2 (10,0), #3 (20,5), #4 (25,0), #1 (40,0), #6 (60,0); #7 has no pin
    expect(walks.map((w) => w.guid)).toEqual([5, 2, 3, 4, 1, 6].map(guidOf));
  });

  it('priority order, and the issues without a pin are left out', () => {
    const r = compile(`repeat for each issue in issues in order of priority\n  walk to issue it\nend repeat`);
    const walks = r.score!.cues.filter((c) => c.kind === 'issueWalk') as Array<Extract<Cue, { kind: 'issueWalk' }>>;
    expect(walks.map((w) => w.guid)).toEqual([2, 3, 6, 4, 1, 5].map(guidOf));
  });

  it('it reads the facts of the issue in captions and conditions', () => {
    const r = compile(`repeat for each issue in issues where "Type = 'Punch'" in order of number\n  caption "#" & the number of it && the title of it & " (" & the type of it & ", " & the status of it & ")" for 1 seconds\nend repeat`);
    expect(r.errors).toEqual([]);
    const caps = r.score!.cues.filter((c) => c.kind === 'caption') as Array<Extract<Cue, { kind: 'caption' }>>;
    expect(caps.map((c) => c.title)).toEqual(['#3 Issue 3 (Punch, Open)', '#5 Issue 5 (Punch, Closed)']);
    expect(compile(`repeat for each issue\n  caption property "Field.Crew" of it for 1 seconds\nend repeat`).score!.cues.filter((c) => c.kind === 'caption').map((c) => (c as { title: string }).title)).toEqual(['C1', 'C2', 'C3', 'C4', 'C5', 'C6']);
  });

  it('the status of it follows set status and complete earlier in the script', () => {
    const r = compile(`repeat for each issue in issues where "Type = 'Inspection'"\n  if the status of it = "In progress" then\n    complete issue it\n  end if\n  caption the status of it for 1 seconds\nend repeat`);
    expect(r.errors).toEqual([]);
    const st = r.score!.cues.filter((c) => c.kind === 'issueStatus') as Array<Extract<Cue, { kind: 'issueStatus' }>>;
    expect(st.map((c) => [c.guid, c.status])).toEqual([[guidOf(2), 'Closed'], [guidOf(4), 'Closed']]);
    const caps = r.score!.cues.filter((c) => c.kind === 'caption').map((c) => (c as { title: string }).title);
    expect(caps).toEqual(['Open', 'Closed', 'Closed', 'Open']);
  });

  it('walk time: default pace capped, at and over exact', () => {
    const w = (text: string) => compile(text).score!.cues.find((c) => c.kind === 'issueWalk')!;
    // #1 is 40 m from the camera: 28.6 s at 1.4 m/s, capped
    expect(w('walk to issue 1').dur).toBeCloseTo(WALK_CAP_SECONDS, 6);
    // #2 is 10 m: 7.14 s at pace
    expect(w('walk to issue 2').dur).toBeCloseTo(10 / WALK_SPEED, 6);
    expect(w('walk to issue 1 at 2 metres per second').dur).toBeCloseTo(20, 6);
    expect(w('walk to issue 1 over 5 seconds').dur).toBe(5);
  });

  it('walk to the same place takes no time; a walk with no camera starts at the pin', () => {
    const r = compile('walk to issue 2\nwalk to issue 2');
    const walks = r.score!.cues.filter((c) => c.kind === 'issueWalk');
    expect(walks[1]!.dur).toBe(0);
    const none = compile('walk to issue 2', demoSource(null).source);
    expect(none.score!.cues.find((c) => c.kind === 'issueWalk')).toMatchObject({ dur: 0, from: [10, 0], to: [10, 0] });
  });

  it('fly, examine and status cues', () => {
    const r = compile('fly to issue 2 over 3 seconds\nexamine issue 2 for 4 seconds\nset status of issue 2 to "In progress"\ncomplete issue 2');
    expect(r.errors).toEqual([]);
    const c = r.score!.cues;
    expect(c.find((q) => q.kind === 'issueFly')).toMatchObject({ at: 0, dur: 3, guid: guidOf(2) });
    expect(c.find((q) => q.kind === 'issueExamine')).toMatchObject({ at: 3, dur: 4 });
    expect(c.find((q) => q.kind === 'caption')).toMatchObject({ at: 3, dur: 4, title: '#2 Inspection', text: 'Issue 2' });
    expect(c.filter((q) => q.kind === 'issueStatus').map((q) => [q.at, (q as { status: string }).status])).toEqual([[7, 'In progress'], [7, 'Closed']]);
  });

  it('errors: no issues, no such issue, it outside a loop, an issue without a pin', () => {
    expect(errs('walk to issue 1', undefined as never)).toEqual([]); // sanity: the default source
    const bare = compileScript('walk to issue 1', {});
    expect(bare.errors[0]!.message).toMatch(/need the issues of the open model/);
    expect(errs('walk to issue 99')).toEqual(['There is no issue with the pin number 99.']);
    expect(errs('walk to issue it')[0]).toMatch(/`it` is not an issue here/);
    expect(errs('examine issue "nope"')[0]).toMatch(/do not know the issue/);
    expect(errs('repeat for each issue where "Type ="\n  wait 1\nend repeat')[0]).toMatch(/issue filter does not work/);
    expect(errs('repeat for each issue\n  hover it\nend repeat')[0]).toMatch(/`it` is an issue here/);
    expect(errs('walk to issue 1 at 0 metres per second')[0]).toMatch(/outside 0 to 30/);
    const r = compile('walk to issue 7');
    expect(r.errors.map((e) => e.severity)).toEqual(['warning']);
    expect(r.score!.cues.find((c) => c.kind === 'issueWalk')).toBeUndefined();
  });

  it('a script with no issue statement does not show the pins by itself', () => {
    const r = compile('wait 1');
    expect(r.score!.cues.some((c) => c.kind === 'overlays')).toBe(false);
  });

  it('a later hide issues still hides them', () => {
    const r = compile('walk to issue 2\nhide issues');
    const o = r.score!.cues.filter((c) => c.kind === 'overlays');
    expect(o.map((c) => (c as { issues?: boolean }).issues)).toEqual([true, false]);
  });
});

describe('the order of a round', () => {
  const mk = (n: number, x: number | null, y: number | null, priority = ''): IssueRef => ({ guid: `g${n}`, number: n, title: '', type: '', status: '', priority, level: '', elevation: null, x, y, z: 0 });
  it('nearest neighbour from a start; ties by number; without a start from the lowest number', () => {
    const items = [mk(1, 10, 0), mk(2, 0, 0), mk(3, 5, 0), mk(4, null, null)];
    expect(orderIssues(items, 'nearest', [11, 0]).map((i) => i.number)).toEqual([1, 3, 2]);
    expect(orderIssues(items, 'nearest', null).map((i) => i.number)).toEqual([1, 3, 2]);
    expect(orderIssues([mk(1, 0, 0), mk(2, 2, 0), mk(3, -2, 0)], 'nearest', [0, 0]).map((i) => i.number)).toEqual([1, 2, 3]);
    expect(orderIssues([mk(1, 1, 0), mk(2, -1, 0)], 'nearest', [0, 0]).map((i) => i.number)).toEqual([1, 2]);
  });
  it('priority and number', () => {
    const items = [mk(1, 0, 0, 'Low'), mk(2, 0, 0, ''), mk(3, 0, 0, 'Critical'), mk(4, 0, 0, 'High'), mk(5, 0, 0, 'High')];
    expect(orderIssues(items, 'priority', null).map((i) => i.number)).toEqual([3, 4, 5, 1, 2]);
    expect(orderIssues(items.slice().reverse(), 'number', null).map((i) => i.number)).toEqual([1, 2, 3, 4, 5]);
  });
  it('a nearest route is no longer than the number order on a line', () => {
    const items = [mk(1, 50, 0), mk(2, 10, 0), mk(3, 30, 0), mk(4, 20, 0), mk(5, 40, 0)];
    const len = (xs: IssueRef[]): number => xs.reduce((s, q, i) => s + (i ? Math.abs(q.x! - xs[i - 1]!.x!) : Math.abs(q.x!)), 0);
    expect(len(orderIssues(items, 'nearest', [0, 0]))).toBeLessThan(len(orderIssues(items, 'number', null)));
  });
});

describe('walking maths', () => {
  it('walkTime', () => {
    expect(walkTime(14).seconds).toBeCloseTo(10, 6);
    expect(walkTime(100)).toMatchObject({ seconds: WALK_CAP_SECONDS, capped: true });
    expect(walkTime(0.1).seconds).toBe(0.5);
    expect(walkTime(0).seconds).toBe(0);
    expect(walkTime(100, { speed: 2 }).seconds).toBe(50);
    expect(walkTime(100, { seconds: 4 })).toMatchObject({ seconds: 4, speed: 25 });
  });
  it('heading is clockwise from north', () => {
    expect(headingOf([0, 0], [0, 5])).toBe(0);
    expect(headingOf([0, 0], [5, 0])).toBe(90);
    expect(headingOf([0, 0], [0, -5])).toBe(180);
    expect(headingOf([0, 0], [-5, 0])).toBe(270);
    expect(headingOf([1, 1], [1, 1], 33)).toBe(33);
  });
  it('the trail fades with the distance behind', () => {
    const t = [{ x: 0, y: 0, s: 0 }];
    pushTrail(t, { x: 0.01, y: 0, s: 0.01 });
    expect(t).toHaveLength(1);
    pushTrail(t, { x: 10, y: 0, s: 10 });
    expect(t).toHaveLength(2);
    expect(trailAlpha(10, 10)).toBe(1);
    expect(trailAlpha(0, 15)).toBeCloseTo(0.5, 6);
    expect(trailAlpha(0, 60)).toBe(0);
  });
  it('closed and the colours', () => {
    expect(['Closed', 'resolved', 'Done'].every(isClosed)).toBe(true);
    expect(isClosed('Open')).toBe(false);
    expect(simColour('Closed')).toBe('#2e9e5b');
    expect(simColour('In progress')).toBe('#e0a100');
    expect(simColour('Open')).toBe('#4a78d6');
  });
});

describe('simulated statuses', () => {
  const real: Record<string, string> = { a: 'Open', b: 'In progress', c: 'Closed', d: 'Open' };
  it('count, and forget everything at the end', () => {
    const s = new SimStatuses();
    s.begin(['a', 'b', 'c', 'd'], (g) => real[g]!);
    expect(s.text).toBe('Closed 1 / 4');
    s.set('b', 'Closed');
    s.set('a', 'In progress');
    expect(s.text).toBe('Closed 2 / 4');
    expect(s.statusOf('a')).toBe('In progress');
    expect(s.changedGuids().sort()).toEqual(['a', 'b']);
    s.set('c', 'Open');
    expect(s.closed).toBe(1);
    s.end();
    expect(s.active).toBe(false);
    expect(s.changedGuids()).toEqual([]);
    expect(s.statusOf('b')).toBeNull();
    s.set('b', 'Closed'); // ignored when no round runs
    expect(s.changedGuids()).toEqual([]);
    // the real data was never touched
    expect(real).toEqual({ a: 'Open', b: 'In progress', c: 'Closed', d: 'Open' });
  });
  it('a second round starts clean', () => {
    const s = new SimStatuses();
    s.begin(['a'], (g) => real[g]!);
    s.set('a', 'Closed');
    s.begin(['a', 'b'], (g) => real[g]!);
    expect(s.changedGuids()).toEqual([]);
    expect(s.text).toBe('Closed 0 / 2');
  });
});

describe('the round state and its host', () => {
  function fake(): { host: WalkHost; log: string[] } {
    const log: string[] = [];
    const host: WalkHost = {
      begin: () => log.push('begin'), end: () => log.push('end'), statusOf: (g) => (g === 'a' ? 'In progress' : 'Open'),
      changed: (f) => log.push(f ? 'step' : 'changed'), cameraPose: () => null, flyPose: () => null, followPose: () => null, floorY: () => 0, moveCamera: () => undefined, level: () => ({ plan: false, top: null }),
      examine: (g) => log.push(`examine:${g}`),
    };
    return { host, log };
  }
  it('begin, steps, statuses, end: the counter follows and the end puts everything back', () => {
    const sim = new WalkSim();
    const { host, log } = fake();
    sim.host = host;
    sim.begin(['a', 'b', 'c']);
    expect(sim.active).toBe(true);
    expect(sim.statuses.text).toBe('Closed 0 / 3');
    sim.moveWalker(0, 0, 0, 0);
    sim.moveWalker(3, 4, 37, 0);
    expect(sim.walked).toBeCloseTo(5, 6);
    expect(sim.trail).toHaveLength(2);
    sim.setExamine('a');
    sim.setStatus('a', 'Closed');
    sim.setStatus('b', 'Closed');
    expect(sim.statuses.text).toBe('Closed 2 / 3');
    sim.end();
    expect(sim.active).toBe(false);
    expect(sim.walker).toBeNull();
    expect(sim.trail).toEqual([]);
    expect(sim.statuses.changedGuids()).toEqual([]);
    expect(sim.examining).toBeNull();
    expect(log.filter((l) => l === 'begin' || l === 'end')).toEqual(['begin', 'end']);
    expect(log).toContain('examine:a');
    expect(log.at(-3)).toBe('examine:null');
    // a stop twice, or a call after the end, does nothing
    sim.end();
    sim.setStatus('c', 'Closed');
    expect(sim.statuses.changedGuids()).toEqual([]);
  });
  it('without a host the round still counts (the 3D part of a headless run)', () => {
    const sim = new WalkSim();
    sim.begin(['a']);
    sim.setStatus('a', 'Closed');
    expect(sim.statuses.closed).toBe(1);
    sim.end();
    expect(sim.statuses.closed).toBe(0);
  });
});

describe('route order, the clock, log, add and speed', () => {
  const levelled = (): ReturnType<typeof demoSource>['source'] => {
    const base = demoSource([0, 0]).source;
    const list = base.list().map((i) => ({ ...i, level: i.x! > 30 ? 'Upper' : 'Ground', elevation: i.x! > 30 ? 3 : 0 }));
    return { ...base, list: () => list, stairs: () => [{ x: 30, y: 2, name: 'Stair' }] };
  };
  const walks = (r: ReturnType<typeof compile>) => r.score!.cues.filter((c) => c.kind === 'issueWalk') as Array<Extract<Cue, { kind: 'issueWalk' }>>;

  it('in order of route: level by level, by the stair, with a route line', () => {
    const r = compile('repeat for each issue in issues in order of route\n  walk to issue it\nend repeat', levelled());
    expect(r.errors).toEqual([]);
    const w = walks(r);
    const levels = w.map((x) => x.level);
    expect(levels).toEqual(['Ground', 'Ground', 'Ground', 'Ground', 'Upper', 'Upper']);
    expect(w[4]!.via).toEqual([30, 2]);
    expect(w[4]!.levelFrom).toBe('Ground');
    expect(w[0]!.via).toBeUndefined();
    const line = r.score!.cues.find((c) => c.kind === 'log') as Extract<Cue, { kind: 'log' }>;
    expect(line.text).toMatch(/^route: 6 issues on 2 levels \(Ground, Upper\), about \d+ m, [\d.]+ min walking at 1.4 m\/s/);
  });

  it('a walk between levels passes the stair even outside a route loop', () => {
    const r = compile('walk to issue 2\nwalk to issue 1', levelled());
    expect(walks(r)[1]!.via).toEqual([30, 2]);
  });

  it('the simulated clock counts real walking time, examining and waiting; the elapsed time and the walked distance read it', () => {
    const r = compile('walk to issue 2\nexamine issue 2 for 4 seconds\nwait 6 seconds\nlog "t=" & the elapsed time & " d=" & the walked distance\nput the elapsed time into e', demoSource([0, 0]).source);
    expect(r.errors).toEqual([]);
    const lg = r.score!.cues.find((c) => c.kind === 'log') as Extract<Cue, { kind: 'log' }>;
    expect(lg.text).toBe(`t=${Math.round((10 / 1.4 + 10) * 100) / 100} d=10`);
    expect(lg.clock).toBeCloseTo(10 / 1.4 + 10, 6);
  });

  it('add, subtract and text variables', () => {
    const r = compile('put 5 into n\nadd 2 to n\nsubtract 1 from n\nput "Level " & n into name\nlog name');
    expect(r.errors).toEqual([]);
    expect((r.score!.cues.find((c) => c.kind === 'log') as { text: string }).text).toBe('Level 6');
    expect(errs('add 1 to nothing')[0]).toMatch(/do not know the name/);
    expect(errs('put "a" into t\nadd 1 to t')[0]).toMatch(/not a number/);
    expect(errs('add 1 into n')[0]).toMatch(/Expected `to`/);
  });

  it('speed up scales the film, not the simulated clock; a long round fits about 100 seconds by itself', () => {
    const text = 'repeat for each issue in issues\n  walk to issue it at 1 metres per second\n  examine issue it for 3 seconds\nend repeat\nlog "end"';
    const base = compile(`speed up 1 times\n${text}`);
    const fast = compile(`speed up 4 times\n${text}`);
    expect(fast.score!.duration).toBeCloseTo(base.score!.duration / 4, 6);
    const lg = (r: ReturnType<typeof compile>): number => (r.score!.cues.find((c) => c.kind === 'log') as { clock: number }).clock;
    expect(lg(fast)).toBeCloseTo(lg(base), 6);
    expect(base.score!.duration).toBeGreaterThan(120);
    const auto = compile(text);
    expect(auto.score!.duration).toBeCloseTo(100, 6);
    expect(compile('wait 50 seconds').score).toBeNull; // no cues: nothing to scale
    expect(errs('speed up 0 times')[0]).toMatch(/outside 0.1 to 100/);
  });

  it('a short film is left alone', () => {
    expect(compile('walk to issue 2 over 5 seconds').score!.duration).toBe(5);
  });
});

describe('the built-in example Walk the issues (route by level)', () => {
  const ex = EXAMPLES.find((e) => e.id === 'walk-issues-route')!;
  it('compiles on the demo issues: route log, every open issue walked and examined, rule-based status changes, summary log', () => {
    const r = compile(ex.text);
    expect(r.errors.filter((e) => e.severity === 'error')).toEqual([]);
    const cues = r.score!.cues;
    const walks = cues.filter((c) => c.kind === 'issueWalk');
    const open = source.list().filter((t) => t.x !== null && !isClosed(t.status)).length;
    expect(walks).toHaveLength(open);
    expect(cues.filter((c) => c.kind === 'issueExamine')).toHaveLength(open);
    const logs = cues.filter((c) => c.kind === 'log').map((c) => (c as { text: string }).text);
    expect(logs.some((t) => t.startsWith('route:'))).toBe(true);
    expect(logs[logs.length - 1]).toMatch(/^visited \d+ issues, closed \d+, walked [\d.]+ m in [\d.]+ s$/);
  });
});

describe('the cutaway plan of a level', () => {
  // slab ground floor, ground walls, upper slab, attic wall, roof slab (kind 0 slab, 1 wall)
  const prep: PreparedPlan = {
    n: 5,
    rect: Float64Array.from([0, 0, 12, 10, 0, 0, 12, 0.3, 0, 0, 12, 10, 1, 0, 11, 9, 0, 0, 13, 10]),
    z: Float64Array.from([-0.3, 0, 0, 2.7, 2.4, 2.7, 2.7, 5.5, 2.8, 6.3]),
    kind: Uint8Array.from([0, 1, 0, 1, 0]),
    rgb: new Uint8Array(15),
    ctx: new Uint8Array(5),
  };
  it('the ground floor cut keeps its slab and walls; the upper slab, the attic wall and the roof are gone', () => {
    const p = cutPass(prep, 0);
    expect([0, 1, 2, 3, 4].filter(p)).toEqual([0, 1]);
  });
  it('the upper floor cut keeps its slab and the attic wall; the ground walls and the roof are gone', () => {
    const p = cutPass(prep, 2.7);
    expect([0, 1, 2, 3, 4].filter(p)).toEqual([2, 3]);
    expect(CUT_HEIGHT).toBe(1.5);
  });
  it('the extent of a cut and a view that fits it with the walker', () => {
    expect(cutExtent(prep, cutPass(prep, 0), [-5, -5, 20, 20])).toEqual([0, 0, 12, 10]);
    const v = fitView([0, 0, 12, 10], [14, 5], 600, 400);
    expect(v.cx).toBeCloseTo(7, 6);
    expect(v.s * 600).toBeGreaterThanOrEqual(14);
    expect(v.s * 400).toBeGreaterThanOrEqual(10);
  });
  it('the view pans only when the walker leaves the middle 70 percent', () => {
    const v = { cx: 0, cy: 0, s: 1 };
    expect(inInner(200, 0, v, 600, 400, 0.7)).toBe(true);
    expect(inInner(220, 0, v, 600, 400, 0.7)).toBe(false);
    expect(inInner(0, 150, v, 600, 400, 0.7)).toBe(false);
  });
});

describe('cut levels', () => {
  const walkCues = (text: string) => compile(text).score!.cues.filter((c) => c.kind === 'issueWalk') as Array<Extract<Cue, { kind: 'issueWalk' }>>;
  it('is auto by default (no field), and on or off from the statement on', () => {
    expect(walkCues('walk to issue 1')[0]!.cut3d).toBeUndefined();
    expect(walkCues('cut levels off\nwalk to issue 1')[0]!.cut3d).toBe('off');
    expect(walkCues('cut levels on\nwalk to issue 1\ncut levels auto\nwalk to issue 2').map((c) => c.cut3d)).toEqual(['on', undefined]);
  });
  it('reports a word that is not on, off or auto', () => {
    expect(errs('cut levels maybe')[0]).toMatch(/on, off or auto/);
    expect(errs('cut floors')[0]).toMatch(/levels/);
  });
});
