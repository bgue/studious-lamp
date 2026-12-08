// The Gantt chart of the 4D tab, pure parts (no DOM): the activities with their WBS, baseline and progress, the grouped and filtered rows,
// the time scale (zoom, pan, fit, axis ticks), the virtualised row window, hit testing from a point to a bar, selection sync helpers and
// the rows the film's compact panel shows around the current date. The interactive panel (src/map4d/ganttPanel.ts) and the film HUD
// (src/anim/hud/ganttPanel.ts) draw what these functions lay out. Times are plan times: ms of the local wall time read as UTC.

import type { FourDPlan, PlanTask, Schedule, ScheduleTask } from './types';
import { actualSpan, plannedSpan, parseLocal } from './planTime';

export const DAY_MS = 86400000;

// ---------------------------------------------------------------- the activities

export interface GanttActivity {
  code: string;
  name: string;
  /** WBS short names from the top down; empty: no WBS. */
  wbsPath: string[];
  start: number;
  end: number;
  milestone: boolean;
  critical: boolean;
  /** Linked elements. */
  elements: number;
  trade?: string;
  /** Baseline dates (the baseline schedule's) when a baseline is set and has the activity. */
  baseStart?: number;
  baseEnd?: number;
  /** Actual dates (site progress laid over the schedule included). */
  actualStart?: number;
  actualEnd?: number;
  /** 0..100. */
  percent?: number;
  floatHours?: number;
  /** Its dates or percent come from site progress records. */
  site?: boolean;
  notModelled?: boolean;
}

const pctOf = (t: ScheduleTask): number | undefined => (t.percentComplete !== undefined ? Math.max(0, Math.min(100, t.percentComplete)) : t.status === 'complete' ? 100 : t.status === 'notStarted' ? 0 : undefined);

/**
 * The activities of a plan with what the schedule adds: WBS path, float, percent complete and actual dates from `schedule` (pass the
 * schedule with the site progress laid over it so the progress shows), the baseline dates from `baseline`. The bar is the plan task's
 * span (what the film plays) unless a baseline replaced the planned dates there: then it is the schedule's own span and the baseline
 * is the thin bar below it.
 */
export function ganttActivities(plan: FourDPlan, schedule: Schedule | null, baseline?: Schedule | null): GanttActivity[] {
  const byCode = new Map((schedule?.tasks ?? []).map((t) => [t.code, t]));
  const baseByCode = new Map((baseline?.tasks ?? []).map((t) => [t.code, t]));
  const dd = parseLocal(schedule?.project.dataDate);
  const out: GanttActivity[] = [];
  for (const k of plan.tasks) {
    const t = byCode.get(k.code);
    const b = baseByCode.get(k.code);
    let start = k.start;
    let end = k.end;
    if (t && b) {
      const own = plan.style.view === 'actual' ? actualSpan(t, dd) : plannedSpan(t);
      if (own) { start = own.start; end = k.milestone ? own.start : own.end; }
    }
    const a: GanttActivity = { code: k.code, name: k.name, wbsPath: t?.wbsPath ?? [], start, end, milestone: k.milestone, critical: k.critical, elements: k.elements };
    if (k.trade !== undefined) a.trade = k.trade;
    if (k.site) a.site = true;
    if (k.notModelled) a.notModelled = true;
    if (t) {
      const p = pctOf(t);
      if (p !== undefined) a.percent = p;
      if (t.totalFloatHours !== undefined) a.floatHours = t.totalFloatHours;
      const as = parseLocal(t.dates.actualStart);
      const ae = parseLocal(t.dates.actualEnd);
      if (as !== undefined) a.actualStart = as;
      if (ae !== undefined) a.actualEnd = ae;
    }
    if (b) {
      const sp = plannedSpan(b);
      if (sp) { a.baseStart = sp.start; a.baseEnd = k.milestone ? sp.start : sp.end; }
    }
    out.push(a);
  }
  return out;
}

