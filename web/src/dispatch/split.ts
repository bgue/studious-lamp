// The quick plan: a small built-in solver, so the planner is of use without an outside one, and an outside one has something to beat. It puts each job
// where it costs least, most valuable first, then improves: moves, swaps, turned pieces of a walk, and small parts taken out and put back. The same
// problem and seed give the same plan. It is NOT optimal and never says so. Pure; tested in tests/dispatch-core.test.ts.
//
// It knows every rule and goal of the format except `after` (one walk waiting for another): such a problem is refused, not solved half.

import { Evaluator, goalList, imbalance, orderKey } from './evaluate';
import { GOALS, SOLUTION_FORMAT } from './types';
import type { Goal, GoalValues, Job, Plan, Problem, Slot, Solution, UnassignedReason } from './types';

export const SPLIT_NAME = 'xray-quick-split';
export const SPLIT_VERSION = '1';

/** What the goals of one slot add up from. */
interface Load { jobs: Job[]; walk: number; busy: number; length: number; late: number; delay: number; zones: number }
type Plans = Load[];
/** Tiers of weighted goals, compared one after the other. */
type Weights = Array<Partial<Record<Goal, number>>>;

const EPS = 1e-7;
/** Walking always counts a little, so that of two equal plans the shorter one is taken. */
const TIE = 1e-4;

