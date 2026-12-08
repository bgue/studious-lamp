// The data of the fourd extension: the plan a script means, the state of every element at a date, and the rows of the collection
// `activities`. Pure; the plans come from the registry of src/anim/fourd/plans.ts.

import { stateAt } from '../../../fourd/timeline';
import type { ElementState, ElementTimeline, FourDPlan, PlanTask } from '../../../../schedule/types';

const DAY = 86400000;

/** Plan time (ms, local read as UTC) of an ISO date `YYYY-MM-DD`, with an optional `THH:MM[:SS]`; null when it is not a real date. */
export function dateMs(text: string): number | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?)?$/.exec(text.trim());
  if (!m) return null;
  const [y, mo, d, h, mi, se] = [m[1], m[2], m[3], m[4] ?? '0', m[5] ?? '0', m[6] ?? '0'].map(Number) as [number, number, number, number, number, number];
  const ms = Date.UTC(y, mo - 1, d, h, mi, se);
  const back = new Date(ms);
  if (back.getUTCFullYear() !== y || back.getUTCMonth() !== mo - 1 || back.getUTCDate() !== d || h > 23 || mi > 59 || se > 59) return null;
  return ms;
}

export const isoDay = (ms: number): string => {
  const d = new Date(ms);
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}-${String(d.getUTCDate()).padStart(2, '0')}`;
};

/** What a script can ask of one plan, indexed once. */
export class PlanView {
  readonly byGid = new Map<string, ElementTimeline>();
  readonly tasks = new Map<string, PlanTask>();
  /** GlobalIds per task code (the elements whose timeline names the task). */
  readonly members = new Map<string, string[]>();

  constructor(readonly name: string, readonly plan: FourDPlan) {
    for (const t of plan.tasks) this.tasks.set(t.code, t);
    for (const tl of plan.elements) {
      this.byGid.set(tl.globalId, tl);
      const seen = new Set<string>();
      for (const iv of tl.intervals) {
        if (!iv.task || seen.has(iv.task)) continue;
        seen.add(iv.task);
        (this.members.get(iv.task) ?? this.members.set(iv.task, []).get(iv.task)!).push(tl.globalId);
      }
    }
  }

  /** The date the columns are read at when the script names none: the data date of the schedule, else the start of the window. */
  defaultDate(): number {
    return (this.plan.schedule.dataDate ? dateMs(this.plan.schedule.dataDate) : null) ?? this.plan.window["from"];
  }

  state(gid: string, t: number): ElementState | null {
    const tl = this.byGid.get(gid);
    return tl ? stateAt(tl, t).state : null;
  }

  /** The elements in a state at a plan time, in the order of the plan. */
  inState(states: readonly ElementState[], t: number): string[] {
    const out: string[] = [];
    for (const tl of this.plan.elements) if (states.includes(stateAt(tl, t).state)) out.push(tl.globalId);
    return out;
  }

  /** The task an element is in at `t`: its latest interval's task, else the task of its first interval. */
  taskOf(gid: string, t: number): PlanTask | null {
    const tl = this.byGid.get(gid);
    if (!tl) return null;
    const iv = stateAt(tl, t).interval ?? tl.intervals[0];
    return iv?.task ? this.tasks.get(iv.task) ?? null : null;
  }

  /** How far the element's work is at `t`, percent: 100 once complete, 0 before it starts, in between by the task's dates. */
  percent(gid: string, t: number): number | null {
    const tl = this.byGid.get(gid);
    if (!tl) return null;
    const { state, interval } = stateAt(tl, t);
    if (state === 'complete' || state === 'ahead' || state === 'existing' || state === 'removed') return 100;
    if (state === 'future') return 0;
    if (!interval) return 0;
    const span = Math.max(1, interval.to - interval.from);
    return Math.round(Math.min(1, Math.max(0, (t - interval.from) / span)) * 1000) / 10;
  }
}

export interface ActivityRow {
  code: string;
  name: string;
  percent: number;
  plannedStart: string | null;
  plannedFinish: string | null;
  actualStart: string | null;
  actualFinish: string | null;
  status: 'not started' | 'in progress' | 'complete';
  critical: boolean;
  /** Site progress records changed its dates or percent. */
  site: boolean;
  /** Not carried by the plan. */
  float: number | null;
  members: string[];
}

export function activityRows(v: PlanView, t: number): ActivityRow[] {
  const actual = v.plan.style.view === 'actual';
  return [...v.plan.tasks]
    .sort((a, b) => a.start - b.start || (a.code < b.code ? -1 : 1))
    .map((k) => {
      const span = Math.max(1, k.end - k.start);
      const percent = k.milestone ? (t >= k.end ? 100 : 0) : Math.round(Math.min(1, Math.max(0, (t - k.start) / span)) * 1000) / 10;
      return {
        code: k.code, name: k.name, percent,
        plannedStart: actual ? null : isoDay(k.start), plannedFinish: actual ? null : isoDay(k.end),
        actualStart: actual ? isoDay(k.start) : null, actualFinish: actual ? isoDay(k.end) : null,
        status: percent >= 100 ? 'complete' : percent > 0 ? 'in progress' : 'not started',
        critical: k.critical, site: k.site === true, float: null, members: v.members.get(k.code) ?? [],
      };
    });
}

export const DAY_MS = DAY;
