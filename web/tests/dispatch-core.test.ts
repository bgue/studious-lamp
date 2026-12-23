// The core of the dispatch planner: the walking rule, the check of a plan against the worked example of the design, the reader of untrusted files and
// the quick built-in plan.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { Evaluator } from '../src/dispatch/evaluate';
import { DispatchError, checkSolution, readProblem, readSolution } from '../src/dispatch/read';
import { runSplit, splitSteps } from '../src/dispatch/split';
import { gridAngle, manhattan } from '../src/dispatch/travel';
import { GOALS } from '../src/dispatch/types';
import type { Problem, Solution } from '../src/dispatch/types';

const D = fileURLToPath(new URL('../../docs/design/dispatch-planner/', import.meta.url));
const problemText = readFileSync(`${D}example-problem.json`, 'utf8');
const solutionText = readFileSync(`${D}example-solution.json`, 'utf8');
const problem = (change?: (p: Problem) => void): Problem => { const p = readProblem(problemText); change?.(p); return p; };
const solution = (change?: (s: Solution) => void): Solution => { const s = readSolution(solutionText); change?.(s); return s; };
const goal = (l: ReadonlyArray<{ goal: string; value: number }>, g: string): number => l.find((x) => x.goal === g)!.value;

describe('walking', () => {
  it('goes along the grid, turned or not', () => {
    expect(manhattan(0, 0, 3, 4)).toBe(7);
    const s = Math.SQRT1_2;
    expect(manhattan(0, 0, 10 * s, 10 * s, 45)).toBeCloseTo(10);
    expect(manhattan(0, 0, 10 * s, 10 * s, 0)).toBeCloseTo(14.142, 2);
  });
  it('finds the angle of the grid from its axes', () => {
    const turn = (deg: number, x: number, y: number): [number, number] => { const r = (deg * Math.PI) / 180; return [x * Math.cos(r) - y * Math.sin(r), x * Math.sin(r) + y * Math.cos(r)]; };
    for (const d of [0, 12.5, -30, 44]) {
      const axes = [0, 5, 10].flatMap((k) => [{ a: turn(d, 0, k), b: turn(d, 30, k) }, { a: turn(d, k, 0), b: turn(d, k, 20) }]);
      expect(gridAngle(axes)).toBeCloseTo(d, 1);
    }
    expect(gridAngle([])).toBe(0);
  });
});

describe('checking a solution', () => {
  it('agrees with the worked example in every goal and time', () => {
    const c = checkSolution(problem(), solution());
    expect(c).toHaveLength(2);
    for (const x of c) { expect(x.broken).toEqual([]); expect(x.differs).toEqual([]); expect(x.ok).toBe(true); }
  });
  it('uses its own numbers when the file says others', () => {
    const c = checkSolution(problem(), solution((s) => { s.plans![0]!.goals.find((g) => g.goal === 'walk_minutes')!.value = 1; }))[0]!;
    expect(c.ok).toBe(true);
    expect(c.differs.join()).toMatch(/walk_minutes: the file says 1, it is /);
    expect(goal(c.goals, 'walk_minutes')).toBeGreaterThan(10);
  });
  it('names each broken rule', () => {
    const rules = (cp: (p: Problem) => void, cs: (s: Solution) => void): string[] => [...new Set(checkSolution(problem(cp), solution(cs))[0]!.broken.map((b) => b.rule))].sort();
    const none = (): void => {};
    expect(rules(none, (s) => { const r = s.plans![0]!.routes; r[1]!.stops.push(r[0]!.stops[0]!); })).toContain('H1');
    expect(rules(none, (s) => { const r = s.plans![0]!.routes; const t = r.find((x) => x.slot !== r[0]!.slot && !x.slot.startsWith(r[0]!.slot.slice(0, 6)))!; t.stops.push(r[0]!.stops.pop()!); })).toContain('H2');
    expect(rules((p) => { p.slots.forEach((x) => { x.to_minute = 5; }); }, none)).toContain('H5');
    expect(rules((p) => { p.slots.forEach((x) => { x.max_jobs = 1; }); }, none)).toContain('H6');
    expect(rules((p) => { p.jobs.forEach((x) => { x.latest = 1; }); }, none)).toContain('H7');
    expect(rules(none, (s) => { for (const r of s.plans![0]!.routes) r.stops.reverse(); })).toContain('H9');
    expect(rules((p) => { p.jobs.forEach((x) => { x.mandatory = true; }); }, (s) => { s.plans![0]!.routes[0]!.stops.pop(); })).toContain('H10');
    expect(rules(none, (s) => { s.plans![0]!.routes[0]!.slot = 'nobody'; })).toContain('unknown');
    expect(rules(none, (s) => { s.plans![0]!.routes[0]!.stops[0]!.job = 'nothing'; })).toContain('unknown');
  });
  it('waits for the jobs of another walk, and refuses two walks that wait for each other', () => {
    const s = solution();
    const [r1, r2] = s.plans![0]!.routes.filter((r) => r.stops.length > 1);
    const first = r1!.stops[r1!.stops.length - 1]!, then = r2!.stops[0]!;
    const wait = (p: Problem): void => { p.jobs.find((j) => j.id === then.job)!.after = [first.job]; p.slots.forEach((x) => { x.to_minute = 2000; }); };
    const p = problem(wait);
    const w = checkSolution(p, s)[0]!;
    expect(w.broken).toEqual([]);
    expect(w.evaluation.routes.get(r2!.slot)!.stops[0]!.start).toBeCloseTo(first.finish, 1);
    const both = problem((q) => { wait(q); q.jobs.find((j) => j.id === r1!.stops[0]!.job)!.after = [r2!.stops[1]!.job]; });
    expect(checkSolution(both, s)[0]!.broken.map((b) => b.rule)).toContain('H7');
  });
  it('refuses a solution for another problem', () => {
    expect(() => checkSolution(problem((p) => { p.id = 'XDP-0000000000000000'; }), solution())).toThrow(/another problem/);
  });
  it('walks a table of distances with no way through', () => {
    const p = problem((q) => { q.travel = { method: 'matrix', walk_speed: 1, matrix: q.locations.map((l) => ({ from_location: l.id, metres: q.locations.map(() => -1) })) }; });
    expect(checkSolution(p, solution())[0]!.broken.some((b) => b.rule === 'no_way')).toBe(true);
    expect(runSplit(p).plans![0]!.routes).toEqual([]);
  });
});

