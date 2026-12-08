// The fourd extension (docs/design/script-extensions.md A.2, C.6, D.2). Its statements (`schedule`, `at`) and the live sets
// `active`, `completed`, `critical` stay in the parser and the compiler of the kernel. Here:
//
//   late, ahead, not started                 live sets while a schedule plays (they reach the runner as `behind`, `ahead`, `future`)
//   late at date "2027-03-01" [of plan "P"]  the same, worked out for a date: countable, loopable
//   repeat for each activity in activities   the activities of the plan
//   fourd.percent, fourd.state, ...          columns of every element, read at the data date (or `use fourd date "..."`)
//   use fourd plan "Tower A"                 which plan; without it the only loaded plan
//
// The plans are read from the registry of src/anim/fourd/plans.ts when the script compiles, so a plan loaded after the last run is seen.

import { getPlan, planNames as registryPlanNames } from '../../../fourd/plans';
import type { FourDPlan } from '../../../../schedule/types';
import type { ElementState } from '../../../../schedule/types';
import { registerColumns } from '../host';
import type { OpImpl, OpOutcome } from '../../../../ops/types';
import type { CollectionDef, ColumnDef, CompileCtx, ExtData, ExtHost, ExtNeed, HelpEntry, Num, ParseCtx, ScriptExtension, SetDef, Span, Str, Tok, Unavailable } from '../types';
import { isPending } from '../types';
import { once, quoted } from '../clash/shared';
import { activityRows, dateMs, isoDay, PlanView } from './data';
import type { ActivityRow } from './data';

export interface FourdData {
  /** `use fourd plan "..."`. */
  planName: string | null;
  /** `use fourd date "..."` in plan time, or null: the data date of the plan. */
  date: number | null;
}

// ---------------------------------------------------------------- plans

const views = new WeakMap<FourDPlan, PlanView>();
const viewOf = (name: string, plan: FourDPlan): PlanView => {
  let v = views.get(plan);
  if (!v) views.set(plan, (v = new PlanView(name, plan)));
  return v;
};

function plansOf(c: CompileCtx): { names: string[]; get(name: string): FourDPlan | null } {
  const o = c.options();
  return { names: [...(o.planNames?.() ?? registryPlanNames())], get: (n) => (o.plans ? o.plans(n) : getPlan(n)) };
}

/** The plan a script means; throws the message why it cannot be told the first time, and answers null for the later uses of the same cause. */
function planFor(c: CompileCtx, d: FourdData, named: string | undefined, what: string): PlanView | null {
  const { names, get } = plansOf(c);
  const want = named ?? d.planName ?? undefined;
  if (want !== undefined) {
    const p = get(want);
    if (!p) return once(c, `plan:${want}`, () => c.err('fourd.plan-unknown', c.site(), { name: want, list: names.length ? `The loaded plans are ${quoted(names)}.` : 'No plan is loaded: link a schedule in the 4D tab first.' }));
    return viewOf(want, p);
  }
  if (names.length === 0) return once(c, 'no-plan', () => c.err('fourd.no-plan', c.site(), { what }));
  if (names.length > 1) return once(c, 'which-plan', () => c.err('fourd.which-plan', c.site(), { what, count: names.length, list: quoted(names), first: `"${names[0]}"` }));
  return viewOf(names[0]!, get(names[0]!)!);
}

const dataOf = (c: CompileCtx): FourdData | { pending: true } => c.data<FourdData>('fourd');

// ---------------------------------------------------------------- sets

interface DatedNode {
  date: Str;
  plan?: Str;
}

function parseDated(p: ParseCtx): DatedNode {
  const date = p.str('the date');
  let plan: Str | undefined;
  if (p.cursor.word() === 'of' && p.cursor.word(1) === 'plan') {
    p.cursor.next();
    p.cursor.next();
    plan = p.str('the plan name');
  }
  return { date, ...(plan ? { plan } : {}) };
}

