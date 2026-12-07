// Pinch-zoom and pan for a picture (the markup editor and the viewer). Pure maths in `ZoomState`, the pointer wiring in `attachZoom`.
// Two fingers zoom about their midpoint and pan; the wheel zooms about the pointer; with `panWith1` one finger or the mouse pans while zoomed in.

export const ZOOM_MIN = 1;
export const ZOOM_MAX = 8;

export class ZoomState {
  scale = 1;
  x = 0;
  y = 0;
  /** Keep the picture covering the stage: at scale 1 it sits at 0, 0; when zoomed it cannot be dragged off the edge. `w` and `h` are the stage size. */
  clamp(w: number, h: number): void {
    this.scale = Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, this.scale));
    const mx = (w * (this.scale - 1)) / 2;
    const my = (h * (this.scale - 1)) / 2;
    this.x = Math.min(mx, Math.max(-mx, this.x));
    this.y = Math.min(my, Math.max(-my, this.y));
  }
  /** Zoom by `f` about a point given relative to the centre of the stage. */
  zoomAt(f: number, cx: number, cy: number): void {
    const s = Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, this.scale * f));
    const k = s / this.scale;
    this.x = cx - (cx - this.x) * k;
    this.y = cy - (cy - this.y) * k;
    this.scale = s;
  }
  reset(): void { this.scale = 1; this.x = 0; this.y = 0; }
  css(): string { return `translate(${this.x}px, ${this.y}px) scale(${this.scale})`; }
}

export interface ZoomHandle {
  readonly state: ZoomState;
  /** True while two fingers are down: a drawing handler must not draw. */
  readonly gesturing: boolean;
  reset(): void;
  zoomBy(f: number): void;
  dispose(): void;
}

/**
 * Wire gestures on `stage` that move `target` (a transform). `onChange` runs after each change (the caller may redraw).
 * `panWith1`: a single pointer pans (when zoomed in) instead of being left to the caller.
 */
export function attachZoom(stage: HTMLElement, target: HTMLElement, o: { panWith1?: () => boolean; onGesture?: (on: boolean) => void; onChange?: () => void } = {}): ZoomHandle {
  const st = new ZoomState();
  const ptrs = new Map<number, { x: number; y: number }>();
  let gesturing = false;
  let last: { d: number; cx: number; cy: number } | null = null;
  let pan1: { x: number; y: number } | null = null;
  const size = (): { w: number; h: number; cx: number; cy: number } => { const r = stage.getBoundingClientRect(); return { w: r.width, h: r.height, cx: r.left + r.width / 2, cy: r.top + r.height / 2 }; };
  const apply = (): void => { const s = size(); st.clamp(s.w, s.h); target.style.transform = st.css(); o.onChange?.(); };
  const two = (): { d: number; cx: number; cy: number } => {
    const [a, b] = [...ptrs.values()];
    return { d: Math.hypot(a!.x - b!.x, a!.y - b!.y) || 1, cx: (a!.x + b!.x) / 2, cy: (a!.y + b!.y) / 2 };
  };
  const down = (e: PointerEvent): void => {
    ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (ptrs.size === 2) { gesturing = true; o.onGesture?.(true); last = two(); pan1 = null; }
    else if (ptrs.size === 1 && o.panWith1?.() && st.scale > 1) pan1 = { x: e.clientX, y: e.clientY };
  };
  const move = (e: PointerEvent): void => {
    const p = ptrs.get(e.pointerId);
    if (!p) return;
    p.x = e.clientX; p.y = e.clientY;
    const s = size();
    if (ptrs.size >= 2 && last) {
      const n = two();
      st.zoomAt(n.d / last.d, n.cx - s.cx, n.cy - s.cy);
      st.x += n.cx - last.cx;
      st.y += n.cy - last.cy;
      last = n;
      apply();
      e.preventDefault();
    } else if (pan1 && ptrs.size === 1) {
      st.x += e.clientX - pan1.x;
      st.y += e.clientY - pan1.y;
      pan1 = { x: e.clientX, y: e.clientY };
      apply();
    }
  };
  const up = (e: PointerEvent): void => {
    ptrs.delete(e.pointerId);
    if (ptrs.size < 2) { last = null; if (gesturing) { gesturing = false; o.onGesture?.(false); } }
    if (ptrs.size === 0) pan1 = null;
  };
  const wheel = (e: WheelEvent): void => {
    e.preventDefault();
    const s = size();
    st.zoomAt(e.deltaY < 0 ? 1.15 : 1 / 1.15, e.clientX - s.cx, e.clientY - s.cy);
    apply();
  };
  stage.addEventListener('pointerdown', down, true);
  stage.addEventListener('pointermove', move, true);
  stage.addEventListener('pointerup', up, true);
  stage.addEventListener('pointercancel', up, true);
  stage.addEventListener('wheel', wheel, { passive: false });
  stage.style.touchAction = 'none';
  return {
    state: st,
    get gesturing() { return gesturing; },
    reset() { st.reset(); apply(); },
    zoomBy(f) { st.zoomAt(f, 0, 0); apply(); },
    dispose() {
      stage.removeEventListener('pointerdown', down, true);
      stage.removeEventListener('pointermove', move, true);
      stage.removeEventListener('pointerup', up, true);
      stage.removeEventListener('pointercancel', up, true);
      stage.removeEventListener('wheel', wheel);
    },
  };
}

/** Size `box` to the largest rectangle of the picture's ratio that fits `stage`, now and whenever the stage changes. Returns the stop function. */
export function fitInto(stage: HTMLElement, box: HTMLElement, w: number, h: number): () => void {
  const run = (): void => {
    const r = stage.getBoundingClientRect();
    if (!r.width || !r.height) return;
    const s = Math.min(r.width / w, r.height / h);
    box.style.width = `${Math.floor(w * s)}px`;
    box.style.height = `${Math.floor(h * s)}px`;
  };
  run();
  let ro: ResizeObserver | null = null;
  if (typeof ResizeObserver !== 'undefined') { ro = new ResizeObserver(run); ro.observe(stage); } else window.addEventListener('resize', run);
  return () => { ro?.disconnect(); window.removeEventListener('resize', run); };
}
