// "Export what you see": the colour and the opacity of every element as the viewer shows them for the camera it has now (or, headless, the model's
// own colours), and what Blender needs to recompute the ghosting itself (the bucket, proximity weight, tier rank, floor and cap of every occluder).
// Pure data in, pure data out, except `captureLook`, which reads the live viewer.

import type { ViewerApp } from '../app';
import { FLAG_FOCUS, FLAG_HIDDEN, FLAG_SELECTED } from '../types';
import type { ElementId, SceneModel } from '../types';
import { OPAQUE_ALPHA } from '../render/ghostMath';
import type { Rgb } from './blenderScript';

/** f: focus, g: ghosted occluder (opacity below 1), n: normal, h: hidden. */
export type LookRole = 'f' | 'g' | 'n' | 'h';

export interface LookElement {
  gid: string;
  /** sRGB 0..1 as the viewer draws it (its own colour, a style or a tint, not the class mean). */
  color: Rgb;
  /** 0..1, the settled ghost opacity for the camera. */
  alpha: number;
  role: LookRole;
  /** The viewer's selection flag: the renderer mixes the lit colour of a selected element toward the highlight colour. */
  sel?: boolean;
}

/** What recomputing needs per context element: h host, n near, f far. */
export interface OccElement {
  gid: string;
  kind: 'h' | 'n' | 'f';
  /** Proximity weight (host 1, near 0..1); far elements use farWeight instead. */
  w: number;
  /** Tier rank (tiers mode), else 0. */
  rank: number;
  /** Lowest opacity allowed (pins, class floors); -1: hidden. */
  floor: number;
  /** Highest opacity (class alphaMax); 1 when uncapped. */
  cap: number;
}

export interface BlenderLookInput {
  /** `viewer`: read from the live renderer for the current camera. `model`: the model's own colours, no opacity yet. */
  source: 'viewer' | 'model';
  /** True when `alpha` and `role` g are the viewer's settled opacities; false: opacities are not known (every alpha is 1). */
  opacity: boolean;
  elements: LookElement[];
  /** The context of the live classification; null when there was none (the script classifies by IFC class). */
  occ: OccElement[] | null;
}

export const GHOST_BELOW = 0.995;

const q = (v: number, step: number): number => Math.round(v / step) * step;
export const quantAlpha = (a: number): number => Math.min(1, Math.max(0, Math.round(a * 100) / 100));
export const quantColor = (c: readonly number[]): Rgb => [q(c[0] ?? 0, 0.001), q(c[1] ?? 0, 0.001), q(c[2] ?? 0, 0.001)].map((x) => Math.round(x * 1000) / 1000) as Rgb;

/** The model's own colour of every element (no viewer): used by the command line, and as the colour fallback. */
export function modelLook(scene: Pick<SceneModel, 'elements'>, focusClasses: ReadonlySet<string>, hasFocus: boolean): BlenderLookInput {
  const elements: LookElement[] = scene.elements.filter((e) => !!e.globalId).map((e) => ({
    gid: e.globalId,
    color: quantColor(e.color),
    alpha: 1,
    role: hasFocus && focusClasses.has(e.ifcClass) ? 'f' : 'n',
  }));
  return { source: 'model', opacity: false, elements, occ: null };
}

interface ControllerPrivates {
  floors: ReadonlyMap<ElementId, number>;
  capOf(id: ElementId): number;
  tiered: { rank: ReadonlyMap<ElementId, number>; farRank: ReadonlyMap<ElementId, number> } | null;
}

/**
 * Reads the viewer: settles the sightlines for the camera as it is (the way the shots do), then takes each element's colour from the renderer state,
 * its opacity from the settled alpha, and its role from the flags. Leaves the viewer as it is (only the easing runs to its end).
 */