function datedSet(words: string[], states: ElementState[], critical = false): SetDef {
  return {
    words: [...words, 'at', 'date'],
    how: {
      parse: parseDated,
      resolve(node, c) {
        const n = node as DatedNode;
        const d = dataOf(c);
        if (isPending(d)) return [];
        const what = `${words.join(' ')} at date`;
        const view = planFor(c, d, n.plan ? c.text(n.plan) : undefined, what);
        if (!view) return [];
        const text = c.text(n.date);
        const t = dateMs(text);
        if (t === null) throw c.err('fourd.bad-date', c.site(), { text });
        const known = new Set(c.allIds() ?? []);
        return view.inState(states, t).filter((g) => (known.size === 0 || known.has(g)) && (!critical || view.taskOf(g, t)?.critical === true));
      },
    },
  };
}

const SETS: SetDef[] = [
  { words: ['late'], how: { live: { schedule: 'behind' } } },
  { words: ['ahead'], how: { live: { schedule: 'ahead' } } },
  { words: ['not', 'started'], how: { live: { schedule: 'future' } } },
  datedSet(['late'], ['behind']),
  datedSet(['ahead'], ['ahead']),
  datedSet(['not', 'started'], ['future']),
  // the dated forms of the core live sets, with the same meaning as while a schedule plays
  datedSet(['active'], ['active', 'behind']),
  datedSet(['completed'], ['complete', 'ahead']),
  datedSet(['critical'], ['active', 'behind'], true),
];

// ---------------------------------------------------------------- columns

const dataColumn = <T extends string | number | boolean>(f: (v: PlanView, g: string, t: number) => T | null): ColumnDef['get'] => (g, data) => {
  const d = data as FourdData;
  const v = currentView(d);
  return v ? f(v, g, d.date ?? v.defaultDate()) : null;
};

/** The plan the columns read: the named one, else the only loaded one; null when it cannot be told (the columns are then empty). */
function currentView(d: FourdData): PlanView | null {
  const names = registryPlanNames();
  const name = d.planName ?? (names.length === 1 ? names[0]! : null);
  const plan = name === null ? null : getPlan(name);
  return name !== null && plan ? viewOf(name, plan) : null;
}

const COLUMNS: ColumnDef[] = [
  { name: 'activity', kind: 'text', short: false, describe: 'The code of the activity the element belongs to.', get: dataColumn((v, g, t) => v.taskOf(g, t)?.code ?? null) },
  { name: 'percent', kind: 'number', short: false, describe: 'How far the element\'s work is at the data date, 0 to 100.', get: dataColumn((v, g, t) => v.percent(g, t)) },
  { name: 'plannedStart', kind: 'date', short: false, describe: 'The planned start of its activity, YYYY-MM-DD.', get: dataColumn((v, g, t) => (v.plan.style.view === 'actual' ? null : v.taskOf(g, t) ? isoDay(v.taskOf(g, t)!.start) : null)) },
  { name: 'plannedFinish', kind: 'date', short: false, describe: 'The planned finish of its activity, YYYY-MM-DD.', get: dataColumn((v, g, t) => (v.plan.style.view === 'actual' ? null : v.taskOf(g, t) ? isoDay(v.taskOf(g, t)!.end) : null)) },
  { name: 'actualStart', kind: 'date', short: false, describe: 'The actual start (only in a plan built from the actual dates), YYYY-MM-DD.', get: dataColumn((v, g, t) => (v.plan.style.view === 'actual' && v.taskOf(g, t) ? isoDay(v.taskOf(g, t)!.start) : null)) },
  { name: 'actualFinish', kind: 'date', short: false, describe: 'The actual finish (only in a plan built from the actual dates), YYYY-MM-DD.', get: dataColumn((v, g, t) => (v.plan.style.view === 'actual' && v.taskOf(g, t) ? isoDay(v.taskOf(g, t)!.end) : null)) },
  { name: 'state', kind: 'text', short: false, describe: 'future, existing, active, complete, removed, behind or ahead at the data date.', get: dataColumn((v, g, t) => v.state(g, t)) },
  { name: 'late', kind: 'yesno', short: false, describe: 'Behind its plan at the data date (a plan built for the variance view).', get: dataColumn((v, g, t) => (v.state(g, t) === null ? null : v.state(g, t) === 'behind')) },
  { name: 'ahead', kind: 'yesno', short: false, describe: 'Ahead of its plan at the data date.', get: dataColumn((v, g, t) => (v.state(g, t) === null ? null : v.state(g, t) === 'ahead')) },
  { name: 'notStarted', kind: 'yesno', short: false, describe: 'Work on the element has not started at the data date.', get: dataColumn((v, g, t) => (v.state(g, t) === null ? null : v.state(g, t) === 'future')) },
  { name: 'critical', kind: 'yesno', short: false, describe: 'Is its activity on the critical path?', get: dataColumn((v, g, t) => v.taskOf(g, t)?.critical ?? null) },
  { name: 'siteProgress', kind: 'yesno', short: false, describe: 'Site progress records changed its activity (dates or percent come from the field, not from P6).', get: dataColumn((v, g, t) => (v.taskOf(g, t) ? v.taskOf(g, t)!.site === true : null)) },
  { name: 'float', kind: 'number', short: false, describe: 'The float of its activity in days; empty: the plan does not carry it.', get: () => null },
];

