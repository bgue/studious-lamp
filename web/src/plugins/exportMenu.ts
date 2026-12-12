// The Export menu: one place for every export of the viewer. The "Export" button at the right end of the top bar (and the action `export.open`,
// key Shift+E, and the command palette) open a panel that lists the exports by group (Model, Look, Pictures & film, Issues, Data), each with one
// line of what you get. A disabled row says why. A row runs the operator, action or plugin api that already makes that export; this file holds
// no export logic. The list and its state are in export/exportMenu.ts (pure).
//
//   window.__xrayExportMenu = { open(anchor?), close(), toggle(anchor?), isOpen(), entries(), run(id) }
//   action export.open "Export..." (Shift+E)

import type { AppPlugin, ViewerApp } from '../app';
import { EXPORT_ACTION, exportEntries, exportSections } from '../export/exportMenu';
import type { ExportEntry, ExportMenuState } from '../export/exportMenu';
import { getAction, registerAction, runAction } from '../input/actions';
import { installOpHooks, runOp } from '../ops/actionBridge';
import { opRegistry } from '../ops/default';
import { viewerContext } from '../ops/viewerContext';
import { el } from '../ui/dom';

export interface ExportMenuApi {
  open(anchor?: HTMLElement | null): void;
  close(): void;
  toggle(anchor?: HTMLElement | null): void;
  isOpen(): boolean;
  /** The rows now, with their state. */
  entries(): ExportEntry[];
  /** Run a row by id (what a click does). False when the row is disabled or unknown. */
  run(id: string): Promise<boolean>;
}

declare global {
  interface Window {
    __xrayExportMenu?: ExportMenuApi;
  }
}

const STYLE_ID = 'xray-export-menu-style';
const CSS = `
.xe-menu{position:fixed;z-index:1000;width:min(440px,calc(100vw - 16px));max-height:calc(100vh - 56px);overflow:auto;box-sizing:border-box;padding:4px 4px 6px;
  background:#1a202b;color:var(--sb-fg,#dfe6ee);border:1px solid #344055;border-radius:6px;box-shadow:0 10px 30px rgba(0,0,0,.5);
  font:12px/1.35 system-ui,-apple-system,'Segoe UI',sans-serif}
.xe-menu *{box-sizing:border-box}
.xe-head{display:flex;justify-content:space-between;align-items:baseline;gap:8px;padding:5px 8px 6px;border-bottom:1px solid #2a3344;margin-bottom:2px}
.xe-head b{font-size:13px;font-weight:600}
.xe-head span{color:var(--sb-dim,#8d99a8);font-size:11px}
.xe-sec{padding:8px 8px 2px;color:var(--sb-dim,#8d99a8);font-size:10.5px;letter-spacing:.06em;text-transform:uppercase}
.xe-row{display:block;width:100%;text-align:left;background:transparent;border:0;border-radius:4px;padding:5px 8px;color:inherit;font:inherit;cursor:pointer}
.xe-row:hover,.xe-row:focus-visible{background:#243049;outline:none}
.xe-row .xe-label{display:block;font-weight:600}
.xe-row .xe-desc{display:block;color:#aab6c6}
.xe-row .xe-why{display:block;color:#e0b36a;margin-top:1px}
.xe-row[aria-disabled=true]{cursor:default}
.xe-row[aria-disabled=true] .xe-label,.xe-row[aria-disabled=true] .xe-desc{opacity:.5}
.xe-row[aria-disabled=true]:hover{background:transparent}
@media (hover:none){.xe-row{padding:9px 10px}}
`;

function ensureStyle(): void {
  if (document.getElementById(STYLE_ID)) return;
  const st = document.createElement('style');
  st.id = STYLE_ID;
  st.textContent = CSS;
  document.head.appendChild(st);
}

let appRef: ViewerApp | null = null;
let menu: HTMLElement | null = null;
let opener: HTMLElement | null = null;
let teardown: (() => void) | null = null;

function stateOf(app: ViewerApp): ExportMenuState {
  installOpHooks();
  const ctx = viewerContext(app, 'ui');
  const act = (id: string): boolean => { const a = getAction(id); return !!a && (!a.enabled || a.enabled(app)); };
  return {
    hasModel: !!app.loaded,
    hasIfc: (window.__xrayIfcSave?.sources().length ?? 0) > 0,
    hasGeometry: !!app.geometry,
    hasUsdz: !!window.__xrayXr?.usdz,
    refusal: (op) => opRegistry.poll(op, ctx),
    actionReady: act,
  };
}

function entries(): ExportEntry[] {
  return appRef ? exportEntries(stateOf(appRef)) : [];
}

async function runEntry(app: ViewerApp, e: ExportEntry): Promise<void> {
  const r = e.run;
  if (r.kind === 'op') { await runOp(app, r.op, r.params ?? {}, 'ui', { ask: true }); return; }
  if (r.kind === 'action') { runAction(app, r.action); return; }
  switch (r.api) {
    case 'usdz': await window.__xrayXr?.usdz.open(); break;
    case 'paramsJson': window.__xrayParams?.exportJson(); break;
    case 'paramsShare': window.__xrayParams?.copyShare(); break;
    case 'paramsPython': window.__xrayParams?.exportPython(); break;
    case 'ledger': (await import('../ledger/ui')).showExportDialog(); break;
  }
}

