// The one Next bar of the field page: `‹ Prev` · `#7 title · 18 m NE` · `Next ›`. Pure ordering and wording here (tested in node), the bar below.
// Order: with a position fix, open issues nearest first, then the closed ones nearest first; without one, level then number. The bar is never
// disabled while issues remain: with nobody in reach it reads "Nearest: #7, 140 m" and Next goes there. The shared maths are the page's
// Nearby wording (src/issues/overheadNearby.ts), imported, not copied.

import { wayText } from './trace';
import { nearbyDir, fmtMetres } from '../issues/overheadNearby';
import { button, el } from './dom';
import type { XoApi } from './xo';

export interface NavPin {
  n: number;
  lv: string;
  open: boolean;
  /** Metres from the device, or null without a fix. */
  d: number | null;
  /** Dispatch pages: it is a task to do now, and its place in the walking order. */
  task?: boolean;
  rank?: number;
}

const collator = (): Intl.Collator | null => { try { return new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' }); } catch { return null; } };

/** Level names compared the way a person reads them ("Level 2" before "Level 10"); a pin without a level comes after the others. */
export function compareLevel(a: string, b: string): number {
  if (a === b) return 0;
  if (!a) return 1;
  if (!b) return -1;
  const c = collator();
  return c ? c.compare(a, b) : a < b ? -1 : 1;
}

/** The issue numbers in the order Next walks them. */
export function navOrder(pins: readonly NavPin[]): number[] {
  const fix = pins.some((p) => p.d !== null);
  const list = pins.slice();
  if (fix) list.sort((a, b) => Number(b.open) - Number(a.open) || Number(b.task ?? false) - Number(a.task ?? false) || (a.d ?? 1e18) - (b.d ?? 1e18) || a.n - b.n);
  else if (pins.some((p) => p.task)) list.sort((a, b) => (a.rank ?? 1e9) - (b.rank ?? 1e9) || a.n - b.n);
  else list.sort((a, b) => compareLevel(a.lv, b.lv) || a.n - b.n);
  return list.map((p) => p.n);
}

/** The issue a step from `at` (null: none shown, or not in the list) lands on; wraps; null for an empty list. */
export function navStep(order: readonly number[], at: number | null, dir: 1 | -1): number | null {
  if (!order.length) return null;
  const i = at === null ? -1 : order.indexOf(at);
  if (i < 0) return dir > 0 ? order[0]! : order[order.length - 1]!;
  return order[(i + dir + order.length) % order.length]!;
}

export interface NavText {
  /** The first line: "#7 Crack in slab" or "Nearest: #7". */
  main: string;
  /** The second line: "13.2 m NE", with " · ahead" when it is in the funnel, "140 m", "3 of 8" or "". */
  sub: string;
}

/** What the bar says. `info` is the distance and bearing of the shown issue, `first` the first of the order (what Next goes to from nothing). */
export function navText(o: { sel: number | null; title: (n: number) => string; order: readonly number[]; info: (n: number) => { d: number; b: number; ahead?: boolean } | null; fix: boolean }): NavText {
  const { sel, order } = o;
  if (!order.length) return { main: 'No issues to show', sub: '' };
  if (sel !== null && order.includes(sel)) {
    const i = o.info(sel);
    return { main: `#${sel} ${o.title(sel)}`, sub: i ? `${i.d < 100 ? wayText(i) : nearbyDir(i.d, i.b)}${i.ahead ? ' · ahead' : ''}` : `${order.indexOf(sel) + 1} of ${order.length}` };
  }
  const first = order[0]!;
  const i = o.info(first);
  if (o.fix && i) return { main: `Nearest: #${first}`, sub: fmtMetres(i.d) };
  return { main: sel !== null ? `#${sel} ${o.title(sel)}` : `${order.length} issue${order.length === 1 ? '' : 's'}`, sub: 'Tap Next to start' };
}

export interface NavBar {
  root: HTMLElement;
  /** Set the filter (which issues the bar walks); called by the marks when "To do / All" changes. */
  setFilter(f: (n: number) => boolean): void;
  update(): void;
}

/** Build the bar. `reveal` pans the plan to a selected issue (the shell knows what covers the plan). */
export function mountNav(xo: XoApi, reveal: (n: number) => void): NavBar {
  let filter: (n: number) => boolean = () => true;
  const byN = new Map(xo.pins.map((p) => [p.n, p] as const));
  // a dispatch page: the rows of the table are in the order of the work, the tasks first
  const roles = new Map<number, { task: boolean; rank: number }>();
  if (document.querySelector('#xo-table tr.xo-task')) xo.pins.forEach((p) => { const r = document.getElementById(`xo-r${p.n}`) as HTMLTableRowElement | null; if (r) roles.set(p.n, { task: r.classList.contains('xo-task'), rank: r.sectionRowIndex }); });
  const title = (n: number): string => byN.get(n)?.t ?? '';
  const order = (): number[] => navOrder(xo.pins.filter((p) => filter(p.n)).map((p) => ({ n: p.n, lv: p.lv ?? p.ls ?? '', open: p.o === 1, d: xo.info(p.n)?.d ?? null, ...roles.get(p.n) })));
  const go = (dir: 1 | -1): void => {
    const to = navStep(order(), xo.sel(), dir);
    if (to === null) return;
    xo.select(to);
    reveal(to);
  };
  const prev = button('xf-prev', '‹ Prev', 'Previous issue', () => go(-1), 'xf-nb');
  const next = button('xf-next', 'Next ›', 'Next issue', () => go(1), 'xf-nb');
  const main = el('span', { id: 'xf-nav-main' });
  const sub = el('span', { id: 'xf-nav-sub' });
  const mid = el('div', { id: 'xf-nav-mid', attrs: { 'aria-live': 'polite' } }, [main, sub]);
  const root = el('div', { id: 'xf-nav', attrs: { role: 'group', 'aria-label': 'Next issue' } }, [prev, mid, next]);
  const update = (): void => {
    const o = order();
    const t = navText({ sel: xo.sel(), title, order: o, info: (n) => xo.info(n), fix: xo.fix() !== null });
    main.textContent = t.main;
    sub.textContent = t.sub;
    prev.disabled = next.disabled = o.length === 0;
    root.setAttribute('data-count', String(o.length));
    root.setAttribute('data-next', String(o.length ? navStep(o, xo.sel(), 1) : ''));
  };
  xo.on(update);
  update();
  return { root, setFilter: (f) => { filter = f; update(); }, update };
}