// ---------------------------------------------------------------- activities

const activities: CollectionDef<ActivityRow> = {
  item: 'activity',
  plural: 'activities',
  filter: 'criteria',
  fields: [
    { name: 'code', kind: 'text', describe: 'the activity code', get: (r) => r.code },
    { name: 'name', kind: 'text', describe: 'the name', get: (r) => r.name },
    { name: 'percent', kind: 'number', describe: 'how far it is at the data date, 0 to 100', get: (r) => r.percent },
    { name: 'plannedStart', kind: 'date', describe: 'planned start, YYYY-MM-DD', get: (r) => r.plannedStart },
    { name: 'plannedFinish', kind: 'date', describe: 'planned finish, YYYY-MM-DD', get: (r) => r.plannedFinish },
    { name: 'actualStart', kind: 'date', describe: 'actual start, YYYY-MM-DD', get: (r) => r.actualStart },
    { name: 'actualFinish', kind: 'date', describe: 'actual finish, YYYY-MM-DD', get: (r) => r.actualFinish },
    { name: 'status', kind: 'text', describe: 'not started, in progress or complete', get: (r) => r.status },
    { name: 'critical', kind: 'yesno', describe: 'is it on the critical path', get: (r) => r.critical },
    { name: 'siteProgress', kind: 'yesno', describe: 'do site progress records change it', get: (r) => r.site },
    { name: 'float', kind: 'number', describe: 'float in days (empty: not in the plan)', get: (r) => r.float },
  ],
  orders: { plannedStart: (rows) => [...(rows as ActivityRow[])].sort((a, b) => (a.plannedStart ?? a.actualStart ?? '').localeCompare(b.plannedStart ?? b.actualStart ?? '') || a.code.localeCompare(b.code, 'en', { numeric: true })) },
  defaultOrder: 'plannedStart',
  rows(c) {
    const d = dataOf(c);
    if (isPending(d)) return d;
    const view = planFor(c, d, undefined, 'repeat for each activity');
    if (!view) return [];
    return activityRows(view, d.date ?? view.defaultDate());
  },
  key: (r) => `fourd:${r.code}`,
  elements: (r) => r.members,
  label: (r) => `${r.code} ${r.name}`.trim(),
};

// ---------------------------------------------------------------- prepare

export function prepareFourd(need: ExtNeed, host: ExtHost): ExtData | Unavailable {
  if (!host.model) return { unavailable: 'no model is open', hint: 'Open a model, then run the script again.' };
  const planName = typeof need.options.plan === 'string' ? need.options.plan : null;
  let date: number | null = null;
  if (typeof need.options.date === 'string') {
    date = dateMs(need.options.date);
    if (date === null) return { unavailable: `\`${need.options.date}\` is not a date`, hint: 'Write it as year-month-day, like use fourd date "2027-03-01".' };
  }
  if (planName !== null && !getPlan(planName)) {
    const names = registryPlanNames();
    return { unavailable: `there is no 4D plan called "${planName}"`, hint: names.length ? `The loaded plans are ${quoted(names)}.` : 'No plan is loaded: link a schedule in the 4D tab first.' };
  }
  const data: FourdData = { planName, date };
  registerColumns(host.model.scene, 'fourd', COLUMNS, data);
  return data;
}

