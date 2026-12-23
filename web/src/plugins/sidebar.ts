// Sidebar plugin: collapsible left panel with a model tree ("Model"), selection sets ("Sets") and plugin tabs (Views, Issues).
// The properties of the selection live in the right sidebar (src/plugins/rightSidebar.ts).
// Other plugins add tabs with addSidebarTab (the saved views of src/plugins/views.ts add "Views").
// Sets can be static (explicit members) or criteria sets (a query, src/query).
//
// Layout lives in index.html (#app > #sidebar + #stage > canvas). This module fills #sidebar, owns its state
// (collapsed flag and active tab, persisted as the settings ui.sidebar.collapsed and ui.sidebar.tab) and keeps the renderer sized.
//
// Visibility (eye icon): there is no controller method that takes an id list, so the tree edits
// controller.settings.overrides.userHides directly (the same set hideSelected() writes; ids being hidden are also
// removed from userPins, as hideSelected() does), then calls controller.refreshOverrides() (Algorithm 7) and
// app.runSightlinesNow() (applies hidden flags and reruns Algorithm 2). This avoids touching the selection.

import { pathQuery } from '../sourcetree/queries';
import { buildSourceRows } from '../sourcetree/rows';
import { onSourceTree, sourceState } from '../sourcetree/host';
import type { AppPlugin, ViewerApp } from '../app';
import type { ElementId } from '../types';
import { isAddMode } from '../input/addMode';
import { MemoryStorage } from '../selectionSets';
import type { StorageLike } from '../selectionSets';
import { unionBounds } from '../selectionSets';
import { SetsView } from '../ui/setsView';
import { TreeView } from '../ui/treeView';
import { openElementMenu } from '../ui/elementMenu';
import { elementTarget, targetOf } from '../ui/treeMenuModel';
import { createClassTreePanel } from '../ui/classTreePanel';
import type { ClassSource, ClassTreePanel } from '../ui/classTreePanel';
import { boxFromTuple, requestFrame } from '../ui/fit';
import { debounce, el } from '../ui/dom';
import { registerAction } from '../input/actions';
import { mountSidebarGrip, storedSidebarWidth } from '../ui/sidebarResize';
import { readStoredFields, writeStoredFields } from '../settings/stored';

const STATE_FIELDS = { collapsed: 'ui.sidebar.collapsed', tab: 'ui.sidebar.tab' } as const;
const REFRESH_MS = 250;

type Tab = string;
const BASE_TABS = ['model', 'sets'];
interface SidebarState {
  collapsed: boolean;
  tab: Tab;
}

function storage(): StorageLike {
  try {
    const s = window.localStorage;
    s.getItem('xray.probe');
    return s;
  } catch {
    return new MemoryStorage();
  }
}

function sameIds(a: readonly ElementId[], b: readonly ElementId[]): boolean {
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return false;
  return true;
}

interface Ui {
  app: ViewerApp;
  sidebar: HTMLElement;
  toggle: HTMLButtonElement;
  tabsEl: HTMLElement;
  body: HTMLElement;
  tabs: Record<Tab, HTMLButtonElement>;
  panes: Record<Tab, HTMLElement>;
  filter: HTMLInputElement;
  filterInfo: HTMLElement;
  tree: TreeView;
  classTree: ClassTreePanel;
  sets: SetsView;
  store: StorageLike;
  state: SidebarState;
  lastSelection: ElementId[];
  fromUi: boolean;
  lastRefresh: number;
}

let ui: Ui | null = null;

function readState(store: StorageLike): SidebarState {
  const narrow = window.matchMedia?.('(max-width: 700px)').matches ?? false;
  const def: SidebarState = { collapsed: narrow, tab: 'model' };
  try {
    const v = readStoredFields(STATE_FIELDS, store) as Partial<SidebarState>;
    // Any tab id is kept: a plugin tab (views) registers after the state is read.
    if (Object.keys(v).length) return { collapsed: typeof v.collapsed === 'boolean' ? v.collapsed : def.collapsed, tab: typeof v.tab === 'string' && v.tab ? v.tab : 'model' };
  } catch {
    /* ignore */
  }
  return def;
}

function saveState(u: Ui): void {
  writeStoredFields(STATE_FIELDS, u.state as unknown as Record<string, unknown>, u.store);
}

