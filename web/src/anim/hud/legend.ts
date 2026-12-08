// The colour legend of the 4D HUD: trade colours of the film and the state key in a compact panel, wrapped to the width it is given.
// Fixed light-on-dark colours (independent of the viewer theme, so a video looks the same). `layoutLegend` measures and returns the
// rectangle and a paint call; the caller decides where it goes (bottom left, above the strip) and drops it when it does not fit.

import type { LegendContent, LegendEntry } from '../fourd/legend';
import type { Rect } from './place';
import { fitText } from './text';

type Ctx = CanvasRenderingContext2D | OffscreenCanvasRenderingContext2D;

const FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif";
const PANEL = 'rgba(12, 16, 22, 0.86)';
const font = (size: number, bold = false): string => `${bold ? '700 ' : ''}${size}px ${FONT}`;

export interface LegendLayout {
  rect: Rect;
  /** Labels in order (trades, then states). */
  entries: string[];
  paint(): void;
}

interface Placed {
  e: LegendEntry | null;
  text: string;
  head: boolean;
  x: number;
  y: number;
}

/**
 * Lay the legend out with its bottom left corner at (x, bottom), at most `maxW` wide. `headings`: "Trades" and "State" lead their rows;
 * without them (the compact form) the entries run on as one flow.
 */
export function layoutLegend(ctx: Ctx, c: LegendContent, o: { x: number; bottom: number; maxW: number; size: number; headings: boolean; compactStates?: boolean }): LegendLayout | null {
  const size = o.size;
  const pad = 6;
  const sw = 10;
  const gap = 9;
  const rowH = Math.round(size * 1.45);
  ctx.font = font(size);
  const tw = (t: string): number => ctx.measureText(t).width;
  const inner = Math.max(40, o.maxW - 2 * pad);
  const items: Placed[] = [];
  let y = pad;
  let widest = 0;
  const flow = (list: LegendEntry[], extra: string | null, head: string | null): void => {
    let cx = 0;
    if (head) {
      ctx.font = font(size - 1, true);
      items.push({ e: null, text: head, head: true, x: 0, y });
      cx = tw(head) + gap;
      ctx.font = font(size);
    }
    const all: Array<LegendEntry | string> = extra ? [...list, extra] : list;
    for (const it of all) {
      const label = typeof it === 'string' ? it : it.label;
      const w = (typeof it === 'string' ? 0 : sw + 4) + tw(label);
      if (cx > 0 && cx + w > inner) {
        y += rowH;
        cx = o.headings && head ? tw(head) + gap : 0;
      }
      items.push({ e: typeof it === 'string' ? null : it, text: label, head: false, x: cx, y });
      widest = Math.max(widest, cx + w);
      cx += w + gap;
    }
    widest = Math.max(widest, cx - gap);
    y += rowH;
  };
  const more = c.moreTrades > 0 ? `+${c.moreTrades} more` : null;
  if (o.headings) {
    if (c.trades.length) flow(c.trades, more, 'Trades');
    flow(c.states, null, 'State');
  } else {
    flow([...c.trades, ...c.states], more, null);
  }
  const w = Math.min(o.maxW, Math.ceil(widest) + 2 * pad);
  const h = y - (rowH - size) + pad;
  const rect: Rect = { x: o.x, y: o.bottom - h, w, h };
  if (rect.y < 0) return null;
  const entries = [...c.trades, ...c.states].map((e) => e.label);
  const paint = (): void => {
    ctx.fillStyle = PANEL;
    ctx.beginPath();
    const k = 5;
    ctx.moveTo(rect.x + k, rect.y);
    ctx.lineTo(rect.x + rect.w - k, rect.y);
    ctx.arcTo(rect.x + rect.w, rect.y, rect.x + rect.w, rect.y + k, k);
    ctx.lineTo(rect.x + rect.w, rect.y + rect.h - k);
    ctx.arcTo(rect.x + rect.w, rect.y + rect.h, rect.x + rect.w - k, rect.y + rect.h, k);
    ctx.lineTo(rect.x + k, rect.y + rect.h);
    ctx.arcTo(rect.x, rect.y + rect.h, rect.x, rect.y + rect.h - k, k);
    ctx.lineTo(rect.x, rect.y + k);
    ctx.arcTo(rect.x, rect.y, rect.x + k, rect.y, k);
    ctx.closePath();
    ctx.fill();
    for (const it of items) {
      const ix = rect.x + pad + it.x;
      const iy = rect.y + it.y;
      if (it.head) {
        ctx.font = font(size - 1, true);
        ctx.fillStyle = 'rgba(148, 163, 184, 0.95)';
        ctx.fillText(it.text, ix, iy + 1);
        continue;
      }
      let tx = ix;
      if (it.e) {
        paintSwatch(ctx, it.e, ix, iy + 1, sw, size - 2);
        tx = ix + sw + 4;
      }
      ctx.font = font(size);
      ctx.fillStyle = it.e ? 'rgba(241, 245, 249, 0.96)' : 'rgba(148, 163, 184, 0.95)';
      ctx.fillText(it.text, tx, iy);
    }
  };
  return { rect, entries, paint };
}

