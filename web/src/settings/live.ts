// Settings whose state has no store of its own, or whose plugin caches the state: the backends go through the plugin's own setter.
// Each accessor reads `window.__xray*` (the plugin's service, set at install) or a module that owns a shared object; without the
// plugin the read answers undefined (the default) and the write says why it could not.

import { navSettings, saveNavSettings, setNavStyle } from '../input/navigation';
import type { NavSettings } from '../input/navigation';
import { runAction } from '../input/actions';
import { ganttState, setGanttState } from '../map4d/ganttState';
import { minimiseGizmoSetting, setMinimiseGizmoSetting } from '../map4d/playUi';
import { isLengthUnit } from '../cleanup/units';
import type { Backend } from './types';

type W = Window & Record<string, any>;
const win = (): W | null => (typeof window === 'undefined' ? null : (window as unknown as W));
const local = (): Storage | null => { try { return typeof localStorage === 'undefined' ? null : localStorage; } catch { return null; } };

const live = (get: Extract<Backend, { kind: 'live' }>['get'], set: Extract<Backend, { kind: 'live' }>['set']): Backend => ({ kind: 'live', get, set });
const missing = (what: string): string => `${what} is not available.`;

/** `keys.navigation.*`: one field of the shared navigation settings, saved as the keyboard plugin saves them. */
export const navField = (k: keyof NavSettings): Backend => live(
  () => navSettings[k],
  (_a, v) => {
    if (k === 'style') setNavStyle(v as NavSettings['style']);
    else (navSettings as unknown as Record<string, unknown>)[k] = v;
    saveNavSettings(local());
  },
);

export const POINTER_MODE: Backend = live(
  () => win()?.__xrayPointer?.mode,
  (_a, v) => { const p = win()?.__xrayPointer; if (!p) return missing('The pointer mode'); p.setMode(v as never); },
);

/** A panel toggle that only has a flip action: read the state, run the action when it differs. */
const flip = (what: string, actionId: string, read: () => boolean | undefined): Backend => live(
  () => read(),
  (app, v) => {
    const now = read();
    if (now === undefined || !app) return missing(what);
    if (now !== v && !runAction(app, actionId)) return missing(what);
  },
);

export const LEFT_SIDEBAR_COLLAPSED = flip('The left sidebar', 'panel.left', () => (typeof document === 'undefined' ? undefined : document.body.classList.contains('sb-collapsed')));

export const DOCK_COLLAPSED: Backend = live(
  () => win()?.__xrayRightSidebar?.state().collapsed,
  (_a, v) => { const d = win()?.__xrayRightSidebar; if (!d) return missing('The right sidebar'); const st = d.state(); if (st.collapsed !== v) d.toggle(); },
);
export const DOCK_TAB: Backend = live(
  () => win()?.__xrayRightSidebar?.state().tab,
  (_a, v) => { const d = win()?.__xrayRightSidebar; if (!d) return missing('The right sidebar'); if (!d.open(String(v))) return `There is no tab "${String(v)}". The tabs are ${d.tabs().join(', ')}.`; },
);

export const TOOLBAR_HIDDEN: Backend = live(
  () => { try { const v = JSON.parse(local()?.getItem('xray.toolbar') ?? 'null') as { hidden?: unknown } | null; return v?.hidden === true; } catch { return false; } },
  (_a, v) => {
    const t = win()?.__xrayToolbar;
    if (!t) return missing('The tool strip');
    let hidden = false;
    try { hidden = (JSON.parse(local()?.getItem('xray.toolbar') ?? 'null') as { hidden?: unknown } | null)?.hidden === true; } catch { /* default */ }
    if (hidden !== v) t.toggle();
  },
);

export const MINIMISE_GIZMO: Backend = live(() => minimiseGizmoSetting(), (_a, v) => { setMinimiseGizmoSetting(v === true); });

export const ganttField = (k: 'shown' | 'collapsed' | 'height'): Backend => live(() => ganttState()[k] ?? undefined, (_a, v) => { setGanttState({ [k]: v } as never); });

export const CLEANUP_UNIT: Backend = live(
  () => win()?.__xrayCleanup?.lengthUnit,
  (_a, v) => { const c = win()?.__xrayCleanup; if (!c) return missing('The cleanup tool'); if (!isLengthUnit(v)) return 'Not a length unit.'; c.lengthUnit = v; },
);

const mapSettings = (): Record<string, unknown> | undefined => win()?.__xrayMap?.controller?.settings as unknown as Record<string, unknown> | undefined;
export const mapField = (k: string): Backend => live(
  () => mapSettings()?.[k],
  (_a, v) => { const m = win()?.__xrayMap; if (!m) return missing('The map'); m.patch({ [k]: v }); },
);
export const MAP_ENABLED: Backend = live(() => mapSettings()?.['enabled'], () => 'The map is switched on in the Map panel, where its privacy notice is answered. It is always off at the start.');

/** The cinematic post-processing switches (`set post.ao`): they are not in the params document. */
export const postField = (k: string): Backend => live(
  () => win()?.__cinematic?.post?.settings?.[k],
  (_a, v) => { const c = win()?.__cinematic; if (!c?.post) return missing('The cinematic effects'); c.post.settings[k] = v; c.post.sync(); },
);

/** A facet switch of the classifier (Trade, Placement, ...), kept by the classify service in this browser. */
export const facetSwitch = (id: string): Backend => live(
  () => win()?.__xrayClassify?.facets?.enabled()?.[id],
  (_a, v) => { const c = win()?.__xrayClassify; if (!c?.facets) return missing('The classifier'); c.facets.setEnabled(id as never, v === true); },
);
export const CONCRETE_SWITCH: Backend = live(
  () => win()?.__xrayClassify?.concrete?.enabled(),
  (_a, v) => { const c = win()?.__xrayClassify; if (!c?.concrete) return missing('The classifier'); c.concrete.setEnabled(v === true); },
);
