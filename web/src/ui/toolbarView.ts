// DOM for the action panel: a 44 px icon strip docked at the left edge of #stage and a drawer beside it.
// No tool knowledge here: plugins/toolbar.ts feeds it tools and handles the actions.

import type { ViewerApp } from '../app';
import type { XrayTool } from '../tools/registry';
import { TOOL_KEY_ACTIONS, clampDrawerWidth } from '../tools/toolbarModel';
import type { RailSplit } from '../tools/toolbarModel';
import { getAction } from '../input/actions';
import { formatChord, getKeymap } from '../input/keymap';
import { el } from './dom';
import { STATUS_H } from './statusBar';

export const STRIP_W = 44;
export const DRAWER_W = 320;

const CSS = `
.xt-strip{position:absolute;left:0;top:0;bottom:0;width:${STRIP_W}px;z-index:15;box-sizing:border-box;display:flex;flex-direction:column;align-items:center;gap:4px;padding:6px 0;
  background:var(--sb-bg,#141820);color:var(--sb-fg,#dfe6ee);border-right:1px solid var(--sb-line,#262d3a);font:12px/1.35 system-ui,-apple-system,'Segoe UI',sans-serif;overflow:visible}
.xt-strip.hidden,.xt-drawer.hidden{display:none}
.xt-btn-tool{position:relative;width:34px;height:34px;padding:0;display:flex;align-items:center;justify-content:center;background:transparent;color:#aab6c5;border:1px solid transparent;border-radius:6px;cursor:pointer}
.xt-btn-tool:hover{background:var(--sb-hover,#1c2230);color:var(--sb-fg,#dfe6ee)}
.xt-btn-tool.active{background:var(--sb-sel,#1f4a7a);color:#fff;border-color:#2d6aa8}
.xt-btn-tool.open{border-color:var(--sb-accent,#3b9cff)}
.xt-btn-tool:focus-visible{outline:2px solid var(--sb-accent,#3b9cff);outline-offset:1px}
.xt-btn-tool::after{content:attr(data-tip);position:absolute;left:calc(100% + 8px);top:50%;transform:translateY(-50%);white-space:nowrap;background:#0e1218;color:#dfe6ee;border:1px solid #2d3748;border-radius:4px;padding:3px 7px;font-size:11px;opacity:0;pointer-events:none;transition:opacity .05s;z-index:30}
.xt-btn-tool:hover::after,.xt-btn-tool:focus-visible::after{opacity:1}
.xt-btn-tool[data-experimental]::before{content:'';position:absolute;right:3px;top:3px;width:6px;height:6px;border-radius:50%;background:#e0a526}
.xt-pill{flex:0 0 auto;font-size:9px;font-weight:700;letter-spacing:.08em;padding:1px 6px;border-radius:9px;background:rgba(224,165,38,.16);color:#f0b840;border:1px solid #8a6a1c}
.xt-drawer{position:absolute;left:${STRIP_W}px;top:0;bottom:${STATUS_H}px;width:${DRAWER_W}px;z-index:14;box-sizing:border-box;display:flex;flex-direction:column;background:rgba(20,24,32,.97);color:var(--sb-fg,#dfe6ee);
  border-right:1px solid var(--sb-line,#262d3a);box-shadow:4px 0 14px rgba(0,0,0,.35);font:12px/1.35 system-ui,-apple-system,'Segoe UI',sans-serif}
.xt-drawer *{box-sizing:border-box}
.xt-head{display:flex;align-items:center;gap:6px;padding:8px 10px;border-bottom:1px solid var(--sb-line,#262d3a);flex:0 0 auto}
.xt-title{flex:1 1 auto;font-weight:600;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.xt-close{width:22px;height:22px;padding:0;line-height:20px;text-align:center;background:transparent;color:inherit;border:1px solid var(--sb-line,#262d3a);border-radius:3px;cursor:pointer;font-size:14px}
.xt-close:hover{background:var(--sb-hover,#1c2230)}
.xt-body{flex:1 1 auto;min-height:0;overflow:auto;padding:8px 10px 12px;display:flex;flex-direction:column;gap:8px}
.xt-grip{position:absolute;right:-3px;top:0;bottom:0;width:6px;cursor:ew-resize}
.xt-grip:hover,.xt-grip.drag{background:rgba(59,156,255,.35)}
.xt-sec{color:var(--sb-dim,#8d99a8);text-transform:uppercase;font-size:10px;letter-spacing:.06em;font-weight:600;margin-top:2px}
.xt-note{color:var(--sb-dim,#8d99a8)}
.xt-status{color:#b9c4d2;font-variant-numeric:tabular-nums;min-height:16px}
.xt-row{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.xt-btn{background:#1b2230;color:inherit;border:1px solid #2d3748;border-radius:3px;padding:2px 9px;height:24px;cursor:pointer;font:inherit;white-space:nowrap}
.xt-btn:hover:not(:disabled){background:#243049;border-color:#3a4a66}
.xt-btn:disabled{opacity:.45;cursor:default}
.xt-btn.primary{background:#1f4a7a;border-color:#2d6aa8}
.xt-btn.primary:hover:not(:disabled){background:#26598f}
.xt-check{display:flex;align-items:center;gap:6px;cursor:pointer;user-select:none}
.xt-slider{display:grid;grid-template-columns:96px 1fr 52px;gap:6px;align-items:center}
.xt-slider input{width:100%;margin:0}
.xt-lbl{color:#b9c4d2}
.xt-val{text-align:right;font-variant-numeric:tabular-nums;color:var(--sb-dim,#8d99a8)}
.xt-select{display:grid;grid-template-columns:96px 1fr;gap:6px;align-items:center}
.xt-select select,.xt-num{background:#0e1218;color:inherit;border:1px solid var(--sb-line,#262d3a);border-radius:3px;height:24px;padding:0 4px;font:inherit;min-width:0}
.xt-chips{display:flex;flex-wrap:wrap;gap:4px}
.xt-chip{background:#10141b;color:#b9c4d2;border:1px solid #2d3748;border-radius:11px;padding:1px 9px;height:22px;cursor:pointer;font:inherit}
.xt-chip:hover{border-color:#3a4a66}
.xt-chip.on{background:#1f4a7a;border-color:#2d6aa8;color:#fff}
.xt-table-wrap{overflow:auto;border:1px solid var(--sb-line,#262d3a);border-radius:3px;max-height:46vh;min-height:60px}
.xt-table{border-collapse:collapse;width:100%;font-size:11px;font-variant-numeric:tabular-nums}
.xt-table th{position:sticky;top:0;background:#10141b;color:var(--sb-dim,#8d99a8);text-align:left;font-weight:600;padding:3px 5px;cursor:pointer;white-space:nowrap;user-select:none;z-index:1}
.xt-table th.sorted::after{content:' \\25B4'}
.xt-table th.sorted.desc::after{content:' \\25BE'}
.xt-table td{padding:2px 5px;white-space:nowrap;border-top:1px solid #1a202b;max-width:130px;overflow:hidden;text-overflow:ellipsis}
.xt-table tbody tr{cursor:pointer}
.xt-table tbody tr:hover{background:var(--sb-hover,#1c2230)}
.xt-table tbody tr.sel{background:var(--sb-sel,#1f4a7a)}
.xt-dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:5px;vertical-align:baseline}
.xt-list{display:flex;flex-direction:column;gap:3px}
.xt-item{display:flex;align-items:center;gap:6px;padding:3px 6px;background:#10141b;border:1px solid var(--sb-line,#262d3a);border-radius:3px}
.xt-item .grow{flex:1 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.xt-item .x{background:transparent;border:0;color:var(--sb-dim,#8d99a8);cursor:pointer;font-size:14px;line-height:1;padding:0 3px}
.xt-item .x:hover{color:#ff7a7a}
/* Narrow screens (index.html): the tree and dock rails overlay the stage, so the strip starts after the left rail and the
   drawer stops before the right one. */
@media (max-width: 700px){
  .xt-strip{left:var(--sb-rail,28px)}
  .xt-drawer{left:calc(var(--sb-rail,28px) + ${STRIP_W}px);max-width:calc(100% - var(--sb-rail,28px) - var(--dk-rail,28px) - ${STRIP_W}px)}
}
/* The More list: a flyout beside the strip. */
.xt-more-pop{position:absolute;left:${STRIP_W}px;z-index:16;box-sizing:border-box;width:236px;max-height:calc(100% - ${STATUS_H + 8}px);overflow:auto;padding:4px 0 6px;background:rgba(20,24,32,.98);color:var(--sb-fg,#dfe6ee);
  border:1px solid var(--sb-line,#262d3a);border-radius:0 6px 6px 0;box-shadow:4px 0 14px rgba(0,0,0,.35);font:12px/1.35 system-ui,-apple-system,'Segoe UI',sans-serif}
.xt-more-pop[hidden]{display:none}
.xt-more-h{padding:7px 12px 3px;color:var(--sb-dim,#8d99a8);text-transform:uppercase;font-size:10px;letter-spacing:.06em;font-weight:600}
.xt-more-row{display:flex;align-items:center;gap:9px;width:100%;height:30px;padding:0 12px;background:transparent;color:inherit;border:0;text-align:left;font:inherit;cursor:pointer}
.xt-more-row:hover,.xt-more-row:focus-visible{background:var(--sb-hover,#1c2230);outline:none}
.xt-more-row.on{color:#fff}
.xt-more-row .ic{flex:0 0 20px;width:20px;height:20px;display:flex;align-items:center;justify-content:center;color:#aab6c5}
.xt-more-row.on .ic{color:var(--sb-accent,#3b9cff)}
.xt-more-row .nm{flex:1 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.xt-more-row .xp{display:inline-block;width:6px;height:6px;margin-left:6px;border-radius:50%;background:#e0a526;vertical-align:middle}
.xt-more-row .ky{flex:0 0 auto;min-width:1.2em;padding:0 5px;border:1px solid #2d3748;border-radius:3px;background:#10141b;color:var(--sb-dim,#8d99a8);font-size:10px;line-height:15px;text-align:center}
.xt-btn-tool.xt-more{font-size:18px;line-height:1;margin-top:2px}
.xt-btn-tool.xt-more[aria-expanded="true"]{background:var(--sb-hover,#1c2230);color:var(--sb-fg,#dfe6ee);border-color:var(--sb-accent,#3b9cff)}
@media (max-width: 700px){
  .xt-more-pop{left:calc(var(--sb-rail,28px) + ${STRIP_W}px);width:min(236px,calc(100% - var(--sb-rail,28px) - var(--dk-rail,28px) - ${STRIP_W}px))}
}
@keyframes xt-pulse{0%{r:6;opacity:1;stroke-width:3}100%{r:34;opacity:0;stroke-width:1}}
`;

