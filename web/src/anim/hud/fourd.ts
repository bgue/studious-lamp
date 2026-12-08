// The 4D part of the HUD (docs/design/4d-xer-animation.md section 5.5): while a `schedule4d` cue runs the layer draws one status line
// at the bottom (the schedule date and ISO week, % complete, the activities under way, see ./status.ts) under the film's Gantt panel or
// strip, a small S-curve (planned vs actual) top right with the colour legend as a narrow vertical stack under it, the milestone
// caption, and a data-date mark on the progress bar. The date is also what replaces the m:ss clock on the progress bar.
// Layout and drawing only; the numbers come from src/anim/fourd/live.ts. Draws with the same 2D calls as the rest of the layer.

import type { FourDView } from '../fourd/live';
import { AHEAD_RGB, BEHIND_RGB, CRITICAL_RGB, GLOW_RGB, toHex } from '../fourd/look';
import { ganttMode, legendContent, legendOn } from '../fourd/legend';
import type { GanttNow } from '../fourd/ganttState';
import type { LegendContent } from '../fourd/legend';
import type { FourDPlan } from '../../schedule/types';
import { layoutLegendStack } from './legend';
import { layoutStatus } from './status';
import type { StatusLayout } from './status';
import { ganttBodyHeight, ganttPanelHeight, ganttPanelLayout, paintGanttPanel, panelOptions, rowsThatFit } from './ganttPanel';
import { paintStrip, stripGroups, stripHeight, stripLayout, stripRange } from './strip';
import { isoDate } from '../fourd/live';
import type { Rect } from './place';
import type { HudSettings } from './settings';
import { fitText } from './text';

type Ctx = CanvasRenderingContext2D | OffscreenCanvasRenderingContext2D;

const FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif";
const PANEL = 'rgba(12, 16, 22, 0.8)';
const font = (size: number, bold = false): string => `${bold ? '700 ' : ''}${size}px ${FONT}`;
const PLANNED = '#8fb4ff';
const ACTUAL = '#ffb347';
const DATA_DATE = '#ffc447';

export interface FourDDescription {
  date: string;
  week: number;
  plannedPct: number;
  actualPct: number | null;
  /** The text that replaces the clock on the progress bar. */
  clockText: string;
  /** The date badge of older films: no longer drawn (the status line has the date); always null. */
  panel: Rect | null;
  /** The "Now" badge of older films: no longer drawn (the status line has the activities); always null. */
  activities: { rect: Rect; rows: Array<{ name: string; colour: string; elements: number }>; more: number; notInModel?: string } | null;
  /** The one status line at the bottom of the Gantt panel (or the strip, or alone): its rectangle and what it says. */
  status?: { rect: Rect; text: string; date: string; activities: string[]; more: number; outside: string; lines: number; placement: 'panel' | 'strip' | 'alone' } | null;
  curve: { rect: Rect; plannedPoints: number; actualPoints: number; marker: { x: number; y: number } } | null;
  milestone: { name: string; alpha: number; rect: Rect } | null;
  legend: { rect: Rect; entries: string[] } | null;
  /** The schedule strip along the bottom (additive). */
  strip?: { rect: Rect; rows: number; bars: number; marker: number } | null;
  /** The Gantt panel (style `gantt: panel`, or the script's `gantt expand`): rect as drawn (its height follows the glide), rows, open 0..1 (additive). */
  gantt?: { rect: Rect; rows: string[]; open: number; marker: number } | null;
  dataDate: { x: number } | null;
}

export interface FourDLayoutInput {
  view: FourDView;
  /** The plan: gives the legend and the strip their content (absent: the legend falls back to what runs now, no strip). */
  plan?: FourDPlan;
  settings: HudSettings;
  W: number;
  H: number;
  margin: number;
  compact: boolean;
  /** Where the cue sits on the score, for the data-date mark on the progress bar (seconds) and the score length. */
  cueAt: number;
  cueDur: number;
  duration: number;
  /** Pixels the bottom-left corner is lifted by the progress bar and the scale bar. */
  bottomLift: number;
  /** The compass sits top right: keep the S-curve below it. */
  compass: boolean;
  /** CSS pixels at the right of the bottom edge to keep free (on-screen controls such as the gizmo); 0 in a video. */
  reserveRight?: number;
  /** How high that control stands above the bottom edge (the legend on the right keeps above it); 0 in a video. */
  reserveRightH?: number;
  progressBar: boolean;
  /** What the Gantt shows now (style and the script's `gantt` cues); absent: the plan's style. */
  gantt?: GanttNow;
}

