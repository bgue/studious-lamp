// The setting `ui.showAllTools`: the studio opens with a short main path (a few rail tools, two right-sidebar tabs, a folded
// section strip, a quiet status bar). With it on, the whole layout of earlier versions comes back. Nothing else is hidden by this
// switch; every hidden thing stays reachable by key, action, search and the More lists.
//
// State lives in the browser storage like any other user setting (src/settings/stored.ts). `body.show-all-tools` mirrors it, so
// plain CSS can follow it (the status bar, the gizmo). Plugins that build DOM listen with onShowAllToolsChange.

import { readStored, writeStored } from '../settings/stored';

export const SHOW_ALL_TOOLS = 'ui.showAllTools';
export const SHOW_ALL_CLASS = 'show-all-tools';

const listeners = new Set<() => void>();
let override: boolean | null = null;

/** True when the person asked for every tool. A page can also force it (tests, packaged viewers). */
export function showAllTools(): boolean {
  if (override !== null) return override;
  return readStored(SHOW_ALL_TOOLS) === true;
}

/** Mirror the state on <body>. Safe to call again and before the body has content. */
export function syncShowAllClass(): void {
  if (typeof document === 'undefined') return;
  document.body?.classList.toggle(SHOW_ALL_CLASS, showAllTools());
}

export function setShowAllTools(v: boolean): void {
  if (showAllTools() === v && readStored(SHOW_ALL_TOOLS) === v) return;
  writeStored(SHOW_ALL_TOOLS, v);
  syncShowAllClass();
  for (const l of [...listeners]) l();
}

/** Runs `cb` after the setting changed. Returns the unsubscribe function. */
export function onShowAllToolsChange(cb: () => void): () => void {
  listeners.add(cb);
  return () => listeners.delete(cb);
}

/** Tests: force the state (null gives the stored one back). */
export function forceShowAllTools(v: boolean | null): void {
  override = v;
  syncShowAllClass();
}
