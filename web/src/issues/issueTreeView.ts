// DOM of the Issues tree: virtualised rows (one line each, fixed height), chevrons, counts, eye toggles on group rows, keyboard
// like the model tree (ui/treeView.ts: Up/Down/Left/Right/Home/End, type-ahead, the context menu key) and a context menu on rows.
// One persistent instance: the panel draws again on every change and hands the new tree to `update`. The model is in issueTree.ts.

import { esc } from '../ui/dom';
import { EMPTY_TYPE_AHEAD, TYPE_AHEAD_MS, isTypeAheadChar, leftMove, moveActive, rightMove, siblingKeysToOpen, typeAhead } from '../ui/treeKeys';
import type { TypeAheadState } from '../ui/treeKeys';
import { flattenIssueTree, issueTitleTip, priorityMark, statusAbbr } from './issueTree';
import type { EyeState, FlatIssueRow, GroupNode, TreeNode } from './issueTree';
import type { FieldTopic } from './fieldTypes';

export const ROW_H = 22;
export const ROW_H_PHONE = 40;
const OVERSCAN = 6;
/** Up to this many rows are all drawn. */
const WHOLE_UNDER = 300;
export const LONG_PRESS_MS = 500;
let uid = 0;

export interface RowMenuRequest {
  node: TreeNode;
  at: { x: number; y: number };
  returnFocus: HTMLElement;
  via: 'mouse' | 'touch' | 'key';
}

export interface IssueTreeHost {
  topic(guid: string): FieldTopic | undefined;
  /** The colour of the pin of an issue under the current colouring (the type dot). */
  colour(guid: string): string | undefined;
  /** The legend colour of a group when its level is the colour key. */
  groupColour(g: GroupNode): string | undefined;
  eye(g: GroupNode): EyeState;
  /** The distance text and reference flag of an active relation. */
  relation(guid: string): { distance?: string; reference?: boolean } | null;
  selected(): string;
  picked(): ReadonlySet<string>;
  /** The issue's legend entry is hidden: its row is dim. */
  hiddenIssue(guid: string): boolean;
  phone(): boolean;
  collapsed(): ReadonlySet<string>;
  setCollapsed(keys: Set<string>): void;
  /** A plain click on a row (desktop): select the issue, show and frame its pin. */
  select(guid: string): void;
  /** Enter, double click, or a tap on a phone. */
  open(guid: string): void;
  /** Ctrl/Shift pick for "Set property on N issues". `toggle` flips one issue; `set` replaces the picked set. */
  pick(guids: readonly string[], mode: 'toggle' | 'set'): void;
  eyeClick(g: GroupNode): void;
  rowMenu(req: RowMenuRequest): void;
  /** The top-level keys for `*`-style expansion are the view's own; nothing is asked of the host for them. */
}

const EYE = '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M1 8s2.5-4.5 7-4.5S15 8 15 8s-2.5 4.5-7 4.5S1 8 1 8z" fill="none" stroke="currentColor" stroke-width="1.3"/><circle cx="8" cy="8" r="2" fill="currentColor"/></svg>';
const EYE_OFF = '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M1 8s2.5-4.5 7-4.5S15 8 15 8s-2.5 4.5-7 4.5S1 8 1 8z" fill="none" stroke="currentColor" stroke-width="1.3"/><path d="M2 14L14 2" stroke="currentColor" stroke-width="1.5"/></svg>';

