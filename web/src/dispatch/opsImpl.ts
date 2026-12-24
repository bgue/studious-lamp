// The operators of the dispatch planner (ops.ts). The work is in build.ts, split.ts, read.ts and pages.ts; here are the files in and out and the words.

import { issuesOverheadBatch, overheadSourceOf } from '../issues/overheadOpImpl';
import { slugOf } from '../issues/issueSubset';
import type { OverheadSource } from '../issues/overheadModel';
import { subsetTopics } from '../issues/issueSubset';
import type { FieldTopic } from '../issues/fieldTypes';
import { isClosedStatus, issueTable } from '../issues/issueTable';
import type { OpContext, OpImpl, OpOutcome } from '../ops/types';
import { EXCLUDED_TEXT, buildProblem } from './build';
import type { BuildInput, Built } from './build';
import { defaultConfig, readConfig, suggestTeams } from './config';
import type { DispatchConfig } from './config';
import { NOMINAL, nominal, nominalLine } from './nominal';
import { pageJobs } from './pages';
import { DispatchError, checkSolution, readProblem, readSolution } from './read';
import type { CheckedPlan } from './read';
import { countsText, goingOn, readSite, waitsFor, withUpdates } from './site';
import { splitSteps } from './split';
import type { Goal, Problem, Solution } from './types';

/** A file parameter (an alias, not the interface of ops/types: parameters are plain JSON). */
type FileRef = { $file: string };
const fail = (code: 'bad_params' | 'failed' | 'no_model' | 'cancelled', message: string): OpOutcome => ({ ok: false, error: { code, message } });
const told = (e: unknown): OpOutcome => { if (e instanceof DispatchError) return fail('bad_params', e.message); throw e; };

/** What build.ts needs of an issue source. */
export const inputOf = (src: OverheadSource, topics: readonly FieldTopic[], files: ReadonlyArray<{ name: string; sha256: string }>, now = Date.now()): BuildInput => ({
  topics, scene: src.scene, numberOf: (t) => src.numberOf(t as never), isPrivate: src.isPrivate, modelName: src.modelName, now, ...(files.length === 1 && files[0]!.sha256 ? { sha256: files[0]!.sha256 } : {}),
});

/** Settings somebody can start from: the usual team for each kind of issue. */
export function startConfig(src: OverheadSource, topics: readonly FieldTopic[]): DispatchConfig {
  return { ...defaultConfig(), teams: suggestTeams(topics, issueTable(topics, src.scene), src.isPrivate) };
}

export const GOAL_TEXT: Record<Goal, (v: number) => string> = {
  unserved_value: (v) => `left out worth ${Math.round(v)}`, late_minutes: (v) => `${Math.round(v)} min late`, longest_minutes: (v) => `longest ${Math.round(v)} min`, walk_minutes: (v) => `${Math.round(v)} min walking`,
  imbalance_minutes: (v) => `${Math.round(v)} min uneven`, zone_changes: (v) => `${Math.round(v)} zone changes`, slots_used: (v) => `${Math.round(v)} walks`, value_delay: (v) => `urgency ${Math.round(v)}`,
};
export const planLine = (c: CheckedPlan): string => {
  const words = c.goals.filter((g) => g.goal !== 'unserved_value').map((g) => GOAL_TEXT[g.goal](g.value));
  return `${c.plan.label ?? c.plan.id}: ${c.left.length ? `${c.left.length} left out` : 'every job done'}${words.length ? `, ${words.join(', ')}` : ''}`;
};
/** "27 jobs, 3 teams, 5 walks; left out: closed 3". */
export const builtLine = (b: Built): string => {
  const n = (k: number, w: string): string => `${k} ${w}${k === 1 ? '' : 's'}`;
  return `${n(b.problem.jobs.length, 'job')}, ${n(b.teams.length, 'team')}, ${n(b.problem.slots.length, 'walk')}${b.excluded.length ? `; left out: ${b.excluded.map((e) => `${EXCLUDED_TEXT[e.reason]} ${e.count}`).join(', ')}` : ''}`;
};