export interface FourDLayout {
  desc: FourDDescription;
  /** Draw calls to run in order (the caller runs them with the rest of the layer's paint list). */
  paint: Array<() => void>;
  /** Drawn after the progress bar (the data-date mark sits on it). */
  late: Array<() => void>;
  /** Rectangles the labels keep clear of. */
  occupied: Rect[];
  /** Bottom of the top-left stack (the "+N more" chip of the labels goes under it); the margin now that the top left is free. */
  topLeftBottom: number;
  /** Top of the bottom stack (status line, Gantt panel or strip): captions at the bottom stay above it. H when there is none. */
  bottomTop: number;
}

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

export function clockTextOf(v: FourDView): string {
  return `${v.date}  W${String(v.week).padStart(2, '0')}`;
}

const fmtPct = (v: number): string => `${v.toFixed(1)} %`;

export function layoutFourD(ctx: Ctx, inp: FourDLayoutInput): FourDLayout {
  const { view: v, settings: st, W, H, margin, compact } = inp;
  const measure = (f: string) => (text: string): number => {
    ctx.font = f;
    return ctx.measureText(text).width;
  };
  const paint: Array<() => void> = [];
  const late: Array<() => void> = [];
  const occupied: Rect[] = [];
  const desc: FourDDescription = {
    date: v.date,
    week: v.week,
    plannedPct: v.plannedPct,
    actualPct: v.actualPct ?? null,
    clockText: clockTextOf(v),
    panel: null,
    activities: null,
    curve: null,
    milestone: null,
    legend: null,
    strip: null,
    gantt: null,
    dataDate: null,
  };

  // (the date badge and the "Now" badge are gone: their content is the status line at the bottom, see ./status.ts)
  const topLeftBottom = margin;

  // ---- S-curve, top right (below the compass)
  if (st.sCurve && v.curve.length >= 2 && !(compact && W < 380)) {
    const cw = compact ? 110 : 160;
    const ch = compact ? 64 : 88;
    const pad = 6;
    const rect: Rect = { x: W - margin - cw, y: margin + (inp.compass ? 52 : 0), w: cw, h: ch };
    const gx = rect.x + pad;
    const gy = rect.y + 14;
    const gw = rect.w - 2 * pad;
    const gh = rect.h - 14 - pad;
    const t0 = v.window.from;
    const span = Math.max(1, v.window.to - t0);
    const px = (at: number): number => gx + ((at - t0) / span) * gw;
    const py = (f: number): number => gy + gh - Math.min(1, Math.max(0, f)) * gh;
    const actual = v.curve.filter((q) => q.actual !== undefined);
    const nowX = Math.min(gx + gw, Math.max(gx, px(v.planMs)));
    const nowF = interpolate(v.curve.map((q) => [q.at, q.planned] as const), v.planMs);
    const marker = { x: nowX, y: py(nowF) };
    desc.curve = { rect, plannedPoints: v.curve.length, actualPoints: actual.length, marker };
    occupied.push(rect);
    paint.push(() => {
      ctx.fillStyle = PANEL;
      rr(ctx, rect.x, rect.y, rect.w, rect.h, 6);
      ctx.fill();
      ctx.font = font(10, true);
      ctx.fillStyle = '#f8fafc';
      ctx.fillText('S-curve', rect.x + pad, rect.y + 3);
      ctx.fillStyle = PLANNED;
      ctx.fillRect(rect.x + rect.w - pad - 70, rect.y + 6, 8, 3);
      ctx.font = font(9);
      ctx.fillStyle = 'rgba(226, 232, 240, 0.9)';
      ctx.fillText('plan', rect.x + rect.w - pad - 58, rect.y + 3);
      if (actual.length) {
        ctx.fillStyle = ACTUAL;
        ctx.fillRect(rect.x + rect.w - pad - 32, rect.y + 6, 8, 3);
        ctx.fillStyle = 'rgba(226, 232, 240, 0.9)';
        ctx.fillText('actual', rect.x + rect.w - pad - 20, rect.y + 3);
      }
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.25)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(gx, gy + gh);
      ctx.lineTo(gx + gw, gy + gh);
      ctx.moveTo(gx, gy);
      ctx.lineTo(gx, gy + gh);
      ctx.stroke();
      ctx.strokeStyle = PLANNED;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      v.curve.forEach((q, i) => (i === 0 ? ctx.moveTo(px(q.at), py(q.planned)) : ctx.lineTo(px(q.at), py(q.planned))));
      ctx.stroke();
      if (actual.length) {
        ctx.strokeStyle = ACTUAL;
        ctx.beginPath();
        actual.forEach((q, i) => (i === 0 ? ctx.moveTo(px(q.at), py(q.actual!)) : ctx.lineTo(px(q.at), py(q.actual!))));
        ctx.stroke();
      }
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.7)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(nowX, gy);
      ctx.lineTo(nowX, gy + gh);
      ctx.stroke();
      ctx.fillStyle = '#ffffff';
      ctx.beginPath();
      ctx.arc(marker.x, marker.y, 2.5, 0, Math.PI * 2);
      ctx.fill();
    });
  }

  // ---- milestone caption, top centre
  if (st.milestones && v.milestone) {
    const size = compact ? 14 : 17;
    const pad = 12;
    const maxW = Math.min(520, W - 2 * margin);
    const text = fitText(measure(font(size, true)), v.milestone.name, maxW - 2 * pad - 16);
    const w = measure(font(size, true))(text) + 2 * pad + 16;
    const h = size * 1.3 + 2 * 8;
    const rect: Rect = { x: Math.round((W - w) / 2), y: margin + (compact ? 0 : 4), w, h };
    const alpha = v.milestone.alpha;
    desc.milestone = { name: v.milestone.name, alpha, rect };
    occupied.push(rect);
    paint.push(() => {
      ctx.globalAlpha = alpha;
      ctx.fillStyle = PANEL;
      rr(ctx, rect.x, rect.y, rect.w, rect.h, 6);
      ctx.fill();
      ctx.fillStyle = DATA_DATE;
      ctx.beginPath();
      ctx.moveTo(rect.x + pad, rect.y + rect.h / 2 - 5);
      ctx.lineTo(rect.x + pad + 5, rect.y + rect.h / 2);
      ctx.lineTo(rect.x + pad, rect.y + rect.h / 2 + 5);
      ctx.lineTo(rect.x + pad - 5, rect.y + rect.h / 2);
      ctx.closePath();
      ctx.fill();
      ctx.font = font(size, true);
      ctx.fillStyle = '#f8fafc';
      ctx.fillText(text, rect.x + pad + 14, rect.y + 8);
      ctx.globalAlpha = 1;
    });
  }

  // ---- the bottom stack: status line (lowest), under the film's Gantt panel or strip
  const bottomEdge = H - inp.bottomLift - 6;
  const plan = inp.plan;
  const gnow: GanttNow | null = plan ? inp.gantt ?? { mode: ganttMode(plan), open: 1 } : null;
  const reserve = Math.min(Math.max(0, inp.reserveRight ?? 0), W * 0.5);
  const fullW = Math.max(60, W - 2 * margin - reserve);
  const status: StatusLayout | null = layoutStatus(ctx, v, { x: margin, w: fullW, compact, head: st.scheduleDate, activities: st.activities });
  let stackBottom = bottomEdge;
  let stackTop = bottomEdge;
  if (status) {
    const rect: Rect = { x: margin, y: bottomEdge - status.h, w: fullW, h: status.h };
    const placement = gnow?.mode === 'panel' ? 'panel' : gnow?.mode === 'strip' ? 'strip' : 'alone';
    desc.status = {
      rect,
      text: status.text,
      date: v.date,
      activities: status.activities ? status.activities.shown.map((a) => a.name) : [],
      more: status.activities?.more ?? 0,
      outside: status.outside,
      lines: status.lines,
      placement,
    };
    occupied.push({ x: rect.x - 4, y: rect.y - 2, w: rect.w + 8, h: rect.h + 4 });
    paint.push(() => status.paint(rect));
    stackBottom = rect.y - 3;
    stackTop = rect.y;
  }
  if (plan && gnow?.mode === 'strip') {
    const rowH = compact ? 4 : 7;
    const gs = stripGroups(plan);
    const h = stripHeight(gs.length, plan.milestones.some((m) => m.at >= stripRange(plan)[0] && m.at <= stripRange(plan)[1]), rowH);
    const rect: Rect = { x: margin, y: stackBottom - h, w: fullW, h };
    if (gs.length > 0 && rect.y >= topLeftBottom) {
      const lay = stripLayout(plan, rect, v.planMs, { rowH });
      desc.strip = { rect, rows: lay.rows.length, bars: lay.rows.reduce((n, r) => n + r.bars.length, 0), marker: lay.marker.x };
      occupied.push({ x: rect.x - 4, y: rect.y - 2, w: rect.w + 8, h: rect.h + 4 });
      paint.push(() => paintStrip(ctx, lay, { from: isoDate(lay.from), to: isoDate(lay.to), now: v.date }));
      stackTop = rect.y;
    }
  } else if (plan && gnow?.mode === 'panel') {
    const o = panelOptions(compact);
    // as many rows as the free height allows (at most a third of the frame)
    const room = Math.min(H * 0.34, stackBottom - topLeftBottom);
    const nrows = rowsThatFit(room, o);
    const open = nrows > 0 ? gnow.open : 0;
    const fullH = o.headerH + ganttBodyHeight(nrows, o);
    const h = ganttPanelHeight(nrows, o, open);
    const rect: Rect = { x: margin, y: stackBottom - h, w: fullW, h: fullH };
    if (rect.y + 0 >= topLeftBottom || h <= o.headerH) {
      const lay = ganttPanelLayout(plan, rect, v.planMs, o, open, nrows);
      desc.gantt = { rect: { x: rect.x, y: rect.y, w: rect.w, h }, rows: lay.rows.map((r) => r.code), open, marker: lay.marker.x };
      occupied.push({ x: rect.x - 4, y: rect.y - 2, w: rect.w + 8, h: h + 4 });
      paint.push(() => paintGanttPanel(ctx, lay, v.date));
      stackTop = rect.y - 2;
    }
  }
  // ---- colour legend: a narrow vertical stack on the right edge, under the S-curve
  if (st.legend && (!plan || legendOn(plan))) {
    const content = plan ? legendContent(plan) : legendFromView(v);
    const size = compact ? 10 : 11;
    const top = desc.curve ? desc.curve.rect.y + desc.curve.rect.h + 6 : margin + (inp.compass ? 52 : 0);
    const keep = (inp.reserveRightH ?? 0) > 0 ? H - (inp.reserveRightH ?? 0) - 8 : H;
    const bottom = Math.min(stackTop - 8, keep);
    const lay = layoutLegendStack(ctx, content, { right: W - margin, top, bottom, maxW: compact ? 104 : 150, size });
    if (lay && lay.rect.y + lay.rect.h <= H) {
      desc.legend = { rect: lay.rect, entries: lay.entries };
      occupied.push(lay.rect);
      paint.push(lay.paint);
    }
  }

  // ---- data-date mark on the progress bar
  if (inp.progressBar && v.dataDate !== null && inp.duration > 0) {
    const sec = inp.cueAt + v.dataDate * inp.cueDur;
    const xx = Math.round((sec / inp.duration) * W);
    desc.dataDate = { x: xx };
    late.push(() => {
      ctx.fillStyle = DATA_DATE;
      ctx.fillRect(xx - 1, H - 11, 3, 11);
    });
  }

  return { desc, paint, late, occupied, topLeftBottom, bottomTop: stackTop };
}

