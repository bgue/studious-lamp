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
  // an empty selection first: a preset that frames the selection then leaves the camera alone
  quiet(() => app.selectIds([]));
  try {
    presets.apply(def.presetId);
  } catch (e) {
    console.warn(`[overhead] look ${look} could not be applied: ${e instanceof Error ? e.message : String(e)}`);
    quiet(() => app.selectIds(saved.selection));
    return null;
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