// ---------------------------------------------------------------- the vertical stack at the right edge (the 4D film)

export interface LegendRows {
  trades: LegendEntry[];
  states: LegendEntry[];
  /** Entries left out; the last row then reads "+N more". */
  more: number;
}

/**
 * The rows of a legend of at most `maxRows` rows (the "+N more" row counts). Everything when it fits; otherwise the trades give way
 * first (the state key stays: at most `maxRows - 2` of it, so that a trade or two and the "+N more" row remain). Null when less than
 * three rows fit: the legend is left out then.
 */
export function legendRows(c: LegendContent, maxRows: number): LegendRows | null {
  const total = c.trades.length + c.states.length;
  const extra = c.moreTrades;
  if (maxRows < 3) return null;
  if (total + (extra > 0 ? 1 : 0) <= maxRows) return { trades: c.trades, states: c.states, more: extra };
  const avail = maxRows - 1;
  const states = Math.min(c.states.length, Math.max(1, avail - Math.min(c.trades.length, 1)));
  const trades = Math.min(c.trades.length, avail - states);
  return { trades: c.trades.slice(0, trades), states: c.states.slice(0, states), more: c.trades.length - trades + c.states.length - states + extra };
}

export interface LegendStackLayout {
  rect: Rect;
  /** Labels in order (trades, then states), the "+N more" row included. */
  entries: string[];
  rows: number;
  more: number;
  paint(): void;
}

/**
 * A narrow vertical legend with its right edge at `right`, its top at `top`, and at most `bottom` down: small swatches and labels, one
 * per row, the rest as "+N more". Null when it does not fit (fewer than three rows).
 */
