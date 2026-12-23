// Reading the two files of the planner. Both may come from outside, so nothing is taken on trust: the size, the schema, every reference between the
// parts, and for a solution every rule and number again (evaluate.ts). Messages say where something is wrong and never repeat text of the file, except
// names a person needs to find the place. Pure; tested in tests/dispatch-core.test.ts.

import { validateValue } from '../issues/importValidate';
import { Evaluator, goalList } from './evaluate';
import type { Broken, Evaluation } from './evaluate';
import problemSchema from './problem.schema.json';
import solutionSchema from './solution.schema.json';
import { GOALS, PROBLEM_FORMAT, SOLUTION_FORMAT } from './types';
import type { Goal, Plan, Problem, Solution } from './types';

export const MAX_BYTES = 20 * 1024 * 1024;
export const MAX_JOBS = 2000;
export const MAX_SLOTS = 200;
export const MAX_PLANS = 50;
export const MAX_FRAMES = 200;

/** An Error whose message is the sentence to show. */
export class DispatchError extends Error {}

/** Empty (null) fields are the same as absent ones. */
function dropNulls(v: unknown, depth = 0): unknown {
  if (depth > 12) throw new DispatchError('The file is nested too deeply.');
  if (Array.isArray(v)) return v.map((x) => dropNulls(x, depth + 1));
  if (v && typeof v === 'object') return Object.fromEntries(Object.entries(v).filter(([k, x]) => x !== null && k !== '__proto__').map(([k, x]) => [k, dropNulls(x, depth + 1)]));
  return v;
}

function parse(text: string, what: string, format: string, schema: Record<string, unknown>): unknown {
  if (text.length > MAX_BYTES) throw new DispatchError(`This ${what} is larger than ${MAX_BYTES / 1024 / 1024} MB.`);
  let doc: unknown;
  try { doc = JSON.parse(text); } catch { throw new DispatchError(`This ${what} is not JSON.`); }
  const f = (doc as { format?: unknown } | null)?.format;
  if (f !== format) throw new DispatchError(`This is not a ${what} (${format})${typeof f === 'string' && /^xray-dispatch-[a-z]+\/\d$/.test(f) ? `; it says ${f}` : ''}.`);
  doc = dropNulls(doc);
  const out: Array<{ pointer: string; problem: string }> = [];
  validateValue(doc, schema, schema, '', out);
  if (out.length) throw new DispatchError(`This ${what} does not fit the format: ${out.slice(0, 4).map((e) => `${e.pointer.slice(0, 80) || 'the file'} ${e.problem.slice(0, 160)}`).join('; ')}${out.length > 4 ? `; and ${out.length - 4} more` : ''}.`);
  return doc;
}

const unique = (ids: string[], what: string): Set<string> => { const s = new Set(ids); if (s.size !== ids.length) throw new DispatchError(`The problem has two ${what} with the same id.`); return s; };

/** Everything a solver takes for granted: ids that are unique and references that exist. */
export function checkProblem(p: Problem): void {
  if (p.jobs.length > MAX_JOBS) throw new DispatchError(`The problem has ${p.jobs.length} jobs; at most ${MAX_JOBS} are read.`);
  if (p.slots.length > MAX_SLOTS) throw new DispatchError(`The problem has ${p.slots.length} walks; at most ${MAX_SLOTS} are read.`);
  const levels = unique(p.levels.map((x) => x.id), 'levels'), zones = unique((p.zones ?? []).map((x) => x.id), 'zones'), teams = unique(p.teams.map((x) => x.id), 'teams');
  const places = unique(p.locations.map((x) => x.id), 'places'), jobs = unique(p.jobs.map((x) => x.id), 'jobs'), slots = unique(p.slots.map((x) => x.id), 'walks');
  const need = (set: Set<string>, id: string | undefined, where: string): void => { if (id !== undefined && !set.has(id)) throw new DispatchError(`The problem names something that is not in it: ${where}.`); };
  for (const l of p.locations) need(levels, l.level, `the level of place ${l.id}`);
  for (const j of p.jobs) {
    need(teams, j.team, `the team of job ${j.id}`); need(places, j.location, `the place of job ${j.id}`); need(zones, j.zone, `the zone of job ${j.id}`); need(slots, j.fixed_slot, `the walk of job ${j.id}`);
    for (const a of j.after ?? []) need(jobs, a, `a job that ${j.id} waits for`);
  }
  for (const s of p.slots) {
    need(places, s.start, `the start of ${s.id}`); need(places, s.end, `the end of ${s.id}`);
    for (const t of s.teams) need(teams, t, `a team of ${s.id}`);
    for (const z of s.zones ?? []) need(zones, z, `a zone of ${s.id}`);
  }
  const t = p.travel;
  if (t.method === 'formula' && (t.grid_angle === undefined || t.access_factor === undefined || t.level_change_metres === undefined)) throw new DispatchError('The problem does not say how to work out the walking: grid_angle, access_factor and level_change_metres.');
  if (t.method === 'matrix' && (unique((t.matrix ?? []).map((r) => r.from_location), 'rows of the distance table').size !== places.size || t.matrix!.some((r) => !places.has(r.from_location) || r.metres.length !== p.locations.length))) throw new DispatchError('The distance table of the problem does not have one row and one column for each place.');
}

