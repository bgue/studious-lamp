// The Gantt panel of the 4D film (style `gantt: panel`): a compact Gantt along the bottom of the frame. A header line with the date and
// a chevron, a time axis that moves with the film (the date line a third of the way in), and a few rows around the current date: the
// activities running now first, then the nearest ones, as bars in their trade colour with critical ones outlined red. `ganttPanelLayout`
// is pure geometry (tested); `paintGanttPanel` draws it with the same plain 2D calls as the rest of the HUD, in fixed light-on-dark colours.
// `open` (0..1) is the glide of `gantt expand` / `gantt collapse`: the body is clipped to that part of its height under the header.

import type { FourDPlan } from '../../schedule/types';
import { axisTicks, filmGantt } from '../../schedule/gantt';
import type { FilmGanttRow, Tick, TimeScale } from '../../schedule/gantt';
import { CRITICAL_RGB, toHex, tradeColour } from '../fourd/look';
import type { Rect } from './place';
import { fitText } from './text';

type Ctx = CanvasRenderingContext2D | OffscreenCanvasRenderingContext2D;

export interface GanttPanelOptions {
  rowH: number;
  headerH: number;
  axisH: number;
  /** Width of the label column (0: no names, the phone layout). */
  labelW: number;
  maxRows: number;
}

export const panelOptions = (compact: boolean): GanttPanelOptions => (compact ? { rowH: 8, headerH: 14, axisH: 9, labelW: 0, maxRows: 4 } : { rowH: 13, headerH: 18, axisH: 12, labelW: 150, maxRows: 7 });

/** Height of the body (axis and rows) of an expanded panel with `rows` rows. */
export const ganttBodyHeight = (rows: number, o: GanttPanelOptions): number => o.axisH + rows * o.rowH + 4;

/** The height the panel takes at `open` (0..1) with `rows` rows. */
export const ganttPanelHeight = (rows: number, o: GanttPanelOptions, open: number): number => o.headerH + Math.round(ganttBodyHeight(rows, o) * Math.min(1, Math.max(0, open)));

export interface GanttPanelRow {
  y: number;
  code: string;
  label: string;
  colour: string;
  state: FilmGanttRow['state'];
  critical: boolean;
  x: number;
  w: number;
}

export interface GanttPanelLayout {
  rect: Rect;
  open: number;
  headerH: number;
  /** x range of the date axis. */
  axis: { x: number; w: number; y: number; h: number };
  ticks: Tick[];
  rows: GanttPanelRow[];
  rowH: number;
  labelW: number;
  from: number;
  to: number;
  /** The date line, x in CSS px. */
  marker: { x: number };
  milestones: Array<{ x: number; name: string }>;
  hidden: number;
}

/** How many rows fit in `maxH` of height for the panel (at least 1 when it can show the header, 0 when it cannot). */
export function rowsThatFit(maxH: number, o: GanttPanelOptions): number {
  const free = maxH - o.headerH - o.axisH - 4;
  return Math.max(0, Math.min(o.maxRows, Math.floor(free / o.rowH)));
}

/** The panel's geometry in `rect` (its full expanded size, rect.h = header + body) for plan time `planMs`. */
export function ganttPanelLayout(plan: FourDPlan, rect: Rect, planMs: number, o: GanttPanelOptions, open = 1, rowsMax = o.maxRows): GanttPanelLayout {
  const film = filmGantt(plan, planMs, rowsMax);
  const axis = { x: rect.x + o.labelW, w: Math.max(1, rect.w - o.labelW), y: rect.y + o.headerH, h: o.axisH };
  const scale: TimeScale = { t0: film.from, ppms: axis.w / (film.to - film.from) };
  const px = (ms: number): number => axis.x + (ms - scale.t0) * scale.ppms;
  const ticks = axisTicks({ t0: scale.t0, ppms: scale.ppms }, axis.w).map((t) => ({ ...t, x: axis.x + t.x }));
  const rows: GanttPanelRow[] = film.rows.map((r, i) => {
    const x0 = Math.max(axis.x, px(r.task.start));
    const x1 = Math.min(axis.x + axis.w, px(r.task.end));
    return {
      y: axis.y + axis.h + 2 + i * o.rowH, code: r.task.code, label: `${r.task.code}  ${r.task.name}`, colour: tradeColour(r.task.trade, plan.style.colours), state: r.state,
      critical: r.task.critical, x: x0, w: Math.max(1.5, x1 - x0),
    };
  });
  const milestones = plan.milestones.filter((m) => m.at >= film.from && m.at <= film.to).map((m) => ({ x: px(m.at), name: m.name }));
  return { rect, open, headerH: o.headerH, axis, ticks, rows, rowH: o.rowH, labelW: o.labelW, from: film.from, to: film.to, marker: { x: px(planMs) }, milestones, hidden: film.hidden };
}

const FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif";
const PANEL = 'rgba(12, 16, 22, 0.86)';
const TEXT = 'rgba(203, 213, 225, 0.92)';

