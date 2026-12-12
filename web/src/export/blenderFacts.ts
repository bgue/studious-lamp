// The facts the settings groups (blenderGroups.ts) match on: one record per element, from the look of the export (roles, opacity, selection), the
// model (class, storey, properties), the live viewer (selection, issues, the See-through mask) and the exterior analysis (model/exterior.ts).
// Only the facts a rule asks for are worked out (the exterior analysis and the issue list are not free).

import type { ViewerApp } from '../app';
import { exteriorOf } from '../model/exterior';
import { SEE_THROUGH_LIMITS, ghostedElements } from '../model/seeThrough';
import type { SeeThroughConfig } from '../model/seeThrough';
import { issueAnchoredIds } from '../plugins/issueAnchors';
import type { SceneModel } from '../types';
import { GROUP_FACTS } from './blenderGroups';
import type { ElementFacts, GroupFact, MatchContext } from './blenderGroups';
import { GHOST_BELOW, quantAlpha, quantColor } from './blenderLook';
import type { BlenderLookInput } from './blenderLook';

const clamp = (v: number, lo: number, hi: number): number => Math.min(hi, Math.max(lo, v));

/** The ids See-through ghosts for a target, nothing selected (a preset or a run with no viewer). */
export function seeThroughMask(scene: Pick<SceneModel, 'elements' | 'relations'>, cfg: SeeThroughConfig, protect: ReadonlySet<number> = new Set()): Uint8Array {
  return ghostedElements(scene.elements.length, exteriorOf(scene), cfg, protect);
}

/**
 * Puts the See-through look into a look that does not carry the viewer's own (a preset, or no viewer): the ghosted elements get the mode's opacity,
 * lose colour toward the cool grey the ghost shader uses (the same numbers as controller.applyStyles), and become ghosted occluders.
 * Returns how many elements it ghosted. Selected, focus and hidden elements stay as they are.
 */
export function applySeeThroughToLook(look: BlenderLookInput, scene: Pick<SceneModel, 'elements' | 'relations'>, cfg: SeeThroughConfig): number {
  const mask = seeThroughMask(scene, cfg);
  const byGid = new Map(scene.elements.map((e) => [e.globalId, e.id]));
  const op = clamp(cfg.opacity, ...SEE_THROUGH_LIMITS.opacity);
  const k = clamp(cfg.desaturate, ...SEE_THROUGH_LIMITS.desaturate);
  let n = 0;
  for (const e of look.elements) {
    const id = byGid.get(e.gid);
    if (id === undefined || !mask[id] || e.role === 'h' || e.role === 'f' || e.sel) continue;
    const a = quantAlpha(Math.min(e.alpha, op));
    e.alpha = a;
    if (a < GHOST_BELOW) e.role = 'g';
    if (k > 0) {
      const [r, g, b] = e.color;
      const lum = r * 0.299 + g * 0.587 + b * 0.114;
      e.color = quantColor([r + (lum * 0.92 - r) * k, g + (lum * 0.97 + 0.01 - g) * k, b + (lum * 1.06 + 0.03 - b) * k]);
    }
    n++;
  }
  return n;
}

export interface FactsInput {
  scene: Pick<SceneModel, 'elements' | 'storeys' | 'relations'>;
  look: BlenderLookInput | null;
  /** Context (host and near) GlobalIds, when the viewer knows them; else the context classes decide. */
  contextIds: readonly string[] | null;
  focusIds: readonly string[] | null;
  hiddenIds: readonly string[];
  tintedIds: readonly string[];
  /** The ids See-through ghosts (viewer ids), or null when the mode is off. */
  seeThroughIds: readonly number[] | null;
  /** Elements named by an issue. */
  issueIds: ReadonlySet<string>;
  /** Which facts to work out. */
  needs: ReadonlySet<GroupFact>;
  focusClasses: ReadonlySet<string>;
  ctxClasses: ReadonlySet<string>;
}

export function collectFacts(inp: FactsInput): ElementFacts[] {
  const { scene, look, needs } = inp;
  const role = new Map<string, { r: string; sel: boolean }>();
  if (look) for (const e of look.elements) role.set(e.gid, { r: e.role, sel: !!e.sel });
  const focus = new Set(inp.focusIds ?? []);
  const ctx = new Set(inp.contextIds ?? []);
  const hidden = new Set(inp.hiddenIds);
  const tinted = new Set(inp.tintedIds);
  const live = inp.focusIds !== null;
  const hasFocusClass = scene.elements.some((e) => inp.focusClasses.has(e.ifcClass));
  const ext = needs.has('exterior') ? exteriorOf(scene) : null;
  const see = new Set(inp.seeThroughIds ?? []);
  const out: ElementFacts[] = [];
  for (const e of scene.elements) {
    if (!e.globalId) continue;
    const rr = role.get(e.globalId);
    const r = rr?.r ?? (live ? (focus.has(e.globalId) ? 'f' : 'n') : hasFocusClass && inp.focusClasses.has(e.ifcClass) ? 'f' : 'n');
    const isHidden = r === 'h' || hidden.has(e.globalId);
    const flags = {} as Record<GroupFact, boolean>;
    for (const f of GROUP_FACTS) flags[f] = false;
    flags.focus = r === 'f' || (!rr && focus.has(e.globalId));
    flags.occluded = r === 'g';
    flags.context = live ? ctx.has(e.globalId) : hasFocusClass && inp.ctxClasses.has(e.ifcClass) && !flags.focus;
    flags.hidden = isHidden;
    flags.normal = r === 'n' && !isHidden;
    flags.selected = !!rr?.sel;
    flags.tinted = tinted.has(e.globalId);
    flags.exterior = ext?.info[e.id]?.exterior === true;
    flags.seeThrough = see.has(e.id);
    flags.issueAnchored = inp.issueIds.has(e.globalId);
    const storey = e.storey !== null && e.storey !== undefined ? (scene.storeys.find((s) => s.id === e.storey)?.name ?? '') : '';
    out.push({ gid: e.globalId, ifcClass: e.ifcClass, storey, ...(e.name ? { name: e.name } : {}), ...(e.props ? { props: e.props } : {}), flags });
  }
  return out;
}

export { issueAnchoredIds };

/** What the viewer knows for the matcher: the saved sets (name to GlobalIds) and the selection. Null without a viewer. */
export function liveMatchContext(app: ViewerApp | null | undefined): MatchContext {
  if (!app?.loaded) return { sets: null, selection: null };
  const sets = new Map<string, readonly string[]>();
  try {
    const api = app.services.get('sets');
    if (api) for (const s of api.list()) sets.set(s.name, api.members(s.name) ?? []);
  } catch { /* no sets */ }
  const els = app.controller.model.elements;
  const selection = [...app.controller.selection].map((id) => els[id]?.globalId).filter((g): g is string => !!g);
  return { sets, selection };
}
