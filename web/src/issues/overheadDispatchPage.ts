// The page parts of dispatch mode (overheadDispatch.ts): the size and look of a task pin and an opportunistic pin, the legend entries, the line in the
// title block and the Distance column of the table. Strings only; issue text goes through xml(). Nothing here appears when `OverheadData.dispatch`
// is absent, so a page made without `dispatch` is as it always was.

import type { OverheadData, OverheadPin } from './overheadModel';
import { distanceText } from './overheadDispatch';
import { clockText } from './overheadRoute';
import type { Estimate } from './overheadRoute';
import { xml } from './overheadSvg';

/** Pin radius in pixels: a task is larger than the usual 9, an opportunistic issue smaller. */
export const TASK_R = 12;
export const OPP_R = 6.5;
export const OPP_OPACITY = 0.55;

export const roleClass = (p: Pick<OverheadPin, 'role'>): string => (p.role === 'task' ? ' xo-task' : p.role === 'opportunistic' ? ' xo-opp' : '');

/** The pin radius of the role (`base` for a page without dispatch). */
export const pinRadius = (p: Pick<OverheadPin, 'role'>, base: number): number => (p.role === 'task' ? TASK_R : p.role === 'opportunistic' ? OPP_R : base);

/** The line of the title block: "2 tasks · 5 if time within 15 m, same level". */
export function dispatchLine(d: OverheadData): string {
  const x = d.dispatch;
  if (!x) return '';
  if (!(x.radius > 0)) return `${x.tasks} task${x.tasks === 1 ? '' : 's'} first, the other ${x.opportunistic} if time`;
  return `${x.tasks} task${x.tasks === 1 ? '' : 's'}, ${x.opportunistic} if time within ${x.radius} m of a task (${x.levels === 'same' ? 'same level' : 'any level'}); the rest of the issues are left off`;
}

const min = (m: number): string => (m > 0 && m < 0.5 ? '<1' : String(Math.round(m)));

/** "20 min pro forma (Punch)", "45 min issue estimate". */
export const workText = (e: Estimate | undefined): string => (!e ? '' : `${min(e.minutes)} min ${e.basis === 'issue' ? 'issue estimate' : `pro forma (${e.rule === '*' ? 'other types' : e.rule ?? ''})`}`);

/** "Stop 3 \u00b7 4 m \u00b7 +6 min \u00b7 at 0:41": the leg, the time the stop adds (walk and work) and the clock when its work starts. */
export function walkText(p: OverheadPin): string {
  if (p.beyondBudget) return 'Beyond budget';
  if (p.atMinute === undefined) return '';
  const leg = p.walkLeg !== undefined ? `${p.walkLeg} m` : '';
  const head = p.role === 'task' ? (leg || 'Start') : `Stop ${p.walkStep} \u00b7 ${leg}`;
  const adds = p.role === 'task' ? '' : ` \u00b7 +${min((p.walkMinutes ?? 0) + (p.estimate?.minutes ?? 0))} min`;
  return `${head}${adds} \u00b7 at ${clockText(p.atMinute)}`;
}

/** The lines of the title block of a dispatch page: what is on it and, with the walking order, the walk, the time and the budget. */
export function dispatchMeta(d: OverheadData): Array<[string, string]> {
  const x = d.dispatch;
  if (!x) return [];
  const out: Array<[string, string]> = [['Dispatch', dispatchLine(d)]];
  const t = x.time;
  if (!x.walk || !t) return out;
  const metres = x.walk.reduce((a, w) => a + w.metres, 0);
  out.push(['Walk', `${t.stopsFitted} stop${t.stopsFitted === 1 ? '' : 's'}, about ${Math.round(metres)} m walk (straight lines, not round walls)`]);
  out.push(['Time', `${clockText(t.totalMinutes)} total: tasks ${min(t.taskMinutes)} min, if time ${min(t.ifTimeMinutes)} min, walking ${min(t.walkMinutes)} min; work ${min(t.proformaMinutes)} min pro forma, ${min(t.issueMinutes)} min issue estimate`]);
  const budget = x.params?.timeBudget;
  if (budget !== undefined) {
    const all = t.stopsFitted + t.stopsBeyond;
    out.push(['Budget', `${clockText(budget)}: ${t.stopsFitted} of ${all} if-time stop${all === 1 ? '' : 's'} fit${t.totalMinutes > budget + 1e-9 ? '; the tasks alone take longer than the budget' : ''}`]);
  }
  return out;
}