function rr(ctx: Ctx, x: number, y: number, w: number, h: number, r: number): void {
  const k = Math.max(0, Math.min(r, w / 2, h / 2));
  ctx.beginPath();
  ctx.moveTo(x + k, y);
  ctx.lineTo(x + w - k, y);
  ctx.arcTo(x + w, y, x + w, y + k, k);
  ctx.lineTo(x + w, y + h - k);
  ctx.arcTo(x + w, y + h, x + w - k, y + h, k);
  ctx.lineTo(x + k, y + h);
  ctx.arcTo(x, y + h, x, y + h - k, k);
  ctx.lineTo(x, y + k);
  ctx.arcTo(x, y, x + k, y, k);
  ctx.closePath();
}

export function paintGanttPanel(ctx: Ctx, g: GanttPanelLayout, date: string): void {
  const r = g.rect;
  const fullH = r.h;
  const shownH = g.headerH + (fullH - g.headerH) * g.open;
  ctx.save();
  ctx.fillStyle = PANEL;
  rr(ctx, r.x - 4, r.y - 2, r.w + 8, shownH + 4, 5);
  ctx.fill();
  const fs = g.headerH >= 16 ? 11 : 9;
  ctx.font = `700 ${fs}px ${FONT}`;
  ctx.textBaseline = 'middle';
  ctx.fillStyle = '#f8fafc';
  ctx.fillText('Schedule', r.x + 4, r.y + g.headerH / 2);
  ctx.font = `${fs}px ${FONT}`;
  ctx.fillStyle = TEXT;
  ctx.fillText(date, r.x + 4 + (g.headerH >= 16 ? 62 : 48), r.y + g.headerH / 2);
  // the chevron: down when the panel is open, up when it is collapsed
  const cx = r.x + r.w - 10;
  const cy = r.y + g.headerH / 2;
  const up = g.open < 0.5;
  ctx.strokeStyle = TEXT;
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(cx - 4, cy + (up ? 2 : -2));
  ctx.lineTo(cx, cy + (up ? -2 : 2));
  ctx.lineTo(cx + 4, cy + (up ? 2 : -2));
  ctx.stroke();
  if (g.open > 0) {
    ctx.beginPath();
    ctx.rect(r.x - 4, r.y + g.headerH, r.w + 8, shownH - g.headerH);
    ctx.clip();
    ctx.textBaseline = 'alphabetic';
    const ax = g.axis;
    // axis ticks and labels
    ctx.font = `8px ${FONT}`;
    for (const t of g.ticks) {
      if (t.x < ax.x - 1 || t.x > ax.x + ax.w + 1) continue;
      ctx.fillStyle = t.major ? 'rgba(255,255,255,0.22)' : 'rgba(255,255,255,0.1)';
      ctx.fillRect(Math.round(t.x), ax.y + ax.h - 3, 1, 3 + g.rows.length * g.rowH + 2);
      if (t.label && t.x + ctx.measureText(t.label).width < ax.x + ax.w) {
        ctx.fillStyle = TEXT;
        ctx.fillText(t.label, t.x + 2, ax.y + ax.h - 3);
      }
    }
    const h = g.rowH;
    ctx.font = `${g.rowH >= 12 ? 9 : 8}px ${FONT}`;
    for (const row of g.rows) {
      const active = row.state === 'active';
      ctx.fillStyle = 'rgba(255,255,255,0.05)';
      ctx.fillRect(ax.x, row.y, ax.w, h - 1);
      ctx.globalAlpha = active ? 1 : row.state === 'done' ? 0.4 : 0.6;
      ctx.fillStyle = row.colour;
      ctx.fillRect(row.x, row.y + 2, row.w, h - 5);
      if (row.critical) {
        ctx.fillStyle = toHex(CRITICAL_RGB);
        ctx.fillRect(row.x, row.y + 1, row.w, 1.5);
        ctx.fillRect(row.x, row.y + h - 3.5, row.w, 1.5);
      }
      if (active) {
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(row.x, row.y + 1, row.w, 1);
      }
      ctx.globalAlpha = 1;
      if (g.labelW > 0) {
        ctx.fillStyle = active ? '#f8fafc' : 'rgba(203,213,225,0.7)';
        ctx.fillText(fitText((s) => ctx.measureText(s).width, row.label, g.labelW - 8), r.x + 4, row.y + h - 3);
      }
    }
    ctx.fillStyle = '#ffc447';
    for (const m of g.milestones) {
      const my = ax.y + ax.h - 5;
      ctx.beginPath();
      ctx.moveTo(m.x, my - 3);
      ctx.lineTo(m.x + 3, my);
      ctx.lineTo(m.x, my + 3);
      ctx.lineTo(m.x - 3, my);
      ctx.closePath();
      ctx.fill();
    }
    if (g.hidden > 0 && g.labelW > 0) {
      ctx.fillStyle = TEXT;
      ctx.font = `8px ${FONT}`;
      ctx.fillText(`+${g.hidden} more`, r.x + 4, ax.y + ax.h - 3);
    }
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(Math.round(g.marker.x) - 1, ax.y, 2, fullH - g.headerH);
    ctx.beginPath();
    ctx.moveTo(g.marker.x - 3, ax.y);
    ctx.lineTo(g.marker.x + 3, ax.y);
    ctx.lineTo(g.marker.x, ax.y + 3.5);
    ctx.closePath();
    ctx.fill();
  }
  ctx.restore();
}