const STYLE_ID = 'issue-tree-styles';
const CSS = `
.it-tree.tv { flex: 1 1 240px; min-height: 160px; border: 1px solid var(--is-line, #262d3a); border-radius: 4px; }
.it-tree .tv-scroll { min-height: 0; }
.it-tree .tr { padding-left: 4px; }
.it-tree .tr.k-group { font-weight: 600; }
.it-tree .tr.k-group .lbl { font-weight: 600; }
.it-tree .tr.k-issue .lbl { font-weight: 400; }
.it-tree .tr.pk { box-shadow: inset 3px 0 0 var(--sb-accent, #3b9cff); background: rgba(59,156,255,.14); }
.it-tree .tr.pk.sel { background: var(--sb-sel, #1f4a7a); }
.it-tree .tr.ref { background: rgba(255,196,61,.14); box-shadow: inset 3px 0 0 #ffc43d; }
.it-tree .tr.dim { opacity: .5; }
.it-tree .tr.dim .lbl { text-decoration: line-through; }
.it-num { flex: 0 0 auto; min-width: 20px; text-align: right; color: var(--sb-dim, #8d99a8); font-size: 11px; font-variant-numeric: tabular-nums; }
.it-chk { flex: 0 0 auto; margin: 0 2px 0 0; width: 16px; height: 16px; cursor: pointer; accent-color: #3a7bd5; }
.it-dot { flex: 0 0 9px; width: 9px; height: 9px; border-radius: 50%; background: #7f7f7f; box-shadow: inset 0 0 0 1px rgba(0,0,0,.45); }
.it-st { flex: 0 0 auto; min-width: 18px; padding: 0 3px; text-align: center; font-size: 10px; line-height: 14px; border-radius: 7px; background: #2a303c; color: #c3ccd8; }
.it-st.open { background: #4a3a12; color: #ffd37a; } .it-st.progress { background: #14365c; color: #8cc4ff; } .it-st.done { background: #16401f; color: #8fe0a0; }
.it-pr { flex: 0 0 auto; min-width: 12px; text-align: center; font-weight: 700; font-size: 11px; color: #ff8a8a; }
.it-pr.low { color: var(--sb-dim, #8d99a8); font-weight: 400; }
.it-dist { flex: 0 0 auto; font-weight: 700; font-size: 11px; font-variant-numeric: tabular-nums; color: var(--sb-accent, #3b9cff); }
.it-tree .tr .eye.none { opacity: .25; }
.it-empty { padding: 12px; color: var(--sb-dim, #8d99a8); }
@media (max-width: 700px) { .it-tree .tr { font-size: 13px; } .it-tree .tr .eye { flex-basis: 32px; height: 32px; } .it-tree .caret { flex-basis: 24px; width: 24px; } .it-num { min-width: 24px; } }
`;
function ensureStyles(): void {
  if (document.getElementById(STYLE_ID)) return;
  const s = document.createElement('style');
  s.id = STYLE_ID;
  s.textContent = CSS;
  document.head.appendChild(s);
}

export class IssueTreeView {
  readonly root: HTMLDivElement;
  readonly scroller: HTMLDivElement;
  private readonly spacer: HTMLDivElement;
  private readonly win: HTMLDivElement;
  private roots: TreeNode[] = [];
  private rows: FlatIssueRow[] = [];
  private activeKey: string | null = null;
  private anchorKey: string | null = null;
  private ta: TypeAheadState = EMPTY_TYPE_AHEAD;
  private top = 0;
  private lastHtml = '';
  private lastStart = -1;
  private raf = 0;
  private emptyText = 'No issues';
  private readonly id = `it${++uid}`;
  private press: { x: number; y: number; key: string; timer: ReturnType<typeof setTimeout> } | null = null;
  private menuAt = 0;
  private longPressed = false;
  private lastClick: { key: string; at: number } | null = null;
  private openedAt: { guid: string; at: number } | null = null;

  constructor(private readonly host: IssueTreeHost) {
    ensureStyles();
    this.root = document.createElement('div');
    this.root.className = 'tv it-tree';
    this.root.setAttribute('data-issue-tree', '');
    this.root.setAttribute('data-help-key', 'Issues panel/Tree');
    this.scroller = document.createElement('div');
    this.scroller.className = 'tv-scroll';
    this.scroller.setAttribute('role', 'tree');
    this.scroller.setAttribute('aria-label', 'Issues');
    this.scroller.setAttribute('aria-multiselectable', 'true');
    this.scroller.setAttribute('data-itree-scroll', '');
    this.scroller.tabIndex = 0;
    this.spacer = document.createElement('div');
    this.spacer.className = 'tv-spacer';
    this.win = document.createElement('div');
    this.win.className = 'tv-win';
    this.spacer.appendChild(this.win);
    this.scroller.appendChild(this.spacer);
    this.root.appendChild(this.scroller);
    this.scroller.addEventListener('scroll', () => {
      this.top = this.scroller.scrollTop;
      this.cancelPress();
      if (this.raf) return;
      this.raf = requestAnimationFrame(() => { this.raf = 0; this.render(); });
    });
    this.scroller.addEventListener('keydown', (e) => this.onKey(e));
    this.scroller.addEventListener('focus', () => this.onFocus());
    this.win.addEventListener('mousedown', (e) => {
      const key = (e.target as HTMLElement | null)?.closest<HTMLElement>('.tr')?.dataset['key'];
      if (key) this.activeKey = key;
    });
    this.win.addEventListener('click', (e) => this.onClick(e));
    this.win.addEventListener('dblclick', (e) => this.onDouble(e));
    this.win.addEventListener('contextmenu', (e) => this.onContextMenu(e));
    this.win.addEventListener('pointerdown', (e) => this.onPressDown(e));
    this.win.addEventListener('pointermove', (e) => { if (this.press && Math.hypot(e.clientX - this.press.x, e.clientY - this.press.y) > 10) this.cancelPress(); });
    for (const t of ['pointerup', 'pointercancel', 'pointerleave']) this.win.addEventListener(t, () => this.cancelPress());
  }

