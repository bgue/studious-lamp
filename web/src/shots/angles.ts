// Camera angles of a shot: azimuth, elevation, roll and distance of a camera about its target, the named views of the view cube, the fit of
// a box and the 35 mm lens. Pure (no three.js, no DOM), tested in tests/shots-angles.test.ts.
//
// CONVENTIONS (one place; src/shots/registry.ts, the operators, the script statements and docs-features/shots.md all say the same)
//
//   The viewer frame (src/gizmo/maths.ts, src/map/geo.ts): x = IFC X (east when the model is drawn to its project north), y = IFC Z (up),
//   z = -IFC Y. So project north is -Z, east is +X, and the camera of the view cube's Front face stands on +Z looking north.
//
//   azimuth    degrees, the compass bearing the camera LOOKS towards: 0 = looking north, 90 = looking east, 180 = south, -90 = west.
//              Clockwise seen from above. Always in (-180, 180] (wrapDegrees); input of any size wraps.
//   elevation  degrees, the angle of the camera ABOVE the horizontal plane of the target: 0 = level, 90 = straight above looking down
//              (Top), -90 = straight below looking up (Bottom). Clamped to -90..90.
//   roll       degrees about the line of sight; positive turns the PICTURE clockwise (as `rollView` of the view cube does). 0 = the
//              horizon is level. At elevation +-90 the picture's up is set by the azimuth, so roll reads 0 there.
//   distance   metres from the camera to its target.
//
//        north (-Z)                  azimuth 0   = Front   (camera on +Z)
//            ^                       azimuth 90  = Left    (camera on -X)
//            |                       azimuth 180 = Back    (camera on -Z)
//   west <---+---> east (+X)         azimuth -90 = Right   (camera on +X)
//            |                       elevation 90 = Top, -90 = Bottom
//          south (+Z)                `iso` = the Top Front Right corner: camera south-east, looking north-west: azimuth -45, elevation 35.26
//
//   The camera is at   target + distance * (-f cos(el) + Y sin(el))   with f = (sin az, 0, -cos az) the horizontal look direction, and
//   its screen up is   Y cos(el) + f sin(el)   turned by `roll` about the line of sight. That up is continuous through +-90 degrees, so
//   the poles have no gimbal flip and no NaN.
//
//   True north. A model may be turned against true north (`Georef.rotation`, src/map/geo.ts: the bearing of the model's +Y from true
//   north, clockwise). With `{ north: 'true', trueNorth: rotation }` the azimuth is a true compass bearing: azimuth = project azimuth + rotation.
//   The default is project north.
//
//   Lens. `lens` is the focal length in mm of a 35 mm camera (a frame 36 x 24 mm) that sees the same height: lens = 12 / tan(fov / 2) with
//   `fov` the vertical field of view. 50 deg = 25.7 mm, 39.6 deg = 33.3 mm, 27 deg = 50 mm.

import { wrapDegrees } from '../registry/field';
import { add, cross, dot, length, normalize, scale, sub } from '../gizmo/maths';
import type { Vec3, ViewCamera } from '../views/model';

const D2R = Math.PI / 180;
const R2D = 180 / Math.PI;

export interface Angles {
  azimuth: number;
  elevation: number;
  roll: number;
  distance: number;
}

/** Which north the azimuth is counted from. `trueNorth`: `Georef.rotation` of the model (degrees), needed for `north: 'true'`. */
export interface NorthOption {
  north?: 'project' | 'true';
  trueNorth?: number;
}

/** What the angle functions read of a camera, and what they return (a ViewCamera without the projection flag is fine). */
export type PoseCamera = Pick<ViewCamera, 'position' | 'target' | 'up'>;
export interface Pose extends PoseCamera {
  fov: number;
  ortho: boolean;
}

export interface Box {
  min: Vec3;
  max: Vec3;
}

const clamp = (n: number, lo: number, hi: number): number => Math.min(hi, Math.max(lo, n));
const clean = (n: number): number => (Math.abs(n) < 1e-9 ? 0 : n);
/** Round away float noise (1e-9) so a round trip reads 45, not 44.99999999999999. */
const tidy = (n: number): number => clean(Math.round(n * 1e9) / 1e9);

function offsetOf(north: NorthOption | undefined): number {
  return north?.north === 'true' ? (north.trueNorth ?? 0) : 0;
}

// ---------------------------------------------------------------- lens

/** Vertical field of view (degrees) of a 35 mm lens. */
export function lensToFov(lens: number): number {
  return 2 * Math.atan(12 / Math.max(lens, 1e-6)) * R2D;
}

/** Focal length (mm, 35 mm equivalent) of a vertical field of view in degrees. */
export function fovToLens(fov: number): number {
  return 12 / Math.tan((clamp(fov, 1e-6, 179.9) * D2R) / 2);
}

// ---------------------------------------------------------------- the basis of an angle triple