describe('the solver kit', () => {
  // docs/design/dispatch-planner/solver-kit/reference.py is what an outside solver is built against: both have to say the same about good and broken plans
  const want = JSON.parse(readFileSync(fileURLToPath(new URL('./fixtures/dispatch/reference-scores.json', import.meta.url)), 'utf8')) as Record<string, Array<{ routes: Array<[string, string[]]>; goals: number[] | null; broken: string[] }>>;
  it.each(Object.keys(want))('scores as the reference does: %s', (name) => {
    const ev = new Evaluator(readProblem(readFileSync(`${D}solver-kit/bench/${name}.json`, 'utf8')));
    for (const [n, x] of want[name]!.entries()) {
      const e = ev.evaluate(x.routes.map(([slot, jobs]) => ({ slot, jobs })));
      // the reference counts the rules about who may do a job (H2, H3, H4) as one
      const rules = [...new Set(e.broken.map((b) => (b.rule === 'H3' || b.rule === 'H4' ? 'H2' : b.rule)))].sort();
      if (x.goals) expect(rules, `${name} ${n}`).toEqual([...x.broken].sort());
      else expect(rules).toContain('no_way');
      x.goals?.forEach((v, g) => expect(e.goals[GOALS[g]!], `${name} ${n} ${GOALS[g]}`).toBeCloseTo(v, 4));
    }
  });
});

describe('reading untrusted files', () => {
  const edit = (text: string, f: (o: Record<string, never>) => void): string => { const o = JSON.parse(text); f(o); return JSON.stringify(o); };
  it.each([
    ['not JSON', () => readProblem('{'), /not JSON/],
    ['another format', () => readProblem(solutionText), /it says xray-dispatch-solution\/1/],
    ['an unknown field', () => readSolution(edit(solutionText, (o: any) => { o.command = 'rm'; })), /command is not allowed here/],
    ['a missing reference', () => readProblem(edit(problemText, (o: any) => { o.jobs[0].location = 'gone'; })), /not in it: the place of job/],
    ['two of one id', () => readProblem(edit(problemText, (o: any) => { o.jobs[1].id = o.jobs[0].id; })), /two jobs/],
    ['too many plans', () => readSolution(edit(solutionText, (o: any) => { o.plans = Array.from({ length: 51 }, (_, i) => ({ ...o.plans[0], id: `p${i}` })); })), /at most 50/],
    ['deep nesting', () => readSolution('{"format":"xray-dispatch-solution/1","a":' + '['.repeat(60) + ']'.repeat(60) + '}'), /nested too deeply/],
  ])('%s', (_n, f, re) => { expect(f).toThrow(re as RegExp); expect(f).toThrow(DispatchError); });
  it('takes null for absent', () => {
    expect(readProblem(edit(problemText, (o: any) => { o.jobs[0].skills = null; })).jobs[0]!.skills).toBeUndefined();
  });
});