  private get rowH(): number {
    return this.host.phone() ? ROW_H_PHONE : ROW_H;
  }

  /** Hand over the tree for the current issues and grouping (the panel draws again on every change). The scroll position and the active row stay. */
  update(roots: TreeNode[], emptyText = 'No issues'): void {
    this.roots = roots;
    this.emptyText = emptyText;
    this.rebuild();
    this.render(true);
    // The panel put the element back in the page after this call: scroll and size are right only then.
    queueMicrotask(() => {
      this.scroller.scrollTop = this.top;
      this.render(true);
    });
  }

  /** The rows on screen (scripts and tests). */
  get flat(): readonly FlatIssueRow[] {
    return this.rows;
  }
  get activeRowKey(): string | null {
    return this.activeIndex() >= 0 ? this.activeKey : null;
  }
  focus(): void {
    this.scroller.focus({ preventScroll: true });
  }
  get hasFocus(): boolean {
    return document.activeElement === this.scroller;
  }

  /** Scroll the row of an issue into view when it is on screen (it does not open closed groups). */
  scrollTo(guid: string): void {
    const i = this.rows.findIndex((r) => r.node.kind === 'issue' && r.node.guid === guid);
    if (i >= 0) this.ensureVisible(i);
  }

  private rebuild(): void {
    this.rows = flattenIssueTree(this.roots, this.host.collapsed());
    this.spacer.style.height = `${this.rows.length * this.rowH}px`;
    this.lastHtml = '';
  }

  private activeIndex(): number {
    return this.activeKey === null ? -1 : this.rows.findIndex((r) => r.node.key === this.activeKey);
  }

  private ensureVisible(i: number): void {
    const h = this.scroller.clientHeight || 300;
    const top = i * this.rowH;
    const st = this.scroller.scrollTop;
    if (top < st) this.scroller.scrollTop = top;
    else if (top + this.rowH > st + h) this.scroller.scrollTop = top + this.rowH - h;
    this.top = this.scroller.scrollTop;
  }

  private setActive(i: number): void {
    const r = this.rows[i];
    if (!r) return;
    this.activeKey = r.node.key;
    this.ensureVisible(i);
    this.render(true);
  }

  private onFocus(): void {
    if (this.activeIndex() >= 0) return;
    const sel = this.host.selected();
    let i = sel ? this.rows.findIndex((r) => r.node.kind === 'issue' && r.node.guid === sel) : -1;
    if (i < 0) i = this.rows.length ? 0 : -1;
    this.activeKey = i >= 0 ? this.rows[i]!.node.key : null;
    if (i >= 0) this.ensureVisible(i);
    this.render(true);
  }

  private page(): number {
    return Math.max(1, Math.floor((this.scroller.clientHeight || 300) / this.rowH) - 1);
  }

  private setCollapsedKeys(keys: string[], open: boolean): void {
    if (!keys.length) return;
    const next = new Set(this.host.collapsed());
    for (const k of keys) {
      if (open) next.delete(k);
      else next.add(k);
    }
    this.host.setCollapsed(next);
  }

  private toggleKey(key: string): void {
    this.setCollapsedKeys([key], this.host.collapsed().has(key));
  }

  // ---------------------------------------------------------------- keyboard

