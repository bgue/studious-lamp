// The right-hand sidebar: a tabbed column that mirrors the left sidebar (collapse chevron, 28 px rail, state in localStorage).
// Pure DOM, no app dependency: the plugin (plugins/rightSidebar.ts) fills it with the Properties, Classification and
// Parameters tabs, and any other feature adds its own with `addTab`.
//
//   const tab = rightSidebar.addTab({ id: 'revision', label: 'Revision', mount: (pane, ctx) => { ...build into pane...; return () => cleanup } });
//   tab.show();      // open the sidebar (when collapsed) and switch to the tab
//
// How to add a tab (the integration point for other features):
//   * `window.__xrayRightSidebar.addTab(spec)` (or `addRightSidebarTab(spec)` from src/plugins/rightSidebar.ts when you import);
//     it works before and after the page has built the sidebar: a tab added early is kept and appears when the column exists.
//   * `mount(pane, ctx)` runs once, the first time the tab is shown (not at registration), with an empty flex-column <div>.
//     `ctx.visible()` says whether the tab is on screen now; `ctx.onVisible(cb)` runs `cb(true|false)` when it is shown or hidden;
//     `ctx.setBadge(text)` puts a short count or mark on the tab button. Return a function to run when the tab is removed.
//   * `order` sorts the tabs (the built-in ones are 10, 20, 30; the default is 100: after them, in the order added).
//   * `width` is the preferred width in px while the tab is shown (default 300; the Classification tab asks for 420).
//   * ids are unique: addTab with a known id returns the existing handle.
//   * on a phone (max-width 700 px) the same column is a bottom sheet with the same tabs; the left sidebar and this one never
//     both stay open there (opening one closes the other), so a tab never needs to know.
//   * the column is #dock, an edge chrome of the overlay: `ov.reserve` rects and the gizmo, drawing toolbar and top bar keep
//     clear of it through the overlay's insets, and on a phone sheet it is registered as `ov.reserved` too.
// Persistence: the settings `ui.dock.collapsed` and `ui.dock.tab`; `dk-collapsed` is mirrored on <body> (index.html applies it
// before first paint, like `sb-collapsed` for the left sidebar). Key `]` toggles it (action `panel.right`).

import { el } from './dom';
import { registerAction } from '../input/actions';
import { migrateTabId } from './propsPanel';
import { onShowAllToolsChange, showAllTools, syncShowAllClass } from './studioMode';
import type { Store } from '../settings/stored';
import { readStoredFields, writeStoredFields } from '../settings/stored';
import { mountSidebarGrip, storedSidebarWidth } from './sidebarResize';

/** The dock state is kept as two settings (src/settings/stored.ts). */
export const DOCK_FIELDS = { collapsed: 'ui.dock.collapsed', tab: 'ui.dock.tab' } as const;
export const DOCK_TRANSITION_MS = 220;
export const DEFAULT_TAB = 'properties';
export const DEFAULT_WIDTH = 300;
export const PHONE_QUERY = '(max-width: 700px)';
/** The tabs that always show while `ui.showAllTools` is off; the others sit behind the ⋯ tab menu. */
export const PRIMARY_TABS: readonly string[] = ['properties', '4d'];

/**
 * Which tab buttons show and which are in the ⋯ menu. With `showAll` every tab shows. Otherwise the primary tabs show, plus the
 * tab that is on screen (an overflow tab someone chose stays until the sidebar is closed or another tab is chosen).
 */
export function tabLayout(ids: readonly string[], active: string, collapsed: boolean, showAll: boolean, primary: readonly string[] = PRIMARY_TABS): { visible: string[]; overflow: string[] } {
  if (showAll) return { visible: [...ids], overflow: [] };
  const visible = ids.filter((id) => primary.includes(id) || (!collapsed && id === active));
  return { visible, overflow: ids.filter((id) => !visible.includes(id)) };
}