/** Unit vector from the target to the camera, the screen up and the screen right for angles (project north). */
export function basisOf(a: { azimuth: number; elevation: number; roll?: number }): { back: Vec3; up: Vec3; right: Vec3 } {
  const az = a.azimuth * D2R;
  const el = clamp(a.elevation, -90, 90) * D2R;
  const f: Vec3 = [Math.sin(az), 0, -Math.cos(az)];
  const back: Vec3 = [-f[0] * Math.cos(el), Math.sin(el), -f[2] * Math.cos(el)];
  let up: Vec3 = [f[0] * Math.sin(el), Math.cos(el), f[2] * Math.sin(el)];
  const roll = (a.roll ?? 0) * D2R;
  if (roll !== 0) {
    // rotate the up about `back` (right hand rule: counter-clockwise on screen, so the picture turns clockwise)
    const right0 = normalize(cross(up, back));
    up = add(scale(up, Math.cos(roll)), scale(right0, -Math.sin(roll)));
    up = normalize(up);
  }
  return { back, up, right: normalize(cross(up, back)) };
}

/** The angles of a camera: where it looks from, about its target. */
export function toAngles(cam: PoseCamera, o?: NorthOption): Angles {
  const d = sub(cam.position, cam.target);
  const dist = length(d);
  const off = offsetOf(o);
  if (dist < 1e-12) return { azimuth: 0, elevation: 0, roll: 0, distance: 0 };
  const back = scale(d, 1 / dist);
  const el = Math.asin(clamp(back[1], -1, 1)) * R2D;
  const horizontal = Math.hypot(back[0], back[2]);
  let az: number;
  let roll = 0;
  if (horizontal > 1e-6) {
    az = Math.atan2(-back[0], back[2]) * R2D; // f = -(back.x, back.z) / h; az = atan2(f.x, -f.z)
    const natural = basisOf({ azimuth: az, elevation: el }).up;
    const up = normalize(sub(cam.up, scale(back, dot(cam.up, back))));
    if (length(up) > 0.5) roll = Math.atan2(dot(cross(natural, up), back), dot(natural, up)) * R2D;
  } else {
    // straight above or below: the screen up is the look direction (above) or its opposite (below)
    const up = sub(cam.up, scale(back, dot(cam.up, back)));
    const f = back[1] > 0 ? up : scale(up, -1);
    az = length(f) > 1e-9 ? Math.atan2(f[0], -f[2]) * R2D : 0;
  }
  return { azimuth: tidy(wrapDegrees(az + off)), elevation: tidy(el), roll: tidy(wrapDegrees(roll)), distance: tidy(dist) };
}

/** A camera that looks at `target` from the given angles. `fov` is the vertical field of view; the projection flag is off. */
export function fromAngles(target: Vec3, a: Angles, fov: number, o?: NorthOption): Pose {
  const { back, up } = basisOf({ azimuth: a.azimuth - offsetOf(o), elevation: a.elevation, roll: a.roll });
  const position = add(target, scale(back, a.distance));
  return { position: [clean(position[0]), clean(position[1]), clean(position[2])], target: [...target], up: [clean(up[0]), clean(up[1]), clean(up[2])], fov, ortho: false };
}

/** The camera with some of its angles replaced (any subset); the target stays. */
export function withAngles(cam: Pose, set: Partial<Angles>, o?: NorthOption): Pose {
  const now = toAngles(cam, o);
  const next: Angles = {
    azimuth: set.azimuth ?? now.azimuth,
    elevation: set.elevation ?? now.elevation,
    roll: set.roll ?? now.roll,
    distance: set.distance ?? now.distance,
  };
  const out = fromAngles(cam.target, { ...next, distance: Math.max(next.distance, 1e-6) }, cam.fov, o);
  out.ortho = cam.ortho;
  return out;
}

// ---------------------------------------------------------------- moves

/** Orbit about the target: add to azimuth and elevation (elevation stops at the poles). Distance and roll stay. */
export function orbit(cam: Pose, dAz: number, dEl: number, o?: NorthOption): Pose {
  const now = toAngles(cam, o);
  return withAngles(cam, { azimuth: wrapDegrees(now.azimuth + dAz), elevation: clamp(now.elevation + dEl, -90, 90) }, o);
}

/** Move along the line of sight: `{ distance }` sets it (metres), `{ factor }` multiplies it (below 1 comes closer). */
export function dolly(cam: Pose, by: { distance: number } | { factor: number }): Pose {
  const now = toAngles(cam);
  const distance = 'distance' in by ? by.distance : now.distance * by.factor;
  return withAngles(cam, { distance: Math.max(distance, 1e-6) });
}