// ---------------------------------------------------------------- the read operator fourd.stateAt (manifest: ext/ops.ts)

type StateAtParams = { date: string; plan?: { [key: string]: string }; planName?: string; state?: ElementState; limit?: number };
const STATES: readonly ElementState[] = ['existing', 'future', 'active', 'complete', 'removed', 'behind', 'ahead'];
const refuse = (message: string, code: 'bad_params' | 'poll_refused' = 'poll_refused'): OpOutcome => ({ ok: false, error: { code, message } });

/**
 * `fourd.stateAt`: the state of every element of a 4D plan on a date (`future`, `active`, `complete`, ...), as counts and, with `state`, the
 * elements in that state. The plan is a plan file (`xray-4d plan` makes one), so it runs headless; else the one the 4D tab built, by name when
 * several are loaded. Only elements that are in the model count.
 */
export const fourdStateAtImpl: OpImpl<StateAtParams> = {
  async execute(ctx, p): Promise<OpOutcome> {
    const t = dateMs(p.date);
    if (t === null) return refuse(`date: \`${p.date}\` is not a date; write it as year-month-day, like 2027-03-01`, 'bad_params');
    let plan: FourDPlan | null = null;
    let name = '';
    if (p.plan) {
      const f = await ctx.io.read(p.plan as never);
      try { plan = JSON.parse(new TextDecoder().decode(f.bytes)) as FourDPlan; } catch { return refuse(`plan: ${f.name} is not JSON`, 'bad_params'); }
      if (!plan || !Array.isArray(plan.elements) || !Array.isArray(plan.tasks) || !plan.window) return refuse(`plan: ${f.name} is not a 4D plan (xray-4d plan makes one)`, 'bad_params');
      name = f.name;
    } else {
      const names = registryPlanNames();
      name = p.planName ?? (names.length === 1 ? names[0]! : '');
      if (!name) return refuse(names.length ? `${names.length} 4D plans are loaded (${quoted(names)}): give planName.` : 'No 4D plan is loaded: give a plan file (plan), or link a schedule in the 4D tab first.');
      plan = getPlan(name);
      if (!plan) return refuse(`There is no 4D plan called "${name}".${names.length ? ` The loaded plans are ${quoted(names)}.` : ''}`);
    }
    const view = viewOf(name, plan);
    const known = ctx.model?.scene.byGlobalId;
    const counts: Record<string, number> = {};
    const listed: string[] = [];
    let notInModel = 0;
    for (const tl of plan.elements) {
      if (known && !known.has(tl.globalId)) { notInModel++; continue; }
      const s = view.state(tl.globalId, t)!;
      counts[s] = (counts[s] ?? 0) + 1;
      if (p.state === s) listed.push(tl.globalId);
    }
    const total = Object.values(counts).reduce((a, b) => a + b, 0);
    const limit = Math.max(1, Math.min(5000, Math.floor(p.limit ?? 500)));
    return {
      ok: true,
      value: { date: isoDay(t), plan: name, project: plan.schedule.project, counts, total, notInModel, ...(p.state ? { state: p.state, count: listed.length, truncated: listed.length > limit, elements: listed.slice(0, limit) } : {}) },
      summary: `On ${isoDay(t)}: ${STATES.filter((s) => counts[s]).map((s) => `${counts[s]} ${s}`).join(', ') || 'no elements of the model are in the plan'}`,
      facts: { total, notInModel, ...Object.fromEntries(Object.entries(counts)) },
    };
  },
};

// ---------------------------------------------------------------- help, grammar, messages