const MORE_CSS = `
.dk-top{position:relative}
.dk-more{flex:0 0 auto;width:24px;height:22px;padding:0;line-height:18px;text-align:center;background:transparent;border:1px solid transparent;border-radius:3px;cursor:pointer;color:var(--sb-dim);font-size:16px}
.dk-more[hidden]{display:none}
.dk-more:hover,.dk-more[aria-expanded="true"]{background:var(--sb-hover);color:var(--sb-fg);border-color:var(--sb-line)}
.dk-more.has-badge::after{content:'';display:inline-block;width:5px;height:5px;margin-left:1px;border-radius:50%;background:var(--sb-accent);vertical-align:top}
.dk-tab[hidden]{display:none}
.dk-menu{position:absolute;top:100%;right:4px;z-index:30;min-width:170px;padding:4px 0;background:var(--sb-bg);border:1px solid var(--sb-line);border-radius:0 0 6px 6px;box-shadow:0 6px 16px rgba(0,0,0,.4)}
.dk-menu[hidden]{display:none}
.dk-menu-item{display:flex;align-items:center;justify-content:space-between;gap:10px;width:100%;height:28px;padding:0 12px;background:transparent;border:0;text-align:left;cursor:pointer;color:var(--sb-fg)}
.dk-menu-item:hover,.dk-menu-item:focus-visible{background:var(--sb-hover);outline:none}
body.dk-collapsed .dk-more,body.dk-collapsed .dk-menu{display:none}
`;

export interface DockState {
  collapsed: boolean;
  tab: string;
}

export type DockStorage = Store;

/** Parse the stored state; `narrow` (viewport <= 700 px) is the default for "collapsed" when nothing valid is stored. */
export function parseDockState(raw: string | null, narrow: boolean): DockState {
  let collapsed = narrow;
  let tab = DEFAULT_TAB;
  try {
    const v = JSON.parse(raw ?? 'null') as Partial<DockState> | null;
    if (v && typeof v.collapsed === 'boolean') collapsed = v.collapsed;
    if (v && typeof v.tab === 'string' && v.tab) tab = migrateTabId(v.tab); // an old stored `issue` tab is the Properties tab now
  } catch {
    /* corrupt: fall through to the defaults */
  }
  return { collapsed, tab };
}

export interface RightTabContext {
  /** The tab is on screen now (the sidebar is open on it). */
  visible(): boolean;
  /** Runs when the tab is shown or hidden (also when the sidebar collapses or expands). Returns an unsubscribe function. */
  onVisible(cb: (visible: boolean) => void): () => void;
  /** A short mark on the tab button (a count); empty text removes it. */
  setBadge(text: string): void;
  /** Open the sidebar on this tab. */
  show(): void;
}

export interface RightTabSpec {
  id: string;
  label: string;
  /** Builds the content into `pane`, once, on the first show. May return a cleanup function. */
  mount(pane: HTMLElement, ctx: RightTabContext): (() => void) | void;
  /** Sort key; built-in tabs use 10, 20, 30. Default 100. */
  order?: number;
  /** Preferred sidebar width in px while this tab is shown (default 300). */
  width?: number;
  /** Tooltip of the tab button. */
  title?: string;
  /** Help popover key of the tab button (data-help-key). */
  helpKey?: string;
}

export interface RightTabHandle {
  readonly id: string;
  /** Open the sidebar (when collapsed) and switch to this tab. */
  show(): void;
  /** The sidebar is open on this tab. */
  visible(): boolean;
  /** Take the tab away (its cleanup runs); the sidebar falls back to the first tab. */
  remove(): void;
  setBadge(text: string): void;
}

export interface DockOptions {
  /** Called after the layout changed (immediately, and once more when the width transition has ended). */
  onResize?: () => void;
  storage?: DockStorage | null;
  narrow?: boolean;
}

interface TabRec {
  spec: RightTabSpec;
  button: HTMLButtonElement;
  badge: HTMLElement;
  pane: HTMLElement;
  mounted: boolean;
  cleanup: (() => void) | null;
  listeners: Set<(v: boolean) => void>;
  shown: boolean;
  handle: RightTabHandle;
}

export class RightSidebar {
  readonly host: HTMLElement;
  readonly toggle: HTMLButtonElement;
  readonly tabsEl: HTMLElement;
  readonly body: HTMLElement;
  readonly railLabel: HTMLElement;
  /** The ⋯ button at the end of the tabs, and the menu it opens. */
  readonly moreBtn: HTMLButtonElement;
  readonly menu: HTMLElement;
  state: DockState;
  /** The width the person dragged it to; 0: the own width of each tab. */
  private width = storedSidebarWidth('ui.dock.width');
  private menuAway: ((e: PointerEvent) => void) | null = null;
  private menuKeys: ((e: KeyboardEvent) => void) | null = null;

  private readonly store: DockStorage | null;
  private readonly onResize: () => void;
  private readonly recs = new Map<string, TabRec>();
  private readonly changeListeners = new Set<() => void>();

