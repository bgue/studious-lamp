// Zone geometry (docs/design/script-extensions.md A.10, C.10): the shapes of `zone` and `route`, in the viewer frame (metres, Y up).
// Pure: no three.js, no DOM. The cue runner (runner.ts) turns the arrays into meshes; `inside zone` asks `contains` and `inCorridor`.
//
// Angles are the plan angles of IFC: degrees counter-clockwise from the +x axis seen from above, with y north. The viewer frame is
// (x, z, -y), so a plan direction of angle a points along (cos a, 0, -sin a) in the viewer.

export type V3 = [number, number, number];

/** A zone shape as the score carries it (src/anim/score.ts ZoneShape), for the part that needs no element references. */
export interface ZoneGeom {
  radius: number;
  /** Degrees, counter-clockwise from +x; absent: a full circle. */
  from?: number;
  to?: number;
  /** Metres: the hole of a ring. */
  inner?: number;
}

/** Where a zone stands: its centre in the plan (viewer x, z), its floor (viewer y) and the height of the prism (absent: unbounded when testing). */
export interface ZoneFrame {
  x: number;
  z: number;
  base: number;
  /** Metres. Used for drawing (default 0.2) and, when `bounded`, for testing. */
  height: number;
  /** The script gave `height`: elements outside [base, base + height] are not inside. */
  bounded: boolean;
}

/** The degrees of a swing as a pair `[from, to]` with `to - from` in (0, 360]; null for a full circle. */
export function sweepOf(g: Pick<ZoneGeom, 'from' | 'to'>): [number, number] | null {
  if (g.from === undefined && g.to === undefined) return null;
  const from = g.from ?? 0;
  let to = g.to ?? 360;
  let span = to - from;
  if (!(span > 0)) span = ((span % 360) + 360) % 360 || 360; // 200 to 20 sweeps the long way round
  if (span >= 360 - 1e-9) return null;
  to = from + span;
  return [from, to];
}

/** The plan angle, in degrees [0, 360), of the direction from (ax, az) to (px, pz) in the viewer frame. */
export function planAngle(ax: number, az: number, px: number, pz: number): number {
  const deg = (Math.atan2(-(pz - az), px - ax) * 180) / Math.PI;
  return ((deg % 360) + 360) % 360;
}

const inSweep = (a: number, sweep: [number, number]): boolean => {
  const [from, to] = sweep;
  let d = (((a - from) % 360) + 360) % 360;
  if (d > 360 - 1e-9) d = 0;
  return d <= to - from + 1e-9;
};

/** Is the plan point (px, pz) inside the shape standing at `frame`? Height is not looked at. */
export function containsPlan(g: ZoneGeom, f: Pick<ZoneFrame, 'x' | 'z'>, px: number, pz: number): boolean {
  const d = Math.hypot(px - f.x, pz - f.z);
  if (d > g.radius + 1e-9) return false;
  if (g.inner !== undefined && d < g.inner - 1e-9) return false;
  const sweep = sweepOf(g);
  if (!sweep || d < 1e-9) return true;
  return inSweep(planAngle(f.x, f.z, px, pz), sweep);
}

/** Does an element with these viewer bounds count as inside? Its centre in the plan, and its height range against the prism when the script gave a height. */
export function contains(g: ZoneGeom, f: ZoneFrame, b: readonly [number, number, number, number, number, number]): boolean {
  if (!containsPlan(g, f, (b[0] + b[3]) / 2, (b[2] + b[5]) / 2)) return false;
  if (!f.bounded) return true;
  return b[4] >= f.base - 1e-9 && b[1] <= f.base + f.height + 1e-9;
}

/** The distance from a plan point to the polyline, in metres. */
export function distanceToPolyline(pts: ReadonlyArray<readonly [number, number]>, px: number, pz: number): number {
  if (pts.length === 0) return Infinity;
  if (pts.length === 1) return Math.hypot(px - pts[0]![0], pz - pts[0]![1]);
  let best = Infinity;
  for (let i = 0; i + 1 < pts.length; i++) {
    const [ax, az] = pts[i]!;
    const [bx, bz] = pts[i + 1]!;
    const dx = bx - ax;
    const dz = bz - az;
    const len2 = dx * dx + dz * dz;
    const t = len2 < 1e-12 ? 0 : Math.max(0, Math.min(1, ((px - ax) * dx + (pz - az) * dz) / len2));
    best = Math.min(best, Math.hypot(px - (ax + t * dx), pz - (az + t * dz)));
  }
  return best;
}