const textOf = async (ctx: OpContext, ref: FileRef, what: string): Promise<string> => {
  try { return new TextDecoder('utf-8').decode((await ctx.io.read(ref)).bytes); } catch (e) { throw new DispatchError(`Could not read the ${what}: ${e instanceof Error ? e.message : 'error'}`); }
};
const jsonOut = (v: unknown): string => `${JSON.stringify(v, null, 1)}\n`;
const nameOf = (given: string | undefined, fallback: string): string => { const n = (given ?? '').trim().replace(/[\\/:*?"<>|]+/g, '-').replace(/^\.+/, ''); return n ? (/\.json$/i.test(n) ? n : `${n}.json`) : fallback; };

export const dispatchExport: OpImpl<{ config?: FileRef; updates?: FileRef[]; goOn?: string[]; where?: string; filter?: boolean; fileName?: string }> = {
  async execute(ctx, p): Promise<OpOutcome> {
    const src = overheadSourceOf(ctx);
    if (!src || !ctx.model) return fail('no_model', 'No model with issues is loaded.');
    try {
      let given: DispatchConfig | null = null;
      if (p.config) {
        let doc: unknown;
        const text = await textOf(ctx, p.config, 'settings');
        try { doc = JSON.parse(text); } catch { return fail('bad_params', 'The dispatch settings are not JSON.'); }
        given = readConfig(doc);
      }
      const where = [given?.issues, p.where].filter((x): x is string => !!x?.trim());
      let topics = src.issues(p.filter !== false).topics as readonly FieldTopic[];
      // the reports from site come before the filter, so that a filter on the status sees them. Nothing of the issues is changed: these are copies.
      let site = null;
      if (p.updates?.length) {
        const entries = [];
        for (const ref of p.updates) {
          let f;
          try { f = await ctx.io.read(ref); } catch (e) { return fail('bad_params', `Could not read an updates file: ${e instanceof Error ? e.message : 'error'}`); }
          entries.push(...await readSite(f.name, f.bytes));
        }
        site = withUpdates(topics, entries);
        topics = site.topics;
        ctx.log?.(`[dispatch] reported: ${countsText(site.counts)}${site.unknown ? `; ${site.unknown} not in the list` : ''}${site.older ? `; ${site.older} older than what the issue says` : ''}`);
      }
      if (p.goOn?.length) {
        const go = new Set<string>();
        for (const id of p.goOn) {
          const hit = subsetTopics(topics, src.scene, { ids: [id] }).topics;
          if (!hit.length) return fail('bad_params', `goOn: there is no issue ${id.slice(0, 120)}.`);
          for (const t of hit) if (waitsFor(t)) go.add(t.guid); else ctx.log?.(`[dispatch] ${id.slice(0, 120)} was not waiting`);
        }
        topics = topics.map((t) => (go.has(t.guid) ? goingOn(t) : t));
      }
      if (ctx.partitions && /\b(unit|part|cell)\b/i.test(JSON.stringify([where, given?.zone_by, given?.teams]))) await ctx.partitions.ensure();
      for (const w of where) topics = subsetTopics(topics, src.scene, { where: w }).topics;
      if (!topics.length) return fail('bad_params', 'There are no issues to plan.');
      const built = buildProblem(inputOf(src, topics, ctx.model.files), given ?? startConfig(src, topics));
      const file = nameOf(p.fileName, `${slugOf(src.modelName.replace(/\.ifc$/i, ''))}-dispatch-problem.json`);
      await ctx.io.write(file, jsonOut(built.problem), 'application/json');
      for (const n of built.notes) ctx.log?.(`[dispatch] ${n}`);
      const waiting = topics.flatMap((t) => { const w = waitsFor(t); return w && !isClosedStatus(t.topicStatus) ? [{ number: src.numberOf(t as never), why: w.why }] : []; });
      for (const w of waiting.slice(0, 50)) ctx.log?.(`[dispatch] waits: #${w.number} ${w.why}`);
      if (waiting.length > 50) ctx.log?.(`[dispatch] and ${waiting.length - 50} more`);
      return {
        ok: true, summary: `Wrote ${file}: ${builtLine(built)}`, facts: { jobs: built.problem.jobs.length, slots: built.problem.slots.length },
        value: { file, id: built.problem.id, jobs: built.problem.jobs.length, slots: built.problem.slots.length, teams: built.teams.map((t) => ({ team: t.label, jobs: t.jobs })), excluded: built.excluded.map((e) => ({ reason: e.reason, count: e.count })), waiting, ...(site ? { reported: site.counts } : {}), notes: built.notes } as never,
      };
    } catch (e) { return e instanceof Error && e.name !== 'TypeError' && !(e instanceof DispatchError) ? fail('bad_params', e.message) : told(e); }
  },
};

/** Run the quick plan in slices, so a page stays alive and Stop works. */
export async function quickPlan(p: Problem, effort: number, signal: AbortSignal, progress?: (plan: number, of: number) => void): Promise<Solution | null> {
  const g = splitSteps(p, { effort: effort * 100_000 });
  let last = Date.now(), at = 0;
  for (let r = g.next(); ; r = g.next()) {
    if (r.done) return r.value;
    if (Date.now() - last < 30) continue;
    if (r.value.plan !== at) { at = r.value.plan; progress?.(at, r.value.of); }
    await new Promise((done) => setTimeout(done, 0));
    if (signal.aborted) { g.return(undefined as never); return null; }
    last = Date.now();
  }
}

const listed = (checked: readonly CheckedPlan[]): Array<{ id: string; label: string; allowed: boolean; left_out: number; goals: Record<string, number>; broken: string[]; differs: string[] }> =>
  checked.map((c) => ({ id: c.plan.id, label: c.plan.label ?? '', allowed: c.ok, left_out: c.left.length, goals: Object.fromEntries(c.goals.map((g) => [g.goal, g.value])), broken: c.broken.map((b) => b.text), differs: c.differs }));

export const dispatchSolve: OpImpl<{ problem: FileRef; effort?: number; fileName?: string }> = {
  async execute(ctx, p): Promise<OpOutcome> {
    try {
      const problem = readProblem(await textOf(ctx, p.problem, 'problem'));
      const s = await quickPlan(problem, p.effort ?? 10, ctx.signal, (n, of) => ctx.progress(n - 1, of, of > 1 ? `Working out plan ${n} of ${of}...` : 'Working out the plan...'));
      if (!s) return fail('cancelled', 'Stopped.');
      const file = nameOf(p.fileName, 'dispatch-solution.json');
      if (s.outcome === 'failed') return fail('failed', s.message ?? 'No plan was found.');
      await ctx.io.write(file, jsonOut(s), 'application/json');
      const checked = checkSolution(problem, s);
      return { ok: true, value: { file, outcome: s.outcome, plans: listed(checked), ...(s.recommended ? { recommended: s.recommended } : {}) } as never, summary: `Wrote ${file}. ${checked.length ? checked.map(planLine).join('. ') : s.message ?? ''}`, facts: { plans: checked.length } };
    } catch (e) { return told(e); }
  },
};

async function both(ctx: OpContext, p: { problem: FileRef; solution: FileRef }): Promise<{ problem: Problem; solution: Solution; checked: CheckedPlan[] }> {
  const problem = readProblem(await textOf(ctx, p.problem, 'problem'));
  const solution = readSolution(await textOf(ctx, p.solution, 'solution'));
  return { problem, solution, checked: checkSolution(problem, solution) };
}

export const dispatchCheck: OpImpl<{ problem: FileRef; solution: FileRef; atATime?: number; trip?: number }> = {
  async execute(ctx, p): Promise<OpOutcome> {
    try {
      const { problem, solution, checked } = await both(ctx, p);
      if (!checked.length) return fail('failed', `The solver found no plan (${solution.outcome})${solution.message ? `: ${solution.message.slice(0, 300)}` : '.'}`);
      const lines = checked.map((c) => (c.ok ? planLine(c) : `${c.plan.label ?? c.plan.id}: not allowed. ${c.broken.slice(0, 3).map((b) => b.text).join(' ')}${c.broken.length > 3 ? ` And ${c.broken.length - 3} more.` : ''}`));
      for (const c of checked) for (const d of c.differs) ctx.log?.(`[dispatch] ${c.plan.id}: ${d}. The number worked out here is used.`);
      if (!checked.some((c) => c.ok)) return fail('failed', lines.join('\n'));
      const s = { at_a_time: p.atATime ?? NOMINAL.at_a_time, trip_minutes: p.trip ?? NOMINAL.trip_minutes };
      const n = nominal(problem, s);
      lines.push(nominalLine(problem, s, n));
      return { ok: true, value: { plans: listed(checked), ...(solution.recommended ? { recommended: solution.recommended } : {}), nominal: { ...s, jobs: n.done, sent_out: n.lots.length, way_minutes: Math.round(n.way), work_minutes: Math.round(n.work) } } as never, summary: lines.join('\n'), facts: { plans: checked.length, allowed: checked.filter((c) => c.ok).length } };
    } catch (e) { return told(e); }
  },
};

/** The plan to use: the one named, else the recommended one, else the first that is allowed. Throws DispatchError. */
export function choosePlan(solution: Solution, checked: readonly CheckedPlan[], id?: string): CheckedPlan {
  const c = id ? checked.find((x) => x.plan.id === id) : checked.find((x) => x.ok && x.plan.id === solution.recommended) ?? checked.find((x) => x.ok) ?? checked[0];
  if (!c) throw new DispatchError(id ? `There is no plan "${id}"; the solution has ${checked.map((x) => x.plan.id).join(', ') || 'none'}.` : 'The solution has no plan.');
  if (!c.ok) throw new DispatchError(`${c.plan.id} breaks a rule, so no pages are made. ${c.broken[0]!.text}`);
  return c;
}

export const dispatchPages: OpImpl<{ problem: FileRef; solution: FileRef; plan?: string; listSize?: number; gps?: boolean; photos?: boolean; look?: string; filter?: boolean; zipName?: string }> = {
  async execute(ctx, p): Promise<OpOutcome> {
    const src = overheadSourceOf(ctx);
    if (!src) return fail('no_model', 'No model with issues is loaded.');
    try {
      const { problem, solution, checked } = await both(ctx, p);
      const c = choosePlan(solution, checked, p.plan);
      const located = !!src.georef;
      if (p.gps && !located) ctx.log?.('[dispatch] gps: the model has no location, so the pages have no live map.');
      const gps = located && p.gps !== false;
      const pages = pageJobs(problem, c.plan.routes.map((r) => ({ slot: r.slot, jobs: r.stops.map((s) => s.job) })), src.issues(p.filter === true).topics as readonly FieldTopic[], src.scene, { listSize: p.listSize ?? 10, gps, updates: !gps, ...(p.photos ? { photos: true } : {}), ...(p.look ? { look: p.look } : {}) });
      for (const n of pages.notes) ctx.log?.(`[dispatch] ${n}`);
      if (!pages.jobs.length) return fail('failed', `No job of this plan is left. ${pages.notes.join(' ')}`);
      const r = await issuesOverheadBatch.execute(ctx, { jobs: pages.jobs as never, filter: p.filter === true, zipName: p.zipName ?? 'dispatch' });
      if (!r.ok) return r;
      return { ...r, value: { ...(r.value as object), plan: c.plan.id, lists: pages.lists, notes: pages.notes } as never, summary: `${pages.lists.length} page${pages.lists.length === 1 ? '' : 's'} for ${c.plan.routes.length} walk${c.plan.routes.length === 1 ? '' : 's'} of ${c.plan.id}, and index.html${pages.notes.length ? `. ${pages.notes.join(' ')}` : ''}` };
    } catch (e) { return told(e); }
  },
};
