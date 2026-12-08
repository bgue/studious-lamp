// The status line of the 4D film: one slim bar at the bottom of the film's Gantt panel (above the thin strip, or alone when the Gantt is
// off) that says where the film is: the date, the ISO week, the planned (and actual) % complete with a small bar, the activities under
// way now (truncated with "+N more") and the work that is under way but not in the model. It replaces the separate date badge and "Now"
// badge of the viewport. Pure text and geometry (tested in tests/hud-status.test.ts); `paintStatus` draws it with plain 2D calls in fixed
// light-on-dark colours, so the screen, the recording and the headless render show the same line.

import type { FourDView } from '../fourd/live';
import { CRITICAL_RGB, toHex } from '../fourd/look';
import type { Rect } from './place';
import { fitText } from './text';
import type { Measure } from './text';

type Ctx = CanvasRenderingContext2D | OffscreenCanvasRenderingContext2D;

const FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif";
const PANEL = 'rgba(12, 16, 22, 0.86)';
const PLANNED = '#8fb4ff';
const font = (size: number, bold = false): string => `${bold ? '700 ' : ''}${size}px ${FONT}`;

const fmtPct = (v: number): string => `${v.toFixed(1)} %`;

/** What the status line shows besides the activities: the head text pieces. */
export interface StatusHead {
  date: string;
  /** `Week 21 · 2027` (compact: `W21`). */
  week: string;
  planned: string;
  /** `Actual 71.2 %`, absent without actuals. */
  actual?: string;
}

export function statusHead(v: Pick<FourDView, 'date' | 'week' | 'weekYear' | 'plannedPct' | 'actualPct'>, compact: boolean): StatusHead {
  return {
    date: v.date,
    week: compact ? `W${String(v.week).padStart(2, '0')}` : `Week ${v.week} · ${v.weekYear}`,
    planned: compact ? fmtPct(v.plannedPct) : `Planned ${fmtPct(v.plannedPct)}`,
    ...(v.actualPct !== undefined ? { actual: compact ? fmtPct(v.actualPct) : `Actual ${fmtPct(v.actualPct)}` } : {}),
  };
}

export interface StatusItem {
  name: string;
  colour: string;
  elements: number;
  critical?: boolean;
}

export interface FittedActivities {
  shown: StatusItem[];
  /** Activities under way that the line has no room for (the ones cut here and the ones the view never listed). */
  more: number;
  /** The label of the cut-off, `+3 more` (empty when nothing is cut). */
  moreText: string;
  /** Width of everything, swatches included. */
  width: number;
}

const SWATCH = 8;
const SWATCH_GAP = 4;
const ITEM_GAP = 12;

/**
 * The activities that fit in `maxW`: as many whole items as fit with room left for "+N more" when some are left out; the first item is
 * cut with an ellipsis when it alone does not fit. `listed` are the activities the view names, `extra` the ones it only counts.
 */
export function fitActivities(items: readonly StatusItem[], extra: number, measure: Measure, maxW: number): FittedActivities {
  const label = (it: StatusItem): string => `${it.name} (${it.elements})`;
  const itemW = (text: string): number => SWATCH + SWATCH_GAP + measure(text);
  const moreOf = (n: number): string => `+${n} more`;
  const shown: StatusItem[] = [];
  let used = 0;
  for (let i = 0; i < items.length; i++) {
    const it = items[i]!;
    const w = itemW(label(it)) + (shown.length ? ITEM_GAP : 0);
    const left = items.length - i - 1 + extra;
    const reserve = left > 0 ? ITEM_GAP + measure(moreOf(left)) : 0;
    if (used + w + reserve <= maxW) {
      shown.push(it);
      used += w;
      continue;
    }
    if (shown.length === 0) {
      // nothing fits whole: the first activity, cut
      const rest = items.length - 1 + extra;
      const r = rest > 0 ? ITEM_GAP + measure(moreOf(rest)) : 0;
      const room = Math.max(0, maxW - r - SWATCH - SWATCH_GAP);
      if (room > measure('…') * 2) {
        const cut = fitText(measure, it.name, room);
        shown.push({ ...it, name: cut, elements: it.elements });
        used = itemW(cut) + 0;
        break;
      }
    }
    break;
  }
  const more = items.length - shown.length + extra;
  const moreText = more > 0 ? moreOf(more) : '';
  const width = used + (more > 0 ? (shown.length ? ITEM_GAP : 0) + measure(moreText) : 0);
  // not even "+N more" fits: the line says nothing about the activities
  if (width > maxW) return { shown: [], more, moreText: '', width: 0 };
  return { shown, more, moreText, width };
}