// ---------------------------------------------------------------- rows (WBS groups, filter)

export interface GanttRow {
  kind: 'group' | 'task';
  /** Unique: `wbs:A/L1` for a group, `task:CODE`. */
  key: string;
  depth: number;
  label: string;
  /** The span of the row: the task's, or all tasks under the group. */
  start: number;
  end: number;
  /** Tasks under a group (after the filter); 1 for a task. */
  count: number;
  collapsed?: boolean;
  act?: GanttActivity;
}

export interface RowOptions {
  /** Keys of the groups that are collapsed. */
  collapsed?: ReadonlySet<string>;
  /** Text over code and name (case-insensitive, all words must occur). */
  filter?: string;
  onlyCritical?: boolean;
  onlyWithElements?: boolean;
}

const natural = (a: string, b: string): number => a.localeCompare(b, undefined, { numeric: true });

export function matchesFilter(a: GanttActivity, o: RowOptions): boolean {
  if (o.onlyCritical && !a.critical) return false;
  if (o.onlyWithElements && a.elements <= 0) return false;
  const words = (o.filter ?? '').toLowerCase().split(/\s+/).filter(Boolean);
  if (words.length) {
    const hay = `${a.code} ${a.name}`.toLowerCase();
    for (const w of words) if (!hay.includes(w)) return false;
  }
  return true;
}

interface Node { key: string; label: string; children: Map<string, Node>; tasks: GanttActivity[]; start: number; end: number; count: number }

/** The flat rows to show: groups by WBS (each group, then its sub-groups and its activities), collapsed groups without their content. */
export function buildRows(acts: readonly GanttActivity[], o: RowOptions = {}): GanttRow[] {
  const root: Node = { key: '', label: '', children: new Map(), tasks: [], start: Infinity, end: -Infinity, count: 0 };
  for (const a of acts) {
    if (!matchesFilter(a, o)) continue;
    let n = root;
    const path = a.wbsPath.length ? a.wbsPath : ['No WBS'];
    path.forEach((seg, i) => {
      let c = n.children.get(seg);
      if (!c) { c = { key: `wbs:${path.slice(0, i + 1).join('/')}`, label: seg, children: new Map(), tasks: [], start: Infinity, end: -Infinity, count: 0 }; n.children.set(seg, c); }
      c.start = Math.min(c.start, a.start); c.end = Math.max(c.end, a.end); c.count++;
      n = c;
    });
    n.tasks.push(a);
  }
  const forced = (o.filter ?? '').trim() !== '';
  const rows: GanttRow[] = [];
  const walk = (n: Node, depth: number): void => {
    const kids = [...n.children.values()].sort((a, b) => a.start - b.start || natural(a.label, b.label));
    const tasks = n.tasks.slice().sort((a, b) => a.start - b.start || a.end - b.end || natural(a.code, b.code));
    for (const c of kids) {
      const collapsed = !forced && !!o.collapsed?.has(c.key);
      rows.push({ kind: 'group', key: c.key, depth, label: c.label, start: c.start, end: c.end, count: c.count, collapsed });
      if (!collapsed) walk(c, depth + 1);
    }
    for (const a of tasks) rows.push({ kind: 'task', key: `task:${a.code}`, depth, label: `${a.code}  ${a.name}`, start: a.start, end: a.end, count: 1, act: a });
  };
  walk(root, 0);
  return rows;
}

/** Keys of every group of `acts` (for "collapse all"). */
export function groupKeys(acts: readonly GanttActivity[]): string[] {
  const keys = new Set<string>();
  for (const a of acts) {
    const path = a.wbsPath.length ? a.wbsPath : ['No WBS'];
    for (let i = 0; i < path.length; i++) keys.add(`wbs:${path.slice(0, i + 1).join('/')}`);
  }
  return [...keys];
}