export function readProblem(text: string): Problem {
  const p = parse(text, 'dispatch problem', PROBLEM_FORMAT, problemSchema as Record<string, unknown>) as Problem;
  checkProblem(p);
  return p;
}

export function readSolution(text: string): Solution {
  const s = parse(text, 'dispatch solution', SOLUTION_FORMAT, solutionSchema as Record<string, unknown>) as Solution;
  if ((s.plans ?? []).length > MAX_PLANS) throw new DispatchError(`The solution has ${s.plans!.length} plans; at most ${MAX_PLANS} are read.`);
  if ((s.search ?? []).length > MAX_FRAMES) throw new DispatchError(`The solution has ${s.search!.length} search frames; at most ${MAX_FRAMES} are read.`);
  if (new Set((s.plans ?? []).map((x) => x.id)).size !== (s.plans ?? []).length) throw new DispatchError('The solution has two plans with the same id.');
  return s;
}

export interface CheckedPlan {
  plan: Plan;
  ok: boolean;
  broken: Broken[];
  evaluation: Evaluation;
  /** The goals of the problem, worked out here. */
  goals: Array<{ goal: Goal; value: number }>;
  /** What the file says that is not so: ours are used. */
  differs: string[];
  left: string[];
}

/** Check every plan of a solution against its problem. Throws DispatchError when the solution is for another problem. */
export function checkSolution(p: Problem, s: Solution): CheckedPlan[] {
  if (s.problem_id !== p.id) throw new DispatchError(`This solution is for another problem (${s.problem_id}); this one is ${p.id}.`);
  const ev = new Evaluator(p);
  return (s.plans ?? []).map((plan) => {
    const e = ev.evaluate(plan.routes.map((r) => ({ slot: r.slot, jobs: r.stops.map((x) => x.job) })));
    const differs: string[] = [];
    for (const g of plan.goals) if (Math.abs(g.value - e.goals[g.goal]) > Math.max(0.05, Math.abs(e.goals[g.goal]) * 0.001)) differs.push(`${g.goal}: the file says ${round(g.value)}, it is ${round(e.goals[g.goal])}`);
    for (const r of plan.routes) { const w = e.routes.get(r.slot); if (w && Math.abs(w.finish - r.finish) > 0.05) differs.push(`${p.slots.find((x) => x.id === r.slot)?.label ?? r.slot}: the file ends at minute ${round(r.finish)}, it is ${round(w.finish)}`); }
    const done = new Set(plan.routes.flatMap((r) => r.stops.map((x) => x.job)));
    const used = new Set<Goal>(p.goals.terms.map((t) => t.goal));
    return { plan, ok: e.broken.length === 0, broken: e.broken, evaluation: e, goals: goalList(e.goals, GOALS.filter((g) => used.has(g))), differs, left: p.jobs.filter((j) => !done.has(j.id)).map((j) => j.id) };
  });
}
const round = (v: number): string => String(Math.round(v * 10) / 10);