function close(restore = true): void {
  if (!menu) return;
  const o = opener;
  teardown?.();
  menu.remove();
  menu = null;
  teardown = null;
  o?.setAttribute('aria-expanded', 'false');
  if (restore) o?.focus();
}

function open(anchor?: HTMLElement | null): void {
  const app = appRef;
  if (!app) return;
  close(false);
  ensureStyle();
  const bar = document.getElementById('xray-topbar');
  const a = anchor ?? (bar && !bar.hidden ? (bar.querySelector('.tb-export') as HTMLElement | null) : null);
  opener = a;
  const box = el('div', 'xe-menu', { role: 'menu', 'aria-label': 'Export', 'data-xray-menu': 'export', tabindex: '-1' });
  const head = el('div', 'xe-head');
  head.append(el('b', undefined, undefined, 'Export'), el('span', undefined, undefined, `${EXPORT_ACTION.keyLabel} opens this menu`));
  box.appendChild(head);
  const rows: HTMLButtonElement[] = [];
  const list = entries();
  for (const sec of exportSections(list)) {
    box.appendChild(el('div', 'xe-sec', { role: 'presentation', 'data-group': sec.group }, sec.group));
    for (const e of sec.entries) {
      const b = el('button', 'xe-row', { type: 'button', role: 'menuitem', 'data-export': e.id, tabindex: '-1' }) as HTMLButtonElement;
      if (!e.enabled) b.setAttribute('aria-disabled', 'true');
      b.append(el('span', 'xe-label', undefined, e.label), el('span', 'xe-desc', undefined, e.description));
      if (!e.enabled && e.reason) b.append(el('span', 'xe-why', { 'data-role': 'reason' }, e.reason));
      b.addEventListener('click', () => {
        if (!e.enabled) return;
        close(false);
        void runEntry(app, e);
      });
      rows.push(b);
      box.appendChild(b);
    }
  }
  document.body.appendChild(box);
  menu = box;
  a?.setAttribute('aria-expanded', 'true');
  // below the opener, right edges aligned; else at the top right of the window
  const vw = document.documentElement.clientWidth || window.innerWidth;
  const w = box.offsetWidth;
  const r = a?.getBoundingClientRect();
  const x = r ? Math.min(vw - w - 8, Math.max(8, r.right - w)) : Math.max(8, vw - w - 12);
  box.style.left = `${Math.round(x)}px`;
  box.style.top = `${Math.round(r ? r.bottom + 3 : 40)}px`;
  const focusAt = (i: number): void => rows[(i + rows.length) % rows.length]?.focus();
  const onKey = (ev: KeyboardEvent): void => {
    const i = rows.indexOf(document.activeElement as HTMLButtonElement);
    let handled = true;
    if (ev.key === 'ArrowDown') focusAt(i + 1);
    else if (ev.key === 'ArrowUp') focusAt(i < 0 ? -1 : i - 1);
    else if (ev.key === 'Home') focusAt(0);
    else if (ev.key === 'End') focusAt(-1);
    else if (ev.key === 'Escape' || ev.key === 'Tab' || (ev.shiftKey && ev.key.toLowerCase() === 'e' && !ev.ctrlKey && !ev.metaKey && !ev.altKey)) close(true);
    else handled = false;
    if (handled) ev.preventDefault();
    ev.stopPropagation(); // arrows would orbit the view, Escape would clear the selection
  };
  const onDown = (ev: Event): void => {
    const t = ev.target as Node;
    if (!box.contains(t) && !(a && a.contains(t))) close(false);
  };
  const onResize = (): void => close(false);
  box.addEventListener('keydown', onKey);
  document.addEventListener('pointerdown', onDown, true);
  window.addEventListener('resize', onResize);
  teardown = () => { document.removeEventListener('pointerdown', onDown, true); window.removeEventListener('resize', onResize); };
  const first = list.findIndex((e) => e.enabled);
  rows[Math.max(0, first)]?.focus();
}

const api: ExportMenuApi = {
  open,
  close: () => close(false),
  toggle: (anchor) => { if (menu) close(true); else open(anchor); },
  isOpen: () => !!menu,
  entries,
  async run(id) {
    const app = appRef;
    const e = entries().find((x) => x.id === id);
    if (!app || !e || !e.enabled) return false;
    close(false);
    await runEntry(app, e);
    return true;
  },
};

export const exportMenuPlugin: AppPlugin = {
  name: 'exportMenu',
  install(app: ViewerApp): void {
    appRef = app;
    window.__xrayExportMenu = api;
    registerAction({
      id: EXPORT_ACTION.id, label: EXPORT_ACTION.label, group: 'File', keys: [EXPORT_ACTION.key],
      description: 'Open the Export menu: every export of the viewer in one list (the model, the look, pictures and film, issues, data)',
      run: () => api.toggle(),
    });
  },
};