function applyState(u: Ui): void {
  document.body.classList.toggle('sb-collapsed', u.state.collapsed);
  u.toggle.setAttribute('aria-expanded', String(!u.state.collapsed));
  u.toggle.title = u.state.collapsed ? 'Expand sidebar ([)' : 'Collapse sidebar ([)';
  u.toggle.textContent = u.state.collapsed ? '›' : '‹';
  // A stored tab that no plugin registered (yet) shows the model tree.
  const shown = u.tabs[u.state.tab] ? u.state.tab : 'model';
  for (const t of Object.keys(u.tabs)) {
    u.tabs[t]!.classList.toggle('active', shown === t);
    u.tabs[t]!.setAttribute('aria-selected', String(shown === t));
    u.panes[t]!.style.display = shown === t ? '' : 'none';
  }
}

function setCollapsed(u: Ui, collapsed: boolean): void {
  u.state.collapsed = collapsed;
  applyState(u);
  saveState(u);
  if (!collapsed) refreshAll(u);
  // The stage resizes with the sidebar; the ResizeObserver on the canvas re-sizes the renderer, and this covers the
  // end of the width transition explicitly.
  window.setTimeout(() => resizeRenderer(u.app), 220);
}

function resizeRenderer(app: ViewerApp): void {
  app.renderer.resize();
  app.renderer.markDirty();
}

function setTab(u: Ui, tab: Tab): void {
  u.state.tab = tab;
  applyState(u);
  saveState(u);
  refreshAll(u);
  if (!BASE_TABS.includes(tab)) extraTabs.get(tab)?.onShow?.();
}

/** Open the criteria-set editor of the sidebar with a query and a name (used by the classifier for the needs-review set). */
export function openCriteriaSetEditor(query: string, name: string): boolean {
  const u = ui;
  if (!u) return false;
  if (u.state.collapsed) setCollapsed(u, false);
  if (u.state.tab !== 'sets') setTab(u, 'sets');
  u.sets.newCriteriaSet(query, name);
  return true;
}

/** The Sets view of the sidebar (the field issues plugin adds its issue sets group to it). Null when the page has no sidebar. */
export function setsView(): SetsView | null {
  return ui?.sets ?? null;
}

/** Put a block at the top of the Model tab (the Models list). Null when the page has no sidebar. */
export function addModelPaneBlock(node: HTMLElement): boolean {
  const u = ui;
  const pane = u?.panes['model'];
  if (!u || !pane) return false;
  pane.insertBefore(node, pane.firstChild);
  return true;
}

/** Collapse the sidebar to its rail (a phone: a bottom sheet takes over). No-op when it is collapsed or absent. */
export function collapseSidebar(): void {
  const u = ui;
  if (u && !u.state.collapsed) setCollapsed(u, true);
}

export interface SidebarTabSpec {
  id: string;
  label: string;
  pane: HTMLElement;
  /** Help popover key of the tab button (data-help-key). */
  helpKey?: string;
  /** Runs when the tab becomes visible. */
  onShow?(): void;
}

export interface SidebarTabHandle {
  /** Open the sidebar (when collapsed) and switch to this tab. */
  show(): void;
  /** The sidebar is open on this tab. */
  visible(): boolean;
}

const extraTabs = new Map<string, SidebarTabSpec>();

/** Add a tab after Model and Sets. Null when the page has no sidebar. Call from a plugin's install(). */
export function addSidebarTab(spec: SidebarTabSpec): SidebarTabHandle | null {
  const u = ui;
  if (!u || u.tabs[spec.id]) return null;
  extraTabs.set(spec.id, spec);
  const attrs: Record<string, string> = { type: 'button', role: 'tab' };
  if (spec.helpKey) {
    attrs['data-help-key'] = spec.helpKey;
    attrs['data-help-title'] = `${spec.label} tab`;
  }
  const tab = el('button', 'sb-tab', attrs, spec.label);
  u.tabs[spec.id] = tab;
  u.tabsEl.append(tab);
  spec.pane.classList.add('sb-pane');
  u.panes[spec.id] = spec.pane;
  u.body.append(spec.pane);
  tab.addEventListener('click', () => setTab(u, spec.id));
  applyState(u);
  return {
    show: () => {
      if (u.state.collapsed) setCollapsed(u, false);
      if (u.state.tab !== spec.id) setTab(u, spec.id);
    },
    visible: () => !u.state.collapsed && u.state.tab === spec.id,
  };
}

/** Run a selection change that originates in the sidebar (the tree must not re-expand or scroll for it). */
function selectFromUi(u: Ui, ids: ElementId[], additive: boolean): void {
  u.fromUi = true;
  try {
    u.app.selectIds(ids, additive);
  } finally {
    u.fromUi = false;
  }
}