  constructor(host: HTMLElement, opts: DockOptions = {}) {
    this.host = host;
    this.store = opts.storage ?? null;
    this.onResize = opts.onResize ?? (() => undefined);
    let raw: string | null = null;
    try {
      raw = this.store ? JSON.stringify(readStoredFields(DOCK_FIELDS, this.store)) : null;
    } catch {
      raw = null;
    }
    this.state = parseDockState(raw, opts.narrow ?? false);

    host.textContent = '';
    const top = el('div', 'dk-top');
    this.toggle = el('button', 'dk-toggle', { type: 'button', 'aria-controls': 'dk-body' });
    this.tabsEl = el('div', 'dk-tabs', { role: 'tablist', 'aria-label': 'Right sidebar' });
    if (!document.getElementById('xray-dock-more-style')) {
      const st = document.createElement('style');
      st.id = 'xray-dock-more-style';
      st.textContent = MORE_CSS;
      document.head.appendChild(st);
    }
    this.moreBtn = el('button', 'dk-more', { type: 'button', 'data-role': 'tab-menu', 'data-help-key': 'Right sidebar/More tabs', 'data-help-title': 'More tabs', 'aria-label': 'More tabs', title: 'More tabs: Classification, Parameters, Script', 'aria-haspopup': 'menu', 'aria-expanded': 'false' }, '\u22EF');
    this.moreBtn.hidden = true;
    this.menu = el('div', 'dk-menu', { role: 'menu', 'aria-label': 'More tabs', 'data-role': 'tab-menu-list' });
    this.menu.hidden = true;
    top.append(this.toggle, this.tabsEl, this.moreBtn, this.menu);
    this.moreBtn.addEventListener('click', () => (this.menu.hidden ? this.openMenu() : this.closeMenu(true)));
    syncShowAllClass();
    onShowAllToolsChange(() => this.apply());
    this.railLabel = el('div', 'dk-rail-label', {}, 'Properties');
    this.body = el('div', 'dk-body', { id: 'dk-body' });
    host.append(top, this.railLabel, this.body);

    this.toggle.addEventListener('click', () => this.setCollapsed(!this.state.collapsed));
    this.railLabel.addEventListener('click', () => this.setCollapsed(false));
    host.addEventListener('transitionend', (e) => {
      if (e.propertyName === 'width') this.onResize();
    });
    // `]` toggles the sidebar through the action registry (keymap plugin owns the key).
    registerAction({
      id: 'panel.right',
      label: 'Toggle right sidebar',
      group: 'Panels',
      keys: [']'],
      run: () => this.setCollapsed(!this.state.collapsed),
    });
    mountSidebarGrip({ host, side: 'right', path: 'ui.dock.width', label: 'right sidebar', apply: (w) => { this.width = w; this.apply(); }, onResize: this.onResize });
    this.apply();
  }

  /** Called after any change of the collapsed flag or the active tab. */
  onChange(cb: () => void): () => void {
    this.changeListeners.add(cb);
    return () => this.changeListeners.delete(cb);
  }

  /** The tabs that sit behind the ⋯ button now (empty with `ui.showAllTools`). */
  overflowTabs(): string[] {
    return tabLayout(this.tabIds(), this.activeTab, this.state.collapsed, showAllTools()).overflow;
  }

