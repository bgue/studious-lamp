// What a plan is worth and whether it is allowed: the rules H1 to H10 and the goals of docs/design/dispatch-planner, worked out from the problem and the
// order of the jobs alone. Nothing a solution file says about its own times and values is used. Pure; tested in tests/dispatch-core.test.ts.

import { manhattan } from './travel';
import type { Goal, GoalValues, Job, Location, Problem, Slot, Stop } from './types';

export type RuleId = 'H1' | 'H2' | 'H3' | 'H4' | 'H5' | 'H6' | 'H7' | 'H8' | 'H9' | 'H10' | 'unknown' | 'no_way';
export interface Broken { rule: RuleId; slot?: string; job?: string; text: string }
export interface Walked { stops: Stop[]; finish: number; walk: number; work: number; metres: number; reachable: boolean }
export interface Evaluation { broken: Broken[]; goals: GoalValues; routes: Map<string, Walked> }

const EPS = 1e-6;
export const zeroGoals = (): GoalValues => ({ unserved_value: 0, late_minutes: 0, longest_minutes: 0, walk_minutes: 0, imbalance_minutes: 0, zone_changes: 0, slots_used: 0, value_delay: 0 });
export const orderKey = (p: Problem, j: Job): number => (p.rules.priority_order === 'bands' ? j.priority : p.rules.priority_order === 'first' ? (j.priority > 1 ? 1 : 0) : 0);

export class Evaluator {
  readonly jobs: Map<string, Job>;
  readonly slots: Map<string, Slot>;
  private readonly at: Map<string, Location>;
  private readonly index: Map<string, number>;
  private readonly level: Map<string, number>;
  private readonly rows = new Map<string, number[]>();

  constructor(readonly p: Problem) {
    this.jobs = new Map(p.jobs.map((j) => [j.id, j]));
    this.slots = new Map(p.slots.map((s) => [s.id, s]));
    this.at = new Map(p.locations.map((l) => [l.id, l]));
    this.index = new Map(p.locations.map((l, i) => [l.id, i]));
    this.level = new Map(p.levels.map((l) => [l.id, l.index]));
    for (const r of p.travel.matrix ?? []) this.rows.set(r.from_location, r.metres);
  }

  /** Metres to walk; Infinity when there is no way through. */
  metres(a: string, b: string): number {
    const t = this.p.travel;
    if (t.method === 'matrix') { const m = this.rows.get(a)?.[this.index.get(b)!]; return m === undefined || m < 0 ? Infinity : m; }
    const p = this.at.get(a)!, q = this.at.get(b)!;
    const access = (t.access_factor ?? 1) * Math.max(p.access_factor ?? 1, q.access_factor ?? 1);
    return manhattan(p.x, p.y, q.x, q.y, t.grid_angle ?? 0) * access + (t.level_change_metres ?? 0) * Math.abs((this.level.get(p.level) ?? 0) - (this.level.get(q.level) ?? 0));
  }

  minutes(a: string, b: string, s: Slot): number { return this.metres(a, b) / (s.walk_speed ?? this.p.travel.walk_speed) / 60; }

  /** Walk one slot through its jobs in this order. `ready`: when the jobs a job waits for are finished. */
  walk(s: Slot, jobs: readonly Job[], ready?: ReadonlyMap<string, number>): Walked {
    let t = s.from_minute, at = s.start, walk = 0, work = 0, metres = 0;
    const stops: Stop[] = [];
    for (const j of jobs) {
      const w = this.minutes(at, j.location, s);
      walk += w; metres += this.metres(at, j.location);
      const arrive = t + w;
      const start = Math.max(arrive, j.earliest ?? -Infinity, ready?.get(j.id) ?? -Infinity);
      const finish = start + j.work_minutes;
      stops.push({ job: j.id, arrive, start, finish });
      work += j.work_minutes; t = finish; at = j.location;
    }
    if (s.end !== undefined && jobs.length) { const w = this.minutes(at, s.end, s); walk += w; metres += this.metres(at, s.end); t += w; }
    return { stops, finish: t, walk, work, metres, reachable: Number.isFinite(walk) };
  }

  /**
   * When each job that waits (`after`) can start: the finish of the last job it waits for, in any slot. Waiting moves the later jobs of a slot, so it is
   * worked out again until nothing moves. Two walks that wait for each other never settle: null.
   */
  private waits(routes: ReadonlyArray<{ s: Slot; jobs: readonly Job[] }>): Map<string, number> | null {
    const waiting = routes.flatMap((r) => r.jobs.filter((j) => j.after?.length));
    const ready = new Map<string, number>();
    for (let round = 0; round <= waiting.length + 1; round++) {
      if (!waiting.length) return ready;
      const finish = new Map(routes.flatMap((r) => this.walk(r.s, r.jobs, ready).stops.map((x) => [x.job, x.finish] as const)));
      let moved = false;
      for (const j of waiting) {
        const at = Math.max(...j.after!.map((a) => finish.get(a) ?? -Infinity));
        if (at > (ready.get(j.id) ?? -Infinity)) { ready.set(j.id, at); moved = true; }
      }
      if (!moved) return ready;
    }
    return null;
  }

