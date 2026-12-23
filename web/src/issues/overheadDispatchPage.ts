// The page parts of dispatch mode (overheadDispatch.ts): the size and look of a task pin and an opportunistic pin, the legend entries, the line in the
// title block and the Distance column of the table. Strings only; issue text goes through xml(). Nothing here appears when `OverheadData.dispatch`
// is absent, so a page made without `dispatch` is as it always was.

import type { OverheadData, OverheadPin } from './overheadModel';
import { distanceText } from './overheadDispatch';
import { clockText } from './overheadRoute';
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
  if (x.plain) return `${x.tasks} issue${x.tasks === 1 ? '' : 's'}, in the order to do them`;
  if (!(x.radius > 0)) return `${x.tasks} task${x.tasks === 1 ? '' : 's'} first, the other ${x.opportunistic} if time`;
  return `${x.tasks} task${x.tasks === 1 ? '' : 's'}, ${x.opportunistic} if time within ${x.radius} m of a task (${x.levels === 'same' ? 'same level' : 'any level'}); the rest of the issues are left off`;
}

/** "Stop 3 \u00b7 4 m": the place on the route and the walk to it. The times behind the order (estimate, clock) are in the data block only. */
export function walkText(p: OverheadPin): string {
  if (p.beyondBudget) return 'Beyond budget';
  if (p.atMinute === undefined) return '';
  const leg = p.walkLeg !== undefined ? (p.walkLeg > 0 && p.walkLeg < 0.5 ? '<1 m' : `${Math.round(p.walkLeg)} m`) : '';
  if (p.walkStep === undefined) return leg || 'Start';
  return `Stop ${p.walkStep}${leg ? ` \u00b7 ${leg}` : ''}`;
}

/** The lines of the title block of a dispatch page: what is on it and, with the walking order, the walk and the budget. */
export function dispatchMeta(d: OverheadData): Array<[string, string]> {
  const x = d.dispatch;
  if (!x) return [];
  const out: Array<[string, string]> = [['Dispatch', dispatchLine(d)]];
  const t = x.time;
  if (!x.walk || !t) return out;
  const metres = x.walk.reduce((a, w) => a + w.metres, 0);
  const stops = x.order === 'given' ? d.pins.filter((p) => p.walkStep !== undefined).length : t.stopsFitted;
  const all = x.order === 'given' ? d.pins.reduce((a, p) => a + (p.walkLeg ?? 0), 0) : metres;
  out.push(['Walk', `${stops} stop${stops === 1 ? '' : 's'}, about ${Math.round(all)} m walk (along the grid of the building, not round walls)`]);
  const budget = x.params?.timeBudget;
  if (budget !== undefined) {
    const all = t.stopsFitted + t.stopsBeyond;
    out.push(['Budget', `${clockText(budget)}: ${t.stopsFitted} of ${all} if-time stop${all === 1 ? '' : 's'} fit${t.totalMinutes > budget + 1e-9 ? '; the tasks alone take longer than the budget' : ''}`]);
  }
  return out;
}

export const ROUTE_LIGHT = '#b0006d';
export const ROUTE_DARK = '#ff7ad9';
/** Faint: the pins are what a person reads, the line only joins them. */
const ROUTE_OPACITY = 0.55;

/** Legs shorter than this share of the plan get no arrowhead: the pins cover them. */
const ARROW_MIN = 0.03;

/**
 * One faint dashed line per task, from the task through its stops, in plan coordinates (inside the flipped plan group), drawn under the pins.
 * An arrowhead in the middle of each leg says which way; on a page the dashes also drift that way (WALK_CSS), unless the person asked for less motion.
 * `upx`: metres of one pixel at the size the plan is first drawn; `dynamic`: a page that keeps such things the same size at every zoom (--u). The arrowheads turn with a
 * turned map, unlike the pins, so they are not `.xo-u`.
 */