function setHidden(app: ViewerApp, ids: ElementId[], hide: boolean): void {
  const ov = app.controller.settings.overrides;
  for (const id of ids) {
    if (hide) {
      ov.userHides.add(id);
      ov.userPins.delete(id);
    } else ov.userHides.delete(id);
  }
  app.controller.refreshOverrides();
  app.runSightlinesNow();
}

function frameIds(app: ViewerApp, ids: ElementId[]): void {
  const b = unionBounds(app.controller.model, ids);
  if (!b) return;
  requestFrame(app.renderer.camera, app.renderer.controls, boxFromTuple(b));
  // Idempotent when the cinematic plugin took over: it moves the camera, which schedules sightlines itself.
  app.renderer.markDirty();
}

function refreshAll(u: Ui): void {
  if (u.state.collapsed || !u.app.loaded) return;
  if (u.state.tab === 'model') u.tree.refresh();
}

function updateFilterInfo(u: Ui): void {
  u.filterInfo.textContent = u.tree.filtered ? `${u.tree.visibleElementCount()} match${u.tree.visibleElementCount() === 1 ? '' : 'es'}` : '';
}

function buildDom(app: ViewerApp, sidebar: HTMLElement): Ui {
  const store = storage();
  sidebar.textContent = '';

  const top = el('div', 'sb-top');
  const toggle = el('button', 'sb-toggle', { type: 'button', 'aria-controls': 'sb-body' });
  const tabsEl = el('div', 'sb-tabs', { role: 'tablist' });
  const tabs: Record<Tab, HTMLButtonElement> = {
    model: el('button', 'sb-tab', { type: 'button', role: 'tab' }, 'Model'),
    sets: el('button', 'sb-tab', { type: 'button', role: 'tab' }, 'Sets'),
  };
  tabsEl.append(tabs['model']!, tabs['sets']!);
  const railLabel = el('div', 'sb-rail-label', {}, 'Model tree');
  top.append(toggle, tabsEl);

  const body = el('div', 'sb-body', { id: 'sb-body' });
  const modelPane = el('div', 'sb-pane');
  const filterRow = el('div', 'sb-filter');
  const filter = el('input', 'inp', { type: 'search', placeholder: 'Filter by name, GlobalId or class', 'aria-label': 'Filter model tree' });
  const filterInfo = el('span', 'sb-filter-info');
  filterRow.append(filter, filterInfo);

  const tree = new TreeView({
    selection: () => app.controller.selection,
    bucketOf: (id) => app.controller.bucketOf(id),
    hidden: () => app.controller.settings.overrides.userHides,
    select: (ids, additive) => selectFromUi(ui!, ids, additive),
    addMode: isAddMode,
    setHidden: (ids, hide) => setHidden(app, ids, hide),
    hover: (id) => {
      app.hoverId = id;
    },
    isGlobalKey: (e) => (window.__keymap?.lookup(e) ?? []).some((a) => !a.enabled || a.enabled(app)),
    saveSet: (n) => ui?.classTree.save(n),
    frame: (ids) => frameIds(app, ids),
    rowMenu: (req) => {
      const target = targetOf(req.node, app.selection);
      const n = req.node;
      // a source tree node: save its elements as a plain set, or its path as a search set
      const extra = n.kind === 'source' && ui?.classTree.sourceActive && n.srcPath
        ? [
            { label: 'Save as set', title: 'A plain set of the elements of this node, as they are now', run: () => void ui!.sets.saveIds(n.label, n.ids) },
            { label: 'Save as search set', title: `A criteria set: source.path is ${n.srcPath} or below it. It needs the source tree loaded.`, run: () => ui!.classTree.saveSearch(n) },
          ]
        : undefined;
      if (target) openElementMenu({ app, target, at: req.at, returnFocus: req.returnFocus, select: (ids) => selectFromUi(ui!, ids, false), ...(extra ? { extra } : {}) });
    },
  });
  const classTree = createClassTreePanel(tree, {
    source: () => (window as unknown as { __xrayClassSource?: ClassSource }).__xrayClassSource ?? null,
    model: () => app.loaded?.model ?? null,
    saveQuery: (query, name) => void openCriteriaSetEditor(query, name),
    saveIds: (name, ids) => ui!.sets.saveIds(name, ids),
    modeChanged: () => {
      if (!ui) return;
      ui.filter.value = '';
      ui.filterInfo.textContent = '';
      const label = classTree.sourceActive ? 'Filter source tree' : classTree.active ? 'Filter classification tree' : 'Filter model tree';
      ui.filter.setAttribute('aria-label', label);
      ui.filter.placeholder = classTree.sourceActive ? 'Filter by node name or upstream id' : 'Filter by name, GlobalId or class';
    },
    sourceTree: {
      available: () => sourceState().trees > 0,
      rows: (q) => {
        const idx = sourceState().index;
        const m = app.loaded?.model;
        if (!idx || !m) return null;
        const r = buildSourceRows(idx, m, q);
        return { roots: r.roots, expand: r.expand };
      },
      header: () => {
        const s = sourceState();
        return { lines: s.lines, problems: s.problems, waiting: s.waiting };
      },
      saveSearch: (n) => {
        if (n.srcPath) void openCriteriaSetEditor(pathQuery(n.srcPath), n.label);
      },
    },
  });
  modelPane.append(classTree.root, filterRow, tree.root);

  const sets = new SetsView(
    {
      selection: () => app.selection,
      select: (ids, additive) => selectFromUi(ui!, ids, additive),
      frame: (ids) => frameIds(app, ids),
    },
    store,
  );
  const setsPane = el('div', 'sb-pane');
  setsPane.append(sets.root);
  body.append(modelPane, setsPane);

  sidebar.append(top, railLabel, body);
  // --sb-w on the root: a folded sidebar (body.sb-collapsed) still wins
  const setWidth = (w: number): void => { if (w) document.documentElement.style.setProperty('--sb-w', `${w}px`); else document.documentElement.style.removeProperty('--sb-w'); };
  setWidth(storedSidebarWidth('ui.sidebar.width'));
  mountSidebarGrip({ host: sidebar, side: 'left', path: 'ui.sidebar.width', label: 'left sidebar', apply: setWidth, onResize: () => resizeRenderer(app) });

  const u: Ui = {
    app,
    sidebar,
    toggle,
    tabsEl,
    body,
    tabs,
    panes: { model: modelPane, sets: setsPane },
    filter,
    filterInfo,
    tree,
    classTree,
    sets,
    store,
    state: readState(store),
    lastSelection: [],
    fromUi: false,
    lastRefresh: 0,
  };

  toggle.addEventListener('click', () => setCollapsed(u, !u.state.collapsed));
  railLabel.addEventListener('click', () => setCollapsed(u, false));
  tabs['model']!.addEventListener('click', () => setTab(u, 'model'));
  tabs['sets']!.addEventListener('click', () => setTab(u, 'sets'));
  const applyFilter = debounce(() => {
    if (classTree.active) classTree.setFilter(filter.value);
    else tree.setFilter(filter.value);
    updateFilterInfo(u);
  }, 150);
  filter.addEventListener('input', applyFilter);
  filter.addEventListener('keydown', (e) => {
    e.stopPropagation();
    if (e.key === 'Escape' && filter.value) {
      filter.value = '';
      if (classTree.active) classTree.setFilter('');
      else tree.setFilter('');
      updateFilterInfo(u);
    } else if (e.key === 'Escape') {
      filter.blur();
    }
  });
  // `[` toggles the sidebar through the action registry (keymap plugin owns the key).
  registerAction({
    id: 'panel.left',
    label: 'Toggle model tree',
    group: 'Panels',
    keys: ['['],
    run: () => setCollapsed(u, !u.state.collapsed),
  });

  // The canvas fills #stage; whenever the stage changes size (toggle, window, mobile overlay) resize the renderer.
  if (typeof ResizeObserver !== 'undefined') new ResizeObserver(() => resizeRenderer(app)).observe(app.canvas);
  sidebar.addEventListener('transitionend', (e) => {
    if (e.propertyName === 'width') resizeRenderer(app);
  });

  (window as unknown as { __xrayClassTree?: unknown }).__xrayClassTree = {
    state: () => classTree.state(),
    setMode: (m: 'model' | 'class' | 'source') => classTree.setMode(m),
    mode: () => classTree.mode,
    setLevels: (l: string[]) => classTree.setLevels(l),
    roots: () => classTree.roots(),
  };
  app.services.provide('sets', {
    list: () => sets.getSets().map((x) => ({ name: x.name, members: x.globalIds.length, criteria: x.kind === 'criteria' ? x.query ?? null : null })),
    members: (name) => sets.getSets().find((x) => x.name === name)?.globalIds ?? null,
    saveIds: (name, ids) => { const n = sets.getSets().length; sets.saveIds(name, ids); const saved = sets.getSets(); return saved.length > n ? saved[saved.length - 1]!.name : null; },
    saveCriteria: (name, query) => sets.addCriteriaSetNow(name, query),
    manage: (edit) => sets.manage(edit),
    restore: (list) => sets.restore(list),
  });
  // The source tree was read, linked or dropped: the third mode of the Model tab follows, and criteria sets that read source.* are evaluated again.
  onSourceTree(() => {
    ui?.classTree.refresh();
    ui?.sets.reevaluate();
  });
  // A new classification (or a facet edit) refreshes the By classification tree.
  window.addEventListener('xray-classification', debounce(() => ui?.classTree.refresh(), 250));
  applyState(u);
  return u;
}

