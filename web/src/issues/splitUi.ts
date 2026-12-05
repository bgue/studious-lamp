// Overhead + 3D split screen, the viewer part. The overhead plan (overheadUi.ts) docks beside the live 3D view (left and right on a desktop,
// top and bottom on a phone or a narrow window) with a draggable divider; the ratio is kept per browser. The two panes show the same pins
// and answer to one selection (the Issues list, the plan, the 3D pins): the selected pin has a ring and a pulse in both, the 3D view frames
// it, the plan centres it, hovering a pin in one pane marks it in the other. The 3D camera shows on the plan as a glyph with its view cone;
// a click on the plan with a modifier (or "Look from here") puts the camera there at eye height, looking at the selected pin.
// The state and maths without DOM are in splitMath.ts. Docs: docs-features/issues.md (Split screen).

import type { OverheadHost, OverheadView } from './overheadUi';
import { DIVIDER, STACK_BELOW, cameraGlyph, clampRatio, loadRatio, orientationFor, planToViewer, ratioFromPointer, saveRatio, splitRects, viewerToPlan } from './splitMath';
import type { RatioStore, SplitOrientation, SplitRects, Vec3 } from './splitMath';

export interface SplitHost {
  stage: HTMLElement;
  canvas: HTMLCanvasElement;
  /** The height of the status bar along the bottom of the stage (the panes stop above it). */
  barHeight: number;
  /** Open the overhead view (loads it on first use) and return it. */
  overhead(): Promise<OverheadView>;
  /** Tell the renderer its canvas changed size. */
  resized(): void;
  /** The camera, viewer frame. */
  camera(): { pos: Vec3; dir: Vec3; up: Vec3; fov: number; aspect: number };
  shift(): readonly number[];
  selected(): string | null;
  /** Select an issue (the Issues list and the pins follow). */
  select(guid: string): void;
  /** Frame an issue in 3D: its viewpoint, else the anchored element, else the pin point. */
  frame(guid: string): void;
  /** Call back when the selection or the issues changed. */
  onChange(cb: () => void): () => void;
  /** The pin under the pointer in the 3D view. */
  hovered3d(): string | null;
  /** The pin point of an issue, viewer frame, or null. */
  pinAt(guid: string): Vec3 | null;
  /** The floor level under an issue (viewer Y), a guess when unknown. */
  floorY(guid: string): number;
  moveCamera(position: Vec3, target: Vec3): void;
  /** The pins and the rings of the 3D view follow the split. */
  marks(on: boolean): void;
  /** Redraw the rings. */
  marksChanged(): void;
  /** Keep the Issues pins on while the split is up (the drawer count of the BCF controller). */
  holdPins(on: boolean): void;
  storage: RatioStore | null;
  say(text: string): void;
}

export interface SplitState { on: boolean; ratio: number; orientation: SplitOrientation }

export interface SplitController {
  set(on: boolean, ratio?: number): Promise<SplitState>;
  readonly state: SplitState;
  readonly rects: SplitRects | null;
  /** Put the divider at a ratio (0.2 to 0.8). */
  setRatio(r: number, save?: boolean): void;
  /** The camera glyph as the plan draws it now, or null. */
  readonly glyph: { x: number; y: number; headingDeg: number } | null;
  /** What the overhead view's host needs (OverheadHost.link). */
  readonly link: NonNullable<OverheadHost['link']>;
  /** The pin the plan's pointer is on, or null. */
  hoverFromPlan(): string | null;
}

const EYE = 1.6;

const CSS = `
#stage.xo-split canvas{right:auto!important;bottom:auto!important}
#stage.xo-split #xray-gizmo{right:var(--xo-gz-r,10px)!important;bottom:var(--xo-gz-b,30px)!important}
#stage.xo-split #fi-legend{bottom:var(--xo-lg-b,30px)!important}
.xo-divider{position:absolute;z-index:31;background:#2d3748;touch-action:none;display:flex;align-items:center;justify-content:center}
.xo-divider::after{content:'';background:#7b8798;border-radius:2px}
.xo-divider.side{cursor:col-resize}.xo-divider.side::after{width:3px;height:36px}
.xo-divider.stack{cursor:row-resize}.xo-divider.stack::after{height:3px;width:36px}
.xo-divider:hover,.xo-divider:focus-visible,.xo-divider.drag{background:#3a7bd5;outline:none}
`;