/** The work that is under way but not in the model, shortened: `Not in model: Landscaping +1`. Empty without any. */
export function outsideText(n: FourDView['notInModel'], measure: Measure, maxW: number): string {
  if (!n) return '';
  const names = n.names.length ? n.names : [];
  const build = (k: number): string => {
    const shown = names.slice(0, k);
    const more = names.length - shown.length + n.more;
    return `Not in model: ${shown.join(', ')}${more > 0 ? ` +${more}` : ''}`;
  };
  for (let k = names.length; k >= 1; k--) {
    const t = build(k);
    if (measure(t) <= maxW) return t;
  }
  const first = build(1);
  const total = names.length + n.more;
  if (measure(first) <= maxW) return first;
  const count = `Not in model: ${total}`;
  return measure(count) <= maxW ? count : fitText(measure, first, maxW);
}

export interface StatusOptions {
  /** The line's rectangle: x and width are the available space; y is where its top is put by the caller. */
  x: number;
  w: number;
  compact: boolean;
  /** Show the date, week and % (settings.scheduleDate) / the activities (settings.activities). */
  head: boolean;
  activities: boolean;
}

export interface StatusLayout {
  /** Height of the line (so the caller can stack it); the rect is placed by `placeStatus`. */
  h: number;
  /** Text of the head and its parts (the smoke checks and tests read these). */
  head: StatusHead | null;
  activities: FittedActivities | null;
  outside: string;
  /** Where the activities and the outside text sit: line 0 or 1 (compact: 2 lines). */
  lines: number;
  paint(rect: Rect): void;
  /** Everything the line says, as one string (tests, smoke checks). */
  text: string;
}

export const statusHeight = (compact: boolean, lines = compact ? 2 : 1): number => (compact || lines === 2 ? 6 + lines * 14 : 24);