const HELP: HelpEntry[] = [
  { id: 'fourd.live', group: '4D schedule', syntax: 'late | ahead | not started', summary: 'Elements that are behind, ahead of or not yet started in the schedule that plays now. Known only while it plays: use them in `tint`, `select` and the like, not in a count.', example: 'at date "2027-03-01"\n  tint late red' },
  { id: 'fourd.dated', group: '4D schedule', syntax: 'active | completed | critical | late | ahead | not started at date "YYYY-MM-DD" [of plan "Name"]', summary: 'The same, worked out for a date of the plan, so they can be counted and looped over.', example: 'caption the count of (late at date "2027-03-01") & " elements late" for 2 seconds' },
  { id: 'fourd.activities', group: '4D schedule', syntax: 'repeat for each activity in activities [where <filter>]', summary: 'Visit each activity of the plan, earliest first. `it` is the elements of the activity; read code, name, percent, plannedStart, plannedFinish, status, critical with `the <field> of it`.', example: 'repeat for each activity in activities where critical = true\n  isolate it\n  caption the name of it for 2 seconds\nend repeat' },
  { id: 'fourd.gantt', group: '4D schedule', syntax: 'gantt expand | collapse | strip | off', summary: 'The Gantt of the film while a schedule plays. `expand` opens the compact Gantt panel along the bottom (rows around the current activities, the date line moving), `collapse` folds it to its header, `strip` shows the thin band, `off` hides it. It takes no time and is part of a recorded film. The style option `gantt` (4D tab, Style) sets how the film starts; a recording made from the viewer starts as the Gantt panel of the 4D tab was (open or collapsed).', example: 'schedule "Tower A"\ngantt expand\nwait 20 seconds\ngantt collapse' },
  { id: 'fourd.inactive', group: '4D schedule', syntax: 'inactive desaturate N percent | inactive off', summary: 'How grey the inactive work is drawn while a schedule plays: the built work (and, in a ghost view, the work not yet started) loses N percent of its colour while other work is active. The active work keeps its colour and its glow. It takes no time and is part of a recorded film. The style option `desaturateInactive` (4D tab, Style) sets how the film starts; `inactive off` is 0 percent.', example: 'schedule "Tower A"\ninactive desaturate 70 percent\nwait 20 seconds\ninactive off' },
  { id: 'fourd.tempworks', group: '4D schedule', syntax: 'temporary works off | on | see-through [N percent]', summary: 'The scaffolding, falsework and formwork of the film: `off` leaves them out, `on` draws them as designed, `see-through 40 percent` draws them at 40 percent opacity (0 is invisible, 100 solid; without a number, the opacity of the style, 40 percent unless set). It takes no time and is part of a recorded film. The style options `temporaryWorks` and `temporaryWorksOpacity` (4D tab, Style) set how the film starts.', example: 'schedule "Tower A"\ntemporary works see-through 40 percent\nwait 20 seconds\ntemporary works off' },
  { id: 'fourd.use', group: '4D schedule', syntax: 'use fourd plan "Name" [date "YYYY-MM-DD"]', summary: 'Choose the plan (needed when several are loaded) and the date the columns fourd.percent, fourd.state and the others are read at (default: the data date).', example: 'use fourd plan "Tower A"' },
  { id: 'fourd.columns', group: '4D schedule', syntax: 'fourd.percent | fourd.state | fourd.activity | fourd.late | fourd.critical | ...', summary: 'Columns of every element for criteria and `tint ... by`: activity, percent, plannedStart, plannedFinish, actualStart, actualFinish, state, late, ahead, notStarted, critical, siteProgress, float.', example: 'use fourd plan "Tower A"\nselect where fourd.percent < 50' },
];

const EBNF = `GanttStmt     ::= "gantt" ( "expand" | "collapse" | "strip" | "off" )
InactiveStmt  ::= "inactive" ( "desaturate" Number "percent"? | "off" )
TempWorksStmt ::= "temporary" "works" ( "off" | "on" | "see-through" ( Number "percent"? )? )
StateSet      ::= StateWord ( "at" "date" String )? ( "of" "plan" String )?
StateWord     ::= "active" | "completed" | "critical" | "late" | "ahead" | "not" "started"
FourdOption   ::= "plan" String | "date" String
FourdLoop     ::= "repeat" "for" "each" "activity" "in" "activities" ( "where" Criteria )? ( "in" "order" "of" ( "plannedStart" | "code" | "name" | "percent" | "status" ) ( "descending" )? )?
FourdColumn   ::= "fourd.activity" | "fourd.percent" | "fourd.plannedStart" | "fourd.plannedFinish" | "fourd.actualStart" | "fourd.actualFinish" | "fourd.state" | "fourd.late" | "fourd.ahead" | "fourd.notStarted" | "fourd.critical" | "fourd.siteProgress" | "fourd.float"`;