function interpolate(pts: ReadonlyArray<readonly [number, number]>, at: number): number {
  if (pts.length === 0) return 0;
  if (at <= pts[0]![0]) return pts[0]![1];
  const last = pts[pts.length - 1]!;
  if (at >= last[0]) return last[1];
  for (let i = 1; i < pts.length; i++) {
    const b = pts[i]!;
    if (at <= b[0]) {
      const a = pts[i - 1]!;
      return b[0] > a[0] ? a[1] + ((at - a[0]) / (b[0] - a[0])) * (b[1] - a[1]) : b[1];
    }
  }
  return last[1];
}

/** The legend without a plan: the active trades now, critical, behind and ahead (what the HUD drew before the plan was passed in). */
function legendFromView(v: FourDView): LegendContent {
  const states: LegendContent['states'] = [];
  if (v.hasCritical) states.push({ label: 'Critical', colour: toHex(CRITICAL_RGB), kind: 'outline' });
  if (v.hasActual) {
    states.push({ label: 'Behind', colour: toHex(BEHIND_RGB), kind: 'fill' });
    states.push({ label: 'Ahead', colour: toHex(AHEAD_RGB), kind: 'fill' });
  }
  states.unshift({ label: 'Active', colour: toHex(GLOW_RGB), kind: 'glow' });
  return { trades: v.trades.slice(0, 4).map((t) => ({ label: t.trade, colour: t.colour, kind: 'fill' as const })), moreTrades: 0, states };
}