function random(seed: number): () => number {
  let a = (seed >>> 0) || 1;
  return () => { a = (a + 0x6d2b79f5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}

class Split {
  readonly ev: Evaluator;
  readonly slots: Slot[];
  private readonly may: Map<string, number[]>;
  private readonly timed: boolean;
  private readonly total: number;
  /** Walks tried: the measure of effort, so the same problem always gets the same amount. */
  tried = 0;

  constructor(readonly p: Problem, readonly w: Weights) {
    this.ev = new Evaluator(p);
    this.slots = p.slots;
    this.may = new Map(p.jobs.map((j) => [j.id, this.slots.flatMap((s, i) => (this.ev.fits(s, j) ? [i] : []))]));
    this.timed = p.jobs.some((j) => j.earliest !== undefined || j.latest !== undefined || (j.due !== undefined && w.some((t) => t.late_minutes))) || w.some((t) => t.value_delay);
    this.total = p.jobs.reduce((a, j) => a + this.worth(j), 0);
  }

  /** A mandatory job is worth more than all the others together. */
  private worth(j: Job): number { return j.mandatory ? 1e9 + j.value : Math.max(j.value, 1e-3); }
  empty(): Load { return { jobs: [], walk: 0, busy: 0, length: 0, late: 0, delay: 0, zones: 0 }; }

  /** The load of a slot with these jobs in this order, or null when a rule is broken. */
  load(i: number, jobs: Job[]): Load | null {
    this.tried++;
    const s = this.slots[i]!;
    if (!jobs.length) return this.empty();
    if (s.max_jobs !== undefined && jobs.length > s.max_jobs) return null;
    let zones = 0;
    for (let k = 1; k < jobs.length; k++) {
      if (orderKey(this.p, jobs[k]!) < orderKey(this.p, jobs[k - 1]!)) return null;
      if (jobs[k]!.zone !== jobs[k - 1]!.zone) zones++;
    }
    if (zones && this.p.rules.one_zone_per_slot) return null;
    let t = s.from_minute, at = s.start, walk = 0, work = 0, late = 0, delay = 0;
    for (const j of jobs) {
      const m = this.ev.minutes(at, j.location, s);
      walk += m; t += m;
      if (j.earliest !== undefined && t < j.earliest) t = j.earliest;
      if (this.timed) delay += j.value * t;
      t += j.work_minutes; work += j.work_minutes;
      if (j.latest !== undefined && t > j.latest + 1e-6) return null;
      if (j.due !== undefined) late += Math.max(0, t - j.due);
      at = j.location;
    }
    if (s.end !== undefined) { const m = this.ev.minutes(at, s.end, s); walk += m; t += m; }
    if (!(t <= s.to_minute + 1e-6)) return null; // also when there is no way through
    return { jobs, walk, busy: walk + work, length: t - s.from_minute, late, delay, zones };
  }

  score(x: Plans): number[] {
    let served = 0, walk = 0, late = 0, delay = 0, zones = 0, longest = 0, used = 0;
    for (const l of x) { for (const j of l.jobs) served += this.worth(j); walk += l.walk; late += l.late; delay += l.delay; zones += l.zones; if (l.jobs.length) used++; if (l.length > longest) longest = l.length; }
    const at = new Map(this.slots.map((s, i) => [s.id, i]));
    const uneven = imbalance(this.slots, (id) => x[at.get(id)!]!.busy);
    const g: GoalValues = { unserved_value: this.total - served, late_minutes: late, longest_minutes: longest, walk_minutes: walk, imbalance_minutes: uneven, zone_changes: zones, slots_used: used, value_delay: delay };
    return [...this.w.map((t) => { let v = 0; for (const [k, n] of Object.entries(t)) v += g[k as Goal] * n!; return v; }), walk * TIE];
  }
  better(a: number[], b: number[]): boolean {
    for (let i = 0; i < a.length; i++) { const d = a[i]! - b[i]!; if (Math.abs(d) > EPS * Math.max(1, Math.abs(b[i]!))) return d < 0; }
    return false;
  }

  /** The cheapest place for a job in one slot. */
  private place(i: number, l: Load, j: Job): Load | null {
    let best: Load | null = null;
    for (let k = 0; k <= l.jobs.length; k++) {
      const n = this.load(i, [...l.jobs.slice(0, k), j, ...l.jobs.slice(k)]);
      if (n && (!best || this.cost(n) < this.cost(best) - EPS)) best = n;
    }
    return best;
  }
  private cost(l: Load): number {
    let v = l.walk * TIE;
    for (const t of this.w) v += (t.walk_minutes ?? 0) * l.walk + (t.late_minutes ?? 0) * l.late + (t.zone_changes ?? 0) * l.zones + (t.value_delay ?? 0) * l.delay + (t.longest_minutes ?? 0) * l.length;
    return v;
  }

  /** Put a job into the slot where the whole plan gets best; false when it fits nowhere. */
  insert(x: Plans, j: Job, not = -1): boolean {
    let best: { i: number; l: Load; s: number[] } | null = null;
    for (const i of this.may.get(j.id)!) {
      if (i === not) continue;
      const l = this.place(i, x[i]!, j);
      if (!l) continue;
      const was = x[i]!;
      x[i] = l;
      const s = this.score(x);
      x[i] = was;
      if (!best || this.better(s, best.s)) best = { i, l, s };
    }
    if (best) x[best.i] = best.l;
    return !!best;
  }

  /** All jobs, the most valuable first; of the same value the farthest first, or in any order (`rnd`). */
  build(jobs: readonly Job[], rnd?: () => number): Plans {
    const x: Plans = this.slots.map(() => this.empty());
    const far = (j: Job): number => { const s = this.slots[this.may.get(j.id)![0] ?? 0]!; const m = this.ev.metres(s.start, j.location); return Number.isFinite(m) ? m : 0; };
    const rank = new Map(jobs.map((j) => [j.id, rnd ? rnd() : far(j)]));
    for (const j of [...jobs].sort((p, q) => this.worth(q) - this.worth(p) || rank.get(q.id)! - rank.get(p.id)! || (p.id < q.id ? -1 : 1))) this.insert(x, j);
    return x;
  }

  left(x: Plans): Job[] { const d = new Set(x.flatMap((l) => l.jobs.map((j) => j.id))); return this.p.jobs.filter((j) => !d.has(j.id)); }

  /** One pass of small changes over the whole plan; true when something got better. */
  *improve(x: Plans, until: number): Generator<void, boolean> {
    let any = false;
    let now = this.score(x);
    const take = (): boolean => { const s = this.score(x); if (this.better(s, now)) { now = s; any = true; return true; } return false; };
    // jobs that are left out: in, or in the place of one that is worth less
    for (const j of this.left(x).sort((a, b) => this.worth(b) - this.worth(a))) {
      if (this.insert(x, j)) { now = this.score(x); any = true; continue; }
      swap: for (const i of this.may.get(j.id)!) for (const o of x[i]!.jobs) {
        if (this.worth(o) >= this.worth(j)) continue;
        const was = [...x];
        const l = this.load(i, x[i]!.jobs.filter((y) => y !== o));
        if (!l) continue;
        x[i] = l;
        const n = this.place(i, l, j);
        if (n) { x[i] = n; this.insert(x, o); if (take()) break swap; }
        for (let k = 0; k < x.length; k++) x[k] = was[k]!;
      }
      yield;
    }
    // a job to its best place anywhere
    for (let i = 0; i < x.length; i++) for (const j of [...x[i]!.jobs]) {
      if (this.tried > until) return any;
      if (!x[i]!.jobs.includes(j)) continue;
      const was = [...x];
      const l = this.load(i, x[i]!.jobs.filter((y) => y !== j));
      if (l) { x[i] = l; if (this.insert(x, j) && take()) continue; }
      for (let k = 0; k < x.length; k++) x[k] = was[k]!;
      yield;
    }
    // a piece of a walk turned round
    for (let i = 0; i < x.length; i++) {
      const n = x[i]!.jobs.length;
      for (let a = 0; a < n - 1; a++) for (let b = a + 1; b < n; b++) {
        const js = x[i]!.jobs;
        const l = this.load(i, [...js.slice(0, a), ...js.slice(a, b + 1).reverse(), ...js.slice(b + 1)]);
        if (!l || this.cost(l) >= this.cost(x[i]!) - EPS) continue;
        const was = x[i]!;
        x[i] = l;
        if (!take()) x[i] = was;
      }
      if (this.tried > until) return any;
      yield;
    }
    // two jobs of two walks change places
    for (let i = 0; i < x.length; i++) for (let k = i + 1; k < x.length; k++) {
      if (!this.slots[i]!.teams.some((t) => this.slots[k]!.teams.includes(t))) continue;
      for (const a of [...x[i]!.jobs]) for (const b of [...x[k]!.jobs]) {
        if (this.tried > until) return any;
        if (!x[i]!.jobs.includes(a) || !x[k]!.jobs.includes(b) || !this.may.get(a.id)!.includes(k) || !this.may.get(b.id)!.includes(i)) continue;
        const wi = x[i]!, wk = x[k]!;
        const li = this.load(i, wi.jobs.filter((y) => y !== a)), lk = this.load(k, wk.jobs.filter((y) => y !== b));
        const ni = li && this.place(i, li, b), nk = lk && this.place(k, lk, a);
        if (!ni || !nk) continue;
        x[i] = ni; x[k] = nk;
        if (!take()) { x[i] = wi; x[k] = wk; }
      }
      yield;
    }
    return any;
  }

  /**
   * Take a few jobs that are near each other out and put them back; keep what is better. When that brings nothing for a while, start again from another
   * plan, and give back the best of them all.
   */
  *search(effort: number, seed: number): Generator<void, Plans> {
    const rnd = random(seed);
    const all = this.p.jobs.filter((j) => this.may.get(j.id)!.length);
    const until = this.tried + effort;
    let best: Plans | null = null;
    let top: number[] = [];
    for (let start = 0; start === 0 || (this.tried < until && start < 200 && all.length > 2); start++) {
      let mine = this.build(all, start ? rnd : undefined);
      while (this.tried < until && (yield* this.improve(mine, until)));
      let score = this.score(mine);
      let still = 0;
      while (this.tried < until && all.length > 2 && still < 40 + all.length) {
        const x = [...mine];
        const seedJob = all[Math.floor(rnd() * all.length)]!;
        const size = Math.min(all.length - 1, 2 + Math.floor(rnd() * Math.min(14, all.length / 2)));
        // near each other, or anywhere in the slots of one team
        const spread = rnd() < 0.4;
        const near = all.map((j) => ({ j, d: (spread ? rnd() : this.ev.metres(seedJob.location, j.location) * (0.6 + 0.8 * rnd())) + (j.team === seedJob.team ? 0 : 1e6) })).sort((p, q) => p.d - q.d).slice(0, size).map((y) => y.j);
        const out = new Set(near);
        let ok = true;
        for (let i = 0; i < x.length; i++) if (x[i]!.jobs.some((j) => out.has(j))) { const l = this.load(i, x[i]!.jobs.filter((j) => !out.has(j))); if (l) x[i] = l; else ok = false; }
        if (ok) {
          const order = [...new Set([...near, ...this.left(x)])];
          for (let i = order.length - 1; i > 0; i--) { const k = Math.floor(rnd() * (i + 1)); [order[i], order[k]] = [order[k]!, order[i]!]; }
          if (rnd() < 0.7) order.sort((p, q) => this.worth(q) - this.worth(p));
          for (const j of order) this.insert(x, j);
          const s = this.score(x);
          if (this.better(s, score)) { mine = x; score = s; still = 0; } else still++;
        }
        yield;
      }
      while (this.tried < until && (yield* this.improve(mine, until)));
      score = this.score(mine);
      if (!best || this.better(score, top)) { best = mine; top = score; }
    }
    return best!;
  }

  /** Shorter ways through the same jobs. Evenness counts walking too, so a plan could be made even by walking in circles: that is not offered. */
  shorten(x: Plans): void {
    const others = (l: Load): number => this.w.reduce((a, t) => a + (t.late_minutes ?? 0) * l.late + (t.zone_changes ?? 0) * l.zones + (t.value_delay ?? 0) * l.delay, 0);
    for (let i = 0; i < x.length; i++) {
      for (let again = true; again;) {
        again = false;
        const now = x[i]!, js = now.jobs, n = js.length;
        const tryOne = (jobs: Job[]): void => { const l = this.load(i, jobs); if (l && l.walk < x[i]!.walk - 1e-6 && l.length <= now.length + 1e-6 && others(l) <= others(now) + 1e-6) { x[i] = l; again = true; } };
        for (let a = 0; a < n; a++) for (let b = 0; b < n; b++) {
          if (a === b) continue;
          const rest = js.filter((_, k) => k !== a);
          tryOne([...rest.slice(0, b), js[a]!, ...rest.slice(b)]);
          if (b > a) tryOne([...js.slice(0, a), ...js.slice(a, b + 1).reverse(), ...js.slice(b + 1)]);
        }
      }
    }
  }

  reason(x: Plans, j: Job): UnassignedReason {
    const may = this.may.get(j.id)!;
    if (!may.length) return 'no_slot';
    if (may.every((i) => { const s = this.slots[i]!; return s.max_jobs !== undefined && x[i]!.jobs.length >= s.max_jobs; })) return 'max_jobs';
    return j.earliest !== undefined || j.latest !== undefined ? 'window' : 'no_time';
  }
}

export interface SplitOptions { /** How hard to try: the walks worked out for each plan. */ effort?: number; made?: string }

/** A step at a time, so a page can draw and stop in between; `runSplit` goes to the end at once. */
export function* splitSteps(p: Problem, o: SplitOptions = {}): Generator<{ plan: number; of: number }, Solution> {
  const head = { format: SOLUTION_FORMAT, problem_id: p.id, made: o.made ?? new Date().toISOString().replace(/\.\d+Z$/, 'Z'), solver: { name: SPLIT_NAME, version: SPLIT_VERSION, seed: p.goals.seed ?? 1 } } as const;
  if (p.jobs.some((j) => j.after?.length)) return { ...head, outcome: 'failed', message: 'The quick plan does not know jobs that wait for other jobs (after). Use an outside solver.' };
  const terms = p.goals.terms;
  const unknown = terms.find((t) => !GOALS.includes(t.goal));
  if (unknown) return { ...head, outcome: 'failed', message: `The quick plan does not know the goal ${unknown.goal}.` };
  if (terms.some((t) => t.slack)) return { ...head, outcome: 'failed', message: 'The quick plan does not know slack between goals. Use an outside solver.' };
  const tiers = [...new Set(terms.flatMap((t) => (t.tier !== undefined || p.goals.approach === 'tiers' ? [t.tier ?? 1] : [])))].sort((a, b) => a - b);
  const settled: Weights = tiers.map((n) => Object.fromEntries(terms.filter((t) => (t.tier ?? 1) === n && (t.tier !== undefined || p.goals.approach === 'tiers')).map((t) => [t.goal, t.weight ?? 1])));
  const free = p.goals.approach === 'pareto' ? terms.filter((t) => t.tier === undefined).map((t) => t.goal) : [];
  // several plans: the free goals weighed differently each time, from each one alone to a mix
  const mixes: Weights[] = !free.length ? [settled] : [
    ...free.map((g) => [...settled, { [g]: 1 }, Object.fromEntries(free.filter((h) => h !== g).map((h) => [h, 1]))]),
    ...[0.1, 0.25, 0.5, 1, 2].map((n) => [...settled, Object.fromEntries(free.map((g, i) => [g, i === 0 ? 1 : n]))]),
  ];
  const effort = o.effort ?? 400_000;
  const found: Array<{ goals: GoalValues; routes: Array<{ slot: string; jobs: string[] }>; split: Split; x: Plans }> = [];
  for (const [n, w] of mixes.entries()) {
    const s = new Split(p, w);
    const g = s.search(mixes.length > 1 ? effort / 2 : effort, (p.goals.seed ?? 1) + n);
    let r = g.next();
    while (!r.done) { yield { plan: n + 1, of: mixes.length }; r = g.next(); }
    s.shorten(r.value);
    const routes = r.value.flatMap((l, i) => (l.jobs.length ? [{ slot: s.slots[i]!.id, jobs: l.jobs.map((j) => j.id) }] : []));
    found.push({ goals: s.ev.evaluate(routes).goals, routes, split: s, x: r.value });
  }
  if (found[0]!.split.left(found[0]!.x).some((j) => j.mandatory)) return { ...head, outcome: 'infeasible', message: 'The jobs that have to be done do not all fit.' };
  // keep the plans no other plan beats, on the settled goals first
  const settledGoals = settled.flatMap((t) => Object.keys(t) as Goal[]);
  const close = (a: number, b: number): boolean => Math.abs(a - b) <= 0.05;
  let keep = found;
  if (free.length) {
    for (const g of settledGoals) { const lo = Math.min(...keep.map((f) => f.goals[g])); keep = keep.filter((f) => close(f.goals[g], lo)); }
    keep = keep.filter((f, i) => !keep.some((h, k) => k !== i && free.every((g) => h.goals[g] <= f.goals[g] + 0.05) && (free.some((g) => h.goals[g] < f.goals[g] - 0.05) || k < i)));
    keep.sort((a, b) => a.goals[free[0]!] - b.goals[free[0]!]);
    keep = keep.slice(0, p.goals.max_plans ?? 5);
  }
  const used = GOALS.filter((g) => terms.some((t) => t.goal === g));
  const names = free.length && keep.length > 1 ? keep.map((_, i) => (i === 0 ? LEAST[free[0]!] : i === keep.length - 1 ? LEAST[free[1] ?? free[0]!] : 'In between')) : [];
  const plans = keep.map((f, i): Plan => ({
    id: `plan-${i + 1}`, ...(names[i] ? { label: names[i]! } : {}), goals: goalList(f.goals, used),
    routes: f.routes.map((r) => { const w = f.split.ev.walk(f.split.ev.slots.get(r.slot)!, r.jobs.map((id) => f.split.ev.jobs.get(id)!)); return { slot: r.slot, stops: w.stops.map((s) => ({ job: s.job, arrive: r3(s.arrive), start: r3(s.start), finish: r3(s.finish) })), finish: r3(w.finish) }; }),
    unassigned: f.split.left(f.x).map((j) => ({ job: j.id, reason: f.split.reason(f.x, j) })),
  }));
  // of several, the one that weighs walking and evenness as "Best plan" does
  const weigh = (g: GoalValues): number => free.reduce((a, k, i) => a + g[k] * (i === 0 ? 1 : 0.25), 0);
  const rec = keep.reduce((b, f, i) => (weigh(f.goals) < weigh(keep[b]!.goals) - 1e-9 ? i : b), 0);
  return { ...head, outcome: 'solved', plans, ...(plans[rec] ? { recommended: plans[rec]!.id } : {}) };
}
const r3 = (v: number): number => Math.round(v * 1000) / 1000;
const LEAST: Record<Goal, string> = { unserved_value: 'Least left out', late_minutes: 'Least late', longest_minutes: 'Shortest day', walk_minutes: 'Least walking', imbalance_minutes: 'Most even', zone_changes: 'Fewest zone changes', slots_used: 'Fewest walks', value_delay: 'Urgent first' };

export function runSplit(p: Problem, o: SplitOptions = {}): Solution {
  const g = splitSteps(p, o);
  let r = g.next();
  while (!r.done) r = g.next();
  return r.value;
}
