// Overhead view: what the plan is made from. Pure (no DOM, no three.js); works on the element records, so the viewer and `xray run` read the
// same thing. Tested in tests/issues-overhead.test.ts.
//
// `prepareFootprints` turns the bounds of every element into plan rectangles once per scene and sorts the classes into four kinds: slab (slabs,
// roofs, coverings, footings), wall (walls, columns, beams, stairs, doors, windows), equipment (everything else) and line (pipe, duct and cable
// segments). Spaces, openings, annotations, grids and the site are left out. The outlines that are drawn from this are made in
// overheadShapes.ts (from the hulls of overheadHull.ts); `FootStats` says what was simplified, so the export can print it.

import type { ElementRecord } from '../types';

export type FootKind = 'slab' | 'wall' | 'equip' | 'line';
export const FOOT_KINDS: readonly FootKind[] = ['slab', 'wall', 'equip', 'line'];

export const DEFAULT_MAX_RECTS = 6000;

const SKIP = /^ifc(space|opening|annotation|grid|site|geographic|virtual|project|zone|group|systemfurniture$|building$|buildingstorey|spatial|alignment|civil)/i;
const SLAB = /^ifc(slab|roof|covering|footing|pavement|course|earthworks|kerb|plate$)/i;
const WALL = /^ifc(wall|curtainwall|column|beam|member|stair|ramp|railing|door|window|reinforc|pile|chimney|shading|bearing|tendon)/i;
const LINE = /(segment|cablecarriersegment|distributionflow)/i;

/**
 * Classes that say what the building is even when a model is not built from walls and slabs: proxies, parts, members, plates, columns, beams, curtain
 * walls and the usual structure and envelope. The cutaway plan draws these as light outlines where the usual classes do not cover the footprint
 * (overheadContext.ts). MEP, furniture and the like are not here.
 */
const CONTEXT = /^ifc(buildingelementproxy|buildingelementpart|member|plate|column|beam|curtainwall|wall|slab|roof|covering|footing|stair|railing)/i;

/** The layer of an element class, or null for a class that is not drawn. */
export function footKind(ifcClass: string): FootKind | null {
  if (SKIP.test(ifcClass)) return null;
  if (LINE.test(ifcClass) && /^ifc(pipe|duct|cable|flowsegment|conduit)/i.test(ifcClass)) return 'line';
  if (SLAB.test(ifcClass)) return 'slab';
  if (WALL.test(ifcClass)) return 'wall';
  return 'equip';
}

/** [minx, miny, maxx, maxy], metres, IFC project frame (x east, y north). */
export type Rect = [number, number, number, number];

/** The elements of a model as plan rectangles: made once per scene (`prepareFootprints`), then selected by region. */
export interface PreparedPlan {
  n: number;
  /** minx, miny, maxx, maxy per element. */
  rect: Float64Array;
  /** IFC z (metres) of the bottom and top per element. */
  z: Float64Array;
  /** Index into FOOT_KINDS, 255 for an element that is not drawn. */
  kind: Uint8Array;
  /** The element's colour, r, g, b (0..255) per element. */
  rgb: Uint8Array;
  /** 1 for an element of a class that tells what the building is (`CONTEXT`), drawn as a light outline when the usual classes leave the footprint bare. */
  ctx: Uint8Array;
}

const prepared = new WeakMap<object, PreparedPlan>();

/**
 * Convert the bounds (viewer frame, Y up, IFC north is -Z, `shift` is the model's origin shift) of every element once. Elements without
 * finite bounds are not drawn. Cached on the `elements` array, so a second call is free.
 */
export function prepareFootprints(elements: readonly ElementRecord[], shift: readonly [number, number, number]): PreparedPlan {
  const hit = prepared.get(elements);
  if (hit) return hit;
  const n = elements.length;
  const rect = new Float64Array(n * 4);
  const z = new Float64Array(n * 2);
  const kind = new Uint8Array(n).fill(255);
  const rgb = new Uint8Array(n * 3);
  const ctx = new Uint8Array(n);
  const memo = new Map<string, number>();
  for (let i = 0; i < n; i++) {
    const e = elements[i]!;
    const b = e.bounds;
    if (!b || (b[0] === 0 && b[1] === 0 && b[2] === 0 && b[3] === 0 && b[4] === 0 && b[5] === 0) || !(b[0]! <= b[3]!) || !Number.isFinite(b[0]! + b[1]! + b[2]! + b[3]! + b[4]! + b[5]!)) continue;
    let k = memo.get(e.ifcClass);
    if (k === undefined) {
      const fk = footKind(e.ifcClass);
      k = fk === null ? 255 : FOOT_KINDS.indexOf(fk);
      memo.set(e.ifcClass, k);
    }
    if (k === 255) continue;
    kind[i] = k;
    if (CONTEXT.test(e.ifcClass)) ctx[i] = 1;
    const c = e.color;
    if (c) for (let j = 0; j < 3; j++) rgb[i * 3 + j] = Math.max(0, Math.min(255, Math.round((c[j] ?? 0.7) * 255)));
    else rgb.fill(180, i * 3, i * 3 + 3);
    rect[i * 4] = b[0]! + shift[0];
    rect[i * 4 + 1] = -b[5]! + shift[1];
    rect[i * 4 + 2] = b[3]! + shift[0];
    rect[i * 4 + 3] = -b[2]! + shift[1];
    z[i * 2] = b[1]! + shift[2];
    z[i * 2 + 1] = b[4]! + shift[2];
  }
  const out = { n, rect, z, kind, rgb, ctx };
  prepared.set(elements, out);
  return out;
}

export interface FootStats {
  /** Elements offered (inside the region, a drawn class). */
  input: number;
  /** Dropped because they are under a pixel. */
  tiny: number;
  /** Dropped as equal to a shape already there. */
  duplicate: number;
  /** Shapes drawn. */
  drawn: number;
  /** The smallest parts left out for the cap. */
  small: number;
  /** Outlines simplified further to stay under the point budget. */
  simplified: number;
  cap: number;
  ms: number;
  /** Other building elements drawn as light outlines because the usual classes left the footprint bare (overheadContext.ts). */
  context?: number;
}