  /** Whether the slot may do the job at all (team, skills, zone, fixed slot). */
  fits(s: Slot, j: Job): boolean { return this.misfit(s, j) === null; }
  private misfit(s: Slot, j: Job): { rule: RuleId; text: string } | null {
    if (!s.teams.includes(j.team)) return { rule: 'H2', text: 'is for another team' };
    if ((j.skills ?? []).some((k) => !(s.skills ?? []).includes(k))) return { rule: 'H2', text: 'needs a skill this walk does not have' };
    if (s.zones?.length && (j.zone === undefined || !s.zones.includes(j.zone))) return { rule: 'H3', text: 'is outside the zones of this walk' };
    if (j.fixed_slot !== undefined && j.fixed_slot !== s.id) return { rule: 'H4', text: 'belongs to another walk' };
    return null;
  }

  evaluate(routes: ReadonlyArray<{ slot: string; jobs: readonly string[] }>): Evaluation {
    const p = this.p;
    const broken: Broken[] = [];
    const goals = zeroGoals();
    const out = new Map<string, Walked>();
    const done = new Map<string, Stop>();
    const busy = new Map(p.slots.map((s) => [s.id, 0]));
    const ready = this.waits(routes.flatMap((r) => { const s = this.slots.get(r.slot); return s ? [{ s, jobs: r.jobs.flatMap((id) => this.jobs.get(id) ?? []) }] : []; }));
    const name = (j: Job): string => (j.number !== undefined ? `#${j.number}` : j.id);
    for (const r of routes) {
      const s = this.slots.get(r.slot);
      if (!s) { broken.push({ rule: 'unknown', slot: r.slot, text: `There is no walk "${r.slot.slice(0, 60)}" in the problem.` }); continue; }
      if (out.has(s.id)) { broken.push({ rule: 'unknown', slot: s.id, text: `${s.label} is in the plan twice.` }); continue; }
      const jobs: Job[] = [];
      for (const id of r.jobs) { const j = this.jobs.get(id); if (j) jobs.push(j); else broken.push({ rule: 'unknown', slot: s.id, job: id, text: `${s.label} has a job "${id.slice(0, 60)}" that is not in the problem.` }); }
      if (!jobs.length) continue;
      const bad = (rule: RuleId, text: string, job?: Job): void => { broken.push({ rule, slot: s.id, ...(job ? { job: job.id } : {}), text }); };
      const w = this.walk(s, jobs, ready ?? undefined);
      out.set(s.id, w);
      if (!w.reachable) bad('no_way', `${s.label} has a walk with no way through.`);
      if (w.finish > s.to_minute + EPS) bad('H5', `${s.label} ends ${Math.ceil(w.finish - s.to_minute)} min after its shift.`);
      if (s.max_jobs !== undefined && jobs.length > s.max_jobs) bad('H6', `${s.label} has ${jobs.length} jobs; at most ${s.max_jobs} are allowed.`);
      if (p.rules.one_zone_per_slot && new Set(jobs.map((j) => j.zone ?? '')).size > 1) bad('H8', `${s.label} is in more than one zone.`);
      for (let i = 1; i < jobs.length; i++) if (orderKey(p, jobs[i]!) < orderKey(p, jobs[i - 1]!)) { bad('H9', `${s.label}: ${name(jobs[i]!)} is more urgent than the job before it.`, jobs[i]); break; }
      jobs.forEach((j, i) => {
        const st = w.stops[i]!;
        if (done.has(j.id)) bad('H1', `${name(j)} is in the plan twice.`, j);
        done.set(j.id, st);
        const m = this.misfit(s, j);
        if (m) bad(m.rule, `${name(j)} ${m.text}: ${s.label}.`, j);
        if (j.latest !== undefined && st.finish > j.latest + EPS) bad('H7', `${name(j)} is finished too late.`, j);
        if (j.due !== undefined) goals.late_minutes += Math.max(0, st.finish - j.due);
        goals.value_delay += j.value * st.start;
        if (i > 0 && jobs[i - 1]!.zone !== j.zone) goals.zone_changes++;
      });
      busy.set(s.id, w.walk + w.work);
      goals.slots_used++;
      goals.walk_minutes += w.walk;
      goals.longest_minutes = Math.max(goals.longest_minutes, w.finish - s.from_minute);
    }
    for (const j of p.jobs) {
      const st = done.get(j.id);
      if (!st) { goals.unserved_value += j.value; if (j.mandatory) broken.push({ rule: 'H10', job: j.id, text: `${name(j)} has to be done and is left out.` }); continue; }
      for (const a of j.after ?? []) { const b = done.get(a); if (!b || b.finish > st.start + EPS) broken.push({ rule: 'H7', job: j.id, text: `${name(j)} starts before the job it waits for is finished.` }); }
    }
    goals.imbalance_minutes = imbalance(p.slots, (id) => busy.get(id) ?? 0);
    return { broken, goals, routes: out };
  }
}

/** The largest difference (walking and work) inside a balance group; an empty slot counts as 0. */
export function imbalance(slots: readonly Slot[], busy: (slot: string) => number): number {
  const g = new Map<string, [number, number]>();
  for (const s of slots) {
    if (!s.balance_group) continue;
    const b = busy(s.id), r = g.get(s.balance_group);
    if (r) { r[0] = Math.min(r[0], b); r[1] = Math.max(r[1], b); } else g.set(s.balance_group, [b, b]);
  }
  let out = 0;
  for (const [lo, hi] of g.values()) out = Math.max(out, hi - lo);
  return out;
}

export const goalList = (g: GoalValues, goals: readonly Goal[]): Array<{ goal: Goal; value: number }> => goals.map((goal) => ({ goal, value: Math.round(g[goal] * 1000) / 1000 }));