/** Lay the status line out for `view`. Null when it has nothing to show (both parts off). */
export function layoutStatus(ctx: Ctx, v: FourDView, o: StatusOptions): StatusLayout | null {
  if (!o.head && !o.activities) return null;
  const pad = o.compact ? 7 : 10;
  const size = o.compact ? 10 : 12;
  const bold = font(size + (o.compact ? 1 : 1), true);
  const reg = font(size);
  const m = (f: string) => (t: string): number => {
    ctx.font = f;
    return ctx.measureText(t).width;
  };
  const mb = m(bold);
  const mr = m(reg);
  const head = o.head ? statusHead(v, o.compact) : null;
  const barW = o.compact ? 44 : 72;
  let headW = 0;
  if (head) {
    headW = mb(head.date) + 10 + mr(head.week) + 12 + mr(head.planned) + 8 + barW + (head.actual ? 12 + mr(head.actual) : 0);
  }
  const inner = Math.max(40, o.w - 2 * pad);
  const items: StatusItem[] = v.activities.map((a) => ({ name: a.name, colour: a.colour, elements: a.elements, critical: a.critical }));
  const hasAct = o.activities && (items.length > 0 || v.moreActivities > 0 || v.notInModel);
  let fitted: FittedActivities | null = null;
  let outside = '';
  // two rows on a phone, and on a narrow picture where the head leaves less than ~200 px for the activities
  const lines = head && hasAct && (o.compact || inner - headW - 16 < 200) ? 2 : 1;
  const sepW = head && hasAct && lines === 1 ? 16 : 0;
  // Room for the activities: on one line what the head leaves, on the second line (compact) the whole inner width.
  let room = lines === 2 || !head ? inner : inner - headW - sepW;
  if (hasAct) {
    const lead = mb('Now') + 8;
    const outMax = v.notInModel ? Math.max(0, Math.floor(room * (items.length || v.moreActivities ? 0.34 : 1))) : 0;
    if (v.notInModel) outside = outsideText(v.notInModel, mr, Math.max(60, outMax));
    const outW = outside ? mr(outside) + ITEM_GAP : 0;
    const actRoom = room - lead - outW;
    if (items.length > 0 || v.moreActivities > 0) fitted = fitActivities(items, v.moreActivities, mr, Math.max(0, actRoom));
    else outside = v.notInModel ? outsideText(v.notInModel, mr, Math.max(60, room - lead)) : '';
    if (fitted && fitted.width === 0) fitted = null;
  }
  const h = statusHeight(o.compact, lines);
  const headText = head ? [head.date, head.week, head.planned, head.actual].filter(Boolean).join('  ') : '';
  const actText = fitted ? `Now: ${fitted.shown.map((s) => `${s.name} (${s.elements})`).join(', ')}${fitted.moreText ? ` ${fitted.moreText}` : ''}` : '';
  const text = [headText, actText, outside].filter(Boolean).join('  |  ');
  const paint = (rect: Rect): void => {
    ctx.save();
    ctx.fillStyle = PANEL;
    rr(ctx, rect.x, rect.y, rect.w, rect.h, 5);
    ctx.fill();
    ctx.textBaseline = 'middle';
    const lineY = (i: number): number => (lines === 2 ? rect.y + 3 + 7 + i * 14 : rect.y + rect.h / 2);
    let x = rect.x + pad;
    if (head) {
      const y = lineY(0);
      ctx.font = bold;
      ctx.fillStyle = '#f8fafc';
      ctx.fillText(head.date, x, y);
      x += mb(head.date) + 10;
      ctx.font = reg;
      ctx.fillStyle = 'rgba(226, 232, 240, 0.92)';
      ctx.fillText(head.week, x, y);
      x += mr(head.week) + 12;
      ctx.fillStyle = 'rgba(241, 245, 249, 0.95)';
      ctx.fillText(head.planned, x, y);
      x += mr(head.planned) + 8;
      ctx.fillStyle = 'rgba(255, 255, 255, 0.2)';
      ctx.fillRect(x, y - 2, barW, 4);
      ctx.fillStyle = PLANNED;
      ctx.fillRect(x, y - 2, (barW * Math.min(100, Math.max(0, v.plannedPct))) / 100, 4);
      x += barW;
      if (head.actual) {
        x += 12;
        ctx.fillStyle = '#ffb347';
        ctx.fillText(head.actual, x, y);
        x += mr(head.actual);
      }
    }
    if (hasAct) {
      const y = lineY(lines === 2 ? 1 : 0);
      let ax = lines === 2 || !head ? rect.x + pad : x + sepW;
      if (lines === 1 && head) {
        ctx.fillStyle = 'rgba(255, 255, 255, 0.22)';
        ctx.fillRect(x + sepW / 2, rect.y + 5, 1, rect.h - 10);
      }
      if (fitted) {
        ctx.font = bold;
        ctx.fillStyle = 'rgba(180, 196, 220, 0.95)';
        ctx.fillText('Now', ax, y);
        ax += mb('Now') + 8;
        ctx.font = reg;
        for (const it of fitted.shown) {
          ctx.fillStyle = it.colour;
          ctx.fillRect(ax, y - SWATCH / 2, SWATCH, SWATCH);
          if (it.critical) {
            // a red frame round the swatch (plain rectangles, like the legend swatches)
            ctx.fillStyle = toHex(CRITICAL_RGB);
            const fy = y - SWATCH / 2 - 1.5;
            ctx.fillRect(ax - 1.5, fy, SWATCH + 3, 1.2);
            ctx.fillRect(ax - 1.5, fy + SWATCH + 2.8, SWATCH + 3, 1.2);
            ctx.fillRect(ax - 1.5, fy, 1.2, SWATCH + 4);
            ctx.fillRect(ax + SWATCH + 0.3, fy, 1.2, SWATCH + 4);
            ctx.fillStyle = it.colour;
            ctx.fillRect(ax, y - SWATCH / 2, SWATCH, SWATCH);
          }
          const label = `${it.name} (${it.elements})`;
          ctx.fillStyle = 'rgba(241, 245, 249, 0.96)';
          ctx.fillText(label, ax + SWATCH + SWATCH_GAP, y);
          ax += SWATCH + SWATCH_GAP + mr(label) + ITEM_GAP;
        }
        if (fitted.moreText) {
          ctx.fillStyle = 'rgba(180, 196, 220, 0.9)';
          ctx.fillText(fitted.moreText, ax, y);
        }
      }
      if (outside) {
        ctx.font = reg;
        ctx.fillStyle = 'rgba(180, 196, 220, 0.85)';
        ctx.textAlign = 'right';
        ctx.fillText(outside, rect.x + rect.w - pad, y);
        ctx.textAlign = 'left';
      }
    }
    ctx.restore();
  };
  return { h, head, activities: fitted, outside, lines, paint, text };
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
