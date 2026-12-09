// The Gantt chart of the 4D tab: a panel docked along the bottom of the 3D view (not in the narrow right sidebar), synced with it and with the
// film. Rows are the plan's activities grouped by WBS, with a bar for the planned dates, a thin baseline bar under it, a fill for percent
// complete (site progress included), critical ones in the film's critical colour, milestones as diamonds, activities without elements dimmed.
// Lines for the data date, today and the film date (it follows while the film plays). Click a bar: select and frame its elements; select
// elements in 3D: their rows light up and scroll into view; click or drag the time axis: the film seeks to that date.
//
// Canvas (crisp on HiDPI: sized in device pixels) inside a native scroll container: the scroll box has a spacer as tall as all the rows and
// the canvas is sticky, drawing only the rows in view (`visibleWindow`), so thousands of activities cost the same as ten. The maths is pure
// (src/schedule/gantt.ts, tested); the collapsed / height state is per viewer (src/map4d/ganttState.ts). Key Shift+G collapses or expands it. It shows only while the 4D tab is the selected tab of the right sidebar (or a film plays or records); its state is kept for when 4D comes back.

import type { ViewerApp } from '../app';
import { registerAction } from '../input/actions';
import { el } from '../ui/dom';
import { getRightSidebar, onRightSidebarChange } from '../ui/rightSidebar';
import { onPlayChange } from '../anim/player';
import { CRITICAL_RGB, toHex, tradeColour } from '../anim/fourd/look';
import {
  DAY_MS, axisTicks, buildRows, fitScale, followDate, hitTest, panBy, presetScale, rowAt, rowsForCodes, rowsRange, scrollToRow, timeAt, visibleWindow, xOf, zoomAt,
} from '../schedule/gantt';
import type { GanttActivity, GanttRow, TimeScale, ZoomPreset } from '../schedule/gantt';
import { formatDate, parseLocal } from '../schedule/planTime';
import type { FourDPlan } from '../schedule/types';
import { GANTT_HEAD_H, PHONE_QUERY, ganttState, ganttVisible, maxPanelHeight, onGanttState, panelHeight, setGanttState } from './ganttState';
import type { ScheduleController } from './scheduleController';

export const GANTT_ID = 'xray-gantt';
const STATUS_H = 22;
const AXIS_H = 34;
const CRITICAL = toHex(CRITICAL_RGB);
const AMBER = '#ffc447';

export interface GanttApi {
  /** What the panel is now. */
  state(): { shown: boolean; remembered: boolean; present: boolean; collapsed: boolean; height: number; rows: number; activities: number; scale: { t0: number; pxPerDay: number }; film: number | null; selected: string[]; active: string | null; filter: string };
  /** Show the panel (expanded unless `collapsed`). */
  open(o?: { collapsed?: boolean }): boolean;
  /** Fold to the header, or open up again. Shows the panel when it was closed. */
  collapse(on?: boolean): boolean;
  /** Hide the panel (the header button x). The Gantt button of the 4D tab opens it again. */
  close(): void;
  toggle(): boolean;
  zoom(how: ZoomPreset): void;
  setFilter(text: string, o?: { onlyCritical?: boolean; onlyWithElements?: boolean }): void;
  /** Select (and frame) an activity as a click on its bar does. */
  pick(code: string, o?: { add?: boolean }): number;
  /** The visible rows' keys (rows drawn now, not all). */
  drawn(): string[];
  /** Plan time of the axis at x (CSS px from the left of the chart). */
  dateAtX(x: number): number;
  /** x of a plan time, CSS px from the left edge of the panel. */
  xOfDate(ms: number): number;
  /** Row index of an activity code in the rows now (-1: not shown). */
  rowOf(code: string): number;
  /** The 3D selection changed (the plugin's onStatic calls it): light up the rows of the selected elements and scroll to them. */
  selectionChanged(): void;
  /** The panel's rectangle on the page. */
  rect(): DOMRect | null;
  /** Pixel offsets of the chart area inside the panel (for tests). */
  layout(): { labelW: number; axisH: number; rowH: number };
}

declare global {
  interface Window { __xrayGantt?: GanttApi }
}

