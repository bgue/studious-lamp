// A quiet hint when what you selected cannot be seen: an element chosen from the tree, the search or an issue whose box fills
// less than about 1% of the view (the real-model runs found the selection invisible at whole-building scale). The hint sits in
// the status bar next to the selection; it never moves the camera. It goes away when the selection changes, when the view
// frames it (the key `f`, `view.frame`) or after a while. A selection made by clicking in the view is not hinted: you saw it.
// Docs: docs-features/toolbar.md (Selection you cannot see).

import { Vector3 } from 'three';
import type { AppPlugin, ViewerApp } from '../app';
import { getAction } from '../input/actions';
import { formatChord, getKeymap } from '../input/keymap';
import { isSmallInView, smallHint, viewShare } from '../ui/selectionCoverage';

const RECHECK_MS = 300;
const HIDE_AFTER_MS = 15000;
/** A selection that follows a pointer release on the canvas within this many ms was picked in the view. */
const PICK_MS = 500;

let lastSig = '';
let lastPick = -1e9;
let shownAt = 0;
let showing = false;
let lastCheck = 0;
let pending = false;

/** The share of the view the selection's box covers (1 when the camera is inside the box: not small). */
export function selectionShare(app: ViewerApp): number | null {
  const els = app.loaded?.model.elements;
  const sel = app.selection;
  if (!els || !sel.length) return null;
  let x0 = Infinity, y0 = Infinity, z0 = Infinity, x1 = -Infinity, y1 = -Infinity, z1 = -Infinity;
  for (const id of sel) {
    const b = els[id]?.bounds;
    if (!b) continue;
    x0 = Math.min(x0, b[0]); y0 = Math.min(y0, b[1]); z0 = Math.min(z0, b[2]);
    x1 = Math.max(x1, b[3]); y1 = Math.max(y1, b[4]); z1 = Math.max(z1, b[5]);
  }
  if (!Number.isFinite(x0)) return null;
  const cam = app.renderer.camera;
  cam.updateMatrixWorld();
  const pts: Array<[number, number]> = [];
  let behind = 0;
  const v = new Vector3();
  for (const x of [x0, x1]) for (const y of [y0, y1]) for (const z of [z0, z1]) {
    v.set(x, y, z).applyMatrix4(cam.matrixWorldInverse);
    if (v.z >= 0) behind++; // camera space looks down -z
    v.set(x, y, z).project(cam);
    pts.push([v.x, v.y]);
  }
  if (behind === 8) return 0;
  if (behind > 0) return 1; // the box crosses the camera plane: it is close and large
  return viewShare(pts);
}

function frameKey(): string {
  const keys = getKeymap()?.bindingsOf('view.frame') ?? getAction('view.frame')?.keys ?? [];
  return keys.length ? formatChord(keys[0]!) : 'F';
}

function setHint(app: ViewerApp, on: boolean): void {
  if (on === showing) return;
  showing = on;
  shownAt = performance.now();
  app.status.setHint(on ? smallHint(frameKey()) : null);
}

function evaluate(app: ViewerApp): void {
  const share = selectionShare(app);
  setHint(app, share !== null && isSmallInView(share));
}

export const selectionHintPlugin: AppPlugin = {
  name: 'selectionHint',

  install(app) {
    // A pick in the view: the pointer is released on the canvas just before the selection changes.
    app.canvas.addEventListener('pointerup', () => { lastPick = performance.now(); }, true);
    // The frame key was pressed: the hint has done its job (a very small element stays small even when framed).
    document.addEventListener('keydown', (e) => {
      if (!showing || e.ctrlKey || e.metaKey || e.altKey) return;
      const t = e.target as HTMLElement | null;
      if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable)) return;
      const keys = getKeymap()?.bindingsOf('view.frame') ?? getAction('view.frame')?.keys ?? [];
      if (keys.some((k) => k.toLowerCase() === e.key.toLowerCase())) setHint(app, false);
    }, true);
  },

  onModel(app) {
    lastSig = '';
    pending = false;
    setHint(app, false);
  },

  onStatic(app) {
    const sel = app.selection;
    const sig = sel.length ? `${sel.length}:${sel.slice(0, 64).join(',')}` : '';
    if (sig === lastSig) return;
    lastSig = sig;
    setHint(app, false);
    if (!sig) {
      pending = false;
      return;
    }
    // From a click in the view: seen already. Otherwise look at the next frame, when the camera and the matrices are current.
    pending = performance.now() - lastPick > PICK_MS;
  },

  afterFrame(app, now) {
    if (pending) {
      pending = false;
      lastCheck = now;
      evaluate(app);
      return;
    }
    if (!showing || now - lastCheck < RECHECK_MS) return;
    lastCheck = now;
    if (now - shownAt > HIDE_AFTER_MS) {
      setHint(app, false);
      return;
    }
    const share = selectionShare(app);
    if (share === null || !isSmallInView(share)) setHint(app, false); // framed or zoomed in
  },
};