  private onKey(e: KeyboardEvent): void {
    if (e.target !== this.scroller || e.isComposing || this.rows.length === 0) return;
    const k = e.key;
    if (e.ctrlKey && !e.altKey && !e.metaKey && k === ' ') {
      this.consume(e);
      this.ensureActive();
      const n = this.rows[this.activeIndex()]?.node;
      if (n?.kind === 'issue') this.host.pick([n.guid], 'toggle');
      else if (n?.kind === 'group') this.host.pick(n.guids, 'set');
      return;
    }
    if (e.ctrlKey || e.metaKey) return;
    if (this.ensureActive() < 0) return;
    const i = this.activeIndex();
    if (k === 'ContextMenu' || (k === 'F10' && e.shiftKey && !e.altKey)) {
      this.consume(e);
      this.openActiveRowMenu();
      return;
    }
    if (e.altKey) {
      if (isTypeAheadChar(k)) this.typeAheadKey(e, i);
      return;
    }
    if (e.shiftKey) {
      if (k === 'ArrowUp' || k === 'ArrowDown') {
        this.consume(e);
        const j = moveActive(this.rows, i, k, 1);
        this.setActive(j);
        const a = this.rows[i]?.node;
        const b = this.rows[j]?.node;
        const ids = [a, b].filter((n): n is Extract<TreeNode, { kind: 'issue' }> => n?.kind === 'issue').map((n) => n.guid);
        if (ids.length) this.host.pick([...this.host.picked(), ...ids], 'set');
      } else if (isTypeAheadChar(k)) this.typeAheadKey(e, i);
      else if (k === '*') { this.consume(e); this.setCollapsedKeys(siblingKeysToOpen(this.rows, i), true); }
      return;
    }
    switch (k) {
      case 'ArrowDown': case 'ArrowUp': case 'Home': case 'End': case 'PageDown': case 'PageUp':
        this.consume(e);
        this.setActive(moveActive(this.rows, i, k, this.page()));
        return;
      case 'ArrowRight':
      case 'ArrowLeft': {
        this.consume(e);
        const m = k === 'ArrowRight' ? rightMove(this.rows, i) : leftMove(this.rows, i);
        if (m.type === 'open' || m.type === 'close') this.setCollapsedKeys([m.key], m.type === 'open');
        else if (m.type === 'move') this.setActive(m.index);
        return;
      }
      case 'Enter': {
        this.consume(e);
        const n = this.rows[i]!.node;
        if (n.kind === 'issue') this.host.open(n.guid);
        else this.toggleKey(n.key);
        return;
      }
      case ' ': {
        this.consume(e);
        const n = this.rows[i]!.node;
        if (n.kind === 'group') this.toggleKey(n.key);
        else this.host.select(n.guid);
        return;
      }
      case '*':
        this.consume(e);
        this.setCollapsedKeys(siblingKeysToOpen(this.rows, i), true);
        return;
      default:
        if (isTypeAheadChar(k)) this.typeAheadKey(e, i);
    }
  }

  private ensureActive(): number {
    if (this.activeIndex() < 0) this.onFocus();
    return this.activeIndex();
  }

  private typeAheadKey(e: KeyboardEvent, i: number): void {
    this.consume(e);
    const r = typeAhead(this.rows, i, this.ta, e.key, e.timeStamp > 0 ? e.timeStamp : performance.now());
    this.ta = r.state;
    if (r.index >= 0) this.setActive(r.index);
  }

  private consume(e: Event): void {
    e.preventDefault();
    e.stopPropagation();
  }

  /** For tests: the time window of type-ahead. */
  static readonly typeAheadMs = TYPE_AHEAD_MS;

  // ---------------------------------------------------------------- render

  private render(force = false): void {
    const H = this.rowH;
    const h = this.scroller.clientHeight || 400;
    const top = this.scroller.scrollTop;
    // Few rows: all of them are in the DOM (finding a row never depends on the scroll position); many: only the window.
    const whole = this.rows.length <= WHOLE_UNDER;
    const start = whole ? 0 : Math.max(0, Math.floor(top / H) - OVERSCAN);
    const end = whole ? this.rows.length : Math.min(this.rows.length, Math.ceil((top + h) / H) + OVERSCAN);
    const act = this.activeIndex();
    const sel = this.host.selected();
    const picked = this.host.picked();
    const closed = this.host.collapsed();
    let html = '';
    for (let i = start; i < end; i++) html += this.rowHtml(i, this.rows[i]!, i === act, sel, picked, closed, H);
    if (this.rows.length === 0) html = `<div class="it-empty">${esc(this.emptyText)}</div>`;
    this.spacer.style.height = `${this.rows.length * H}px`;
    if (!force && start === this.lastStart && html === this.lastHtml) return;
    this.lastStart = start;
    this.lastHtml = html;
    this.win.style.transform = `translateY(${start * H}px)`;
    this.win.innerHTML = html;
    const ai = this.activeIndex();
    if (ai >= 0 && this.win.querySelector(`#${this.id}-${ai}`)) this.scroller.setAttribute('aria-activedescendant', `${this.id}-${ai}`);
    else this.scroller.removeAttribute('aria-activedescendant');
  }