/** The time range the rows cover, padded a little (null: nothing). */
export function rowsRange(rows: readonly GanttRow[]): [number, number] | null {
  let a = Infinity;
  let b = -Infinity;
  for (const r of rows) { if (r.start < a) a = r.start; if (r.end > b) b = r.end; }
  return a <= b ? [a, b] : null;
}

// ---------------------------------------------------------------- the virtual window

/** Rows [first, last) to draw for a scroll position (`overscan` rows more on each side). */
export function visibleWindow(scrollTop: number, viewH: number, rowH: number, n: number, overscan = 2): { first: number; last: number } {
  if (n <= 0 || viewH <= 0 || rowH <= 0) return { first: 0, last: 0 };
  const first = Math.min(n, Math.max(0, Math.floor(scrollTop / rowH) - overscan));
  const last = Math.min(n, Math.ceil((scrollTop + viewH) / rowH) + overscan);
  return { first, last: Math.max(first, last) };
}

export const maxScroll = (n: number, viewH: number, rowH: number): number => Math.max(0, n * rowH - viewH);

/** The scroll position that brings row `index` into view (null when it already is). `margin` rows stay free around it. */
export function scrollToRow(index: number, scrollTop: number, viewH: number, rowH: number, n: number, margin = 1): number | null {
  const top = index * rowH;
  const bottom = top + rowH;
  const lo = scrollTop + margin * rowH;
  const hi = scrollTop + viewH - margin * rowH;
  if (top >= lo && bottom <= hi) return null;
  const want = top < lo ? top - margin * rowH : bottom + margin * rowH - viewH;
  return Math.max(0, Math.min(maxScroll(n, viewH, rowH), want));
}

/** Row indices of the activities with these codes (rows of tasks only). */
export function rowsForCodes(rows: readonly GanttRow[], codes: ReadonlySet<string>): number[] {
  const out: number[] = [];
  rows.forEach((r, i) => { if (r.kind === 'task' && r.act && codes.has(r.act.code)) out.push(i); });
  return out;
}

/** The row under a y (px from the top of the rows area, scroll included), or -1. */
export const rowAt = (y: number, rowH: number, n: number): number => { const i = Math.floor(y / rowH); return y >= 0 && i >= 0 && i < n ? i : -1; };

// ---------------------------------------------------------------- the time scale

export interface TimeScale {
  /** Plan time at x = 0. */
  t0: number;
  /** Pixels per millisecond. */
  ppms: number;
}

export const MIN_PX_PER_DAY = 0.4;
export const MAX_PX_PER_DAY = 160;
const pxPerDay = (s: TimeScale): number => s.ppms * DAY_MS;
export const xOf = (s: TimeScale, ms: number): number => (ms - s.t0) * s.ppms;
export const timeAt = (s: TimeScale, x: number): number => s.t0 + x / s.ppms;
export const scalePxPerDay = pxPerDay;

const clampPpd = (p: number): number => Math.max(MIN_PX_PER_DAY, Math.min(MAX_PX_PER_DAY, p));

/** A scale that shows [from, to] across `width` px (with `padPx` free at each end). */
export function fitScale(from: number, to: number, width: number, padPx = 12): TimeScale {
  const span = Math.max(DAY_MS, to - from);
  const ppd = clampPpd(((Math.max(40, width) - 2 * padPx) / span) * DAY_MS);
  const ppms = ppd / DAY_MS;
  return { t0: from - padPx / ppms, ppms };
}

/** Zoom by `factor` keeping the time under `anchorX` where it is. */
export function zoomAt(s: TimeScale, anchorX: number, factor: number): TimeScale {
  const t = timeAt(s, anchorX);
  const ppd = clampPpd(pxPerDay(s) * factor);
  const ppms = ppd / DAY_MS;
  return { t0: t - anchorX / ppms, ppms };
}

/** Pan by `dx` px (positive: content moves right). */
export const panBy = (s: TimeScale, dx: number): TimeScale => ({ t0: s.t0 - dx / s.ppms, ppms: s.ppms });