export function routeLines(d: OverheadData, dark: boolean, halo: string, upx: number, dynamic: boolean): string {
  if (!d.dispatch?.walk) return '';
  const f = (v: number): string => String(Math.round(v * 100) / 100);
  // no radius: one walk, all the tasks and then the rest (the pins are in that order)
  const one = !(d.dispatch.radius > 0);
  let out = '';
  for (const k of d.pins) {
    if ((k.role !== 'task' && !d.dispatch.plain) || (one && out)) continue;
    const stops = one ? d.pins.filter((p) => p !== k && p.atMinute !== undefined) : d.pins.filter((p) => p.walkStep !== undefined && p.nearTask === k.n).sort((a, b) => a.walkStep! - b.walkStep!);
    if (!stops.length) continue;
    const at = [k, ...stops];
    const pts = at.map((p) => `${f(p.x)},${f(p.y)}`).join(' ');
    const colour = dark ? ROUTE_DARK : ROUTE_LIGHT;
    const min = ARROW_MIN * Math.max(d.bounds[2] - d.bounds[0], d.bounds[3] - d.bounds[1]);
    let heads = '';
    for (let i = 1; i < at.length; i++) {
      const a = at[i - 1]!, b = at[i]!;
      const dx = b.x - a.x, dy = b.y - a.y;
      if (Math.hypot(dx, dy) < min) continue;
      const head = `<path class="xo-ra" d="M-4 -4.5L5 0L-4 4.5L-1.5 0z" fill="${colour}" stroke="${halo}" stroke-width="1"/>`;
      heads += `<g transform="translate(${f((a.x + b.x) / 2)} ${f((a.y + b.y) / 2)})">${dynamic ? '<g class="xo-ru">' : `<g transform="scale(${String(Math.round(upx * 1e5) / 1e5)})">`}<g transform="rotate(${f((Math.atan2(dy, dx) * 180) / Math.PI)})">${head}</g></g></g>`;
    }
    const line = (stroke: string, width: number, extra: string): string => `<polyline points="${pts}" fill="none" stroke="${stroke}" stroke-width="${width}" stroke-linejoin="round" vector-effect="non-scaling-stroke"${extra}/>`;
    out += `<g class="xo-route" data-task="${k.n}">${line(halo, 3.5, ' stroke-opacity=".5"')}${line(colour, 1.4, ` class="xo-rl" stroke-opacity="${ROUTE_OPACITY}" stroke-linecap="round" stroke-dasharray="2 6"`)}<g opacity="${ROUTE_OPACITY + 0.15}">${heads}</g></g>`;
  }
  return out;
}

/** The Walk column of the table (walking order only). */
export function walkColumns(d: OverheadData): Array<{ h: string; num: boolean; cell: (p: OverheadPin) => string; val: (p: OverheadPin) => string }> {
  if (!d.dispatch?.walk) return [];
  const at = new Map(d.pins.map((p, i) => [p.n, i]));
  return [
    { h: 'Walk', num: true, cell: walkText, val: (p) => String(at.get(p.n) ?? 0) },
  ];
}

/** The Distance column of the table: "Task", "6 m from #12". Sorts by metres (tasks first). */
export function distanceColumn(d: OverheadData, live: boolean): { h: string; num: boolean; cell: (p: OverheadPin) => string; val: (p: OverheadPin) => string } | null {
  if (!d.dispatch || d.dispatch.plain) return null;
  return { h: live ? 'From task' : 'Distance', num: true, cell: (p) => distanceText(p.role, p.distance, p.nearTask), val: (p) => String(p.role === 'task' ? 0 : p.distance ?? 0) };
}

export const DISPATCH_CSS = `.xo-dl{display:inline-block;border-radius:50%;border:1px solid #10151c;background:#8893a0;vertical-align:-2px}.xo-dl-t{width:14px;height:14px;border-width:2.5px}.xo-dl-o{width:8px;height:8px;opacity:${OPP_OPACITY}}
#xo-table tbody tr.xo-opp td{color:var(--mu)}#xo-table tbody tr.xo-task td{font-weight:600}`;

/** The dashes move in steps, about seven a second: slow to look at, and little work for a phone. The cut line before the first stop beyond the budget (while the table is in its own order), and the route hidden with the "new and changed only" pins. */
const WALK_CSS = `#xo-table:not(:has(th[aria-sort])) tbody tr.xo-cut td{border-top:3px dashed var(--bs)}body.xo-new .xo-route{display:none}
.xo-ru{transform:scale(var(--u,1))}.xo-rl{animation:xo-flow 2.4s steps(16) infinite}@keyframes xo-flow{to{stroke-dashoffset:-8}}
@media (prefers-reduced-motion:reduce){.xo-rl{animation:none}}@media print{.xo-rl{animation:none}}`;

/** The legend spans of the two roles, for the strip and the GPS page legend. */
export function dispatchLegend(d: OverheadData): string {
  const x = d.dispatch;
  if (!x || x.plain) return '';
  return `<span><i class="xo-dl xo-dl-t"></i>${xml(`Task ${x.tasks}`)}</span><span><i class="xo-dl xo-dl-o"></i>${xml(`If time ${x.opportunistic}`)}</span>`;
}

/** The style of the page. Empty without dispatch. */
export const dispatchCss = (d: OverheadData): string => (d.dispatch ? `\n${DISPATCH_CSS}${d.dispatch.walk ? `\n${WALK_CSS}` : ''}` : '');
