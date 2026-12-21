// The page parts of dispatch mode (overheadDispatch.ts): the size and look of a task pin and an opportunistic pin, the legend entries, the line in the
// title block and the Distance column of the table. Strings only; issue text goes through xml(). Nothing here appears when `OverheadData.dispatch`
// is absent, so a page made without `dispatch` is as it always was.

import type { OverheadData, OverheadPin } from './overheadModel';
import { distanceText } from './overheadDispatch';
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
  return `${x.tasks} task${x.tasks === 1 ? '' : 's'}, ${x.opportunistic} if time within ${x.radius} m of a task (${x.levels === 'same' ? 'same level' : 'any level'}); the rest of the issues are left off`;
}

/** The Distance column of the table: "Task", "6 m from #12". Sorts by metres (tasks first). */
export function distanceColumn(d: OverheadData, live: boolean): { h: string; num: boolean; cell: (p: OverheadPin) => string; val: (p: OverheadPin) => string } | null {
  if (!d.dispatch) return null;
  return { h: live ? 'From task' : 'Distance', num: true, cell: (p) => distanceText(p.role, p.distance, p.nearTask), val: (p) => String(p.role === 'task' ? 0 : p.distance ?? 0) };
}

export const DISPATCH_CSS = `.xo-dl{display:inline-block;border-radius:50%;border:1px solid #10151c;background:#8893a0;vertical-align:-2px}.xo-dl-t{width:14px;height:14px;border-width:2.5px}.xo-dl-o{width:8px;height:8px;opacity:${OPP_OPACITY}}
#xo-table tbody tr.xo-opp td{color:var(--mu)}#xo-table tbody tr.xo-task td{font-weight:600}`;

/** The legend spans of the two roles, for the strip and the GPS page legend. */
export function dispatchLegend(d: OverheadData): string {
  const x = d.dispatch;
  if (!x) return '';
  return `<span><i class="xo-dl xo-dl-t"></i>${xml(`Task ${x.tasks}`)}</span><span><i class="xo-dl xo-dl-o"></i>${xml(`If time ${x.opportunistic}`)}</span>`;
}

/** The style of the page. Empty without dispatch. */
export const dispatchCss = (d: OverheadData): string => (d.dispatch ? `\n${DISPATCH_CSS}` : '');
