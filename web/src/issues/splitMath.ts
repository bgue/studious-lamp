// Issues split screen, the maths and the state without DOM (tests/issues-split.test.ts): the layout (ratio, orientation, rectangles, storage),
// the camera glyph on the plan, the framing of a pin, "Look from here", and the centring of the plan on a pin.
//
// Frames. The plan is the IFC frame seen from above (x east, y north); the viewer frame is Y up with IFC north on -Z, shifted by the model's
// originShift: viewer (x, y, z) = (X - sx, Z - sz, -(Y - sy)).

import { readStored, writeStored } from '../settings/stored';
import type { Store } from '../settings/stored';

export type Vec3 = [number, number, number];
export type Box6 = [number, number, number, number, number, number];

// ---------------------------------------------------------------- layout

export const MIN_RATIO = 0.2;
export const MAX_RATIO = 0.8;
export const DEFAULT_RATIO = 0.55;
export const STACK_BELOW = 700;
export const RATIO_PATH = 'issues.split.ratio';
export const DIVIDER = 8;

export const clampRatio = (r: number): number => (Number.isFinite(r) ? Math.min(MAX_RATIO, Math.max(MIN_RATIO, r)) : DEFAULT_RATIO);

/** Side by side on a desktop, one above the other on a phone or a narrow window. */
export type SplitOrientation = 'side' | 'stack';
export const orientationFor = (width: number): SplitOrientation => (width <= STACK_BELOW ? 'stack' : 'side');

export interface PaneRect { x: number; y: number; w: number; h: number }
export interface SplitRects { three: PaneRect; divider: PaneRect; plan: PaneRect; orientation: SplitOrientation }

/** The 3D view takes `ratio` of the stage (left or top), the plan the rest, a divider between. */
export function splitRects(w: number, h: number, ratio: number, orientation: SplitOrientation = orientationFor(w)): SplitRects {
  const r = clampRatio(ratio);
  if (orientation === 'side') {
    const a = Math.round((w - DIVIDER) * r);
    return { orientation, three: { x: 0, y: 0, w: a, h }, divider: { x: a, y: 0, w: DIVIDER, h }, plan: { x: a + DIVIDER, y: 0, w: Math.max(0, w - a - DIVIDER), h } };
  }
  const a = Math.round((h - DIVIDER) * r);
  return { orientation, three: { x: 0, y: 0, w, h: a }, divider: { x: 0, y: a, w, h: DIVIDER }, plan: { x: 0, y: a + DIVIDER, w, h: Math.max(0, h - a - DIVIDER) } };
}

/** The ratio a pointer at (px, py) inside a stage of w x h asks for. */
export const ratioFromPointer = (px: number, py: number, w: number, h: number, o: SplitOrientation): number => clampRatio(o === 'side' ? px / Math.max(1, w) : py / Math.max(1, h));

export type RatioStore = Store;

export function loadRatio(store: RatioStore | null | undefined): number {
  try {
    const v = store ? readStored(RATIO_PATH, store) : undefined;
    if (v === undefined) return DEFAULT_RATIO;
    const n = Number(v);
    return Number.isFinite(n) ? clampRatio(n) : DEFAULT_RATIO;
  } catch {
    return DEFAULT_RATIO;
  }
}
export function saveRatio(store: RatioStore | null | undefined, r: number): boolean {
  try {
    if (!store) return false;
    return writeStored(RATIO_PATH, Math.round(clampRatio(r) * 1000) / 1000, store);
  } catch {
    return false;
  }
}

// ---------------------------------------------------------------- frames

export const viewerToPlan = (v: readonly number[], shift: readonly number[]): [number, number] => [v[0]! + (shift[0] ?? 0), -v[2]! + (shift[1] ?? 0)];
export const planToViewer = (x: number, y: number, z: number, shift: readonly number[]): Vec3 => [x - (shift[0] ?? 0), z - (shift[2] ?? 0), -(y - (shift[1] ?? 0))];

// ---------------------------------------------------------------- camera glyph

export interface CameraGlyph {
  /** Plan point (IFC metres) of the eye. */
  x: number;
  y: number;
  /** Degrees clockwise from the top of the plan (north up) to the way the camera looks. */
  headingDeg: number;
  /** Horizontal field of view in degrees. */
  hfovDeg: number;
  /** The cone: apex then the two far corners, plan metres, `len` from the apex. */
  cone: [[number, number], [number, number], [number, number]];
}

/** Horizontal field of view in degrees from the vertical one and the aspect ratio. */
export const hfovOf = (vfovDeg: number, aspect: number): number => (2 * Math.atan(Math.tan((vfovDeg * Math.PI) / 360) * Math.max(0.1, aspect)) * 180) / Math.PI;

/**
 * The glyph of a camera at viewer position `pos` looking along `dir` (both viewer frame). Looking straight down or up the heading comes from
 * the screen's up vector `up`, as the plan of a top view would turn. `len`: the cone's length in plan metres.
 */