export function createSplit(host: SplitHost): SplitController {
  if (!document.getElementById('xo-split-style')) {
    const s = document.createElement('style');
    s.id = 'xo-split-style';
    s.textContent = CSS;
    document.head.appendChild(s);
  }
  const st: SplitState = { on: false, ratio: loadRatio(host.storage), orientation: 'side' };
  let rects: SplitRects | null = null;
  let view: OverheadView | null = null;
  let divider: HTMLElement | null = null;
  let raf = 0;
  let offChange: (() => void) | null = null;
  let ro: ResizeObserver | null = null;
  let lastSel: string | null = null;
  let lastHover: string | null = null;
  let lastCam = '';
  let glyph: SplitController['glyph'] = null;
  let escape: ((e: KeyboardEvent) => void) | null = null;
  const stage = host.stage;

  const size = (): { w: number; h: number } => ({ w: Math.max(1, stage.clientWidth), h: Math.max(1, stage.clientHeight - host.barHeight) });

  function layout(): void {
    if (!st.on || !view) return;
    const { w, h } = size();
    st.orientation = orientationFor(w);
    rects = splitRects(w, h, st.ratio, st.orientation);
    const t = rects.three;
    const c = host.canvas;
    c.style.width = `${t.w}px`;
    c.style.height = `${t.h}px`;
    if (divider) {
      const d = rects.divider;
      divider.className = `xo-divider ${st.orientation}`;
      divider.style.cssText = `left:${d.x}px;top:${d.y}px;width:${d.w}px;height:${d.h}px`;
      divider.setAttribute('aria-orientation', st.orientation === 'side' ? 'vertical' : 'horizontal');
      divider.setAttribute('aria-valuenow', String(Math.round(st.ratio * 100)));
    }
    // the view cube and the legend stay in the 3D pane
    if (st.orientation === 'side') {
      stage.style.setProperty('--xo-gz-r', `${rects.plan.w + DIVIDER + 10}px`);
      stage.style.setProperty('--xo-gz-b', '30px');
      stage.style.setProperty('--xo-lg-b', `${host.barHeight + 8}px`);
    } else {
      stage.style.setProperty('--xo-gz-r', '10px');
      stage.style.setProperty('--xo-gz-b', `${rects.plan.h + DIVIDER + 30}px`);
      stage.style.setProperty('--xo-lg-b', `${rects.plan.h + DIVIDER + host.barHeight + 8}px`);
    }
    view.dock(rects.plan);
    host.resized();
    lastCam = '';
  }

  function unlayout(): void {
    host.canvas.style.width = '';
    host.canvas.style.height = '';
    for (const k of ['--xo-gz-r', '--xo-gz-b', '--xo-lg-b']) stage.style.removeProperty(k);
    stage.classList.remove('xo-split');
    host.resized();
  }

  function glyphNow(): void {
    if (!view?.isOpen) return;
    const c = host.camera();
    const key = `${c.pos.map((v) => v.toFixed(2)).join()}|${c.dir.map((v) => v.toFixed(3)).join()}|${c.fov}|${c.aspect.toFixed(3)}`;
    if (key === lastCam) return;
    lastCam = key;
    const d = view.data();
    const side = d ? Math.max(d.bounds[2] - d.bounds[0], d.bounds[3] - d.bounds[1]) : 40;
    const g = cameraGlyph(c.pos, c.dir, c.up, c.fov, c.aspect, host.shift(), side * 0.08);
    glyph = { x: g.x, y: g.y, headingDeg: g.headingDeg };
    view.setCamera(g);
  }

  /** Per frame: the camera glyph, the pin hovered in 3D, the selection changes the Issues list made. */
  function tick(): void {
    raf = requestAnimationFrame(tick);
    if (!st.on || !view) return;
    glyphNow();
    const h = host.hovered3d();
    if (h !== lastHover) { lastHover = h; view.setHover(h); host.marksChanged(); }
    const s = host.selected();
    if (s !== lastSel) { lastSel = s; view.setSelected(s, true); host.marksChanged(); }
  }

  const link = {
    active: () => st.on,
    toggle: (on: boolean) => { void api.set(on); },
    pinPicked(guid: string | null): void {
      if (!guid) return;
      lastSel = guid;
      host.select(guid);
      host.frame(guid);
      host.marksChanged();
    },
    pinHover(guid: string | null): void {
      hoverPlan = guid;
      host.marksChanged();
    },
    selected: () => host.selected(),
    lookFrom(x: number, y: number): void {
      const sel = host.selected();
      const pin = sel ? host.pinAt(sel) : null;
      if (!sel || !pin) { host.say('Select an issue first: the camera looks at it.'); return; }
      const eye = planToViewer(x, y, host.floorY(sel) + EYE, host.shift());
      host.moveCamera([eye[0], eye[1], eye[2]], pin);
      lastCam = '';
      host.say('The 3D camera is at the point you clicked, at eye height, looking at the issue.');
    },
  };
  let hoverPlan: string | null = null;

  function startDrag(e: PointerEvent): void {
    e.preventDefault();
    const el = divider!;
    el.classList.add('drag');
    try { el.setPointerCapture(e.pointerId); } catch { /* a synthetic pointer */ }
    const move = (ev: PointerEvent): void => {
      const r = stage.getBoundingClientRect();
      const { w, h } = size();
      api.setRatio(ratioFromPointer(ev.clientX - r.left, ev.clientY - r.top, w, h, st.orientation), false);
    };
    const up = (): void => {
      el.classList.remove('drag');
      el.removeEventListener('pointermove', move);
      el.removeEventListener('pointerup', up);
      el.removeEventListener('pointercancel', up);
      saveRatio(host.storage, st.ratio);
    };
    el.addEventListener('pointermove', move);
    el.addEventListener('pointerup', up);
    el.addEventListener('pointercancel', up);
  }

  const api: SplitController & { setRatio(r: number, save?: boolean): void } = {
    state: st,
    link,
    get rects() { return rects; },
    get glyph() { return glyph; },
    hoverFromPlan: () => hoverPlan,
    setRatio(r: number, save = true) {
      st.ratio = clampRatio(r);
      if (save) saveRatio(host.storage, st.ratio);
      layout();
    },
    async set(on, ratio) {
      if (ratio !== undefined) { st.ratio = clampRatio(ratio); saveRatio(host.storage, st.ratio); }
      if (on === st.on) { if (on) layout(); return st; }
      if (on) {
        view = await host.overhead();
        st.on = true;
        stage.classList.add('xo-split');
        host.holdPins(true);
        host.marks(true);
        divider = document.createElement('div');
        divider.setAttribute('role', 'separator');
        divider.setAttribute('tabindex', '0');
        divider.setAttribute('aria-label', 'Resize the 3D view and the plan');
        divider.setAttribute('aria-valuemin', '20');
        divider.setAttribute('aria-valuemax', '80');
        divider.setAttribute('data-split-divider', '');
        divider.addEventListener('pointerdown', startDrag);
        divider.addEventListener('keydown', (e) => {
          const k = st.orientation === 'side' ? ['ArrowLeft', 'ArrowRight'] : ['ArrowUp', 'ArrowDown'];
          if (e.key === k[0]) { e.preventDefault(); api.setRatio(st.ratio - 0.03); }
          else if (e.key === k[1]) { e.preventDefault(); api.setRatio(st.ratio + 0.03); }
        });
        divider.addEventListener('dblclick', () => api.setRatio(0.55));
        stage.appendChild(divider);
        ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(() => layout()) : null;
        ro?.observe(stage);
        window.addEventListener('resize', layout);
        escape = (e) => {
          if (e.key !== 'Escape' || e.defaultPrevented) return;
          const t = e.target as HTMLElement | null;
          if (t && /^(input|textarea|select)$/i.test(t.tagName)) return;
          if (document.querySelector('.xm-menu')) return;
          e.preventDefault();
          void api.set(false);
        };
        window.addEventListener('keydown', escape);
        layout();
        lastSel = null;
        lastHover = null;
        raf = requestAnimationFrame(tick);
        const sel = host.selected();
        if (sel) view.setSelected(sel, true);
        host.marksChanged();
      } else {
        st.on = false;
        cancelAnimationFrame(raf);
        offChange?.();
        offChange = null;
        ro?.disconnect();
        ro = null;
        window.removeEventListener('resize', layout);
        if (escape) window.removeEventListener('keydown', escape);
        escape = null;
        divider?.remove();
        divider = null;
        view?.setCamera(null);
        view?.dock(null);
        view?.close();
        unlayout();
        host.marks(false);
        host.holdPins(false);
        rects = null;
        glyph = null;
        hoverPlan = null;
        host.marksChanged();
        host.say('Split screen closed.');
      }
      return st;
    },
  };
  void viewerToPlan; void STACK_BELOW;
  return api;
}