interface GanttNode { mode: 'expand' | 'collapse' | 'strip' | 'off' }
interface InactiveNode { percent?: Num; off: boolean; at: Span }
interface TempWorksNode { mode: 'off' | 'on' | 'alpha'; opacity?: Num; at: Span }
const tokSpan = (t: Tok): Span => ({ line: t.line, col: t.col, end: t.end });
const wordOf = (t: Tok | undefined): string => (t && t.type === 'word' ? t.text.toLowerCase() : '');
/** A percent argument: a number (or expression) and an optional `percent` / `%`. */
function percentArg(p: ParseCtx): Num {
  const n = p.expr();
  if (p.cursor.word() === 'percent') p.cursor.next();
  else p.cursor.eatPunct('%');
  return n;
}
const GANTT_MODES = ['expand', 'collapse', 'strip', 'off'] as const;

export const FOURD_EXTENSION: ScriptExtension = {
  ns: 'fourd',
  implicit: true,
  title: '4D schedule',
  summary: 'The 4D plan: schedule, at, the live sets active, completed, critical, late, ahead and not started, and the activities.',
  options: [
    {
      name: 'plan',
      plural: 'plans',
      once: 'reads one plan',
      usage: 'use fourd plan "Tower A"',
      parse(p: ParseCtx): string {
        const t = p.cursor.peek();
        if (!t || t.type !== 'string') throw p.fail('syntax.expected-word', { word: '"the plan name"', after: '`plan`' }, t);
        return p.cursor.next().text;
      },
    },
    {
      name: 'date',
      plural: 'dates',
      once: 'reads the plan at one date',
      usage: 'use fourd date "2027-03-01"',
      parse(p: ParseCtx): string {
        const t = p.cursor.peek();
        if (!t || t.type !== 'string') throw p.fail('syntax.expected-word', { word: '"YYYY-MM-DD"', after: '`date`' }, t);
        return p.cursor.next().text;
      },
    },
  ],
  statements: [
    {
      word: 'gantt',
      kind: 'fourd.gantt',
      usage: 'gantt expand | collapse | strip | off',
      parse(p: ParseCtx): GanttNode {
        const t = p.cursor.peek();
        const w = t && t.type === 'word' ? t.text.toLowerCase() : '';
        if (!(GANTT_MODES as readonly string[]).includes(w)) throw p.fail('syntax.expected-word', { word: '`expand`, `collapse`, `strip` or `off`', after: '`gantt`' }, t);
        p.cursor.next();
        p.end([], 'A gantt statement is `gantt expand`, `gantt collapse`, `gantt strip` or `gantt off`.');
        return { mode: w as GanttNode['mode'] };
      },
      compile(node, c, t) {
        c.emit({ kind: 'gantt', at: t, dur: 0, mode: (node as GanttNode).mode }, c.site());
        return t;
      },
    },
    {
      word: 'inactive',
      kind: 'fourd.inactive',
      usage: 'inactive desaturate N percent | inactive off',
      parse(p: ParseCtx): InactiveNode {
        const first = p.cursor.peek();
        const w = wordOf(first);
        if (w === 'off' || w === 'normal') {
          p.cursor.next();
          p.end([], 'An inactive statement is `inactive desaturate 70 percent` or `inactive off`.');
          return { off: true, at: tokSpan(first!) };
        }
        if (w !== 'desaturate') throw p.fail('syntax.expected-word', { word: '`desaturate N percent` or `off`', after: '`inactive`' }, first);
        p.cursor.next();
        const at = tokSpan(first!);
        const t = p.cursor.peek();
        if (!t) throw p.fail('syntax.expected-word', { word: 'how many percent, like 70', after: '`inactive desaturate`' }, p.cursor.last());
        const percent = percentArg(p);
        p.end([], 'An inactive statement is `inactive desaturate 70 percent` or `inactive off`.');
        return { percent, off: false, at };
      },
      compile(node, c, t) {
        const n = node as InactiveNode;
        const pct = n.off || !n.percent ? 0 : c.num(n.percent);
        if (!(pct >= 0 && pct <= 100)) throw c.err('fourd.bad-percent', n.at, { what: 'inactive desaturate', value: String(pct) });
        c.emit({ kind: 'inactive', at: t, dur: 0, percent: Math.round(pct) }, n.at);
        return t;
      },
    },
    {
      word: 'temporary',
      kind: 'fourd.tempworks',
      usage: 'temporary works off | on | see-through [N percent]',
      parse(p: ParseCtx): TempWorksNode {
        const works = p.cursor.peek();
        if (wordOf(works) !== 'works') throw p.fail('syntax.expected-word', { word: '`works`', after: '`temporary`' }, works ?? p.cursor.last());
        p.cursor.next();
        const at = tokSpan(works!);
        const t = p.cursor.peek();
        let w = wordOf(t);
        if (w === 'see' && p.cursor.peek(1)?.text === '-' && wordOf(p.cursor.peek(2)) === 'through') { p.cursor.next(); p.cursor.next(); p.cursor.next(); w = 'see-through'; }
        else if (w === 'see-through' || w === 'seethrough' || w === 'alpha') p.cursor.next();
        else if (w === 'off' || w === 'on') p.cursor.next();
        else throw p.fail('syntax.expected-word', { word: '`off`, `on` or `see-through`', after: '`temporary works`' }, t ?? p.cursor.last());
        if (w === 'off' || w === 'on') {
          p.end([], 'A temporary works statement is `temporary works off`, `temporary works on` or `temporary works see-through 40 percent`.');
          return { mode: w, at };
        }
        const more = p.cursor.peek();
        let opacity: Num | undefined;
        if (more) opacity = percentArg(p);
        p.end([], 'A temporary works statement is `temporary works off`, `temporary works on` or `temporary works see-through 40 percent`.');
        return { mode: 'alpha', ...(opacity ? { opacity } : {}), at };
      },
      compile(node, c, t) {
        const n = node as TempWorksNode;
        const op = n.opacity ? c.num(n.opacity) : undefined;
        if (op !== undefined && !(op >= 0 && op <= 100)) throw c.err('fourd.bad-percent', n.at, { what: 'temporary works see-through', value: String(op) });
        c.emit({ kind: 'tempWorks', at: t, dur: 0, mode: n.mode, ...(op !== undefined ? { opacity: Math.round(op) } : {}) }, n.at);
        return t;
      },
    },
  ],
  sets: SETS,
  collections: [activities as CollectionDef<unknown>],
  columns: COLUMNS,
  prepare: prepareFourd,
  diagnostics: {
    'fourd.pending': { severity: 'info', message: 'The plan is read when the script runs, so `{what}` is not checked yet.', hint: 'Press Run, or Check with data, to read it now.' },
    'fourd.which-plan': { severity: 'error', message: '`{what}` needs one plan, and {count} are loaded ({list}).', hint: 'Say which at the top: use fourd plan {first}.' },
    'fourd.no-plan': { severity: 'error', message: '`{what}` needs a 4D plan, and none is loaded.', hint: 'Link a schedule in the 4D tab, then run the script again.' },
    'fourd.plan-unknown': { severity: 'error', message: 'There is no 4D plan called "{name}".', hint: '{list}' },
    'fourd.bad-percent': { severity: 'error', message: '`{what}` takes a percent from 0 to 100, and {value} is outside it.', hint: 'Write it like {what} 70 percent.' },
    'fourd.bad-date': { severity: 'error', message: '`{text}` is not a date.', hint: 'Write it as year-month-day in double quotes, like at date "2027-03-01".' },
  },
  help: HELP,
  // No `examples`: the Script tab lists them in its example menu and compiles each one without a model, where these scripts can only say "worked out when the script runs". The help entries carry the examples.
  grammar: { ebnf: EBNF, keywords: ['schedule', 'at', 'gantt', 'expand', 'collapse', 'strip', 'active', 'completed', 'critical', 'late', 'ahead', 'not', 'started', 'activity', 'activities', 'plan', 'date', 'inactive', 'desaturate', 'percent', 'temporary', 'works', 'on', 'off', 'see-through', 'see', 'through'] },
};
