// Toolbar plugin: the action panel (a 44 px icon strip at the left edge of #stage plus a drawer) for the tools that
// feature plugins register in src/tools/registry.ts. See docs-features/toolbar.md.
//
//   window.__xrayToolbar = { open(id), close(), toggle(), tools() }
//   actions: toolbar.toggle (key t), tool.<id> (no key; command palette)
//   window.__xrayBoot.tools / openTool (packaged viewers) decide which tools show and which one opens first.

import { readStored, writeStored } from '../settings/stored';
import type { AppPlugin, ViewerApp } from '../app';
import { registerAction } from '../input/actions';
import { registerBuiltinTools } from '../tools/builtin';
import { bootConfig, getTool, getTools, onToolsChanged } from '../tools/registry';
import type { XrayTool } from '../tools/registry';
import { litTools, splitRail, visibleTools } from '../tools/toolbarModel';
import type { RailSplit } from '../tools/toolbarModel';
import { onShowAllToolsChange, showAllTools, syncShowAllClass } from '../ui/studioMode';
import { ToolbarView } from '../ui/toolbarView';

export interface ToolbarApi {
  /** Open a tool: its drawer if it has a panel, else switch it on. Returns false for an unknown or hidden id. */
  open(id: string): boolean;
  /** Close the drawer. */
  close(): void;
  /** Show or hide the whole strip (key t). Returns the new visibility. */
  toggle(): boolean;
  /** Ids of the tools this page offers, in order (the strip plus the More list). */
  tools(): string[];
  /** Ids of the tools on the strip now, in order (the short main path, plus any tool that is active or open). */
  rail(): string[];
}

declare global {
  interface Window {
    __xrayToolbar?: ToolbarApi;
  }
}

function readHidden(): boolean {
  return readStored('ui.toolbar.hidden') === true;
}

function saveHidden(hidden: boolean): void {
  writeStored('ui.toolbar.hidden', hidden);
}

let view: ToolbarView | null = null;
/** Every tool this page offers (available here), on the strip or in the More list. */
let shown: XrayTool[] = [];
let railSig = '';
let appRef: ViewerApp | null = null;
let offActions: Array<() => void> = [];
let lastRefresh = 0;

/** The strip and the More list for now: every tool with a packaged viewer's own list or `ui.showAllTools`, else the short main path. */
function currentSplit(): RailSplit {
  const all = showAllTools() || Array.isArray(bootConfig().tools);
  return splitRail(shown, { showAll: all, openId: view?.openToolId ?? null, lit: appRef ? litTools(shown, appRef) : new Set() });
}

const sigOf = (sp: RailSplit): string => `${sp.rail.map((t) => t.id).join(',')}|${sp.more.map((g) => g.tools.map((t) => t.id).join(',')).join(';')}`;

/** Update the strip when a tool was promoted (it became active, got state, or its drawer opened) or went back to the list. */
function reconcile(): void {
  if (!view || !appRef) return;
  const sp = currentSplit();
  const sig = sigOf(sp);
  if (sig !== railSig) {
    railSig = sig;
    view.setTools(sp);
  }
  view.refresh(sp.rail, litTools(shown, appRef));
}

function rebuild(): void {
  if (!view || !appRef) return;
  shown = visibleTools(getTools(), bootConfig(), appRef);
  railSig = '';
  reconcile();
  for (const off of offActions) off();
  offActions = shown.map((t) =>
    registerAction({
      id: `tool.${t.id}`,
      label: `Tool: ${t.label}${t.experimental ? ' (experimental)' : ''}`,
      group: 'Panels',
      keys: [],
      description: t.title,
      run: (app) => activate(app, t),
    }),
  );
}

/** What a click does: open or close the drawer for tools with a panel, else switch the tool on or off. */
function activate(app: ViewerApp, t: XrayTool): void {
  if (!view) return;
  if (t.host) {
    if (t.host.isOpen(app)) t.host.close(app);
    else t.host.open(app);
  } else if (t.panel) {
    if (view.openToolId === t.id) view.closeDrawer(true);
    else {
      if (view.hidden) setHidden(false);
      view.openDrawer(t);
    }
  } else if (t.toggle) {
    const on = t.isActive ? !t.isActive(app) : true;
    t.toggle(app, on);
  }
  reconcile();
}

function setHidden(h: boolean): void {
  view?.setHidden(h);
  saveHidden(h);
}

const api: ToolbarApi = {
  open(id) {
    const t = shown.find((x) => x.id === id) ?? (getTool(id) && visibleTools([getTool(id)!], bootConfig(), appRef ?? undefined).length > 0 ? getTool(id) : undefined);
    if (!t || !view || !appRef) return false;
    if (t.host) {
      t.host.open(appRef);
    } else if (t.panel) {
      if (view.hidden) setHidden(false);
      if (view.openToolId !== t.id) view.openDrawer(t);
    } else if (t.toggle) {
      t.toggle(appRef, true);
    }
    reconcile();
    return true;
  },
  close() {
    view?.closeDrawer(true);
  },
  toggle() {
    if (!view) return false;
    setHidden(!view.hidden);
    return !view.hidden;
  },
  tools() {
    return shown.map((t) => t.id);
  },
  rail() {
    return currentSplit().rail.map((t) => t.id);
  },
};

export const toolbarPlugin: AppPlugin = {
  name: 'toolbar',

  install(app: ViewerApp): void {
    appRef = app;
    const stage = app.canvas.parentElement;
    if (!stage) return;
    registerBuiltinTools();
    view = new ToolbarView(stage, app, {
      click: (t) => activate(app, t),
      closed: () => reconcile(),
      moreOpening: () => reconcile(),
    });
    syncShowAllClass();
    onShowAllToolsChange(() => {
      railSig = '';
      reconcile();
    });
    if (readHidden() && !bootConfig().tools) view.setHidden(true);
    onToolsChanged(rebuild);
    registerAction({
      id: 'toolbar.toggle',
      label: 'Show or hide the tool strip',
      group: 'Panels',
      keys: ['t'],
      description: 'Show or hide the action panel at the left edge of the canvas',
      run: () => void api.toggle(),
    });
    window.__xrayToolbar = api;
    rebuild();
  },

  onModel(app: ViewerApp): void {
    // available() can depend on the model; a first openTool from a packaged viewer runs from the boot plugin.
    rebuild();
    void app;
  },

  afterFrame(app: ViewerApp, now: number): void {
    // active states change from keys and the parameter panel: refresh a few times a second
    if (view && now - lastRefresh > 300) {
      lastRefresh = now;
      reconcile();
    }
    void app;
  },
};