/**
 * A right-click on an element in the 3D view opens the element menu. Right-drag pans, so only a right-click that did not move (5 px) counts;
 * a touch long press never does (the phone menu is the tree's). A click on empty space leaves the browser's default alone.
 */
function bindCanvasMenu(app: ViewerApp): void {
  const canvas = app.canvas;
  // macOS and Linux fire contextmenu when the right button goes down, Windows when it comes up: the menu opens on release, and only when
  // the pointer did not move (a right drag pans the camera). Listeners sit on the window in the capture phase: canvas tools may stop
  // the canvas's own pointer events.
  let down: { x: number; y: number; moved: boolean; pending: boolean } | null = null;
  let touch = false;
  const openAt = (x: number, y: number): boolean => {
    if (!app.loaded) return false;
    const r = canvas.getBoundingClientRect();
    const id = app.renderer.pick(((x - r.left) / r.width) * 2 - 1, -((y - r.top) / r.height) * 2 + 1);
    if (id === null) return false;
    const el = app.loaded.model.elements[id];
    const sel = app.selection;
    const target = sel.length > 1 && sel.includes(id) ? targetOf({ label: '', ids: [id], elementId: id, count: 1 }, sel) : elementTarget(id, el?.name || el?.ifcClass || el?.globalId || 'Element');
    if (!target) return false;
    openElementMenu({ app, target, at: { x, y }, returnFocus: canvas, ...(target.kind === 'element' ? { select: (ids: ElementId[]) => app.selectIds([...ids]) } : {}) });
    if (target.kind === 'element') app.selectIds([id]);
    return true;
  };
  window.addEventListener('pointerdown', (e) => {
    if (e.target !== canvas) { down = null; return; }
    touch = e.pointerType !== 'mouse';
    down = e.button === 2 ? { x: e.clientX, y: e.clientY, moved: false, pending: false } : null;
  }, true);
  window.addEventListener('pointermove', (e) => {
    if (down && Math.hypot(e.clientX - down.x, e.clientY - down.y) > 5) down.moved = true;
  }, true);
  window.addEventListener('pointerup', (e) => {
    const d = down;
    if (!d || e.button !== 2) return;
    down = null;
    if (d.pending && !d.moved) openAt(d.x, d.y);
  }, true);
  canvas.addEventListener('contextmenu', (e) => {
    if (touch || !app.loaded) return;
    const d = down;
    if (d && (e.buttons & 2)) { // button still held (macOS, Linux): decide on release
      e.preventDefault();
      d.pending = true;
      return;
    }
    down = null;
    if ((d && d.moved) || Math.hypot(e.clientX - (d?.x ?? e.clientX), e.clientY - (d?.y ?? e.clientY)) > 5) return;
    if (openAt(e.clientX, e.clientY)) e.preventDefault();
  });
}

