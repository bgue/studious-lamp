// The panes of the field page: every divider can be dragged, and the two side columns fold away.
//   desktop:           list | plan and 3D | issue. A divider on each side of the middle; its chevron folds the column and brings it back.
//   phone on its side: plan | list or issue. One divider.
//   phone:             the grip of the card and of the list sets their height (shell.ts); the height is kept here.
// The sizes are kept in this browser for every field page (numbers and flags only, nothing of the issues). The clamping is pure, tested in node.

import { button, el } from './dom';
import { loadPanes, savePanes } from './store';

export interface PaneState {
  /** Width of the list and of the issue column on a desktop, px. */
  lw?: number;
  cw?: number;
  /** Width of the side column of a phone on its side, part of the window. */
  rw?: number;
  /** Folded columns. */
  lc?: boolean;
  cc?: boolean;
  /** Height of the card and of the list on a phone, part of the window. */
  ch?: number;
  lh?: number;
}

export const LIST_W = { min: 160, max: 640 } as const;
export const CARD_W = { min: 220, max: 720 } as const;
export const STAGE_MIN = 260;
/** Dragged this far under its smallest width, a column folds. */
const FOLD_AT = 70;

const num = (v: unknown, lo: number, hi: number): number | undefined => (typeof v === 'number' && Number.isFinite(v) ? Math.min(hi, Math.max(lo, v)) : undefined);

/** What was stored, checked: anything that is not a number or a flag in range is dropped. */
export function parsePanes(text: string | null): PaneState {
  let v: Record<string, unknown> = {};
  try { const j: unknown = JSON.parse(text ?? 'null'); if (j && typeof j === 'object') v = j as Record<string, unknown>; } catch { /* not ours */ }
  const s: PaneState = {};
  const put = (k: 'lw' | 'cw' | 'rw' | 'ch' | 'lh', n: number | undefined): void => { if (n !== undefined) s[k] = n; };
  put('lw', num(v['lw'], LIST_W.min, LIST_W.max));
  put('cw', num(v['cw'], CARD_W.min, CARD_W.max));
  put('rw', num(v['rw'], 0.25, 0.7));
  put('ch', num(v['ch'], 0.12, 0.85));
  put('lh', num(v['lh'], 0.12, 0.85));
  if (v['lc'] === true) s.lc = true;
  if (v['cc'] === true) s.cc = true;
  return s;
}

/** The width of a side column that was dragged to `want` px: null folds it. `room` is what the window has for both this column and the middle. */
export function sideWidth(want: number, lim: { min: number; max: number }, room: number): number | null {
  if (want < lim.min - FOLD_AT) return null;
  return Math.round(Math.max(lim.min, Math.min(want, lim.max, Math.max(lim.min, room - STAGE_MIN))));
}

export interface Panes {
  state: PaneState;
  /** Store what changed and lay out again. */
  save(): void;
  apply(): void;
}

