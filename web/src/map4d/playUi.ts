// What the 4D tab does to the rest of the screen while a film plays or records: it folds the view cube and the section strip (the gizmo)
// into their small button so that the film has the viewport, and gives them back as they were when the film stops. A setting in the
// Style section turns this off (kept in this browser). The gizmo is a page control, never part of the recorded frames: a recording
// is made from the 3D canvas and the HUD layer only.

const KEY = 'xray.4d.minimiseGizmo';

export function minimiseGizmoSetting(): boolean {
  try {
    return window.localStorage.getItem(KEY) !== 'off';
  } catch {
    return true;
  }
}

export function setMinimiseGizmoSetting(on: boolean): void {
  try {
    window.localStorage.setItem(KEY, on ? 'on' : 'off');
  } catch {
    /* private window: kept for this page only */
  }
  memory = on;
  resyncGizmo();
}

let memory: boolean | null = null;
const wanted = (): boolean => memory ?? minimiseGizmoSetting();

const reasons = new Set<string>();

/** Fold the gizmo while a film plays or records (`busy`, for one `reason`) when the setting allows; give it back when no reason is left. Safe to call often. */
export function syncGizmoToFilm(reason: 'play' | 'record', busy: boolean): void {
  if (busy) reasons.add(reason);
  else reasons.delete(reason);
  try {
    window.__xrayGizmo?.holdMinimised?.(reasons.size > 0 && wanted());
  } catch {
    /* no gizmo in this build */
  }
}

/** Fold or give back again after the setting changed (the box in the Style section). */
export function resyncGizmo(): void {
  try {
    window.__xrayGizmo?.holdMinimised?.(reasons.size > 0 && wanted());
  } catch {
    /* no gizmo in this build */
  }
}