export function layoutLegendStack(ctx: Ctx, c: LegendContent, o: { right: number; top: number; bottom: number; maxW: number; size: number }): LegendStackLayout | null {
  const size = o.size;
  const pad = 6;
  const sw = 9;
  const rowH = Math.round(size * 1.5);
  const sep = 4;
  const room = Math.floor((o.bottom - o.top - 2 * pad + 2) / rowH);
  const rows = legendRows(c, room);
  if (!rows) return null;
  ctx.font = font(size);
  const labelMax = Math.max(30, o.maxW - 2 * pad - sw - 5);
  const measure = (t: string): number => ctx.measureText(t).width;
  const label = (e: LegendEntry): string => fitText(measure, e.label, labelMax);
  const moreText = rows.more > 0 ? `+${rows.more} more` : '';
  const list: Array<{ e: LegendEntry; text: string }> = [...rows.trades, ...rows.states].map((e) => ({ e, text: label(e) }));
  const widest = Math.max(measure(moreText), ...list.map((i) => sw + 5 + measure(i.text)));
  const w = Math.min(o.maxW, Math.ceil(widest) + 2 * pad);
  const gaps = rows.trades.length && rows.states.length ? sep : 0;
  const h = pad * 2 + (list.length + (moreText ? 1 : 0)) * rowH - (rowH - size) + gaps;
  const rect: Rect = { x: o.right - w, y: o.top, w, h };
  const entries = [...list.map((i) => i.text), ...(moreText ? [moreText] : [])];
  const paint = (): void => {
    ctx.fillStyle = PANEL;
    ctx.beginPath();
    const k = 5;
    ctx.moveTo(rect.x + k, rect.y);
    ctx.lineTo(rect.x + rect.w - k, rect.y);
    ctx.arcTo(rect.x + rect.w, rect.y, rect.x + rect.w, rect.y + k, k);
    ctx.lineTo(rect.x + rect.w, rect.y + rect.h - k);
    ctx.arcTo(rect.x + rect.w, rect.y + rect.h, rect.x + rect.w - k, rect.y + rect.h, k);
    ctx.lineTo(rect.x + k, rect.y + rect.h);
    ctx.arcTo(rect.x, rect.y + rect.h, rect.x, rect.y + rect.h - k, k);
    ctx.lineTo(rect.x, rect.y + k);
    ctx.arcTo(rect.x, rect.y, rect.x + k, rect.y, k);
    ctx.closePath();
    ctx.fill();
    ctx.font = font(size);
    let y = rect.y + pad;
    list.forEach((it, i) => {
      if (i === rows.trades.length && gaps) {
        ctx.fillStyle = 'rgba(255, 255, 255, 0.16)';
        ctx.fillRect(rect.x + pad, y - 1, rect.w - 2 * pad, 1);
        y += sep;
      }
      paintSwatch(ctx, it.e, rect.x + pad, y + 1, sw, size - 2);
      ctx.font = font(size);
      ctx.fillStyle = 'rgba(241, 245, 249, 0.96)';
      ctx.fillText(it.text, rect.x + pad + sw + 5, y);
      y += rowH;
    });
    if (moreText) {
      ctx.fillStyle = 'rgba(148, 163, 184, 0.95)';
      ctx.fillText(moreText, rect.x + pad, y);
    }
  };
  return { rect, entries, rows: list.length + (moreText ? 1 : 0), more: rows.more, paint };
}

/** One swatch: a fill, a glow (fill with a bright edge), an outline or a faint ghost. Plain rectangles only. */
export function paintSwatch(ctx: Ctx, e: LegendEntry, x: number, y: number, w: number, h: number): void {
  if (e.kind === 'outline') {
    ctx.fillStyle = 'rgba(255, 255, 255, 0.12)';
    ctx.fillRect(x, y, w, h);
    ctx.fillStyle = e.colour;
    ctx.fillRect(x, y, w, 2);
    ctx.fillRect(x, y + h - 2, w, 2);
    ctx.fillRect(x, y, 2, h);
    ctx.fillRect(x + w - 2, y, 2, h);
    return;
  }
  if (e.kind === 'ghost') {
    ctx.globalAlpha = 0.5;
    ctx.fillStyle = e.colour;
    ctx.fillRect(x, y, w, h);
    ctx.globalAlpha = 1;
    return;
  }
  ctx.fillStyle = e.colour;
  ctx.fillRect(x, y, w, h);
  if (e.kind === 'glow') {
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(x, y, w, 1.5);
  }
}

// ---------------------------------------------------------------- the legend of the script (`legend`, `tint ... by`)

export interface EntriesLayout {
  rect: Rect;
  /** The labels in order. */
  entries: string[];
  paint(alpha?: number): void;
}

/**
 * A legend of plain entries (a colour and a label each) with an optional title: the panel the script's `legend` statement draws.
 * Its bottom left corner is at (x, bottom). Long lists run in columns so the panel stays under `maxH` high. Null when it does not fit.
 */
