// Overhead view: the outline of an element seen from above. Pure (no DOM, no three.js). The vertices of an element are projected onto the
// plan (x east, y north), their convex hull is taken and simplified to a few points: a cylinder becomes a disc, a rotated pipe a thin
// strip, a column a circle. Used by the viewer (the merged geometry) and by `xray run` (the arrays web-ifc read), both through
// `hullsFromVertices`. Tested in tests/issues-overhead-map.test.ts.
//
// Frame: a hull point is (x, -z) of the viewer frame, that is the plan frame minus the model's origin shift (kept small so that it fits a
// Float32 without losing millimetres on a georeferenced model). The consumer adds the shift.

/** The hulls of all elements of a model: element i has the points `pts[start[i] * 2 .. start[i + 1] * 2)` (x, y pairs). No points: no outline. */
export interface PlanHulls {
  n: number;
  start: Uint32Array;
  pts: Float32Array;
}

export const MAX_HULL_POINTS = 24;

/** The convex hull of flat x, y pairs, counter-clockwise, without a repeated first point and without collinear points. Fewer than three points: the points as they are. */
export function convexHull(xy: ArrayLike<number>): number[] {
  const n = xy.length >> 1;
  if (n < 3) return Array.from(xy);
  const idx: number[] = new Array(n);
  for (let i = 0; i < n; i++) idx[i] = i;
  idx.sort((a, b) => xy[a * 2]! - xy[b * 2]! || xy[a * 2 + 1]! - xy[b * 2 + 1]!);
  const cross = (o: number, a: number, b: number): number => (xy[a * 2]! - xy[o * 2]!) * (xy[b * 2 + 1]! - xy[o * 2 + 1]!) - (xy[a * 2 + 1]! - xy[o * 2 + 1]!) * (xy[b * 2]! - xy[o * 2]!);
  const h: number[] = [];
  for (let k = 0; k < n; k++) {
    const i = idx[k]!;
    while (h.length >= 2 && cross(h[h.length - 2]!, h[h.length - 1]!, i) <= 0) h.pop();
    h.push(i);
  }
  const lower = h.length + 1;
  for (let k = n - 2; k >= 0; k--) {
    const i = idx[k]!;
    while (h.length >= lower && cross(h[h.length - 2]!, h[h.length - 1]!, i) <= 0) h.pop();
    h.push(i);
  }
  h.pop();
  const out: number[] = [];
  for (const i of h) out.push(xy[i * 2]!, xy[i * 2 + 1]!);
  return out;
}

/** The polygon (flat x, y pairs) with at most `max` points: the point that adds the least area is removed first. */
export function simplifyHull(poly: readonly number[], max = MAX_HULL_POINTS): number[] {
  let n = poly.length >> 1;
  if (n <= max || n <= 3) return poly.slice();
  let pts = poly.slice();
  // very long outlines are thinned evenly first, so that the work stays small
  if (n > 256) {
    const keep = 256;
    const thin: number[] = [];
    for (let i = 0; i < keep; i++) { const j = Math.floor((i * n) / keep); thin.push(pts[j * 2]!, pts[j * 2 + 1]!); }
    pts = thin;
    n = keep;
  }
  const area = (a: number, b: number, c: number): number => Math.abs((pts[b * 2]! - pts[a * 2]!) * (pts[c * 2 + 1]! - pts[a * 2 + 1]!) - (pts[c * 2]! - pts[a * 2]!) * (pts[b * 2 + 1]! - pts[a * 2 + 1]!));
  const alive: number[] = Array.from({ length: n }, (_, i) => i);
  const cost: number[] = alive.map((_, i) => area((i + n - 1) % n, i, (i + 1) % n));
  while (alive.length > Math.max(max, 3)) {
    let best = 0;
    for (let k = 1; k < alive.length; k++) if (cost[alive[k]!]! < cost[alive[best]!]!) best = k;
    alive.splice(best, 1);
    const m = alive.length;
    for (const k of [(best + m - 1) % m, best % m]) cost[alive[k]!] = area(alive[(k + m - 1) % m]!, alive[k]!, alive[(k + 1) % m]!);
  }
  const out: number[] = [];
  for (const i of alive) out.push(pts[i * 2]!, pts[i * 2 + 1]!);
  return out;
}