export const ROUTE_LIGHT = '#b0006d';
export const ROUTE_DARK = '#ff7ad9';

/** One dashed line per task, from the task through its stops, in plan coordinates (inside the flipped plan group). Drawn under the pins. */
export function routeLines(d: OverheadData, dark: boolean, halo: string): string {
  if (!d.dispatch?.walk) return '';
  const f = (v: number): string => String(Math.round(v * 100) / 100);
  // no radius: one walk, all the tasks and then the rest (the pins are in that order)
  const one = !(d.dispatch.radius > 0);
  let out = '';
  for (const k of d.pins) {
    if (k.role !== 'task' || (one && out)) continue;
    const stops = one ? d.pins.filter((p) => p !== k && p.atMinute !== undefined) : d.pins.filter((p) => p.walkStep !== undefined && p.nearTask === k.n).sort((a, b) => a.walkStep! - b.walkStep!);
    if (!stops.length) continue;
    const pts = [k, ...stops].map((p) => `${f(p.x)},${f(p.y)}`).join(' ');
    const line = (stroke: string, width: number, extra: string): string => `<polyline points="${pts}" fill="none" stroke="${stroke}" stroke-width="${width}" stroke-linejoin="round" vector-effect="non-scaling-stroke"${extra}/>`;
    out += `<g class="xo-route" data-task="${k.n}">${line(halo, 4.5, ' stroke-opacity=".75"')}${line(dark ? ROUTE_DARK : ROUTE_LIGHT, 1.8, ' stroke-dasharray="6 4"')}</g>`;
  }
  return out;
}

/** The Walk and Work columns of the table (walking order only). */
export function walkColumns(d: OverheadData): Array<{ h: string; num: boolean; cell: (p: OverheadPin) => string; val: (p: OverheadPin) => string }> {
  if (!d.dispatch?.walk) return [];
  const at = new Map(d.pins.map((p, i) => [p.n, i]));
  return [
    { h: 'Walk', num: true, cell: walkText, val: (p) => String(at.get(p.n) ?? 0) },
    { h: 'Work', num: true, cell: (p) => workText(p.estimate), val: (p) => String(p.estimate?.minutes ?? 0) },
  ];
}

/** The Distance column of the table: "Task", "6 m from #12". Sorts by metres (tasks first). */
export function distanceColumn(d: OverheadData, live: boolean): { h: string; num: boolean; cell: (p: OverheadPin) => string; val: (p: OverheadPin) => string } | null {
  if (!d.dispatch) return null;
  return { h: live ? 'From task' : 'Distance', num: true, cell: (p) => distanceText(p.role, p.distance, p.nearTask), val: (p) => String(p.role === 'task' ? 0 : p.distance ?? 0) };
}

export const DISPATCH_CSS = `.xo-dl{display:inline-block;border-radius:50%;border:1px solid #10151c;background:#8893a0;vertical-align:-2px}.xo-dl-t{width:14px;height:14px;border-width:2.5px}.xo-dl-o{width:8px;height:8px;opacity:${OPP_OPACITY}}
#xo-table tbody tr.xo-opp td{color:var(--mu)}#xo-table tbody tr.xo-task td{font-weight:600}`;

/** The cut line before the first stop beyond the budget (while the table is in its own order), and the route hidden with the "new and changed only" pins. */
const WALK_CSS = `#xo-table:not(:has(th[aria-sort])) tbody tr.xo-cut td{border-top:3px dashed var(--bs)}body.xo-new .xo-route{display:none}`;

/** The legend spans of the two roles, for the strip and the GPS page legend. */
export function dispatchLegend(d: OverheadData): string {
  const x = d.dispatch;
  if (!x) return '';
  return `<span><i class="xo-dl xo-dl-t"></i>${xml(`Task ${x.tasks}`)}</span><span><i class="xo-dl xo-dl-o"></i>${xml(`If time ${x.opportunistic}`)}</span>`;
}

/** The style of the page. Empty without dispatch. */
export const dispatchCss = (d: OverheadData): string => (d.dispatch ? `\n${DISPATCH_CSS}${d.dispatch.walk ? `\n${WALK_CSS}` : ''}` : '');
