// Camera fly-to: where to put the camera to frame a box, and the eased flight between two views.
// Pure (three math only): no renderer, no DOM.

import { Box3, Sphere, Vector3 } from 'three';
import { easeInOutCubic } from './easing';

export const DEFAULT_FLY_MS = 900;
/** Distance multiplier on top of the exact sphere fit (the fly-to default before the framing controls; explicit callers still pass it). */
export const DEFAULT_FLY_MARGIN = 1.35;

/**
 * How close a fly to the selection frames it (Cinematic > Camera fly-to): `margin` times the distance at which the element exactly fills
 * the view, and never nearer than `minDistance` metres, so a small part keeps some of its surroundings in view. Shared by the cinematic
 * fly-to, the Frame selection key and the immediate fit used when fly-to is off.
 */
export interface Framing {
  margin: number;
  minDistance: number;
}
export const DEFAULT_FRAMING: Readonly<Framing> = { margin: 2.2, minDistance: 4 };
export const FRAMING_LIMITS = { margin: [1, 6, 0.05], minDistance: [0, 30, 0.5] } as const;
export const framing: Framing = { ...DEFAULT_FRAMING };
const DEFAULT_DIRECTION = new Vector3(0.7, 0.55, 0.85).normalize();

export interface FlyView {
  position: Vector3;
  target: Vector3;
}

export interface FlyCamera extends FlyView {
  fovDeg: number;
  aspect: number;
  /** OrbitControls distance limits; the result is clamped into them. */
  minDistance?: number;
  maxDistance?: number;
}

export interface FlyOptions {
  durationMs?: number;
  margin?: number;
  /** Unit direction from the focus to the camera. Overrides the keep-direction rule. */
  direction?: Vector3;
  /** Never nearer than this (m). Default: `framing.minDistance` when the margin is the framing one, else none. */
  minDistance?: number;
  ease?: (t: number) => number;
}

/** Distance at which a sphere of `radius` fits the (smaller) field of view, times `margin`. */
export function fitDistance(radius: number, fovDeg: number, aspect: number, margin = DEFAULT_FLY_MARGIN): number {
  const fov = (fovDeg * Math.PI) / 180;
  const fit = Math.min(fov, 2 * Math.atan(Math.tan(fov / 2) * aspect));
  return (Math.max(radius, 1e-4) / Math.sin(fit / 2)) * margin;
}

/** True when `point` lies behind the camera plane (the camera looks from `position` towards `target`). */
export function isBehindCamera(position: Vector3, target: Vector3, point: Vector3): boolean {
  const fwd = new Vector3().subVectors(target, position);
  const to = new Vector3().subVectors(point, position);
  return fwd.dot(to) < 0;
}

/**
 * The view that frames `box`. Target = box centre. Distance = sphere fit with margin, clamped to the
 * control limits. Direction: keep the current view direction (camera sits on the opposite side of the
 * target, looking the same way) unless the focus is behind the camera; then approach from the side the
 * camera is already on, so it never has to swing through 180 degrees.
 */