  openMenu(): void {
    const items = this.overflowTabs();
    if (!items.length) return;
    this.menu.textContent = '';
    for (const id of items) {
      const r = this.recs.get(id)!;
      const b = el('button', 'dk-menu-item', { type: 'button', role: 'menuitem', 'data-tab-menu': id }, r.spec.label);
      if (r.spec.title) b.title = r.spec.title;
      if (!r.badge.hidden && r.badge.textContent) b.append(el('span', 'dk-badge', {}, r.badge.textContent));
      b.addEventListener('click', () => {
        this.closeMenu(false);
        this.showTab(id);
      });
      this.menu.append(b);
    }
    this.menu.hidden = false;
    this.moreBtn.setAttribute('aria-expanded', 'true');
    this.menuAway = (e) => {
      const t = e.target as Node;
      if (!this.menu.contains(t) && !this.moreBtn.contains(t)) this.closeMenu(false);
    };
    this.menuKeys = (e) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        e.preventDefault();
        this.closeMenu(true);
      } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        const rows = Array.from(this.menu.querySelectorAll<HTMLButtonElement>('.dk-menu-item'));
        const i = rows.indexOf(document.activeElement as HTMLButtonElement);
        e.preventDefault();
        if (rows.length) rows[(i + (e.key === 'ArrowDown' ? 1 : -1) + rows.length) % rows.length]!.focus();
      }
    };
    document.addEventListener('pointerdown', this.menuAway, true);
    document.addEventListener('keydown', this.menuKeys, true);
    this.menu.querySelector<HTMLButtonElement>('.dk-menu-item')?.focus();
  }

  closeMenu(focusButton: boolean): void {
    if (this.menuAway) document.removeEventListener('pointerdown', this.menuAway, true);
    if (this.menuKeys) document.removeEventListener('keydown', this.menuKeys, true);
    this.menuAway = null;
    this.menuKeys = null;
    this.menu.hidden = true;
    this.moreBtn.setAttribute('aria-expanded', 'false');
    if (focusButton) this.moreBtn.focus();
  }

  /** The ⋯ button: shown while a tab is behind it, with a dot when one of those tabs has a badge. */
  private syncMore(overflow = this.overflowTabs()): void {
    this.moreBtn.hidden = overflow.length === 0;
    this.moreBtn.classList.toggle('has-badge', overflow.some((id) => !this.recs.get(id)?.badge.hidden));
    if (!this.menu.hidden && overflow.length === 0) this.closeMenu(false);
  }

  tabIds(): string[] {
    return [...this.recs.keys()];
  }

  /** The tab that is shown (a stored tab that no feature registered shows the first one). */
  get activeTab(): string {
    return this.recs.has(this.state.tab) ? this.state.tab : this.firstTab();
  }

  private firstTab(): string {
    return this.recs.keys().next().value ?? DEFAULT_TAB;
  }

  paneOf(id: string): HTMLElement | null {
    return this.recs.get(id)?.pane ?? null;
  }

  /** Add a tab. Returns the existing handle for a known id. */
  addTab(spec: RightTabSpec): RightTabHandle {
    const known = this.recs.get(spec.id);
    if (known) return known.handle;
    const attrs: Record<string, string> = { type: 'button', role: 'tab', 'data-tab': spec.id, 'aria-controls': `dk-pane-${spec.id}` };
    if (spec.title) attrs['title'] = spec.title;
    if (spec.helpKey) {
      attrs['data-help-key'] = spec.helpKey;
      attrs['data-help-title'] = `${spec.label} tab`;
    }
    const button = el('button', 'dk-tab', attrs, spec.label);
    const badge = el('span', 'dk-badge');
    badge.hidden = true;
    button.append(badge);
    const pane = el('div', 'dk-pane', { id: `dk-pane-${spec.id}`, role: 'tabpanel', 'data-pane': spec.id });
    pane.style.display = 'none';
    const rec: TabRec = {
      spec, button, badge, pane, mounted: false, cleanup: null, listeners: new Set(), shown: false,
      handle: {
        id: spec.id,
        show: () => this.showTab(spec.id),
        visible: () => !this.state.collapsed && this.activeTab === spec.id,
        remove: () => this.removeTab(spec.id),
        setBadge: (t) => {
          badge.textContent = t;
          badge.hidden = t === '';
          this.syncMore();
        },
      },
    };
    button.addEventListener('click', () => this.showTab(spec.id));
    this.recs.set(spec.id, rec);
    // Keep the tabs sorted by order, then by the order added.
    const sorted = [...this.recs.values()].sort((a, b) => (a.spec.order ?? 100) - (b.spec.order ?? 100));
    this.recs.clear();
    for (const r of sorted) this.recs.set(r.spec.id, r);
    this.tabsEl.replaceChildren(...sorted.map((r) => r.button));
    this.body.append(pane);
    this.apply();
    return rec.handle;
  }

  removeTab(id: string): void {
    const rec = this.recs.get(id);
    if (!rec) return;
    this.recs.delete(id);
    try {
      rec.cleanup?.();
    } catch (e) {
      console.warn('[rightSidebar] tab cleanup failed', e);
    }
    rec.button.remove();
    rec.pane.remove();
    this.apply();
  }

  /** Open the sidebar when collapsed and switch to a tab. False for an unknown id. */
  showTab(rawId: string): boolean {
    const id = migrateTabId(rawId);
    if (!this.recs.has(id)) return false;
    this.state.tab = id;
    this.state.collapsed = false;
    this.commit(true);
    return true;
  }

  /** `persist` false: the change is not stored (an automatic collapse on a phone must not overwrite the wide-screen choice). */
  setCollapsed(collapsed: boolean, persist = true): void {
    this.state.collapsed = collapsed;
    this.commit(true, persist);
  }

  /** The tab is on screen now (open sidebar, this tab active). */
  tabsVisible(id: string): boolean {
    return !this.state.collapsed && this.activeTab === id;
  }

  private commit(layout: boolean, persist = true): void {
    this.apply();
    if (persist) {
      if (this.store) writeStoredFields(DOCK_FIELDS, this.state as unknown as Record<string, unknown>, this.store);
    }
    if (layout) {
      // The canvas resizes with the stage (ResizeObserver); this also covers the end of the width transition.
      this.onResize();
      window.setTimeout(this.onResize, DOCK_TRANSITION_MS);
    }
    for (const cb of this.changeListeners) cb();
  }

  private apply(): void {
    const c = this.state.collapsed;
    const active = this.activeTab;
    document.body.classList.toggle('dk-collapsed', c);
    this.toggle.setAttribute('aria-expanded', String(!c));
    this.toggle.title = c ? 'Expand right sidebar (])' : 'Collapse right sidebar (])';
    this.toggle.textContent = c ? '‹' : '›';
    const rec = this.recs.get(active);
    this.railLabel.textContent = rec?.spec.label ?? 'Properties';
    this.host.style.setProperty('--dk-w', `${this.width || (rec?.spec.width ?? DEFAULT_WIDTH)}px`);
    const lay = tabLayout(this.tabIds(), active, c, showAllTools());
    this.syncMore(lay.overflow);
    for (const r of this.recs.values()) {
      r.button.hidden = !lay.visible.includes(r.spec.id);
      const on = r.spec.id === active;
      r.button.classList.toggle('active', on);
      r.button.setAttribute('aria-selected', String(on));
      r.pane.style.display = on ? '' : 'none';
      const visible = on && !c;
      if (visible && !r.mounted) {
        r.mounted = true;
        try {
          const cleanup = r.spec.mount(r.pane, {
            visible: () => r.shown,
            onVisible: (cb) => {
              r.listeners.add(cb);
              return () => r.listeners.delete(cb);
            },
            setBadge: (t) => r.handle.setBadge(t),
            show: () => this.showTab(r.spec.id),
          });
          r.cleanup = typeof cleanup === 'function' ? cleanup : null;
        } catch (e) {
          r.pane.append(el('div', 'dk-error', {}, `Could not build ${r.spec.label}: ${e instanceof Error ? e.message : String(e)}`));
          console.warn('[rightSidebar] tab mount failed', e);
        }
      }
      if (visible !== r.shown) {
        r.shown = visible;
        for (const cb of [...r.listeners]) {
          try {
            cb(visible);
          } catch (e) {
            console.warn('[rightSidebar] tab listener failed', e);
          }
        }
      }
    }
  }
}