export function captureLook(app: ViewerApp, scene: Pick<SceneModel, 'elements'>): BlenderLookInput {
  const c = app.controller;
  try {
    app.runSightlinesNow();
    c.settle();
  } catch { /* the state as it is is still what the viewer shows */ }
  const st = app.renderer.state ?? c.state;
  const els = scene.elements;
  const elements: LookElement[] = [];
  for (let i = 0; i < els.length; i++) {
    const e = els[i]!;
    if (!e.globalId) continue;
    const f = st.flags[i] ?? 0;
    const a = st.alpha[i] ?? 1;
    const hidden = (f & FLAG_HIDDEN) !== 0 || a < 0;
    const focus = (f & FLAG_FOCUS) !== 0;
    const alpha = hidden || focus ? 1 : quantAlpha(a);
    const role: LookRole = hidden ? 'h' : focus ? 'f' : alpha < GHOST_BELOW ? 'g' : 'n';
    const col = st.color.length === els.length * 3 ? [st.color[i * 3]!, st.color[i * 3 + 1]!, st.color[i * 3 + 2]!] : e.color;
    elements.push({ gid: e.globalId, color: quantColor(col), alpha, role, ...((f & FLAG_SELECTED) !== 0 && !hidden ? { sel: true } : {}) });
  }
  let occ: OccElement[] | null = null;
  if (app.settings.xray && c.classification.focus.size > 0) {
    const p = c as unknown as ControllerPrivates;
    const cl = c.classification;
    const out: OccElement[] = [];
    const add = (id: ElementId, kind: 'h' | 'n' | 'f', rank: number): void => {
      const e = els[id];
      if (!e?.globalId) return;
      out.push({ gid: e.globalId, kind, w: Math.round((cl.proximityWeight.get(id) ?? 0) * 100) / 100, rank, floor: Math.round((p.floors.get(id) ?? 0) * 100) / 100, cap: Math.round(p.capOf(id) * 100) / 100 });
    };
    const rank = p.tiered?.rank;
    for (const id of cl.host) add(id, 'h', rank?.get(id) ?? 0);
    for (const id of cl.near) add(id, 'n', rank?.get(id) ?? 0);
    for (const id of cl.far) add(id, 'f', p.tiered?.farRank.get(id) ?? 0);
    out.sort((a, b) => (a.gid < b.gid ? -1 : a.gid > b.gid ? 1 : 0));
    occ = out;
  }
  return { source: 'viewer', opacity: true, elements, occ };
}

// ---------------------------------------------------------------- compact encoding

export interface LookGroup { c: number; a: number; r: LookRole; /** 1: selected (highlight colour mixed in); left out otherwise. */ s?: 1; ids: string[] }
export interface OccGroup { k: 'h' | 'n' | 'f'; w: number; rank: number; floor: number; cap: number; ids: string[] }

/** A palette of the distinct colours, and the elements grouped by (colour, opacity, role). */
export function encodeLook(look: BlenderLookInput): { palette: number[][]; groups: LookGroup[] } {
  const palette: number[][] = [];
  const index = new Map<string, number>();
  const groups = new Map<string, LookGroup>();
  for (const e of look.elements) {
    const col = e.color;
    const ck = col.join(',');
    let ci = index.get(ck);
    if (ci === undefined) {
      ci = palette.length;
      palette.push([...col]);
      index.set(ck, ci);
    }
    const key = `${ci}|${e.alpha}|${e.role}|${e.sel ? 1 : 0}`;
    let g = groups.get(key);
    if (!g) groups.set(key, (g = e.sel ? { c: ci, a: e.alpha, r: e.role, s: 1, ids: [] } : { c: ci, a: e.alpha, r: e.role, ids: [] }));
    g.ids.push(e.gid);
  }
  const out = [...groups.values()].sort((a, b) => a.c - b.c || b.a - a.a || (a.r < b.r ? -1 : a.r > b.r ? 1 : (a.s ?? 0) - (b.s ?? 0)));
  for (const g of out) g.ids.sort();
  return { palette, groups: out };
}

export function encodeOcc(occ: readonly OccElement[]): OccGroup[] {
  const groups = new Map<string, OccGroup>();
  for (const o of occ) {
    const key = `${o.kind}|${o.w}|${o.rank}|${o.floor}|${o.cap}`;
    let g = groups.get(key);
    if (!g) groups.set(key, (g = { k: o.kind, w: o.w, rank: o.rank, floor: o.floor, cap: o.cap, ids: [] }));
    g.ids.push(o.gid);
  }
  const out = [...groups.values()].sort((a, b) => (a.k < b.k ? -1 : a.k > b.k ? 1 : a.rank - b.rank || b.w - a.w || a.floor - b.floor || a.cap - b.cap));
  for (const g of out) g.ids.sort();
  return out;
}