  private rowHtml(i: number, row: FlatIssueRow, active: boolean, sel: string, picked: ReadonlySet<string>, _closed: ReadonlySet<string>, H: number): string {
    const n = row.node;
    const pad = 4 + row.depth * 14;
    const common = `role="treeitem" id="${this.id}-${i}" aria-level="${row.depth + 1}" data-i="${i}" data-key="${esc(n.key)}" style="padding-left:${pad}px;height:${H}px"`;
    if (n.kind === 'group') {
      const eye = this.host.eye(n);
      const caret = row.hasChildren ? `<span class="caret${row.expanded ? ' open' : ''}" data-act="caret"></span>` : '<span class="caret none"></span>';
      const col = this.host.groupColour(n);
      const dot = col ? `<span class="it-dot" style="background:${esc(col)}"></span>` : '';
      const off = eye === 'hidden';
      const eyeTitle = eye === 'none' ? 'No pins in this group' : off ? 'Show the pins of this group' : 'Hide the pins of this group';
      return (
        `<div class="tr k-group${off ? ' hid' : ''}${active ? ' act' : ''}" ${common} data-group="${esc(n.key)}" aria-expanded="${row.expanded}" aria-selected="false" title="${esc(`${n.label}: ${n.count} issue${n.count === 1 ? '' : 's'}`)}">` +
        `${caret}${dot}<span class="lbl">${esc(n.label)}</span><span class="cnt">${n.count}</span>` +
        `<span class="eye ${eye === 'hidden' ? 'off' : eye === 'some' ? 'part' : eye === 'none' ? 'none' : ''}" data-act="eye" title="${eyeTitle}">${off ? EYE_OFF : EYE}</span></div>`
      );
    }
    const t = this.host.topic(n.guid);
    if (!t) return '';
    const isSel = sel === n.guid;
    const isPicked = picked.has(n.guid);
    const rel = this.host.relation(n.guid);
    const col = this.host.colour(n.guid);
    const st = statusAbbr(t.topicStatus);
    const stCls = /^(closed|resolved|done|complete|completed|fixed|verified)$/i.test(t.topicStatus) ? 'done' : /progress|active|review/i.test(t.topicStatus) ? 'progress' : 'open';
    const pm = priorityMark(t.priority);
    const cls = `tr k-issue${isSel ? ' sel' : ''}${isPicked ? ' pk' : ''}${rel?.reference ? ' ref' : ''}${this.host.hiddenIssue(n.guid) ? ' dim' : ''}${active ? ' act' : ''}`;
    return (
      `<div class="${cls}" ${common} data-issue="${esc(n.guid)}" aria-selected="${isSel || isPicked}"${rel?.reference ? ' data-fi-reference=""' : ''} title="${esc(issueTitleTip(t, rel?.distance))}">` +
      `<span class="caret none"></span>${picked.size > 1 ? `<input type="checkbox" class="it-chk" data-act="chk" tabindex="-1" aria-label="${esc(`Select issue ${t.pinNumber ?? ''} ${t.title}`.replace(/\s+/g, ' ').trim())}"${isPicked ? ' checked' : ''}>` : ''}<span class="it-num">${t.pinNumber ?? ''}</span><span class="it-dot" style="background:${esc(col ?? '#7f7f7f')}"></span>` +
      `<span class="lbl">${esc(t.title)}</span>` +
      (rel?.distance ? `<span class="it-dist" data-fi-distance="${esc(rel.distance)}">${esc(rel.distance)}</span>` : '') +
      (st ? `<span class="it-st ${stCls}" title="${esc(t.topicStatus)}">${esc(st)}</span>` : '') +
      (pm ? `<span class="it-pr${pm === '↓' ? ' low' : ''}" title="${esc(t.priority ?? '')}">${pm}</span>` : '') +
      '</div>'
    );
  }

  // ---------------------------------------------------------------- mouse and touch

  private rowOf(target: EventTarget | null): { row: FlatIssueRow; index: number; act: string | null } | null {
    const t = (target as HTMLElement | null)?.closest<HTMLElement>('.tr');
    if (!t) return null;
    const index = Number(t.dataset['i']);
    const row = this.rows[index];
    if (!row) return null;
    const a = (target as HTMLElement).closest<HTMLElement>('[data-act]');
    return { row, index, act: a ? (a.dataset['act'] ?? null) : null };
  }