const STYLE_ID = 'xray-gantt-style';
const CSS = `
#${GANTT_ID}{position:absolute;left:0;right:0;bottom:${STATUS_H}px;z-index:20;display:flex;flex-direction:column;box-sizing:border-box;background:var(--sb-bg,#141820);color:var(--sb-fg,#dfe6ee);border-top:1px solid var(--sb-line,#262d3a);box-shadow:0 -4px 14px rgba(0,0,0,.28);font:12px/1.3 system-ui,-apple-system,'Segoe UI',sans-serif}
#${GANTT_ID}[hidden]{display:none}
#${GANTT_ID} .xgt-grip{position:absolute;left:0;right:0;top:-4px;height:8px;cursor:row-resize;z-index:3;touch-action:none}
#${GANTT_ID} .xgt-grip::after{content:'';position:absolute;left:50%;top:2px;width:36px;height:3px;margin-left:-18px;border-radius:2px;background:var(--sb-dim,#8d99a8);opacity:.5}
#${GANTT_ID} .xgt-grip:hover::after,#${GANTT_ID} .xgt-grip:focus-visible::after,#${GANTT_ID} .xgt-grip.drag::after{opacity:1;background:var(--sb-accent,#3b9cff)}
#${GANTT_ID}[data-collapsed=true] .xgt-grip{display:none}
#${GANTT_ID} .xgt-head{flex:0 0 ${GANTT_HEAD_H}px;display:flex;align-items:center;gap:6px;padding:0 6px;border-bottom:1px solid var(--sb-line,#262d3a);cursor:pointer;user-select:none;white-space:nowrap;overflow:hidden}
#${GANTT_ID}[data-collapsed=true] .xgt-head{border-bottom:0}
#${GANTT_ID} .xgt-head button,#${GANTT_ID} .xgt-head input{height:22px;box-sizing:border-box;border-radius:4px;border:1px solid var(--sb-line,#262d3a);background:var(--sb-hover,#1c2230);color:inherit;font:inherit;padding:0 7px;cursor:pointer}
#${GANTT_ID} .xgt-head button:hover{border-color:var(--sb-accent,#3b9cff)}
#${GANTT_ID} .xgt-head button[aria-pressed=true]{background:var(--sb-sel,#1f4a7a);border-color:var(--sb-accent,#3b9cff);color:#fff}
#${GANTT_ID} .xgt-head input{cursor:text;width:150px;min-width:60px;flex:0 1 150px}
#${GANTT_ID} .xgt-title{font-weight:600}
#${GANTT_ID} .xgt-sub{color:var(--sb-dim,#8d99a8);overflow:hidden;text-overflow:ellipsis;flex:1 1 auto;min-width:0}
#${GANTT_ID} .xgt-tools{display:flex;gap:5px;align-items:center;flex:0 0 auto}
#${GANTT_ID} .xgt-chev{width:24px;padding:0;font-size:13px}
#${GANTT_ID}[data-collapsed=true] .xgt-tools .xgt-opt{display:none}
#${GANTT_ID} .xgt-scroll{position:relative;flex:1 1 auto;min-height:0;overflow-x:hidden;overflow-y:auto;overscroll-behavior:contain}
#${GANTT_ID}[data-collapsed=true] .xgt-scroll{display:none}
#${GANTT_ID} .xgt-spacer{width:1px;pointer-events:none}
#${GANTT_ID} canvas{position:sticky;top:0;left:0;display:block;touch-action:pan-y;outline:none}
#${GANTT_ID} .xgt-tip{position:absolute;z-index:4;max-width:320px;pointer-events:none;padding:6px 8px;border-radius:5px;background:var(--sb-hover,#1c2230);color:var(--sb-fg,#dfe6ee);border:1px solid var(--sb-line,#262d3a);box-shadow:0 4px 14px rgba(0,0,0,.4);font-size:11.5px;line-height:1.4}
#${GANTT_ID} .xgt-tip b{display:block;margin-bottom:2px}
#${GANTT_ID} .xgt-tip span{color:var(--sb-dim,#8d99a8)}
#${GANTT_ID} .xgt-empty{position:absolute;left:0;right:0;top:${AXIS_H + 14}px;text-align:center;color:var(--sb-dim,#8d99a8);pointer-events:none}
#stage.xgt-open:not(.xo-split) canvas#c{height:calc(100% - var(--xgt-total,0px) - ${STATUS_H}px)!important}
#stage.xgt-open #xray-gizmo{bottom:calc(30px + var(--xgt-total,0px))!important}
@media (max-width:700px){
#${GANTT_ID}{left:var(--sb-rail,28px)}
#${GANTT_ID} .xgt-head input{width:90px;flex-basis:90px}
#${GANTT_ID} .xgt-head .xgt-wide{display:none}
#${GANTT_ID} .xgt-head button,#${GANTT_ID} .xgt-head input{height:28px}
#${GANTT_ID} .xgt-sub{display:none}
}
`;

interface Colours { bg: string; fg: string; dim: string; line: string; hover: string; sel: string; accent: string; dark: boolean }

const isoDay = (ms: number): string => formatDate(ms);
const todayMs = (): number => { const d = new Date(); return Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()); };

/** "3 d" or "16 h" for a float in hours (8 h working day). */
export function floatText(hours: number | undefined): string {
  if (hours === undefined) return '-';
  const days = hours / 8;
  return Math.abs(days) >= 1 ? `${Math.round(days * 10) / 10} d` : `${Math.round(hours)} h`;
}

/** The tooltip lines of an activity (plain text, tested). */
export function tooltipLines(a: GanttActivity): string[] {
  const out = [`${a.code}  ${a.name}`];
  out.push(a.milestone ? `Milestone ${isoDay(a.start)}` : `${isoDay(a.start)} to ${isoDay(a.end)}`);
  if (a.baseStart !== undefined && a.baseEnd !== undefined) out.push(`Baseline ${isoDay(a.baseStart)}${a.milestone ? '' : ` to ${isoDay(a.baseEnd)}`}`);
  const bits: string[] = [];
  if (a.percent !== undefined) bits.push(`${Math.round(a.percent)} % complete`);
  bits.push(`float ${floatText(a.floatHours)}`);
  if (a.critical) bits.push('critical');
  out.push(bits.join(' · '));
  out.push(a.elements > 0 ? `${a.elements} element${a.elements === 1 ? '' : 's'}${a.trade ? ` · ${a.trade}` : ''}` : a.notModelled ? 'not in the model' : 'no elements linked');
  if (a.site) out.push('dates or progress from site records');
  return out;
}