export interface ToolbarHooks {
  /** A tool button was clicked. */
  click(tool: XrayTool): void;
  /** The drawer closed by itself (Escape, the close button). */
  closed(): void;
  /** The More list is about to open (the plugin brings the promoted set up to date). */
  moreOpening?(): void;
}

export class ToolbarView {
  readonly strip: HTMLElement;
  readonly drawer: HTMLElement;
  private readonly body: HTMLElement;
  private readonly titleEl: HTMLElement;
  private readonly pillEl: HTMLElement;
  private readonly grip: HTMLElement;
  private buttons = new Map<string, HTMLButtonElement>();
  private cleanup: (() => void) | null = null;
  private openId: string | null = null;
  private width = DRAWER_W;
  private userWidth: number | null = null;
  private escHandler: ((e: KeyboardEvent) => void) | null = null;
  readonly morePop: HTMLElement;
  private moreBtn: HTMLButtonElement | null = null;
  private moreKeys: ((e: KeyboardEvent) => void) | null = null;
  private moreAway: ((e: PointerEvent) => void) | null = null;
  private split: RailSplit | null = null;
  private lit: ReadonlySet<string> = new Set();

  constructor(private readonly stage: HTMLElement, private readonly app: ViewerApp, private readonly hooks: ToolbarHooks) {
    if (!document.getElementById('xray-toolbar-style')) {
      const st = document.createElement('style');
      st.id = 'xray-toolbar-style';
      st.textContent = CSS;
      document.head.appendChild(st);
    }
    this.strip = el('nav', 'xt-strip', { 'aria-label': 'Tools', id: 'xray-toolbar' });
    this.drawer = el('aside', 'xt-drawer hidden', { 'aria-label': 'Tool panel', id: 'xray-toolbar-drawer' });
    const head = el('div', 'xt-head');
    this.titleEl = el('div', 'xt-title');
    const close = el('button', 'xt-close', { type: 'button', 'aria-label': 'Close panel', title: 'Close (Esc)' }, '×');
    close.addEventListener('click', () => this.closeDrawer(true));
    this.pillEl = el('span', 'xt-pill', { 'data-role': 'experimental-pill', title: 'Experimental: results and file formats may change.' }, 'EXPERIMENTAL');
    this.pillEl.hidden = true;
    head.append(this.titleEl, this.pillEl, close);
    this.body = el('div', 'xt-body');
    this.grip = el('div', 'xt-grip', { role: 'separator', 'aria-orientation': 'vertical', title: 'Drag to resize' });
    this.drawer.append(head, this.body, this.grip);
    this.installResize();
    this.morePop = el('div', 'xt-more-pop', { role: 'menu', 'aria-label': 'More tools', 'data-role': 'more-pop' });
    this.morePop.hidden = true;
    stage.append(this.strip, this.drawer, this.morePop);
    document.body.classList.add('xt-on');
  }