/** Is the element's centre within half the width of the route? */
export function inCorridor(pts: ReadonlyArray<readonly [number, number]>, width: number, b: readonly [number, number, number, number, number, number]): boolean {
  return distanceToPolyline(pts, (b[0] + b[3]) / 2, (b[2] + b[5]) / 2) <= width / 2 + 1e-9;
}

// ---------------------------------------------------------------- meshes

export interface ShapeMesh {
  /** Triangles, three numbers per vertex (viewer frame, relative to the zone centre at the floor). */
  positions: Float32Array;
  /** Line segments of the outline on top of the prism, two vertices per segment. */
  outline: Float32Array;
  triangles: number;
}

/** Arc points at plan angles from..to (degrees) at radius r, as viewer (x, z) pairs, `n + 1` of them. */
function arc(r: number, from: number, to: number, n: number): Array<[number, number]> {
  const out: Array<[number, number]> = [];
  for (let i = 0; i <= n; i++) {
    const a = ((from + ((to - from) * i) / n) * Math.PI) / 180;
    out.push([r * Math.cos(a), -r * Math.sin(a)]);
  }
  return out;
}

/** Segments for an arc: one per 6 degrees at least, and enough that a long chord stays close to the circle. */
export function arcSegments(spanDeg: number): number {
  return Math.max(2, Math.ceil(Math.abs(spanDeg) / 6));
}

/**
 * A closed prism over a disc, a sector, a ring or a ring sector: top, bottom, the outer wall, the inner wall of a ring and the two
 * radial walls of a sector. A disc is the same with a small height.
 */
export function zoneMesh(g: ZoneGeom, height: number): ShapeMesh {
  const sweep = sweepOf(g);
  const from = sweep ? sweep[0] : 0;
  const to = sweep ? sweep[1] : 360;
  const inner = g.inner !== undefined && g.inner > 1e-9 && g.inner < g.radius ? g.inner : 0;
  const n = arcSegments(to - from);
  const O = arc(g.radius, from, to, n);
  const I = inner > 0 ? arc(inner, from, to, n) : O.map(() => [0, 0] as [number, number]);
  const tris: number[] = [];
  const tri = (a: V3, b: V3, c: V3): void => {
    tris.push(a[0], a[1], a[2], b[0], b[1], b[2], c[0], c[1], c[2]);
  };
  const p = (xz: [number, number], y: number): V3 => [xz[0], y, xz[1]];
  const quad = (a: V3, b: V3, c: V3, d: V3): void => {
    tri(a, b, c);
    tri(a, c, d);
  };
  for (let i = 0; i < n; i++) {
    // top and bottom faces; with no hole the inner points all sit at the centre, so one triangle of each pair is empty and left out
    if (inner > 0) {
      quad(p(I[i]!, height), p(O[i]!, height), p(O[i + 1]!, height), p(I[i + 1]!, height));
      quad(p(I[i]!, 0), p(I[i + 1]!, 0), p(O[i + 1]!, 0), p(O[i]!, 0));
    } else {
      tri(p(I[i]!, height), p(O[i]!, height), p(O[i + 1]!, height));
      tri(p(I[i]!, 0), p(O[i + 1]!, 0), p(O[i]!, 0));
    }
    quad(p(O[i]!, 0), p(O[i + 1]!, 0), p(O[i + 1]!, height), p(O[i]!, height));
    if (inner > 0) quad(p(I[i]!, 0), p(I[i]!, height), p(I[i + 1]!, height), p(I[i + 1]!, 0));
  }
  if (sweep) {
    quad(p(I[0]!, 0), p(O[0]!, 0), p(O[0]!, height), p(I[0]!, height));
    quad(p(I[n]!, 0), p(I[n]!, height), p(O[n]!, height), p(O[n]!, 0));
  }
  const lines: number[] = [];
  const seg = (a: V3, b: V3): void => {
    lines.push(a[0], a[1], a[2], b[0], b[1], b[2]);
  };
  for (let i = 0; i < n; i++) {
    seg(p(O[i]!, height), p(O[i + 1]!, height));
    if (inner > 0) seg(p(I[i]!, height), p(I[i + 1]!, height));
  }
  if (sweep) {
    seg(p(I[0]!, height), p(O[0]!, height));
    seg(p(I[n]!, height), p(O[n]!, height));
  }
  return { positions: new Float32Array(tris), outline: new Float32Array(lines), triangles: tris.length / 9 };
}