/** Turn the camera on the spot to look at `point` (the position stays; the roll is kept as far as the new line of sight allows). */
export function lookAt(cam: Pose, point: Vec3): Pose {
  const back = normalize(sub(cam.position, point));
  if (length(back) === 0) return { ...cam, position: [...cam.position], target: [...point], up: [...cam.up] };
  let up = sub(cam.up, scale(back, dot(cam.up, back)));
  if (length(up) < 1e-6) up = [0, 1, 0];
  if (length(sub(up, scale(back, dot(up, back)))) < 1e-6 || Math.abs(back[1]) > 1 - 1e-9) up = sub([0, 0, -1], scale(back, dot([0, 0, -1], back)));
  return { ...cam, position: [...cam.position], target: [...point], up: normalize(up) };
}

// ---------------------------------------------------------------- fit a box

export interface FitOptions {
  /** Multiplies the distance that just fits (1.1 = 10 % room). Default 1.15. */
  margin?: number;
  /** Never closer than this (a box that is a point). Default 0.5 m. */
  minDistance?: number;
}

/**
 * The camera that fits a box in the picture from the direction given by angles (azimuth, elevation, roll), looking at the middle of the
 * box. `fov` is the vertical field of view in degrees, `aspect` the width over the height of the picture. The distance is exact for the
 * eight corners of the box (a perspective picture), times `margin`.
 */
export function frameBox(box: Box, fov: number, aspect: number, direction: { azimuth: number; elevation: number; roll?: number }, o: FitOptions & NorthOption = {}): Pose {
  const centre: Vec3 = [(box.min[0] + box.max[0]) / 2, (box.min[1] + box.max[1]) / 2, (box.min[2] + box.max[2]) / 2];
  const { back, up, right } = basisOf({ azimuth: direction.azimuth - offsetOf(o), elevation: direction.elevation, roll: direction.roll ?? 0 });
  const th = Math.tan((clamp(fov, 1e-3, 179) * D2R) / 2);
  const tw = th * Math.max(aspect, 1e-3);
  let need = 0;
  for (const x of [box.min[0], box.max[0]]) {
    for (const y of [box.min[1], box.max[1]]) {
      for (const z of [box.min[2], box.max[2]]) {
        const rel = sub([x, y, z], centre);
        const depth = dot(rel, back);
        need = Math.max(need, depth + Math.abs(dot(rel, right)) / tw, depth + Math.abs(dot(rel, up)) / th);
      }
    }
  }
  const distance = Math.max(need * (o.margin ?? 1.15), o.minDistance ?? 0.5);
  const cam = fromAngles(centre, { azimuth: direction.azimuth, elevation: direction.elevation, roll: direction.roll ?? 0, distance }, fov, o);
  return cam;
}

// ---------------------------------------------------------------- the named views

/** The names the view cube and the script know. `iso` is `iso se`, the Top Front Right corner of the cube. */
export const NAMED_VIEWS: readonly string[] = ['top', 'bottom', 'front', 'back', 'left', 'right', 'iso', 'iso ne', 'iso nw', 'iso se', 'iso sw'];

/** Elevation of a cube corner: atan(1 / sqrt 2). */
export const ISO_ELEVATION = Math.atan(1 / Math.SQRT2) * R2D;

const NAMED: Readonly<Record<string, { azimuth: number; elevation: number }>> = {
  top: { azimuth: 0, elevation: 90 },
  bottom: { azimuth: 0, elevation: -90 },
  front: { azimuth: 0, elevation: 0 },
  back: { azimuth: 180, elevation: 0 },
  left: { azimuth: 90, elevation: 0 },
  right: { azimuth: -90, elevation: 0 },
  'iso se': { azimuth: -45, elevation: ISO_ELEVATION },
  'iso sw': { azimuth: 45, elevation: ISO_ELEVATION },
  'iso nw': { azimuth: 135, elevation: ISO_ELEVATION },
  'iso ne': { azimuth: -135, elevation: ISO_ELEVATION },
};

/** The canonical name of a written one (`Iso NE`, `isometric`, `iso-ne`), or null. */
export function namedView(text: string): string | null {
  const t = text.trim().toLowerCase().replace(/[-_]+/g, ' ').replace(/\s+/g, ' ');
  const s = t === 'isometric' ? 'iso' : t.replace(/^isometric /, 'iso ');
  return NAMED_VIEWS.includes(s) ? s : null;
}

/** The azimuth and elevation of a named view (project north). Null for a name that is not one. */
export function namedAngles(name: string): { azimuth: number; elevation: number } | null {
  const n = namedView(name);
  if (!n) return null;
  return { ...NAMED[n === 'iso' ? 'iso se' : n]! };
}

/** The camera of a named view that fits `box` (project north, or `o.north`). Null for a name that is not one. */
export function named(name: string, box: Box, fov = 50, aspect = 16 / 9, o: FitOptions & NorthOption = {}): Pose | null {
  const a = namedAngles(name);
  if (!a) return null;
  const nOff = offsetOf(o);
  // a named direction is a direction of the project (the cube's faces), so a true-north offset cancels
  return frameBox(box, fov, aspect, { azimuth: a.azimuth + nOff, elevation: a.elevation }, o);
}