describe('the quick plan', () => {
  // walking of the outside solver of the design for the three orders, minutes
  it.each([['first', 21], ['bands', 25], ['free', 19]] as const)('is allowed and close to the outside solver: %s', (order, walk) => {
    const p = problem((q) => { q.rules.priority_order = order; });
    const s = runSplit(p, { effort: 150_000 });
    const [c] = checkSolution(p, s);
    expect(c!.broken).toEqual([]);
    expect(c!.differs).toEqual([]);
    expect(c!.left).toEqual([]);
    console.log(order, c!.goals, s.plans!.length);
    expect(c!.evaluation.goals.walk_minutes).toBeLessThan(walk * 1.12);
  });
  it('gives the same plan for the same problem', () => {
    const o = { effort: 30_000, made: '2027-01-01T00:00:00Z' };
    expect(runSplit(problem(), o)).toEqual(runSplit(problem(), o));
  });
  it('reads back through its own reader', () => { expect(readSolution(JSON.stringify(runSplit(problem(), { effort: 5000 }))).outcome).toBe('solved'); });
  it('leaves the least valuable work out when the time is short, and says why', () => {
    const p = problem((q) => { q.slots.forEach((x) => { x.to_minute = x.from_minute + 45; }); });
    const s = runSplit(p, { effort: 100_000 });
    const [c] = checkSolution(p, s);
    expect(c!.ok).toBe(true);
    expect(c!.left.length).toBeGreaterThan(0);
    expect(s.plans![0]!.unassigned!.every((u) => u.reason === 'no_time')).toBe(true);
  });
  it('offers several plans none of which beats another', () => {
    const p = problem((q) => { q.goals = { approach: 'pareto', max_plans: 5, seed: 1, terms: [{ goal: 'unserved_value', tier: 1 }, { goal: 'walk_minutes' }, { goal: 'imbalance_minutes' }] }; });
    const c = checkSolution(p, runSplit(p, { effort: 100_000 }));
    console.log(c.map((x) => [x.plan.label, x.goals.map((g) => g.value)]));
    expect(c.length).toBeGreaterThan(1);
    for (const x of c) { expect(x.ok).toBe(true); expect(goal(x.goals, 'unserved_value')).toBe(0); }
    for (let i = 1; i < c.length; i++) { expect(goal(c[i]!.goals, 'walk_minutes')).toBeGreaterThan(goal(c[i - 1]!.goals, 'walk_minutes')); expect(goal(c[i]!.goals, 'imbalance_minutes')).toBeLessThan(goal(c[i - 1]!.goals, 'imbalance_minutes')); }
  });
  it('keeps to skills, windows, a fixed walk, a limit of jobs and one zone', () => {
    const p = problem((q) => {
      const same = q.slots.filter((x) => x.balance_group === q.slots.find((y) => y.balance_group)!.balance_group);
      const mine = q.jobs.filter((j) => same[0]!.teams.includes(j.team));
      mine[0]!.fixed_slot = same[1]!.id;
      mine[1]!.skills = ['height']; same[0]!.skills = ['height'];
      mine[2]!.latest = 60;
      mine[3]!.earliest = 90;
      same[0]!.max_jobs = 4;
    });
    const c = checkSolution(p, runSplit(p, { effort: 60_000 }))[0]!;
    expect(c.broken).toEqual([]);
    const z = problem((q) => { q.rules.one_zone_per_slot = true; });
    expect(checkSolution(z, runSplit(z, { effort: 60_000 }))[0]!.broken).toEqual([]);
  });
  it('says so when a job has to be done and cannot', () => {
    expect(runSplit(problem((q) => { q.jobs[0]!.mandatory = true; q.jobs[0]!.latest = 0; }), { effort: 5000 }).outcome).toBe('infeasible');
  });
  it('refuses what it does not know instead of half solving it', () => {
    const s = runSplit(problem((q) => { q.jobs[1]!.after = [q.jobs[0]!.id]; }));
    expect(s.outcome).toBe('failed');
    expect(s.message).toMatch(/after/);
  });
  it('can be stopped between steps', () => {
    const g = splitSteps(problem(), { effort: 50_000 });
    expect(g.next().done).toBe(false);
    expect(g.return(undefined as never).done).toBe(true);
  });
  it('has the evaluator and the solver agree on imbalance with an empty walk', () => {
    const ev = new Evaluator(problem());
    expect(ev.evaluate([]).goals.imbalance_minutes).toBe(0);
  });
});