export function layoutEntries(ctx: Ctx, title: string | null, list: ReadonlyArray<{ colour: string; label: string }>, o: { x: number; bottom: number; maxW: number; maxH: number; size: number }): EntriesLayout | null {
  if (list.length === 0) return null;
  const size = o.size;
  const pad = 8;
  const sw = 12;
  const gap = 14;
  const rowH = Math.round(size * 1.5);
  const labelMax = Math.max(60, o.maxW - 2 * pad - sw - 6);
  ctx.font = font(size);
  const clip = (t: string): string => {
    if (ctx.measureText(t).width <= labelMax) return t;
    let s = t;
    while (s.length > 1 && ctx.measureText(`${s}...`).width > labelMax) s = s.slice(0, -1);
    return `${s}...`;
  };
  const labels = list.map((e) => clip(e.label));
  const widths = labels.map((l) => ctx.measureText(l).width);
  ctx.font = font(size, true);
  const titleText = title ? clip(title) : '';
  const titleW = titleText ? ctx.measureText(titleText).width : 0;
  const titleH = titleText ? rowH + 2 : 0;
  const perCol = Math.max(1, Math.min(list.length, Math.floor((o.maxH - 2 * pad - titleH) / rowH)));
  const cols = Math.ceil(list.length / perCol);
  const colW: number[] = [];
  for (let c = 0; c < cols; c++) colW.push(Math.max(...widths.slice(c * perCol, (c + 1) * perCol)) + sw + 6);
  const bodyW = colW.reduce((a, b) => a + b, 0) + gap * (cols - 1);
  const w = Math.min(o.maxW, Math.ceil(Math.max(bodyW, titleW)) + 2 * pad);
  const h = titleH + perCol * rowH + 2 * pad - (rowH - size) + 2;
  const rect: Rect = { x: o.x, y: o.bottom - h, w, h };
  if (rect.y < 0) return null;
  const paint = (alpha = 1): void => {
    const keep = ctx.globalAlpha;
    ctx.globalAlpha = keep * alpha;
    ctx.fillStyle = PANEL;
    ctx.beginPath();
    const k = 5;
    ctx.moveTo(rect.x + k, rect.y);
    ctx.lineTo(rect.x + rect.w - k, rect.y);
    ctx.arcTo(rect.x + rect.w, rect.y, rect.x + rect.w, rect.y + k, k);
    ctx.lineTo(rect.x + rect.w, rect.y + rect.h - k);
    ctx.arcTo(rect.x + rect.w, rect.y + rect.h, rect.x + rect.w - k, rect.y + rect.h, k);
    ctx.lineTo(rect.x + k, rect.y + rect.h);
    ctx.arcTo(rect.x, rect.y + rect.h, rect.x, rect.y + rect.h - k, k);
    ctx.lineTo(rect.x, rect.y + k);
    ctx.arcTo(rect.x, rect.y, rect.x + k, rect.y, k);
    ctx.closePath();
    ctx.fill();
    let y0 = rect.y + pad;
    if (titleText) {
      ctx.font = font(size, true);
      ctx.fillStyle = 'rgba(241, 245, 249, 0.98)';
      ctx.fillText(titleText, rect.x + pad, y0);
      y0 += titleH;
    }
    ctx.font = font(size);
    list.forEach((e, i) => {
      const c = Math.floor(i / perCol);
      const r = i % perCol;
      const x = rect.x + pad + colW.slice(0, c).reduce((a, b) => a + b, 0) + gap * c;
      const y = y0 + r * rowH;
      ctx.fillStyle = e.colour;
      ctx.fillRect(x, y + 1, sw, size - 1);
      ctx.fillStyle = 'rgba(241, 245, 249, 0.96)';
      ctx.fillText(labels[i]!, x + sw + 6, y);
    });
    ctx.globalAlpha = keep;
  };
  return { rect, entries: labels, paint };
}