/** Drop the points that lie strictly inside the octagon of the extreme points (they cannot be on the hull); keeps the sort small for meshes of many vertices. */
function thinPoints(xy: number[]): number[] {
  const n = xy.length >> 1;
  if (n <= 48) return xy;
  const dirs: Array<[number, number]> = [[1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0], [-1, -1], [0, -1], [1, -1]];
  const ext: number[] = [];
  for (const [dx, dy] of dirs) {
    let best = -Infinity;
    let at = 0;
    for (let i = 0; i < n; i++) { const v = xy[i * 2]! * dx + xy[i * 2 + 1]! * dy; if (v > best) { best = v; at = i; } }
    ext.push(xy[at * 2]!, xy[at * 2 + 1]!);
  }
  const out: number[] = [];
  for (let i = 0; i < n; i++) {
    const x = xy[i * 2]!;
    const y = xy[i * 2 + 1]!;
    let inside = true;
    for (let k = 0; k < 8 && inside; k++) {
      const ax = ext[k * 2]!;
      const ay = ext[k * 2 + 1]!;
      const bx = ext[((k + 1) % 8) * 2]!;
      const by = ext[((k + 1) % 8) * 2 + 1]!;
      if ((bx - ax) * (y - ay) - (by - ay) * (x - ax) <= 1e-9) inside = false;
    }
    if (!inside) out.push(x, y);
  }
  return out;
}

/** The outline of one set of vertices (flat x, y pairs): hull, then simplified. Fewer than three distinct points or no area: an empty outline. */
export function outlineOf(xy: number[], max = MAX_HULL_POINTS): number[] {
  const h = simplifyHull(convexHull(thinPoints(xy)), max);
  return h.length >= 6 ? h : [];
}

/**
 * The hulls of every element from vertex data: `position` (xyz per vertex, viewer frame, Y up) and `vertexRanges` ([start, count] per
 * element, in vertices). The point of a vertex on the plan is (x, -z).
 */
export function hullsFromVertices(position: ArrayLike<number>, vertexRanges: ArrayLike<number>, max = MAX_HULL_POINTS): PlanHulls {
  const n = vertexRanges.length >> 1;
  const start = new Uint32Array(n + 1);
  const chunks: number[][] = [];
  let total = 0;
  for (let i = 0; i < n; i++) {
    const s = vertexRanges[i * 2]!;
    const c = vertexRanges[i * 2 + 1]!;
    const xy: number[] = [];
    for (let v = s; v < s + c; v++) {
      const x = position[v * 3]!;
      const y = -position[v * 3 + 2]!;
      if (Number.isFinite(x) && Number.isFinite(y)) xy.push(x, y);
    }
    const o = xy.length >= 6 ? outlineOf(xy, max) : [];
    chunks.push(o);
    total += o.length >> 1;
    start[i + 1] = total;
  }
  const pts = new Float32Array(total * 2);
  let at = 0;
  for (const o of chunks) for (const v of o) pts[at++] = v;
  return { n, start, pts };
}

/** The viewer's merged geometry, as much of it as the hulls need (a structural type, so that this file has no three.js import). */
export interface MeshLike {
  geometry: { getAttribute(name: string): { array: ArrayLike<number> } };
  vertexRanges: ReadonlyArray<{ start: number; count: number }>;
}

const cache = new WeakMap<object, PlanHulls>();

/** The hulls of a loaded model's geometry, made once per geometry. */
export function hullsOfMesh(mesh: MeshLike): PlanHulls {
  const hit = cache.get(mesh);
  if (hit) return hit;
  const vr = new Uint32Array(mesh.vertexRanges.length * 2);
  mesh.vertexRanges.forEach((r, i) => { vr[i * 2] = r.start; vr[i * 2 + 1] = r.count; });
  const h = hullsFromVertices(mesh.geometry.getAttribute('position').array, vr);
  cache.set(mesh, h);
  return h;
}

// The command line keeps the arrays of the read model for as long as the scene lives and makes the hulls on first use.
const lazy = new WeakMap<object, () => PlanHulls>();
const lazyDone = new WeakMap<object, PlanHulls>();

/** Remember where the vertices of `scene` are (command line): the hulls are made when `hullsOfScene` first asks. */
export function keepVertices(scene: object, position: ArrayLike<number>, vertexRanges: ArrayLike<number>): void {
  lazy.set(scene, () => hullsFromVertices(position, vertexRanges));
}

/** The hulls of a scene whose vertices were kept, or null. */
export function hullsOfScene(scene: object): PlanHulls | null {
  const done = lazyDone.get(scene);
  if (done) return done;
  const make = lazy.get(scene);
  if (!make) return null;
  const h = make();
  lazyDone.set(scene, h);
  return h;
}