export type ZoomPreset = 'fit' | 'weeks' | 'months';
/** Pixels per day of the weeks and months presets. */
export const PRESET_PPD: Record<'weeks' | 'months', number> = { weeks: 24, months: 4 };

/** The scale of a preset: fit the range, or a fixed density centred on `centre` (a plan time). */
export function presetScale(p: ZoomPreset, range: readonly [number, number], width: number, centre: number): TimeScale {
  if (p === 'fit') return fitScale(range[0], range[1], width);
  const ppms = PRESET_PPD[p] / DAY_MS;
  return { t0: centre - width / 2 / ppms, ppms };
}

/**
 * While the film plays: keep the date line in view. Returns the scale unchanged when `date` is inside the middle of the view, else one that puts
 * the line at `at` (a fraction of the width, default 0.3).
 */
export function followDate(s: TimeScale, date: number, width: number, at = 0.3, edge = 0.1): TimeScale {
  const x = xOf(s, date);
  if (x >= width * edge && x <= width * (1 - edge)) return s;
  return { t0: date - (width * at) / s.ppms, ppms: s.ppms };
}

export interface Tick { x: number; label?: string; major: boolean }
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** Axis ticks for a scale and a width: day ticks when zoomed in, weeks, months, then quarters and years. Labelled where they fit. */
export function axisTicks(s: TimeScale, width: number): Tick[] {
  const ppd = pxPerDay(s);
  const from = timeAt(s, -40);
  const to = timeAt(s, width + 40);
  const out: Tick[] = [];
  const d0 = new Date(from);
  if (ppd >= 12) {
    // days; label the day number, months major
    let t = Date.UTC(d0.getUTCFullYear(), d0.getUTCMonth(), d0.getUTCDate());
    for (; t <= to; t += DAY_MS) {
      const d = new Date(t);
      const first = d.getUTCDate() === 1;
      out.push({ x: xOf(s, t), major: first, label: first ? `${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}` : ppd >= 22 || d.getUTCDay() === 1 ? String(d.getUTCDate()) : undefined } as Tick);
    }
  } else if (ppd >= 2.2) {
    // weeks (Monday ticks), months major
    let t = Date.UTC(d0.getUTCFullYear(), d0.getUTCMonth(), d0.getUTCDate());
    t -= ((new Date(t).getUTCDay() + 6) % 7) * DAY_MS;
    for (; t <= to; t += 7 * DAY_MS) out.push({ x: xOf(s, t), major: false });
    let m = Date.UTC(d0.getUTCFullYear(), d0.getUTCMonth(), 1);
    for (; m <= to; m = Date.UTC(new Date(m).getUTCFullYear(), new Date(m).getUTCMonth() + 1, 1)) {
      const d = new Date(m);
      out.push({ x: xOf(s, m), major: true, label: `${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}` });
    }
  } else if (ppd >= 0.7) {
    let m = Date.UTC(d0.getUTCFullYear(), d0.getUTCMonth(), 1);
    for (; m <= to; m = Date.UTC(new Date(m).getUTCFullYear(), new Date(m).getUTCMonth() + 1, 1)) {
      const d = new Date(m);
      out.push({ x: xOf(s, m), major: d.getUTCMonth() === 0, label: d.getUTCMonth() === 0 ? String(d.getUTCFullYear()) : MONTHS[d.getUTCMonth()]! });
    }
  } else {
    let y = Date.UTC(d0.getUTCFullYear(), Math.floor(d0.getUTCMonth() / 3) * 3, 1);
    for (; y <= to; y = Date.UTC(new Date(y).getUTCFullYear(), new Date(y).getUTCMonth() + 3, 1)) {
      const d = new Date(y);
      out.push({ x: xOf(s, y), major: d.getUTCMonth() === 0, label: d.getUTCMonth() === 0 ? String(d.getUTCFullYear()) : `Q${d.getUTCMonth() / 3 + 1}` });
    }
  }
  return out.filter((t) => t.x >= -40 && t.x <= width + 40).sort((a, b) => a.x - b.x);
}