export function installGantt(app: ViewerApp, sc: ScheduleController): GanttApi {
  const stage = document.getElementById('stage') ?? app.canvas.parentElement ?? document.body;
  if (!document.getElementById(STYLE_ID)) {
    const st = document.createElement('style');
    st.id = STYLE_ID;
    st.textContent = CSS;
    document.head.appendChild(st);
  }
  const phoneMq = typeof matchMedia === 'function' ? matchMedia(PHONE_QUERY) : null;
  const isPhone = (): boolean => !!phoneMq?.matches;

  // ---- DOM
  const root = el('div', '', { id: GANTT_ID, role: 'region', 'aria-label': 'Gantt chart', 'data-xgt': 'panel', 'data-help-key': '4D tab/Gantt chart' });
  root.hidden = true;
  const grip = el('div', 'xgt-grip', { role: 'separator', 'aria-orientation': 'horizontal', tabindex: '0', 'aria-label': 'Resize the Gantt chart', 'data-xgt': 'grip' });
  const head = el('div', 'xgt-head', { 'data-xgt': 'header', title: 'Click to collapse or expand the Gantt chart (Shift+G)' });
  const chev = el('button', 'xgt-chev', { type: 'button', 'aria-label': 'Collapse the Gantt chart', 'aria-expanded': 'true', 'data-xgt': 'toggle' }, '▾');
  const title = el('span', 'xgt-title', undefined, 'Gantt');
  const sub = el('span', 'xgt-sub', { 'data-xgt': 'sub' });
  const tools = el('div', 'xgt-tools');
  const filter = el('input', 'xgt-opt', { type: 'search', placeholder: 'Filter code or name', 'aria-label': 'Filter activities by code or name', 'data-xgt': 'filter' });
  const mk = (text: string, label: string, key: string, cls = 'xgt-opt'): HTMLButtonElement => el('button', cls, { type: 'button', 'aria-label': label, title: label, 'data-xgt': key }, text);
  const critBtn = mk('Critical', 'Show only critical activities', 'only-critical');
  critBtn.setAttribute('aria-pressed', 'false');
  const elBtn = mk('With elements', 'Show only activities with linked elements', 'only-elements', 'xgt-opt xgt-wide');
  elBtn.setAttribute('aria-pressed', 'false');
  const fitBtn = mk('Fit', 'Fit the whole job in the width', 'zoom-fit');
  const weeksBtn = mk('Weeks', 'Zoom to weeks', 'zoom-weeks', 'xgt-opt xgt-wide');
  const monthsBtn = mk('Months', 'Zoom to months', 'zoom-months', 'xgt-opt xgt-wide');
  const closeBtn = mk('×', 'Close the Gantt chart', 'close', '');
  closeBtn.classList.add('xgt-close');
  tools.append(filter, critBtn, elBtn, fitBtn, weeksBtn, monthsBtn, closeBtn);
  head.append(chev, title, sub, tools);
  const scroller = el('div', 'xgt-scroll', { 'data-xgt': 'scroll' });
  const spacer = el('div', 'xgt-spacer');
  const canvas = el('canvas', '', { tabindex: '0', role: 'grid', 'aria-label': 'Activities and their dates. Arrow keys move between rows, Enter selects the elements.', 'data-xgt': 'canvas' });
  const empty = el('div', 'xgt-empty', { 'data-xgt': 'empty' }, '');
  empty.hidden = true;
  scroller.append(canvas, spacer, empty);
  const tip = el('div', 'xgt-tip', { role: 'tooltip' });
  tip.hidden = true;
  root.append(grip, head, scroller, tip);
  stage.appendChild(root);
  const ctx = canvas.getContext('2d');

  // ---- data and view state
  let acts: GanttActivity[] = [];
  let rows: GanttRow[] = [];
  let planRef: FourDPlan | null = null;
  const collapsedGroups = new Set<string>();
  let query = '';
  let onlyCritical = false;
  let onlyElements = false;
  let scale: TimeScale = { t0: 0, ppms: 1 / DAY_MS };
  let range: [number, number] = [0, DAY_MS];
  let selected = new Set<string>();
  let active: string | null = null;
  let hover = -1;
  let filmMs: number | null = null;
  let userHoldUntil = 0;
  let dirty = true;
  let raf = 0;
  let fromSelf = 0;
  let colours: Colours = { bg: '#141820', fg: '#dfe6ee', dim: '#8d99a8', line: '#262d3a', hover: '#1c2230', sel: '#1f4a7a', accent: '#3b9cff', dark: true };
  let cw = 0;
  let ch = 0;
  const geo = (): { labelW: number; rowH: number } => (isPhone() ? { labelW: 120, rowH: 28 } : { labelW: 260, rowH: 22 });
  const chartW = (): number => Math.max(40, cw - geo().labelW);
  const barGeo = (): { rowH: number; barH: number; barTop: number } => { const g = geo(); return { rowH: g.rowH, barH: 11, barTop: Math.round((g.rowH - 11) / 2) - 2 }; };

  const present = (): boolean => !!sc.plan && acts.length > 0;
  /** The 4D tab is the selected tab (a wide screen: and the sidebar is open). On a phone the sheet folds away to show the chart, so the tab being selected is what counts. */
  const tab4d = (): boolean => {
    const rs = getRightSidebar();
    if (!rs) return true; // a page without the right sidebar has no other tab to hide it for
    return isPhone() ? rs.activeTab === '4d' : rs.tabsVisible('4d');
  };
  const visibleNow = (): boolean => ganttVisible({ present: present(), shown: ganttState().shown, tab4d: tab4d(), film: sc.filming });

  function readColours(): void {
    const cs = getComputedStyle(root);
    const v = (n: string, d: string): string => cs.getPropertyValue(n).trim() || d;
    colours = { bg: v('--sb-bg', colours.bg), fg: v('--sb-fg', colours.fg), dim: v('--sb-dim', colours.dim), line: v('--sb-line', colours.line), hover: v('--sb-hover', colours.hover), sel: v('--sb-sel', colours.sel), accent: v('--sb-accent', colours.accent), dark: true };
    const m = /^#([0-9a-f]{6})$/i.exec(colours.bg);
    if (m) { const n = parseInt(m[1]!, 16); colours.dark = 0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255) < 140; }
  }

  function rebuildRows(): void {
    rows = buildRows(acts, { collapsed: collapsedGroups, filter: query, onlyCritical, onlyWithElements: onlyElements });
    spacer.style.height = `${rows.length * geo().rowH + AXIS_H}px`;
    empty.hidden = rows.length > 0 || !present();
    empty.textContent = rows.length === 0 && present() ? 'No activity matches the filter.' : '';
    const n = acts.length;
    sub.textContent = `${n} activit${n === 1 ? 'y' : 'ies'}${rows.length && rows.filter((r) => r.kind === 'task').length !== n ? ` · ${rows.filter((r) => r.kind === 'task').length} shown` : ''}${sc.plan?.schedule.dataDate ? ` · data date ${sc.plan.schedule.dataDate.slice(0, 10)}` : ''}`;
    dirty = true;
  }

  function fit(): void {
    const r = rowsRange(rows) ?? (planRef ? [planRef.window.from, planRef.window.to] as [number, number] : range);
    range = r;
    scale = fitScale(r[0], r[1], chartW());
    dirty = true;
  }

  /** Re-read the plan and its activities (a plan was built, site progress or a baseline changed). */
  function refresh(): void {
    const plan = sc.plan;
    if (!plan) { acts = []; rows = []; planRef = null; layout(); return; }
    const first = planRef !== plan;
    acts = sc.ganttActivities();
    if (first) { planRef = plan; collapsedGroups.clear(); selected = new Set(); active = null; }
    rebuildRows();
    if (first) fit();
    layout();
    syncFromSelection(false);
  }

  // ---- layout of the panel in the stage
  function totalHeight(): number {
    const s = ganttState();
    return s.collapsed ? GANTT_HEAD_H : panelHeight(s, isPhone(), maxPanelHeight(stage.clientHeight || 600));
  }

  function layout(): void {
    const show = visibleNow();
    root.hidden = !show;
    const s = ganttState();
    root.setAttribute('data-collapsed', String(s.collapsed));
    chev.textContent = s.collapsed ? '▴' : '▾';
    chev.setAttribute('aria-expanded', String(!s.collapsed));
    chev.setAttribute('aria-label', s.collapsed ? 'Expand the Gantt chart' : 'Collapse the Gantt chart');
    const h = totalHeight();
    root.style.height = `${h}px`;
    stage.classList.toggle('xgt-open', show);
    stage.style.setProperty('--xgt-total', show ? `${h}px` : '0px');
    if (show) resizeCanvas();
    dirty = true;
    kick();
  }

  function resizeCanvas(): void {
    const w = scroller.clientWidth;
    const h = scroller.clientHeight;
    if (w <= 0 || h <= 0) return;
    const dpr = window.devicePixelRatio || 1;
    if (w !== cw || h !== ch || canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      cw = w; ch = h;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      canvas.style.width = `${w}px`;
      canvas.style.height = `${h}px`;
      // the canvas is sticky at the top of the scroll box: the spacer after it starts at the top too, so the scroll height is the rows' only
      spacer.style.marginTop = `-${h}px`;
      dirty = true;
    }
  }

  // ---- drawing
  function kick(): void { if (!raf && dirty && visibleNow() && !ganttState().collapsed) raf = requestAnimationFrame(draw); }

  function draw(): void {
    raf = 0;
    if (!ctx || !visibleNow() || ganttState().collapsed) return;
    resizeCanvas();
    if (cw <= 0) return;
    dirty = false;
    readColours();
    const dpr = window.devicePixelRatio || 1;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const { labelW, rowH } = geo();
    const W = cw;
    const H = ch;
    const bg = barGeo();
    const plan = sc.plan!;
    const scrollTop = scroller.scrollTop;
    ctx.clearRect(0, 0, W, H);
    ctx.fillStyle = colours.bg;
    ctx.fillRect(0, 0, W, H);
    ctx.font = "12px system-ui, -apple-system, 'Segoe UI', sans-serif";
    ctx.textBaseline = 'middle';
    const cwid = W - labelW;
    const win = visibleWindow(scrollTop, H - AXIS_H, rowH, rows.length);
    const sx = (ms: number): number => labelW + xOf(scale, ms);
    const ticks = axisTicks(scale, cwid);

    // grid lines
    ctx.lineWidth = 1;
    for (const t of ticks) {
      const x = Math.round(labelW + t.x) + 0.5;
      if (x < labelW || x > W) continue;
      ctx.strokeStyle = t.major ? colours.line : `${colours.line}99`;
      ctx.beginPath(); ctx.moveTo(x, AXIS_H); ctx.lineTo(x, H); ctx.stroke();
    }

    // rows
    ctx.save();
    ctx.beginPath(); ctx.rect(0, AXIS_H, W, H - AXIS_H); ctx.clip();
    for (let i = win.first; i < win.last; i++) {
      const r = rows[i]!;
      const y = AXIS_H + i * rowH - scrollTop;
      const isSel = r.kind === 'task' && selected.has(r.act!.code);
      const isActive = r.kind === 'task' && r.act!.code === active;
      if (isSel || isActive || i === hover) {
        ctx.fillStyle = isActive ? `${colours.accent}55` : isSel ? `${colours.accent}33` : `${colours.fg}12`;
        ctx.fillRect(0, y, W, rowH);
      } else if (r.kind === 'group') {
        ctx.fillStyle = `${colours.fg}0a`;
        ctx.fillRect(0, y, W, rowH);
      }
      ctx.strokeStyle = `${colours.line}80`;
      ctx.beginPath(); ctx.moveTo(0, Math.round(y + rowH) - 0.5); ctx.lineTo(W, Math.round(y + rowH) - 0.5); ctx.stroke();
      drawLabel(r, y, labelW, rowH);
      drawBar(r, y, plan, sx, bg, isSel || isActive);
    }
    ctx.restore();

    // label column edge
    ctx.strokeStyle = colours.line;
    ctx.beginPath(); ctx.moveTo(labelW - 0.5, 0); ctx.lineTo(labelW - 0.5, H); ctx.stroke();

    // vertical lines: data date, today, the film
    ctx.save();
    ctx.beginPath(); ctx.rect(labelW, 0, cwid, H); ctx.clip();
    const dd = parseLocal(plan.schedule.dataDate);
    if (dd !== undefined) vline(sx(dd), AMBER, [4, 3], 'Data date');
    const td = todayMs();
    if (td !== dd) vline(sx(td), colours.accent, [1, 3], 'Today');
    if (filmMs !== null) vline(sx(filmMs), colours.fg, [], isoDay(filmMs), true);
    ctx.restore();

    // axis band
    ctx.fillStyle = colours.bg;
    ctx.fillRect(0, 0, W, AXIS_H);
    ctx.fillStyle = `${colours.fg}0d`;
    ctx.fillRect(labelW, 0, cwid, AXIS_H);
    ctx.strokeStyle = colours.line;
    ctx.beginPath(); ctx.moveTo(0, AXIS_H - 0.5); ctx.lineTo(W, AXIS_H - 0.5); ctx.stroke();
    ctx.save();
    ctx.beginPath(); ctx.rect(labelW, 0, cwid, AXIS_H); ctx.clip();
    ctx.font = "11px system-ui, -apple-system, 'Segoe UI', sans-serif";
    for (const t of ticks) {
      const x = Math.round(labelW + t.x) + 0.5;
      ctx.strokeStyle = t.major ? colours.dim : `${colours.dim}80`;
      ctx.beginPath(); ctx.moveTo(x, t.major ? 2 : AXIS_H - 8); ctx.lineTo(x, AXIS_H); ctx.stroke();
      if (t.label) {
        ctx.fillStyle = t.major ? colours.fg : colours.dim;
        ctx.fillText(t.label, x + 3, t.major ? 10 : AXIS_H - 12);
      }
    }
    for (const m of plan.milestones) {
      const x = sx(m.at);
      if (x < labelW - 6 || x > W + 6) continue;
      diamond(x, AXIS_H - 4, 3, AMBER);
    }
    if (filmMs !== null) {
      const x = sx(filmMs);
      ctx.fillStyle = colours.fg;
      ctx.beginPath(); ctx.moveTo(x - 5, 0); ctx.lineTo(x + 5, 0); ctx.lineTo(x, 7); ctx.closePath(); ctx.fill();
    }
    ctx.restore();
    ctx.fillStyle = colours.dim;
    ctx.font = "11px system-ui, -apple-system, 'Segoe UI', sans-serif";
    ctx.fillText(isPhone() ? 'Activity' : 'WBS and activity', 8, AXIS_H / 2);
  }

  function vline(x: number, colour: string, dash: number[], label: string, strong = false): void {
    if (!ctx) return;
    ctx.save();
    ctx.strokeStyle = colour;
    ctx.fillStyle = colour;
    ctx.lineWidth = strong ? 2 : 1;
    ctx.setLineDash(dash);
    const px = Math.round(x) + 0.5;
    ctx.beginPath(); ctx.moveTo(px, strong ? 0 : AXIS_H); ctx.lineTo(px, ch); ctx.stroke();
    ctx.setLineDash([]);
    if (!strong) { ctx.font = "10px system-ui, sans-serif"; ctx.fillText(label, px + 3, AXIS_H + 8); }
    ctx.restore();
  }

  function diamond(x: number, y: number, r: number, fill: string, stroke?: string): void {
    if (!ctx) return;
    ctx.beginPath(); ctx.moveTo(x, y - r); ctx.lineTo(x + r, y); ctx.lineTo(x, y + r); ctx.lineTo(x - r, y); ctx.closePath();
    ctx.fillStyle = fill; ctx.fill();
    if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = 1; ctx.stroke(); }
  }

  function fitLabel(text: string, maxW: number): string {
    if (!ctx || ctx.measureText(text).width <= maxW) return text;
    let n = text.length;
    while (n > 1 && ctx.measureText(`${text.slice(0, n)}…`).width > maxW) n--;
    return `${text.slice(0, n)}…`;
  }

  function drawLabel(r: GanttRow, y: number, labelW: number, rowH: number): void {
    if (!ctx) return;
    const indent = 8 + r.depth * 12;
    const cy = y + rowH / 2;
    if (r.kind === 'group') {
      ctx.fillStyle = colours.dim;
      ctx.beginPath();
      if (r.collapsed) { ctx.moveTo(indent, cy - 4); ctx.lineTo(indent + 6, cy); ctx.lineTo(indent, cy + 4); } else { ctx.moveTo(indent - 1, cy - 2); ctx.lineTo(indent + 7, cy - 2); ctx.lineTo(indent + 3, cy + 4); }
      ctx.closePath(); ctx.fill();
      ctx.font = "600 12px system-ui, -apple-system, 'Segoe UI', sans-serif";
      ctx.fillStyle = colours.fg;
      ctx.fillText(fitLabel(`${r.label}  (${r.count})`, labelW - indent - 20), indent + 12, cy);
    } else {
      const a = r.act!;
      ctx.font = "12px system-ui, -apple-system, 'Segoe UI', sans-serif";
      ctx.globalAlpha = a.elements === 0 ? 0.55 : 1;
      let x = indent;
      if (!isPhone()) {
        ctx.fillStyle = a.critical ? CRITICAL : colours.dim;
        ctx.fillText(fitLabel(a.code, 66), x, cy);
        x += 72;
      }
      ctx.fillStyle = colours.fg;
      ctx.fillText(fitLabel(a.name, labelW - x - 6), x, cy);
      ctx.globalAlpha = 1;
    }
  }

  function drawBar(r: GanttRow, y: number, plan: FourDPlan, sx: (ms: number) => number, g: { rowH: number; barH: number; barTop: number }, hot: boolean): void {
    if (!ctx) return;
    const { labelW } = geo();
    const x0 = sx(r.start);
    const x1 = sx(r.end);
    if (x1 < labelW - 8 || x0 > cw + 8) return;
    ctx.save();
    ctx.beginPath(); ctx.rect(labelW, y, cw - labelW, g.rowH); ctx.clip();
    const top = y + g.barTop;
    if (r.kind === 'group') {
      // a summary bracket
      ctx.fillStyle = `${colours.fg}99`;
      ctx.fillRect(x0, top + 3, Math.max(2, x1 - x0), 4);
      ctx.fillRect(x0, top + 3, 2, 8);
      ctx.fillRect(Math.max(x0, x1 - 2), top + 3, 2, 8);
      ctx.restore();
      return;
    }
    const a = r.act!;
    if (a.milestone) {
      diamond(x0, top + g.barH / 2, 6, AMBER, a.critical ? CRITICAL : undefined);
      if (hot) { ctx.strokeStyle = colours.accent; ctx.lineWidth = 2; ctx.strokeRect(x0 - 8, top - 1, 16, g.barH + 2); }
      ctx.restore();
      return;
    }
    const w = Math.max(3, x1 - x0);
    const colour = tradeColour(a.trade, plan.style.colours);
    const dim = a.elements === 0;
    ctx.globalAlpha = dim ? 0.35 : 1;
    const frac = a.percent !== undefined ? Math.max(0, Math.min(1, a.percent / 100)) : null;
    // the planned span, a lighter bar; the done part in full colour
    ctx.fillStyle = colour;
    ctx.globalAlpha = (dim ? 0.35 : 1) * (frac === null ? 0.85 : 0.38);
    roundRect(x0, top, w, g.barH, 3); ctx.fill();
    if (frac !== null && frac > 0) {
      ctx.globalAlpha = dim ? 0.35 : 1;
      ctx.save();
      roundRect(x0, top, w, g.barH, 3); ctx.clip();
      ctx.fillStyle = colour;
      ctx.fillRect(x0, top, w * frac, g.barH);
      ctx.restore();
    }
    ctx.globalAlpha = dim ? 0.5 : 1;
    if (a.critical) { ctx.strokeStyle = CRITICAL; ctx.lineWidth = 1.5; roundRect(x0, top, w, g.barH, 3); ctx.stroke(); }
    if (a.notModelled) { ctx.strokeStyle = colours.dim; ctx.setLineDash([3, 2]); ctx.lineWidth = 1; roundRect(x0, top, w, g.barH, 3); ctx.stroke(); ctx.setLineDash([]); }
    if (a.site) { ctx.fillStyle = colours.fg; ctx.fillRect(x0 + 1, top + g.barH - 3, Math.min(w - 2, 10), 2); }
    ctx.globalAlpha = 1;
    // the baseline: a thin bar under the planned one
    if (a.baseStart !== undefined && a.baseEnd !== undefined) {
      const b0 = sx(a.baseStart);
      const b1 = sx(a.baseEnd);
      ctx.fillStyle = colours.dim;
      ctx.fillRect(b0, top + g.barH + 2, Math.max(2, b1 - b0), 3);
    }
    if (hot) { ctx.strokeStyle = colours.accent; ctx.lineWidth = 2; roundRect(x0 - 1, top - 1, w + 2, g.barH + 2, 4); ctx.stroke(); }
    ctx.restore();
  }

  function roundRect(x: number, y: number, w: number, h: number, r: number): void {
    if (!ctx) return;
    const k = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + k, y); ctx.lineTo(x + w - k, y); ctx.arcTo(x + w, y, x + w, y + k, k); ctx.lineTo(x + w, y + h - k); ctx.arcTo(x + w, y + h, x + w - k, y + h, k);
    ctx.lineTo(x + k, y + h); ctx.arcTo(x, y + h, x, y + h - k, k); ctx.lineTo(x, y + k); ctx.arcTo(x, y, x + k, y, k); ctx.closePath();
  }

  // ---- sync with 3D and the film
  /** The activity rows of what is selected in 3D; scroll to the first. */
  function syncFromSelection(scrollTo = true): void {
    if (fromSelf > 0) return;
    if (!present()) return;
    let codes = new Set<string>();
    try { codes = sc.activitiesOfElements(sc.selectedGlobalIds()); } catch { /* no model yet */ }
    selected = codes;
    if (scrollTo && codes.size) {
      let idx = rowsForCodes(rows, codes);
      if (!idx.length) {
        // the rows are hidden by a collapsed group or a filter: open the groups of the first activity
        const a = acts.find((x) => codes.has(x.code));
        if (a) {
          const path = a.wbsPath.length ? a.wbsPath : ['No WBS'];
          let changed = false;
          for (let i = 0; i < path.length; i++) changed = collapsedGroups.delete(`wbs:${path.slice(0, i + 1).join('/')}`) || changed;
          if (changed) rebuildRows();
          idx = rowsForCodes(rows, codes);
        }
      }
      if (idx.length) {
        const to = scrollToRow(idx[0]!, scroller.scrollTop, Math.max(1, ch - AXIS_H), geo().rowH, rows.length);
        if (to !== null) scroller.scrollTop = to;
      }
    }
    dirty = true;
    kick();
  }
  const onSelection = (): void => syncFromSelection(true);
  document.addEventListener('xray-selection', onSelection);

  function pickRow(i: number, o: { add?: boolean; frame?: boolean } = {}): number {
    const r = rows[i];
    if (!r || r.kind !== 'task' || !r.act) return 0;
    active = r.act.code;
    fromSelf++;
    let n = 0;
    try { n = sc.selectActivities([r.act.code], { frame: o.frame !== false, add: !!o.add }); } finally { setTimeout(() => { fromSelf--; }, 0); }
    selected = o.add ? new Set([...selected, r.act.code]) : new Set([r.act.code]);
    dirty = true; kick();
    return n;
  }

  let seeking = false;
  let pendingSeek: number | null = null;
  function seek(ms: number): void {
    const plan = sc.plan;
    if (!plan) return;
    const t = Math.max(plan.window.from, Math.min(plan.window.to, ms));
    if (seeking) { pendingSeek = t; return; }
    seeking = true;
    filmMs = t;
    userHoldUntil = 0;
    dirty = true; kick();
    void sc.seekDate(t).finally(() => {
      seeking = false;
      if (pendingSeek !== null) { const p = pendingSeek; pendingSeek = null; seek(p); }
    });
  }

  // ---- pointer, wheel, keys
  const local = (e: { clientX: number; clientY: number }): { x: number; y: number } => { const r = canvas.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; };
  const touch = (): void => { userHoldUntil = Date.now() + 5000; };
  type Drag = { kind: 'pan' | 'scrub'; x: number; y: number; moved: boolean; id: number };
  let drag: Drag | null = null;
  const pointers = new Map<number, { x: number; y: number }>();
  let pinch: { d: number; ppms: number } | null = null;

  canvas.addEventListener('pointerdown', (e) => {
    const p = local(e);
    pointers.set(e.pointerId, p);
    canvas.setPointerCapture?.(e.pointerId);
    tip.hidden = true;
    if (pointers.size === 2) {
      const [a, b] = [...pointers.values()];
      pinch = { d: Math.hypot(a!.x - b!.x, a!.y - b!.y) || 1, ppms: scale.ppms };
      drag = null;
      return;
    }
    const { labelW } = geo();
    if (p.y < AXIS_H && p.x >= labelW) {
      drag = { kind: 'scrub', x: p.x, y: p.y, moved: false, id: e.pointerId };
      seek(timeAt(scale, p.x - labelW));
      return;
    }
    drag = { kind: 'pan', x: p.x, y: p.y, moved: false, id: e.pointerId };
  });

  canvas.addEventListener('pointermove', (e) => {
    const p = local(e);
    if (pointers.has(e.pointerId)) pointers.set(e.pointerId, p);
    const { labelW, rowH } = geo();
    if (pinch && pointers.size >= 2) {
      const [a, b] = [...pointers.values()];
      const d = Math.hypot(a!.x - b!.x, a!.y - b!.y) || 1;
      const mid = (a!.x + b!.x) / 2 - labelW;
      const target = pinch.ppms * (d / pinch.d);
      scale = zoomAt(scale, mid, target / scale.ppms);
      touch(); dirty = true; kick();
      return;
    }
    if (drag && drag.id === e.pointerId) {
      if (drag.kind === 'scrub') { seek(timeAt(scale, p.x - labelW)); return; }
      const dx = p.x - drag.x;
      if (Math.abs(dx) > 3 || Math.abs(p.y - drag.y) > 3) drag.moved = true;
      if (drag.moved && dx !== 0) { scale = panBy(scale, dx); drag.x = p.x; touch(); dirty = true; kick(); }
      return;
    }
    // hover
    const row = rowAt(p.y - AXIS_H + scroller.scrollTop, rowH, rows.length);
    const newHover = p.y >= AXIS_H ? row : -1;
    if (newHover !== hover) { hover = newHover; dirty = true; kick(); }
    canvas.style.cursor = p.y < AXIS_H && p.x >= labelW ? 'ew-resize' : 'default';
    const r = rows[row];
    if (p.y >= AXIS_H && r && r.kind === 'task' && r.act) {
      const lines = tooltipLines(r.act);
      tip.replaceChildren();
      const b = el('b', '', undefined, lines[0]!);
      tip.append(b, ...lines.slice(1).map((l) => el('span', '', undefined, l)).flatMap((n) => [n, document.createElement('br')]));
      tip.hidden = false;
      const rr = root.getBoundingClientRect();
      const tx = Math.min(e.clientX - rr.left + 14, Math.max(0, rr.width - tip.offsetWidth - 6));
      const ty = e.clientY - rr.top - tip.offsetHeight - 10;
      tip.style.left = `${Math.max(4, tx)}px`;
      tip.style.top = `${ty < 4 ? e.clientY - rr.top + 18 : ty}px`;
    } else tip.hidden = true;
  });

  const endPointer = (e: PointerEvent): void => {
    const p = local(e);
    pointers.delete(e.pointerId);
    if (pointers.size < 2) pinch = null;
    const d = drag;
    if (!d || d.id !== e.pointerId) return;
    drag = null;
    if (d.kind === 'scrub' || d.moved || e.type === 'pointercancel') return;
    // a click
    const { labelW, rowH } = geo();
    const i = rowAt(p.y - AXIS_H + scroller.scrollTop, rowH, rows.length);
    if (p.y < AXIS_H || i < 0) return;
    const r = rows[i]!;
    if (r.kind === 'group') {
      if (p.x < labelW || hitTest(rows, scale, p.x - labelW, p.y - AXIS_H + scroller.scrollTop, barGeo())?.part === 'group') toggleGroup(r.key);
      return;
    }
    pickRow(i, { add: e.shiftKey });
  };
  canvas.addEventListener('pointerup', endPointer);
  canvas.addEventListener('pointercancel', endPointer);
  canvas.addEventListener('pointerleave', () => { tip.hidden = true; if (hover !== -1 && !drag) { hover = -1; dirty = true; kick(); } });

  function toggleGroup(key: string): void {
    if (collapsedGroups.has(key)) collapsedGroups.delete(key); else collapsedGroups.add(key);
    rebuildRows();
    kick();
  }

  canvas.addEventListener('wheel', (e) => {
    const p = local(e);
    const { labelW } = geo();
    const onAxis = p.y < AXIS_H && p.x >= labelW;
    if (e.ctrlKey || e.metaKey || onAxis) {
      e.preventDefault();
      const f = Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0015));
      scale = zoomAt(scale, Math.max(0, p.x - labelW), f);
      touch(); dirty = true; kick();
    } else if (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
      e.preventDefault();
      scale = panBy(scale, -(e.shiftKey && !e.deltaX ? e.deltaY : e.deltaX));
      touch(); dirty = true; kick();
    }
  }, { passive: false });
  scroller.addEventListener('scroll', () => { dirty = true; kick(); }, { passive: true });

  canvas.addEventListener('keydown', (e) => {
    const cur = active ? rowsForCodes(rows, new Set([active]))[0] ?? -1 : -1;
    const go = (i: number): void => {
      const n = Math.max(0, Math.min(rows.length - 1, i));
      const r = rows[n];
      if (!r) return;
      if (r.kind === 'task' && r.act) { active = r.act.code; } else active = null;
      const to = scrollToRow(n, scroller.scrollTop, Math.max(1, ch - AXIS_H), geo().rowH, rows.length);
      if (to !== null) scroller.scrollTop = to;
      hover = n; dirty = true; kick();
    };
    if (e.key === 'ArrowDown') { e.preventDefault(); go(cur + 1 || (hover >= 0 ? hover + 1 : 0)); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); go((cur >= 0 ? cur : hover) - 1); }
    else if (e.key === 'Home') { e.preventDefault(); go(0); }
    else if (e.key === 'End') { e.preventDefault(); go(rows.length - 1); }
    else if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      const i = hover >= 0 ? hover : cur;
      const r = rows[i];
      if (r?.kind === 'group') toggleGroup(r.key); else if (r) pickRow(i, { add: e.shiftKey });
    } else if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      const r = rows[hover >= 0 ? hover : cur];
      if (r?.kind === 'group') { e.preventDefault(); if ((e.key === 'ArrowLeft') !== !!r.collapsed) toggleGroup(r.key); }
    } else if (e.key === '+' || e.key === '=') { scale = zoomAt(scale, chartW() / 2, 1.4); touch(); dirty = true; kick(); }
    else if (e.key === '-') { scale = zoomAt(scale, chartW() / 2, 1 / 1.4); touch(); dirty = true; kick(); }
  });

  // ---- header controls
  head.addEventListener('click', (e) => {
    const t = e.target as HTMLElement;
    if (t.closest('input') || (t.closest('button') && !t.closest('.xgt-chev'))) return;
    setCollapsed(!ganttState().collapsed);
  });
  chev.addEventListener('keydown', (e) => e.stopPropagation());
  closeBtn.addEventListener('click', () => api.close());
  const setFlag = (btn: HTMLButtonElement, on: boolean): void => { btn.setAttribute('aria-pressed', String(on)); };
  critBtn.addEventListener('click', () => { onlyCritical = !onlyCritical; setFlag(critBtn, onlyCritical); rebuildRows(); kick(); });
  elBtn.addEventListener('click', () => { onlyElements = !onlyElements; setFlag(elBtn, onlyElements); rebuildRows(); kick(); });
  let ft: ReturnType<typeof setTimeout> | null = null;
  filter.addEventListener('input', () => { if (ft) clearTimeout(ft); ft = setTimeout(() => { query = filter.value; rebuildRows(); scroller.scrollTop = 0; kick(); }, 120); });
  filter.addEventListener('keydown', (e) => { if (e.key === 'Escape') { filter.value = ''; query = ''; rebuildRows(); kick(); filter.blur(); e.stopPropagation(); } });
  const zoomTo = (how: ZoomPreset): void => {
    if (how === 'fit') fit();
    else scale = presetScale(how, range, chartW(), filmMs ?? parseLocal(sc.plan?.schedule.dataDate) ?? timeAt(scale, chartW() / 2));
    dirty = true; kick();
  };
  fitBtn.addEventListener('click', () => { zoomTo('fit'); userHoldUntil = 0; });
  weeksBtn.addEventListener('click', () => zoomTo('weeks'));
  monthsBtn.addEventListener('click', () => zoomTo('months'));

  function setCollapsed(on: boolean): void {
    setGanttState({ collapsed: on, shown: true });
    layout();
    if (!on) { dirty = true; kick(); }
  }

  // ---- the resize grip
  {
    let start: { y: number; h: number } | null = null;
    grip.addEventListener('pointerdown', (e) => { start = { y: e.clientY, h: totalHeight() }; grip.setPointerCapture(e.pointerId); grip.classList.add('drag'); e.preventDefault(); });
    grip.addEventListener('pointermove', (e) => {
      if (!start) return;
      const h = Math.round(Math.max(96, Math.min(maxPanelHeight(stage.clientHeight || 600), start.h + (start.y - e.clientY))));
      setGanttState({ height: h }, false);
      layout();
    });
    const end = (): void => { if (!start) return; start = null; grip.classList.remove('drag'); setGanttState({}); };
    grip.addEventListener('pointerup', end);
    grip.addEventListener('pointercancel', end);
    grip.addEventListener('keydown', (e) => {
      if (e.key !== 'ArrowUp' && e.key !== 'ArrowDown') return;
      e.preventDefault();
      setGanttState({ height: Math.round(Math.max(96, Math.min(maxPanelHeight(stage.clientHeight || 600), totalHeight() + (e.key === 'ArrowUp' ? 24 : -24)))) });
      layout();
    });
  }

  // ---- keep up
  const offSc = sc.onChange(() => { if (sc.plan !== planRef || sc.ganttActivities() !== acts) refresh(); });
  const offState = onGanttState(() => layout());
  // the chart follows the tab: another tab or a collapsed sidebar hides it, 4D brings it back in the state it was left; a film keeps it
  onRightSidebarChange(() => layout());
  let wasFilming = sc.filming;
  const filmChanged = (): void => { if (sc.filming !== wasFilming) { wasFilming = sc.filming; layout(); } };
  onPlayChange(() => filmChanged());
  sc.onChange(filmChanged);
  if (typeof ResizeObserver !== 'undefined') new ResizeObserver(() => { layout(); }).observe(stage);
  phoneMq?.addEventListener?.('change', () => { rebuildRows(); layout(); });
  const tick = setInterval(() => {
    filmChanged();
    if (!visibleNow() || ganttState().collapsed) return;
    const ms = sc.playing ? sc.currentPlanMs() : null;
    const was = filmMs;
    if (sc.playing) filmMs = ms; else if (was !== null && !seeking) filmMs = null;
    if (filmMs !== was) {
      if (filmMs !== null && Date.now() > userHoldUntil) scale = followDate(scale, filmMs, chartW());
      dirty = true; kick();
    }
  }, 100);
  void offSc; void offState; void tick;

  // ---- the key and the API
  registerAction({
    id: 'gantt.toggle',
    label: 'Gantt chart: collapse or expand',
    group: 'Panels',
    keys: ['Shift+g'],
    description: 'Collapse the Gantt chart of the 4D schedule to its header, or expand it (it opens when it was closed)',
    enabled: () => !!sc.plan,
    run: () => { api.toggle(); },
  });

  const api: GanttApi = {
    state: () => ({
      shown: visibleNow(), remembered: ganttState().shown, present: present(), collapsed: ganttState().collapsed, height: totalHeight(), rows: rows.length, activities: acts.length,
      scale: { t0: scale.t0, pxPerDay: scale.ppms * DAY_MS }, film: filmMs, selected: [...selected], active, filter: query,
    }),
    open(o = {}) { setGanttState({ shown: true, collapsed: !!o.collapsed }); getRightSidebar()?.showTab('4d'); refresh(); if (!o.collapsed && isPhone()) getRightSidebar()?.setCollapsed(true, false); return visibleNow(); },
    collapse(on = true) { setGanttState({ shown: true, collapsed: on }); layout(); return visibleNow(); },
    close() { setGanttState({ shown: false }); layout(); },
    toggle() {
      if (sc.plan && !present()) refresh();
      const s = ganttState();
      if (!tab4d() && !sc.filming) {
        // another tab is open: the chart is hidden, so Shift+G brings the 4D tab up and opens the chart
        getRightSidebar()?.showTab('4d');
        setGanttState({ shown: true, collapsed: false });
      } else if (!s.shown) setGanttState({ shown: true, collapsed: false }); else setGanttState({ collapsed: !s.collapsed });
      layout();
      if (isPhone() && visibleNow() && !ganttState().collapsed) getRightSidebar()?.setCollapsed(true, false);
      return visibleNow();
    },
    zoom: (how) => zoomTo(how),
    setFilter(text, o = {}) {
      filter.value = text; query = text;
      if (o.onlyCritical !== undefined) { onlyCritical = o.onlyCritical; setFlag(critBtn, onlyCritical); }
      if (o.onlyWithElements !== undefined) { onlyElements = o.onlyWithElements; setFlag(elBtn, onlyElements); }
      rebuildRows(); scroller.scrollTop = 0; kick();
    },
    pick(code, o = {}) { const i = rowsForCodes(rows, new Set([code]))[0]; return i === undefined ? 0 : pickRow(i, { ...(o.add ? { add: true } : {}) }); },
    drawn() { const w = visibleWindow(scroller.scrollTop, Math.max(1, ch - AXIS_H), geo().rowH, rows.length); return rows.slice(w.first, w.last).map((r) => r.key); },
    dateAtX: (x) => timeAt(scale, x),
    xOfDate: (ms) => geo().labelW + xOf(scale, ms),
    rowOf: (code) => rowsForCodes(rows, new Set([code]))[0] ?? -1,
    selectionChanged: () => syncFromSelection(true),
    rect: () => (root.hidden ? null : root.getBoundingClientRect()),
    layout: () => ({ ...geo(), axisH: AXIS_H }),
  };
  window.__xrayGantt = api;
  refresh();
  return api;
}

/** Open the Gantt for the "Gantt" button of the 4D tab: show it (expanded) and bring the viewer to it. */
export function openGantt(): boolean {
  const g = window.__xrayGantt;
  if (!g) return false;
  setGanttState({ shown: true, collapsed: false });
  return g.open();
}