let current: RightSidebar | null = null;
const queued: RightTabSpec[] = [];

/** The sidebar of this page, or null before it is built. */
export function getRightSidebar(): RightSidebar | null {
  return current;
}

const changeSubs = new Set<() => void>();

/** Runs `cb` whenever the sidebar opens, collapses or changes its tab. Works before the column is built. Returns an unsubscribe function. */
export function onRightSidebarChange(cb: () => void): () => void {
  changeSubs.add(cb);
  return () => changeSubs.delete(cb);
}

export function setRightSidebar(s: RightSidebar | null): void {
  current = s;
  if (s) {
    s.onChange(() => { for (const cb of [...changeSubs]) cb(); });
    for (const spec of queued.splice(0)) {
      s.addTab(spec);
    }
  }
}

/**
 * Add a tab to the right sidebar (the integration point for other features; see the top of this file). Safe to call before the
 * sidebar exists: the spec is kept and the tab appears when the column is built. The returned handle works at once (it acts
 * when the column exists).
 */
export function addRightSidebarTab(spec: RightTabSpec): RightTabHandle {
  if (current) return current.addTab(spec);
  if (!queued.some((q) => q.id === spec.id)) queued.push(spec);
  const lazy = (): RightTabHandle | null => (current?.tabIds().includes(spec.id) ? current.addTab(spec) : null);
  return {
    id: spec.id,
    show: () => void lazy()?.show(),
    visible: () => lazy()?.visible() ?? false,
    remove: () => {
      const i = queued.findIndex((q) => q.id === spec.id);
      if (i >= 0) queued.splice(i, 1);
      lazy()?.remove();
    },
    setBadge: (t) => lazy()?.setBadge(t),
  };
}