  get openToolId(): string | null {
    return this.openId;
  }

  get hidden(): boolean {
    return this.strip.classList.contains('hidden');
  }

  setHidden(h: boolean): void {
    this.strip.classList.toggle('hidden', h);
    document.body.classList.toggle('xt-on', !h);
    if (h) {
      this.closeDrawer(true);
      this.closeMore(false);
    }
  }

  /** Rebuild the strip: the tools on it, then the More button when there is a list behind it. */
  setTools(split: RailSplit): void {
    this.buttons.clear();
    this.strip.textContent = '';
    this.closeMore(false);
    this.split = split;
    for (const t of split.rail) {
      const b = el('button', 'xt-btn-tool', { type: 'button', 'data-tool': t.id, 'aria-label': t.label, 'data-tip': `${t.label}: ${t.title}`, title: t.title, ...(t.experimental ? { 'data-experimental': '' } : {}) });
      b.innerHTML = t.icon;
      b.addEventListener('click', () => this.hooks.click(t));
      this.strip.appendChild(b);
      this.buttons.set(t.id, b);
    }
    if (split.more.length) {
      const m = el('button', 'xt-btn-tool xt-more', { type: 'button', 'data-role': 'more-tools', 'data-help-key': 'Tool strip/More tools', 'data-help-title': 'More tools', 'aria-label': 'More tools', 'data-tip': 'More tools', 'aria-haspopup': 'menu', 'aria-expanded': 'false' }, '\u22EF');
      m.addEventListener('click', () => (this.moreOpen ? this.closeMore(true) : this.openMore()));
      this.strip.appendChild(m);
      this.moreBtn = m;
    } else this.moreBtn = null;
    this.refresh(split.rail);
    if (this.openId && !this.buttons.has(this.openId)) this.closeDrawer(true);
  }

