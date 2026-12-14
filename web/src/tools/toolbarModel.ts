// Which tools the toolbar shows, and in what order. Pure (no DOM), so it is tested directly.

import type { ViewerApp } from '../app';
import type { XrayBoot, XrayTool } from './registry';

/**
 * The visible tools. Without `boot.tools`: every registered tool that is available, sorted by `order` then id (the
 * registry's order). With `boot.tools` (a packaged viewer): exactly those ids, in that order, skipping ids that are
 * not registered or not available here and repeated ids.
 */
export function visibleTools(all: readonly XrayTool[], boot: Pick<XrayBoot, 'tools'>, app?: ViewerApp): XrayTool[] {
  const ok = (t: XrayTool): boolean => {
    try {
      return !t.available || !app || t.available(app) !== false;
    } catch {
      return false;
    }
  };
  if (Array.isArray(boot.tools)) {
    const byId = new Map(all.map((t) => [t.id, t]));
    const seen = new Set<string>();
    const out: XrayTool[] = [];
    for (const id of boot.tools) {
      const t = byId.get(id);
      if (!t || seen.has(id) || !ok(t)) continue;
      seen.add(id);
      out.push(t);
    }
    return out;
  }
  return all.filter(ok);
}

/** Clamp a drawer width the user dragged to. */
export function clampDrawerWidth(w: number, viewport: number): number {
  const max = Math.max(280, Math.min(900, viewport - 80));
  return Math.round(Math.min(max, Math.max(280, w)));
}

// ---------------------------------------------------------------- the short main path (ui.showAllTools off)

/** The tools the strip always shows, in this order (the registry order decides within the strip). */
export const RAIL_MAIN: readonly string[] = ['open', 'section', 'measure', 'plan', 'penetrations', 'photo'];

export interface MoreGroup {
  label: string;
  ids: readonly string[];
}

/** The groups of the More list. A tool that no group names (another plugin's) goes to "Other". */
export const MORE_GROUPS: readonly MoreGroup[] = [
  { label: 'Look', ids: ['presets', 'xray', 'viewModes', 'imaging'] },
  { label: 'Check', ids: ['clearance', 'cleanup', 'classify'] },
  { label: 'Data', ids: ['pointcloud', 'largeModel', 'concrete'] },
  { label: 'Other', ids: ['xr'] },
];

export interface RailSplit {
  /** The buttons on the strip, in registry order. */
  rail: XrayTool[];
  /** The rows of the More list, grouped; empty groups are left out. Every tool that is not in RAIL_MAIN is listed, also when it is on the strip. */
  more: Array<{ label: string; tools: XrayTool[] }>;
  /** Ids that are on the strip although they are not in the main list (active, with state, or with the drawer open). */
  promoted: string[];
}

/**
 * Which tools the strip shows. With `showAll` (the setting `ui.showAllTools`, or a packaged viewer's own list) every tool is on the
 * strip and there is no More list. Otherwise the main list shows, plus any other tool that `lit` names (active or with state) or
 * whose drawer is open (`openId`), so a state is never invisible.
 */
export function splitRail(shown: readonly XrayTool[], opts: { showAll: boolean; openId?: string | null; lit?: ReadonlySet<string> }): RailSplit {
  if (opts.showAll) return { rail: [...shown], more: [], promoted: [] };
  const main = new Set(RAIL_MAIN);
  const lit = opts.lit ?? new Set<string>();
  const promoted: string[] = [];
  const rail = shown.filter((t) => {
    if (main.has(t.id)) return true;
    if (t.id === opts.openId || lit.has(t.id)) {
      promoted.push(t.id);
      return true;
    }
    return false;
  });
  const rest = shown.filter((t) => !main.has(t.id));
  const placed = new Set<string>();
  const more: RailSplit['more'] = [];
  for (const g of MORE_GROUPS) {
    const tools = g.ids.map((id) => rest.find((t) => t.id === id)).filter((t): t is XrayTool => !!t);
    tools.forEach((t) => placed.add(t.id));
    if (tools.length) more.push({ label: g.label, tools });
  }
  const other = rest.filter((t) => !placed.has(t.id));
  if (other.length) {
    const g = more.find((m) => m.label === 'Other');
    if (g) g.tools.push(...other);
    else more.push({ label: 'Other', tools: other });
  }
  return { rail, more, promoted };
}

/** Ids of the tools that are on (active, or with state worth showing) now. A throwing probe counts as off. */
export function litTools(shown: readonly XrayTool[], app: ViewerApp): Set<string> {
  const out = new Set<string>();
  for (const t of shown) {
    try {
      const on = t.railState ? t.railState(app) : !!t.isActive?.(app) || !!t.host?.isOpen(app);
      if (on) out.add(t.id);
    } catch {
      /* off */
    }
  }
  return out;
}

/** The actions whose key a More row shows, first with a binding wins. Tools that are not named here show no key. */
export const TOOL_KEY_ACTIONS: Readonly<Record<string, readonly string[]>> = {
  xray: ['xray.toggle'],
  viewModes: ['mode.behind', 'mode.peel'],
  imaging: ['imaging.cycle'],
  section: ['section.toggleBox'],
  plan: ['issues.plan'],
};