  private onClick(e: MouseEvent): void {
    if (this.longPressed) {
      this.longPressed = false;
      return;
    }
    const hit = this.rowOf(e.target);
    if (!hit) return;
    const n = hit.row.node;
    this.activeKey = n.key;
    this.scroller.focus({ preventScroll: true });
    if (n.kind === 'group') {
      if (hit.act === 'eye') this.host.eyeClick(n);
      else this.toggleKey(n.key);
      return;
    }
    if (hit.act === 'chk' || e.ctrlKey || e.metaKey) {
      this.anchorKey = n.key;
      this.host.pick([n.guid], 'toggle');
    } else if (e.shiftKey) {
      const a = this.anchorKey ? this.rows.findIndex((r) => r.node.key === this.anchorKey) : -1;
      const lo = Math.min(a < 0 ? hit.index : a, hit.index);
      const hi = Math.max(a < 0 ? hit.index : a, hit.index);
      const ids: string[] = [];
      for (let j = lo; j <= hi; j++) {
        const m = this.rows[j]!.node;
        if (m.kind === 'issue') ids.push(m.guid);
      }
      this.host.pick(ids, 'set');
    } else {
      this.anchorKey = n.key;
      // A second click on the same row opens it. Counted here, not from `dblclick`: a click redraws the row, and the browser sends no
      // double click when the element changed between the two.
      const now = performance.now();
      const again = this.lastClick && this.lastClick.key === n.key && now - this.lastClick.at < 450;
      this.lastClick = again ? null : { key: n.key, at: now };
      if (this.host.phone() || again) this.openOnce(n.guid);
      else this.host.select(n.guid);
    }
  }

  private onDouble(e: MouseEvent): void {
    const hit = this.rowOf(e.target);
    const n = hit?.row.node;
    if (n?.kind === 'issue' && !e.ctrlKey && !e.metaKey && !e.shiftKey) this.openOnce(n.guid);
  }

  /** Open from a double click: the click counter and the `dblclick` event can both fire for one gesture; open once. */
  private openOnce(guid: string): void {
    const now = performance.now();
    if (this.openedAt && now - this.openedAt.at < 600 && this.openedAt.guid === guid) return;
    this.openedAt = { guid, at: now };
    this.host.open(guid);
  }

  private cancelPress(): void {
    if (!this.press) return;
    clearTimeout(this.press.timer);
    this.press = null;
  }

  private onPressDown(e: PointerEvent): void {
    this.cancelPress();
    if (e.pointerType === 'mouse' || !e.isPrimary) return;
    const key = (e.target as HTMLElement | null)?.closest<HTMLElement>('.tr')?.dataset['key'];
    if (!key) return;
    const x = e.clientX;
    const y = e.clientY;
    const timer = setTimeout(() => {
      this.press = null;
      if (performance.now() - this.menuAt < 800) return;
      this.longPressed = true;
      setTimeout(() => (this.longPressed = false), 600);
      this.openRowMenu(key, { x, y }, 'touch');
    }, LONG_PRESS_MS);
    this.press = { x, y, key, timer };
  }

  private onContextMenu(e: MouseEvent): void {
    const key = (e.target as HTMLElement | null)?.closest<HTMLElement>('.tr')?.dataset['key'];
    if (!key) return;
    e.preventDefault();
    e.stopPropagation();
    if (performance.now() - this.menuAt < 800) return;
    this.cancelPress();
    this.openRowMenu(key, { x: e.clientX, y: e.clientY }, 'mouse');
  }

  private openRowMenu(key: string, at: { x: number; y: number }, via: 'mouse' | 'touch' | 'key'): void {
    const i = this.rows.findIndex((r) => r.node.key === key);
    const node = this.rows[i]?.node;
    if (!node) return;
    this.activeKey = key;
    this.render(true);
    this.menuAt = via === 'touch' ? performance.now() : 0; // only a long press is followed by the browser's own contextmenu event
    this.host.rowMenu({ node, at, returnFocus: this.scroller, via });
  }

  private openActiveRowMenu(): void {
    const i = this.activeIndex();
    if (i < 0) return;
    const before = this.scroller.scrollTop;
    this.ensureVisible(i);
    this.render(true);
    const open = (): void => {
      const rowEl = Array.from(this.win.querySelectorAll<HTMLElement>('.tr')).find((r) => r.dataset['key'] === this.activeKey);
      const r = rowEl?.getBoundingClientRect() ?? this.scroller.getBoundingClientRect();
      this.openRowMenu(this.activeKey!, { x: Math.round(r.left + 28), y: Math.round(rowEl ? r.bottom : r.top + 8) }, 'key');
    };
    if (this.scroller.scrollTop !== before) setTimeout(open, 60);
    else open();
  }
}
