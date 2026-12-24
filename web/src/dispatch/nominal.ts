// The nominal way of working, to hold a plan against: people get one or two issues at the site office, do them, come back for the next, and so on. The
// issues are handed out from the top of the list (priority, then number) to whoever is there first, with the same people, hours, minutes of work and rules
// as the plan. Coming back and going out again takes a fixed time, set by the planner. It is counted between two lots only: the first way out and
// the last way back are the same for a plan, so counting them here would flatter the plan. Never on a page and in no file for a solver. Pure.

import { Evaluator } from './evaluate';
import type { Job, Problem } from './types';

export interface NominalSettings {
  /** Issues handed out at a time, at most. */
  at_a_time: number;
  /** Minutes to come back to the office and be out at the next issue. */
  trip_minutes: number;
}
export const NOMINAL: Readonly<NominalSettings> = { at_a_time: 2, trip_minutes: 30 };
export const NOMINAL_LIMITS = { at_a_time: [1, 20], trip_minutes: [0, 480] } as const;

export interface Lot { slot: string; jobs: string[]; start: number; finish: number }
export interface Nominal { lots: Lot[]; done: number; /** Minutes: the trips between the lots and the walks inside them. */ way: number; work: number }

export function nominal(p: Problem, s: NominalSettings): Nominal {
  const ev = new Evaluator(p);
  const queue = [...p.jobs].sort((a, b) => a.priority - b.priority || (a.number ?? Infinity) - (b.number ?? Infinity));
  const people = p.slots.map((slot) => ({ slot, at: slot.from_minute, lots: 0, jobs: 0 }));
  const finished = new Map<string, number>();
  const out: Nominal = { lots: [], done: 0, way: 0, work: 0 };

  /** The first of the list this person can do from here, with when it is finished. */
  const next = (who: (typeof people)[number], from: number, at: string | null, not: ReadonlySet<Job>): { job: Job; walk: number; finish: number } | null => {
    for (const job of queue) {
      if (not.has(job) || !ev.fits(who.slot, job)) continue;
      if ((job.after ?? []).some((a) => !((finished.get(a) ?? Infinity) <= from))) continue;
      const walk = at === null ? 0 : ev.minutes(at, job.location, who.slot);
      const finish = Math.max(from + walk, job.earliest ?? -Infinity) + job.work_minutes;
      if (finish <= Math.min(who.slot.to_minute, job.latest ?? Infinity) + 1e-6) return { job, walk, finish };
    }
    return null;
  };

  for (;;) {
    // whoever is at the office first gets the next lot
    const who = people.reduce<(typeof people)[number] | null>((a, b) => (Number.isFinite(b.at) && (!a || b.at < a.at) ? b : a), null);
    if (!who) break;
    const start = who.at + (who.lots ? s.trip_minutes : 0);
    const lot = new Set<Job>();
    let t = start, at: string | null = null, walk = 0;
    while (lot.size < s.at_a_time && who.jobs + lot.size < (who.slot.max_jobs ?? Infinity)) {
      const n = next(who, t, at, lot);
      if (!n) break;
      lot.add(n.job); walk += n.walk; t = n.finish; at = n.job.location;
      finished.set(n.job.id, n.finish);
    }
    if (!lot.size) {
      // nothing now; something may come free when a job it waits for is finished
      if (!queue.some((j) => j.after?.length)) { who.at = Infinity; continue; }
      who.at = Math.min(...[...finished.values()].filter((f) => f > start), Infinity) - (who.lots ? s.trip_minutes : 0);
      continue;
    }
    for (const j of lot) { queue.splice(queue.indexOf(j), 1); out.work += j.work_minutes; }
    out.lots.push({ slot: who.slot.id, jobs: [...lot].map((j) => j.id), start, finish: t });
    out.way += walk + (who.lots ? s.trip_minutes : 0);
    out.done += lot.size;
    who.at = t; who.lots++; who.jobs += lot.size;
  }
  return out;
}

export const minutesText = (m: number): string => { const n = Math.round(m); return n >= 60 ? `${Math.floor(n / 60)} h ${n % 60} min` : `${n} min`; };
export const timesText = (n: number): string => `${n} time${n === 1 ? '' : 's'}`;
const settingText = (s: NominalSettings): string => `${s.at_a_time === 1 ? 'one' : `up to ${s.at_a_time}`} at a time from the site office, ${s.trip_minutes} min there and back`;
export const nominalLabel = (s: NominalSettings): string => `Nominal: ${settingText(s)}`;
/** "Nominal: up to 2 at a time from the site office, 30 min there and back: 31 of 62 jobs, sent out 17 times, 6 h 40 min on the way". */
export const nominalLine = (p: Problem, s: NominalSettings, n: Nominal): string => `${nominalLabel(s)}: ${n.done} of ${p.jobs.length} jobs, sent out ${timesText(n.lots.length)}, ${minutesText(n.way)} on the way`;