  get moreOpen(): boolean {
    return !this.morePop.hidden;
  }

  private keyOf(t: XrayTool): string {
    const km = getKeymap();
    for (const id of TOOL_KEY_ACTIONS[t.id] ?? []) {
      const keys = km ? km.bindingsOf(id) : (getAction(id)?.keys ?? []);
      if (keys.length) return formatChord(keys[0]!);
    }
    return '';
  }

  /** Open the More list: icon, name and key of every tool that is not always on the strip, in groups. */
  openMore(): void {
    if (!this.moreBtn || !this.split) return;
    this.hooks.moreOpening?.();
    const pop = this.morePop;
    pop.textContent = '';
    for (const g of this.split.more) {
      pop.appendChild(el('div', 'xt-more-h', undefined, g.label));
      for (const t of g.tools) {
        const row = el('button', 'xt-more-row', { type: 'button', role: 'menuitem', 'data-more-tool': t.id, title: t.title });
        const ic = el('span', 'ic');
        ic.innerHTML = t.icon;
        const nm = el('span', 'nm', undefined, t.label);
        if (t.experimental) nm.appendChild(el('span', 'xp', { 'data-experimental': '', title: 'Experimental' }));
        row.append(ic, nm);
        const k = this.keyOf(t);
        if (k) row.appendChild(el('span', 'ky', undefined, k));
        row.classList.toggle('on', this.lit.has(t.id));
        row.addEventListener('click', () => {
          this.closeMore(false);
          this.hooks.click(t);
        });
        pop.appendChild(row);
      }
    }
    pop.hidden = false;
    this.moreBtn.setAttribute('aria-expanded', 'true');
    const stageR = this.stage.getBoundingClientRect();
    const br = this.moreBtn.getBoundingClientRect();
    const room = Math.max(120, stageR.height - STATUS_H - 8);
    pop.style.maxHeight = `${room}px`;
    const h = Math.min(pop.scrollHeight, room);
    pop.style.top = `${Math.max(0, Math.min(br.top - stageR.top, stageR.height - STATUS_H - h - 4))}px`;
    this.moreKeys = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !e.defaultPrevented) {
        e.stopPropagation();
        e.preventDefault();
        this.closeMore(true);
      } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        const rows = Array.from(pop.querySelectorAll<HTMLButtonElement>('.xt-more-row'));
        const i = rows.indexOf(document.activeElement as HTMLButtonElement);
        const n = rows.length;
        if (!n) return;
        e.preventDefault();
        rows[(i + (e.key === 'ArrowDown' ? 1 : -1) + n) % n]!.focus();
      }
    };
    this.moreAway = (e: PointerEvent) => {
      const t = e.target as Node;
      if (!pop.contains(t) && !this.moreBtn?.contains(t)) this.closeMore(false);
    };
    document.addEventListener('keydown', this.moreKeys, true);
    document.addEventListener('pointerdown', this.moreAway, true);
    pop.querySelector<HTMLButtonElement>('.xt-more-row')?.focus();
  }

  closeMore(focusButton: boolean): void {
    if (this.moreKeys) document.removeEventListener('keydown', this.moreKeys, true);
    if (this.moreAway) document.removeEventListener('pointerdown', this.moreAway, true);
    this.moreKeys = null;
    this.moreAway = null;
    this.morePop.hidden = true;
    this.moreBtn?.setAttribute('aria-expanded', 'false');
    if (focusButton) this.moreBtn?.focus();
  }

  /** Update active/open classes. */
  refresh(tools: readonly XrayTool[], lit?: ReadonlySet<string>): void {
    if (lit) this.lit = lit;
    for (const t of tools) {
      const b = this.buttons.get(t.id);
      if (!b) continue;
      let active = false;
      try {
        active = !!t.isActive?.(this.app);
      } catch {
        active = false;
      }
      b.classList.toggle('active', active);
      b.setAttribute('aria-pressed', String(active));
      let hosted = false;
      try {
        hosted = !!t.host?.isOpen(this.app);
      } catch {
        hosted = false;
      }
      b.classList.toggle('open', this.openId === t.id || hosted);
    }
  }

  openDrawer(tool: XrayTool): void {
    this.closeDrawer(false);
    this.openId = tool.id;
    this.titleEl.textContent = tool.label;
    this.pillEl.hidden = !tool.experimental;
    this.drawer.classList.remove('hidden');
    this.width = this.userWidth ?? tool.drawerWidth ?? DRAWER_W;
    this.applyWidth();
    this.body.textContent = '';
    try {
      const c = tool.panel?.(this.body, this.app);
      this.cleanup = typeof c === 'function' ? c : null;
    } catch (e) {
      this.body.appendChild(el('div', 'xt-note', undefined, `Could not open ${tool.label}: ${e instanceof Error ? e.message : String(e)}`));
      console.warn('[toolbar] panel failed', e);
    }
    // Escape closes the drawer: capture phase on the document, installed only while the drawer is open. The command
    // palette and other overlays get the key first; a tool that has its own pending state (measure) listens on window.
    this.escHandler = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || e.defaultPrevented) return;
      if (getKeymap()?.anyOverlayOpen()) return;
      e.stopPropagation();
      e.preventDefault();
      this.closeDrawer(true);
    };
    document.addEventListener('keydown', this.escHandler, true);
    this.buttons.get(tool.id)?.classList.add('open');
  }

  closeDrawer(notify: boolean): void {
    if (this.escHandler) {
      document.removeEventListener('keydown', this.escHandler, true);
      this.escHandler = null;
    }
    const c = this.cleanup;
    this.cleanup = null;
    const was = this.openId;
    this.openId = null;
    try {
      c?.();
    } catch (e) {
      console.warn('[toolbar] panel cleanup failed', e);
    }
    this.body.textContent = '';
    this.drawer.classList.add('hidden');
    if (was) this.buttons.get(was)?.classList.remove('open');
    if (notify && was) this.hooks.closed();
  }

  private applyWidth(): void {
    this.width = clampDrawerWidth(this.width, this.stage.clientWidth || window.innerWidth);
    this.drawer.style.width = `${this.width}px`;
  }

  private installResize(): void {
    this.grip.addEventListener('pointerdown', (e) => {
      e.preventDefault();
      this.grip.setPointerCapture(e.pointerId);
      this.grip.classList.add('drag');
      const startX = e.clientX;
      const startW = this.width;
      const move = (m: PointerEvent): void => {
        this.width = startW + (m.clientX - startX);
        this.userWidth = this.width;
        this.applyWidth();
      };
      const up = (): void => {
        this.grip.classList.remove('drag');
        this.grip.removeEventListener('pointermove', move);
        this.grip.removeEventListener('pointerup', up);
        this.grip.removeEventListener('pointercancel', up);
      };
      this.grip.addEventListener('pointermove', move);
      this.grip.addEventListener('pointerup', up);
      this.grip.addEventListener('pointercancel', up);
    });
  }
}