/**
 * A flat ribbon of the given width along a polyline of plan points (viewer x, z) at height y: one quad per piece, with the corners
 * mitred (the offset is capped at twice the half width so a sharp turn does not spike).
 */
export function routeRibbon(pts: ReadonlyArray<readonly [number, number]>, width: number, y: number): ShapeMesh {
  const clean: Array<[number, number]> = [];
  for (const q of pts) {
    const last = clean[clean.length - 1];
    if (!last || Math.hypot(q[0] - last[0], q[1] - last[1]) > 1e-9) clean.push([q[0], q[1]]);
  }
  if (clean.length < 2) return { positions: new Float32Array(0), outline: new Float32Array(0), triangles: 0 };
  const h = width / 2;
  const normal = (a: [number, number], b: [number, number]): [number, number] => {
    const dx = b[0] - a[0];
    const dz = b[1] - a[1];
    const l = Math.hypot(dx, dz) || 1;
    return [-dz / l, dx / l];
  };
  const left: Array<[number, number]> = [];
  const right: Array<[number, number]> = [];
  clean.forEach((q, i) => {
    const prev = i > 0 ? normal(clean[i - 1]!, q) : null;
    const next = i + 1 < clean.length ? normal(q, clean[i + 1]!) : null;
    let nx: number;
    let nz: number;
    let k = 1;
    if (prev && next) {
      nx = prev[0] + next[0];
      nz = prev[1] + next[1];
      const l = Math.hypot(nx, nz);
      if (l < 1e-9) {
        [nx, nz] = prev;
      } else {
        nx /= l;
        nz /= l;
        const cos = nx * prev[0] + nz * prev[1];
        k = Math.min(2, 1 / Math.max(cos, 1e-6));
      }
    } else [nx, nz] = (prev ?? next)!;
    left.push([q[0] + nx * h * k, q[1] + nz * h * k]);
    right.push([q[0] - nx * h * k, q[1] - nz * h * k]);
  });
  const tris: number[] = [];
  const v = (xz: [number, number]): V3 => [xz[0], y, xz[1]];
  const push = (a: V3, b: V3, c: V3): void => {
    tris.push(a[0], a[1], a[2], b[0], b[1], b[2], c[0], c[1], c[2]);
  };
  for (let i = 0; i + 1 < clean.length; i++) {
    push(v(left[i]!), v(right[i]!), v(right[i + 1]!));
    push(v(left[i]!), v(right[i + 1]!), v(left[i + 1]!));
  }
  const lines: number[] = [];
  for (const side of [left, right]) for (let i = 0; i + 1 < side.length; i++) lines.push(...v(side[i]!), ...v(side[i + 1]!));
  return { positions: new Float32Array(tris), outline: new Float32Array(lines), triangles: tris.length / 9 };
}

/** The area of a triangle list in the plan (for tests): the sum of |cross| / 2 of every triangle seen from above. */
export function planArea(positions: Float32Array): number {
  let s = 0;
  for (let i = 0; i + 8 < positions.length; i += 9) {
    const ax = positions[i]!;
    const az = positions[i + 2]!;
    const bx = positions[i + 3]!;
    const bz = positions[i + 5]!;
    const cx = positions[i + 6]!;
    const cz = positions[i + 8]!;
    s += Math.abs((bx - ax) * (cz - az) - (cx - ax) * (bz - az)) / 2;
  }
  return s;
}