export function mountPanes(o: { grid: HTMLElement; list: HTMLElement; card: HTMLElement; onChange(): void }): Panes {
  const body = document.body;
  const s = parsePanes(loadPanes());
  const land = (): boolean => body.classList.contains('xf-land');

  type Side = 'l' | 'r';
  const parts = {} as Record<Side, { bar: HTMLElement; sep: HTMLElement; btn: HTMLButtonElement }>;
  const folded = (k: Side): boolean => !!(k === 'l' ? s.lc : s.cc);
  const fold = (k: Side, on: boolean): void => { if (k === 'l') s.lc = on; else s.cc = on; };
  const nameOf = (k: Side): string => (k === 'l' ? 'list' : 'issue');
  /** The width a column has, or gets when it opens. */
  const width = (k: Side): number => {
    const total = o.grid.clientWidth || window.innerWidth;
    if (k === 'l') return s.lw ?? Math.max(220, Math.min(300, window.innerWidth * 0.22));
    return land() ? (s.rw ?? 0.42) * window.innerWidth : s.cw ?? Math.min(360, total * 0.3);
  };
  /** What the column and the middle have together. */
  const room = (k: Side): number => {
    const total = land() ? window.innerWidth : o.grid.clientWidth || window.innerWidth;
    return total - (land() ? 16 : 28) - (land() ? 0 : k === 'l' ? (folded('r') ? 0 : width('r')) : folded('l') ? 0 : width('l'));
  };
  function setWidth(k: Side, want: number): void {
    const w = sideWidth(want, k === 'l' ? LIST_W : CARD_W, room(k));
    fold(k, w === null);
    if (w === null) return;
    if (k === 'l') s.lw = w;
    else if (land()) s.rw = Math.min(0.7, Math.max(0.25, w / Math.max(1, window.innerWidth)));
    else s.cw = w;
  }
  function apply(): void {
    const px = (k: Side): string => { const lim = k === 'l' ? LIST_W : CARD_W; return folded(k) ? '0px' : `${sideWidth(Math.max(width(k), lim.min), lim, room(k)) ?? 0}px`; };
    body.style.setProperty('--lw', px('l'));
    if (land()) body.style.setProperty('--rw', px('r')); else body.style.setProperty('--cw', px('r'));
    body.classList.toggle('xf-lc', folded('l'));
    body.classList.toggle('xf-cc', folded('r'));
    for (const k of ['l', 'r'] as const) {
      const p = parts[k];
      const f = folded(k);
      p.btn.textContent = (k === 'l') === f ? '\u203a' : '\u2039';
      p.btn.setAttribute('aria-expanded', String(!f));
      p.btn.setAttribute('aria-label', `${f ? 'Show' : 'Hide'} the ${nameOf(k)} column`);
      p.btn.title = `${f ? 'Show' : 'Hide'} the ${nameOf(k)} column`;
      p.sep.setAttribute('aria-valuenow', String(f ? 0 : Math.round(width(k))));
    }
    if (s.ch !== undefined) body.style.setProperty('--card-h', `${Math.round(s.ch * window.innerHeight)}px`);
    if (s.lh !== undefined) body.style.setProperty('--list-h', `${Math.round(s.lh * window.innerHeight)}px`);
    o.onChange();
  }
  const save = (): void => { savePanes(JSON.stringify(s)); apply(); };

  for (const k of ['l', 'r'] as const) {
    const lim = k === 'l' ? LIST_W : CARD_W;
    const sep = el('div', { cls: 'xf-dvs', attrs: { role: 'separator', tabindex: '0', 'aria-orientation': 'vertical', 'aria-label': `Resize the ${nameOf(k)} column (left and right arrow keys, Enter folds it)`, 'aria-valuemin': '0', 'aria-valuemax': String(lim.max), 'aria-valuenow': '0' } });
    const btn = button(`xf-dvb-${k}`, '', null, () => { fold(k, !folded(k)); save(); }, 'xf-dvb');
    const bar = el('div', { id: `xf-dv-${k}`, cls: 'xf-dv' }, [sep, btn]);
    parts[k] = { bar, sep, btn };
    sep.addEventListener('pointerdown', (e) => {
      if (e.button) return;
      e.preventDefault();
      const grid = land() ? { left: 0, right: window.innerWidth } : o.grid.getBoundingClientRect();
      // where in the divider it was taken, so that the edge does not jump
      const now = k === 'l' ? o.list.offsetWidth : Math.max(o.card.offsetWidth, land() ? o.list.offsetWidth : 0);
      const off = (k === 'l' ? e.clientX - grid.left : grid.right - e.clientX) - now;
      bar.classList.add('drag');
      try { sep.setPointerCapture(e.pointerId); } catch { /* the pointer is gone */ }
      const move = (v: PointerEvent): void => { setWidth(k, k === 'l' ? v.clientX - grid.left - off : grid.right - v.clientX - off); apply(); };
      const up = (): void => {
        bar.classList.remove('drag');
        sep.removeEventListener('pointermove', move);
        for (const t of ['pointerup', 'pointercancel'] as const) sep.removeEventListener(t, up);
        save();
      };
      sep.addEventListener('pointermove', move);
      for (const t of ['pointerup', 'pointercancel'] as const) sep.addEventListener(t, up);
    });
    sep.addEventListener('keydown', (e) => {
      const step = e.key === 'ArrowLeft' ? -1 : e.key === 'ArrowRight' ? 1 : 0;
      if (e.key === 'Enter') fold(k, !folded(k));
      else if (step && !folded(k)) { const w = width(k) + step * (k === 'l' ? 16 : -16); if (w >= lim.min) setWidth(k, w); }
      else if (step) fold(k, false);
      else return;
      e.preventDefault();
      e.stopPropagation();
      save();
    });
    // a double click gives the column its own width back
    sep.addEventListener('dblclick', () => { if (k === 'l') delete s.lw; else if (land()) delete s.rw; else delete s.cw; fold(k, false); save(); });
  }
  o.list.after(parts.l.bar);
  o.card.before(parts.r.bar);
  window.addEventListener('resize', () => apply());
  return { state: s, save, apply };
}