export function cameraGlyph(pos: readonly number[], dir: readonly number[], up: readonly number[], vfovDeg: number, aspect: number, shift: readonly number[], len: number): CameraGlyph {
  const [x, y] = viewerToPlan(pos, shift);
  let hx = dir[0]!;
  let hz = -dir[2]!; // IFC y
  const flat = Math.hypot(hx, hz);
  const dl = Math.hypot(dir[0]!, dir[1]!, dir[2]!) || 1;
  if (flat / dl < 0.05) { hx = up[0]!; hz = -up[2]!; }
  const heading = ((Math.atan2(hx, hz) * 180) / Math.PI + 360) % 360; // from +Y (north) clockwise towards +X
  const hfov = hfovOf(vfovDeg, aspect);
  const half = (Math.min(hfov, 170) * Math.PI) / 360;
  const a = (heading * Math.PI) / 180;
  const corner = (s: number): [number, number] => [x + len * Math.sin(a + s * half), y + len * Math.cos(a + s * half)];
  return { x, y, headingDeg: heading, hfovDeg: hfov, cone: [[x, y], corner(-1), corner(1)] };
}

// ---------------------------------------------------------------- framing

export interface Framing { box: Box6; radius: number }

const MIN_RADIUS = 1.2;
const MAX_ELEMENT_RADIUS = 12;
const PIN_ONLY_RADIUS = 4;

/** The radius, metres, to frame an element whose bounding box has the diagonal `diag`: half of it with a margin, within [1.2, 12]. Null for no element. */
export function elementFrameRadius(diag: number | null): number {
  if (diag === null || !Number.isFinite(diag)) return PIN_ONLY_RADIUS;
  return Math.min(MAX_ELEMENT_RADIUS, Math.max(MIN_RADIUS, (diag / 2) * 1.15));
}

/**
 * What a "frame this issue" move looks at (viewer frame): the anchored element's box when it is of a size you can see in one view, else a
 * box around the pin point of a sensible size. A very large element (a slab, a long pipe) would frame the whole building.
 */
export function framingBox(pin: readonly number[], element: Box6 | null): Framing {
  if (element) {
    const diag = Math.hypot(element[3] - element[0], element[4] - element[1], element[5] - element[2]);
    if (diag / 2 * 1.15 <= MAX_ELEMENT_RADIUS) {
      const r = elementFrameRadius(diag);
      const c: Vec3 = [(element[0] + element[3]) / 2, (element[1] + element[4]) / 2, (element[2] + element[5]) / 2];
      return { box: [c[0] - r, c[1] - r, c[2] - r, c[0] + r, c[1] + r, c[2] + r], radius: r };
    }
  }
  const r = element ? 5 : PIN_ONLY_RADIUS;
  return { box: [pin[0]! - r, pin[1]! - r, pin[2]! - r, pin[0]! + r, pin[1]! + r, pin[2]! + r], radius: r };
}

/** Distance from a target to the eye that fits a sphere of `radius` in a view of `fovDeg` (vertical) and `aspect`. */
export function frameDistance(radius: number, fovDeg: number, aspect: number, padding = 1.25): number {
  const fov = (fovDeg * Math.PI) / 180;
  const fit = Math.min(fov, 2 * Math.atan(Math.tan(fov / 2) * Math.max(aspect, 0.1)));
  return (Math.max(radius, 0.05) / Math.sin(fit / 2)) * padding;
}

/** "Look from here": the eye at plan point (x, y), `eye` metres above the floor, looking at the pin (viewer frame). */
export function lookFromHere(plan: readonly [number, number], floorZ: number, eye: number, target: readonly number[], shift: readonly number[]): { position: Vec3; target: Vec3 } {
  const position = planToViewer(plan[0], plan[1], floorZ + eye, shift);
  return { position, target: [target[0]!, target[1]!, target[2]!] };
}

// ---------------------------------------------------------------- plan viewport

export interface PlanViewport { cx: number; cy: number; s: number }

/**
 * Centre the plan on plan point (x, y). The zoom stays; only when the point was outside the view is the scale widened so that the old centre
 * stays in view too (the user sees where it came from). `cy` is in SVG coordinates (y down).
 */
export function centreOn(vp: PlanViewport, x: number, y: number, w: number, h: number): PlanViewport {
  const px = x;
  const py = -y;
  const outside = Math.abs(px - vp.cx) > (vp.s * w) / 2 || Math.abs(py - vp.cy) > (vp.s * h) / 2;
  let s = vp.s;
  if (outside) s = Math.max(s, (2 * Math.max(Math.abs(px - vp.cx) / Math.max(1, w), Math.abs(py - vp.cy) / Math.max(1, h)) * 1.2));
  return { cx: px, cy: py, s };
}
