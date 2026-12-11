// The camera of a per-issue picture (field page, PDF field sheet, `ctx.render`): a close-up on the issue's element, pure maths, no DOM
// (tests/shot-frame.test.ts). The same rule as the interactive 3D's fly-to (src/field/view3d.ts): about 5 m of room round the pin fits the
// picture's narrower side, never closer than 8 m, tilted 35 degrees. The view is three-quarter from the side the element faces: a wall, door or window
// (thin in plan) is looked at from the open side of its plane, a slab, column or equipment from the usual 3/4 direction.
//
// Frame: viewer, Y up, IFC north on -Z.

import type { Box6, Vec3 } from './splitMath';

/** Metres of room round the issue that a picture shows (the interactive 3D uses 5). */
export const SHOT_CONTEXT = 5;
export const SHOT_CONTEXT_MIN = 4;
export const SHOT_CONTEXT_MAX = 6;
/** The nearest the eye comes to the target, metres (as the interactive 3D). */
export const SHOT_MIN_DISTANCE = 8;
/** The tilt over the horizon, degrees (as the interactive 3D). */
export const SHOT_TILT = 35;
/** How far round from the element's normal the eye is, degrees: a three-quarter view, not head-on. */
export const SHOT_TURN = 32;
/** The cut of a cutaway picture: metres above the floor of the issue's level (the wall tops come off at about eye height of a seated person). */
export const SHOT_CUT = 1.2;
/** The direction (horizontal part) used where an element has no side it faces: the area picture's. */
export const DEFAULT_HORIZONTAL: readonly [number, number] = [0.62, 0.78];

/** The cut elevation (IFC z) of a per-issue cutaway picture: `SHOT_CUT` over the level's floor, never under the pin; without a level 1.5 m over the pin. */
export function shotCutZ(pinZ: number, levelZ?: number | null): number {
  if (levelZ === undefined || levelZ === null || !Number.isFinite(levelZ)) return pinZ + 1.5;
  return Math.max(levelZ + SHOT_CUT, pinZ + 0.3);
}

/** As the interactive 3D: how far to stand so that `radius` metres round the target fit the narrower side of a view. */
export function standDistance(radius: number, aspect: number, fovDeg: number, min = SHOT_MIN_DISTANCE): number {
  const half = (fovDeg * Math.PI) / 360;
  const narrow = Math.atan(Math.tan(half) * Math.min(1, Math.max(0.05, aspect)));
  return Math.max(min, radius / Math.sin(narrow));
}

export interface ShotFrameInput {
  /** The pin point, viewer frame. */
  pin: Vec3;
  /** The box of the anchored element(s), viewer frame, or null. */
  element: Box6 | null;
  /** The middle of the region (or building), viewer frame: the side towards it is the open one of a wall. Null: unknown. */
  centre?: Vec3 | null;
  /** The picture is cut (cutaway): the eye may stand inside, over the cut walls. Else it stands outside, so a roof does not hide the element. */
  cut: boolean;
  fovDeg: number;
  aspect: number;
}

export interface ShotFrame { position: Vec3; target: Vec3; /** Metres of room round the target that the picture fits. */ radius: number; /** The unit horizontal direction from the target to the eye (x, z). */ side: [number, number] }

/** The element's box cut down to the room round the pin: a long wall or a big slab shows the part at the pin, not all of it. */
export function localBox(pin: Vec3, element: Box6 | null, reach = SHOT_CONTEXT_MAX): Box6 {
  if (!element) return [pin[0], pin[1], pin[2], pin[0], pin[1], pin[2]];
  const lim = (lo: number, hi: number, p: number): [number, number] => [Math.max(lo, p - reach), Math.min(hi, p + reach)];
  const [x0, x1] = lim(element[0], element[3], pin[0]);
  const [y0, y1] = lim(element[1], element[4], pin[1]);
  const [z0, z1] = lim(element[2], element[5], pin[2]);
  return [Math.min(x0, x1), Math.min(y0, y1), Math.min(z0, z1), Math.max(x0, x1), Math.max(y0, y1), Math.max(z0, z1)];
}

/** The horizontal unit normal of a thin element (a wall, door or window), or null for an element that is not a flat thing standing on its edge. */
export function plateNormal(box: Box6): [number, number] | null {
  const ex = box[3] - box[0];
  const ez = box[5] - box[2];
  const ey = box[4] - box[1];
  const thin = Math.min(ex, ez);
  const wide = Math.max(ex, ez);
  if (wide < 0.3 || thin > 0.45 * wide || thin > 0.6 || ey < 0.2) return null;
  return ex < ez ? [1, 0] : [0, 1];
}

const norm2 = (x: number, z: number): [number, number] => { const l = Math.hypot(x, z) || 1; return [x / l, z / l]; };

/** The camera of one issue's picture. */
export function issueShotFrame(i: ShotFrameInput): ShotFrame {
  const local = localBox(i.pin, i.element);
  const target: Vec3 = i.element ? [(local[0] + local[3]) / 2, (local[1] + local[4]) / 2, (local[2] + local[5]) / 2] : [i.pin[0], i.pin[1], i.pin[2]];
  const half = Math.hypot(local[3] - local[0], local[5] - local[2], (local[4] - local[1]) * 0.5) / 2;
  const radius = Math.min(SHOT_CONTEXT_MAX, Math.max(SHOT_CONTEXT_MIN, half + SHOT_CONTEXT - 2.5));
  const def = norm2(DEFAULT_HORIZONTAL[0], DEFAULT_HORIZONTAL[1]);
  let side = def;
  const n = i.element ? plateNormal(i.element) : null;
  if (n) {
    // the open side: towards the middle of the building when the walls are cut (the near ones are low), away from it otherwise
    const toC: [number, number] = i.centre ? [i.centre[0] - target[0], i.centre[2] - target[2]] : [def[0], def[1]];
    let s = n[0] * toC[0] + n[1] * toC[1];
    if (Math.abs(s) < 1e-6) s = n[0] * def[0] + n[1] * def[1];
    const sign = (s >= 0) === i.cut ? 1 : -1;
    const base: [number, number] = [n[0] * sign, n[1] * sign];
    // turn the eye off the normal towards whichever way the usual direction leans, so the face and one edge both show
    const t = (SHOT_TURN * Math.PI) / 180;
    const rot = (k: number): [number, number] => [base[0] * Math.cos(k * t) - base[1] * Math.sin(k * t), base[0] * Math.sin(k * t) + base[1] * Math.cos(k * t)];
    const a = rot(1);
    const b = rot(-1);
    side = a[0] * def[0] + a[1] * def[1] >= b[0] * def[0] + b[1] * def[1] ? a : b;
  }
  const dist = standDistance(radius, i.aspect, i.fovDeg);
  const tilt = (SHOT_TILT * Math.PI) / 180;
  const position: Vec3 = [target[0] + side[0] * Math.cos(tilt) * dist, target[1] + Math.sin(tilt) * dist, target[2] + side[1] * Math.cos(tilt) * dist];
  return { position, target, radius, side };
}