export function computeFlyView(box: Box3, cam: FlyCamera, opts: FlyOptions = {}): FlyView {
  const sphere = box.getBoundingSphere(new Sphere());
  const centre = sphere.center.clone();
  // no margin given: the framing controls (margin and closest distance); an explicit margin (whole-model views, Tab) keeps its own
  let dist = fitDistance(sphere.radius, cam.fovDeg, cam.aspect, opts.margin ?? framing.margin);
  const floor = opts.minDistance ?? (opts.margin === undefined ? framing.minDistance : 0);
  if (floor > 0) dist = Math.max(dist, floor);
  if (cam.minDistance !== undefined) dist = Math.max(dist, cam.minDistance * 1.01);
  if (cam.maxDistance !== undefined && cam.maxDistance > 0) dist = Math.min(dist, cam.maxDistance * 0.99);

  const dir = new Vector3();
  if (opts.direction && opts.direction.lengthSq() > 1e-12) {
    dir.copy(opts.direction).normalize();
  } else {
    const look = new Vector3().subVectors(cam.target, cam.position);
    if (look.lengthSq() > 1e-12 && !isBehindCamera(cam.position, cam.target, centre)) {
      dir.copy(look).normalize().negate(); // focus -> camera
    } else {
      dir.subVectors(cam.position, centre);
      if (dir.lengthSq() > 1e-12) dir.normalize();
      else dir.copy(DEFAULT_DIRECTION);
    }
  }
  const view = { position: centre.clone().addScaledVector(dir, dist), target: centre };
  // a whole-model framing (an explicit margin) of a wide, flat box is centred as drawn; the target of every other framing stays on the box centre
  const size = box.getSize(new Vector3());
  const flat = Math.max(size.x, size.z) >= 4 * Math.max(size.y, 1e-6);
  return opts.margin !== undefined && flat ? centreInView(box, view, cam.fovDeg, cam.aspect) : view;
}

/**
 * Slide the view sideways and up or down (the direction and the distance stay) until the picture of the box is centred in the frame. The box
 * centre is not the centre of what is drawn when the camera looks down at a flat, wide model with a tall part on it: the model then sits low.
 * A view that does not see the whole box in front of it is left as it is.
 */
export function centreInView(box: Box3, view: FlyView, fovDeg: number, aspect: number): FlyView {
  const f = new Vector3().subVectors(view.target, view.position);
  const dist = f.length();
  if (!(dist > 1e-9)) return view;
  f.divideScalar(dist);
  const right = new Vector3().crossVectors(f, new Vector3(0, 1, 0));
  if (right.lengthSq() < 1e-8) return view;
  right.normalize();
  const up = new Vector3().crossVectors(right, f);
  const ty = Math.tan((fovDeg * Math.PI) / 360);
  const tx = ty * aspect;
  const position = view.position.clone();
  const target = view.target.clone();
  for (let pass = 0; pass < 3; pass++) {
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (let i = 0; i < 8; i++) {
      const c = new Vector3(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z).sub(position);
      const depth = c.dot(f);
      if (!(depth > dist * 0.05)) return view;
      const x = c.dot(right) / depth / tx;
      const y = c.dot(up) / depth / ty;
      x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
    }
    const shift = new Vector3().addScaledVector(right, ((x0 + x1) / 2) * tx * dist).addScaledVector(up, ((y0 + y1) / 2) * ty * dist);
    position.add(shift);
    target.add(shift);
  }
  return { position, target };
}

/** An eased interpolation between two views, driven by an external clock. */
export class Flight {
  readonly from: FlyView;
  readonly to: FlyView;
  readonly durationMs: number;
  private readonly ease: (t: number) => number;
  private t0 = Number.NaN;

  constructor(from: FlyView, to: FlyView, durationMs = DEFAULT_FLY_MS, ease: (t: number) => number = easeInOutCubic) {
    this.from = { position: from.position.clone(), target: from.target.clone() };
    this.to = { position: to.position.clone(), target: to.target.clone() };
    this.durationMs = Math.max(0, durationMs);
    this.ease = ease;
  }

  /** Write the view at clock time `now` (ms) into `out`. Returns true when the flight is complete. The first call starts the clock. */
  sample(now: number, out: FlyView): boolean {
    if (Number.isNaN(this.t0)) this.t0 = now;
    const raw = this.durationMs <= 0 ? 1 : (now - this.t0) / this.durationMs;
    if (raw >= 1) {
      out.position.copy(this.to.position);
      out.target.copy(this.to.target);
      return true;
    }
    const k = this.ease(Math.max(0, raw));
    out.position.lerpVectors(this.from.position, this.to.position, k);
    out.target.lerpVectors(this.from.target, this.to.target, k);
    return false;
  }
}