// ---------------------------------------------------------------- hit testing

export interface BarGeometry {
  rowH: number;
  /** Bar height and its top inside the row. */
  barH: number;
  barTop: number;
}
export const DEFAULT_BAR: BarGeometry = { rowH: 24, barH: 11, barTop: 4 };

export type Hit = { index: number; part: 'bar' | 'milestone' | 'group' | 'row'; code?: string };

/**
 * What is at (x, y) of the chart area (x from its left edge, y from the top of the rows area, scroll included): a task's bar or
 * milestone diamond (`tol` px of slack so thin bars stay easy to hit), a group's summary bar, the empty part of a row, or null.
 */
export function hitTest(rows: readonly GanttRow[], scale: TimeScale, x: number, y: number, g: BarGeometry = DEFAULT_BAR, tol = 3): Hit | null {
  const i = rowAt(y, g.rowH, rows.length);
  if (i < 0) return null;
  const r = rows[i]!;
  const dy = y - i * g.rowH;
  const x0 = xOf(scale, r.start);
  const x1 = xOf(scale, r.end);
  const inBarY = dy >= g.barTop - tol && dy <= g.barTop + g.barH + tol;
  if (r.kind === 'group') return inBarY && x >= x0 - tol && x <= x1 + tol ? { index: i, part: 'group' } : { index: i, part: 'row' };
  const act = r.act!;
  if (act.milestone) {
    const half = g.barH / 2 + tol;
    return Math.abs(x - x0) <= half && inBarY ? { index: i, part: 'milestone', code: act.code } : { index: i, part: 'row', code: act.code };
  }
  return inBarY && x >= x0 - tol && x <= Math.max(x1, x0 + 2) + tol ? { index: i, part: 'bar', code: act.code } : { index: i, part: 'row', code: act.code };
}

// ---------------------------------------------------------------- the film's compact panel

export interface FilmGanttRow { task: PlanTask; state: 'done' | 'active' | 'next' }
export interface FilmGantt { from: number; to: number; rows: FilmGanttRow[]; hidden: number }

/** The days the compact panel's axis shows: a sixth of the job, at least 6 weeks and at most 26, never more than the job. */
export function filmWindowDays(plan: FourDPlan): number {
  const days = Math.max(1, (plan.window.to - plan.window.from) / DAY_MS);
  return Math.min(days, Math.max(42, Math.min(182, days / 6)));
}

/**
 * The rows of the film's Gantt panel for plan time `planMs`: the activities that overlap a moving window (the date line a third of the way
 * in), those running now first (critical first), then the nearest in time, at most `maxRows`, shown in start order. `hidden` counts the
 * running or near activities that did not fit.
 */
export function filmGantt(plan: FourDPlan, planMs: number, maxRows: number, windowDays = filmWindowDays(plan)): FilmGantt {
  const span = windowDays * DAY_MS;
  const from = planMs - span * 0.35;
  const to = from + span;
  const cand = plan.tasks.filter((k) => !k.milestone && k.end >= from && k.start <= to);
  const rank = (k: PlanTask): number => {
    if (k.start <= planMs && planMs < k.end) return k.critical ? -2 : -1;
    return Math.min(Math.abs(k.start - planMs), Math.abs(k.end - planMs)) / DAY_MS + 0;
  };
  const picked = cand.slice().sort((a, b) => rank(a) - rank(b) || a.start - b.start || a.code.localeCompare(b.code)).slice(0, Math.max(0, maxRows));
  picked.sort((a, b) => a.start - b.start || a.end - b.end || a.code.localeCompare(b.code));
  const rows: FilmGanttRow[] = picked.map((task) => ({ task, state: task.start <= planMs && planMs < task.end ? 'active' : task.end <= planMs ? 'done' : 'next' }));
  return { from, to, rows, hidden: Math.max(0, cand.length - picked.length) };
}
