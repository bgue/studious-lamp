// Overhead export, the viewer side of the look: put the viewer in a display mode for the 3D pictures and give everything back. The mode is the
// top bar's own (a built-in preset), so the picture is what the bar's button would show; the elements the issues are anchored to are the
// selection, which is what Glow and Ghost put in front. Afterwards the settings, the hides and pins, the selection, the active preset mark and
// the camera are exactly as they were. Browser only (it drives the live viewer); tested by bench/smoke-overhead-look.mjs.

import type { ViewerApp } from '../app';
import type { ElementId } from '../types';
import { getCinematic } from '../plugins/cinematic';
import { applyPlan, currentViewParams } from '../views/capture';
import type { ViewsApp } from '../views/capture';
import { changedSections } from '../views/model';
import type { ParamsApp } from '../ui/params';
import { MODES } from '../ui/topBar';
import { isDark, modeOfLook } from './overheadLook';
import { liveSeeThrough } from './overheadSeeThrough';
import type { Look } from './overheadLook';
import type { LookSession } from './overheadShotsUi';

interface PresetsLike {
  apply(id: string): unknown;
  active?(): string | null;
  markActive?(id: string): boolean;
}

/** The display mode the viewer is in now (the top bar's active mode), or null. */
export function activeMode(): string | null {
  const t = (window as unknown as { __xrayTopBar?: { active(): string | null } }).__xrayTopBar;
  try { return t?.active() ?? null; } catch { return null; }
}

/** `elementsOf(guid)`: the element ids an issue is anchored to. */
export function beginViewerLook(app: ViewerApp, look: Look, elementsOf: (guid: string) => ElementId[]): LookSession | null {
  const presets = app.services.get('presets') as PresetsLike | undefined;
  const def = MODES.find((m) => m.id === modeOfLook(look));
  if (!presets || !def || !app.loaded) return null;
  const cin = getCinematic();
  const quiet = (fn: () => void): void => (cin ? cin.quietly(fn) : fn());
  const vapp = app as unknown as ViewsApp;
  const cam = app.renderer.camera;
  const ctl = app.renderer.controls;
  const saved = {
    params: currentViewParams(app as unknown as ParamsApp),
    selection: [...app.controller.selection],
    hides: [...app.settings.overrides.userHides],
    pins: [...app.settings.overrides.userPins],
    preset: presets.active?.() ?? null,
    pos: cam.position.clone(), quat: cam.quaternion.clone(), up: cam.up.clone(), fov: cam.fov, near: cam.near, far: cam.far,
    target: ctl.target.clone(), min: ctl.minDistance, max: ctl.maxDistance,
  };
  const seeCfg = look === 'seethrough' ? liveSeeThrough() : null; // before the preset: applying it overwrites the live values
  // an empty selection first: a preset that frames the selection then leaves the camera alone
  quiet(() => app.selectIds([]));
  try {
    presets.apply(def.presetId);
  } catch (e) {
    console.warn(`[overhead] look ${look} could not be applied: ${e instanceof Error ? e.message : String(e)}`);
    quiet(() => app.selectIds(saved.selection));
    return null;
  }
  // see-through: the mode's preset ghosts the outer walls; the export has its own target (the studio's, else the shell) and the studio's opacity and colour loss
  if (seeCfg) {
    try { window.__xraySeeThrough?.set({ enabled: true, target: seeCfg.target, opacity: seeCfg.opacity, desaturate: seeCfg.desaturate }); } catch { /* the plugin is not there: the preset's own values */ }
  }
  // the dark looks are drawn on a dark sky (the viewer's glow and radiograph keep the light one; a picture of dim outlines needs the dark)
  const dress = cin?.dressing;
  const sky = dress ? { skyTop: dress.settings.skyTop, skyBottom: dress.settings.skyBottom } : null;
  if (dress && isDark(look)) dress.setSettings({ skyTop: '#04070b', skyBottom: '#0d141c' });
  const count = app.loaded.model.elements.length;
  return {
    focus(guids) {
      const ids = new Set<ElementId>();
      for (const g of guids) for (const id of elementsOf(g)) ids.add(id);
      quiet(() => app.selectIds([...ids]));
      app.runSightlinesNow();
      app.controller.settle();
      app.renderer.markDirty();
    },
    end() {
      const params = changedSections(saved.params, currentViewParams(app as unknown as ParamsApp));
      quiet(() => void applyPlan(vapp, { params, selection: saved.selection.filter((id) => id < count), hides: saved.hides, pins: saved.pins, missing: [] }));
      if (dress && sky) dress.setSettings(sky);
      cin?.refreshFromConfig();
      cin?.cancelFlight();
      if (saved.preset) { try { presets.markActive?.(saved.preset); } catch { /* a presets plugin without the mark */ } }
      cam.position.copy(saved.pos);
      cam.quaternion.copy(saved.quat);
      cam.up.copy(saved.up);
      cam.fov = saved.fov;
      cam.near = saved.near;
      cam.far = saved.far;
      cam.updateProjectionMatrix();
      cam.updateMatrixWorld();
      ctl.target.copy(saved.target);
      ctl.minDistance = saved.min;
      ctl.maxDistance = saved.max;
      app.runSightlinesNow();
      app.controller.settle();
      app.renderer.markDirty();
    },
  };
}

/** The classes whose whole element goes when it rises above the cut (a roof slope or an upper floor is not shown as a sliver of itself). */
const WHOLE_ABOVE = /^ifc(roof|slab|covering|plate)/i;

/**
 * Cut the model at the height `y` (viewer frame, y up): everything above is off, for the picture that follows: a section plane for walls and the
 * like, and the roofs, slabs and coverings that reach above it hidden whole (the slope of a roof would otherwise leave a strip along the eaves).
 * Returns the function that puts the renderer's planes and the hides back as they were.
 */
export function cutBelow(app: ViewerApp, y: number): () => void {
  const r = app.renderer;
  const before = r.getClipPlanes();
  r.setClipPlanes([{ normal: [0, -1, 0], point: [0, y, 0] }], { cap: true });
  const ov = app.controller.settings.overrides;
  const added: number[] = [];
  const els = app.loaded?.model.elements ?? [];
  for (let id = 0; id < els.length; id++) {
    const e = els[id]!;
    if (e.bounds && WHOLE_ABOVE.test(e.ifcClass) && e.bounds[4]! > y && !ov.userHides.has(id)) { ov.userHides.add(id); added.push(id); }
  }
  if (added.length) app.controller.refreshOverrides();
  return () => {
    r.setClipPlanes(before, { cap: true });
    if (added.length) { for (const id of added) ov.userHides.delete(id); app.controller.refreshOverrides(); }
    r.markDirty();
  };
}