export const sidebarPlugin: AppPlugin = {
  name: 'sidebar',

  install(app) {
    const sidebar = document.getElementById('sidebar');
    if (!sidebar) {
      console.warn('sidebar plugin: #sidebar not found in the page; sidebar disabled');
      return;
    }
    ui = buildDom(app, sidebar);
    resizeRenderer(app);
    bindCanvasMenu(app);
  },

  onModel(app) {
    const u = ui;
    if (!u || !app.loaded) return;
    u.filter.value = '';
    u.filterInfo.textContent = '';
    u.tree.setModel(app.loaded.model);
    u.classTree.refresh({ reset: true });
    u.sets.setModel(app.loaded.model, app.modelName);
    u.lastSelection = [];
    refreshAll(u);
  },

  onStatic(app) {
    const u = ui;
    if (!u) return;
    const sel = app.selection;
    const changed = !sameIds(sel, u.lastSelection);
    u.lastSelection = sel;
    if (changed && !u.fromUi && sel.length > 0) u.tree.reveal(sel[0]!);
    u.lastRefresh = performance.now();
    refreshAll(u);
  },

  afterFrame(app, now) {
    const u = ui;
    if (!u || now - u.lastRefresh < REFRESH_MS) return;
    u.lastRefresh = now;
    refreshAll(u);
  },
};
