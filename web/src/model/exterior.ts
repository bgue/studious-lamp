// Exterior detection: which elements are the outside of the building (outer walls, curtain walls, roofs, exterior slabs and coverings, and the
// windows and doors in them). Pure: it works on the element list of a model (ifcClass, bounds, storey, props) and the host relations, with no
// DOM and no three.js, so the viewer's See-through mode (src/plugins/seeThrough.ts) and the field-page exporter can share it.
//
// The rule per element, in this order:
//   1. The IFC property `IsExternal` (`Pset_WallCommon.IsExternal`, ...) when the element has one: it wins over the geometry, both ways.
//   2. Walls without it: the geometric fallback. A wall is exterior when one of its two faces lies on the outline of its storey's convex
//      footprint (within `tolerance`, 0.15 m by default) and the point just outside that face is outside the footprint.
//   3. Roofs: IfcRoof, an IfcSlab or IfcCovering of type ROOF/ROOFING, and (no property) the top slabs: a slab whose top is the top of the
//      building and that is not under another slab.
//   4. Windows and doors follow the wall they sit in (relations `hosts`); without a host, their own IsExternal, else their centre inside an
//      exterior wall's bounds.
// Viewer coordinates: Y is up, the footprint is in X and Z. Bounds are [minx, miny, minz, maxx, maxy, maxz].

export type Box6 = readonly [number, number, number, number, number, number];

/** What the module reads of an element (a subset of ElementRecord). */
export interface ExteriorElement {
  id: number;
  ifcClass: string;
  bounds: Box6;
  storey?: number | null;
  props?: Readonly<Record<string, string | number | boolean>>;
}

export type ExteriorKind = 'wall' | 'roof' | 'slab' | 'covering' | 'opening' | 'none';
export type ExteriorSource = 'property' | 'geometry' | 'host' | 'type' | 'none';

export interface ExteriorOptions {
  /** How near the outline a wall face must be, m. Default 0.15. */
  tolerance?: number;
  /** [filler, host] pairs (SceneModel.relations.hosts): a window or door and the wall it sits in. */
  hosts?: ReadonlyArray<readonly [number, number]>;
}

export interface ExteriorInfo {
  /** What the element is, as far as the envelope goes ('none' for everything else). */
  kind: ExteriorKind;
  /** True when the element is part of the outside: kind is not 'none' and it is exterior. */
  exterior: boolean;
  /** Why: the IFC property, the geometric fallback, the wall of a window, the element's type (ROOF) or nothing. */
  source: ExteriorSource;
}

export interface ExteriorAnalysis {
  readonly info: readonly ExteriorInfo[];
  /** Ids by group, each ascending. `walls`: every wall (exterior or not). `outerWalls`, `roofs`, `outerSlabs`, `outerCoverings`: the exterior ones. */
  readonly walls: readonly number[];
  readonly outerWalls: readonly number[];
  readonly roofs: readonly number[];
  readonly outerSlabs: readonly number[];
  readonly outerCoverings: readonly number[];
  /** Windows and doors (`openings`) and, of them, those in an exterior wall (`outerOpenings`) or in any wall (`wallOpenings`). */
  readonly openings: readonly number[];
  readonly outerOpenings: readonly number[];
  readonly wallOpenings: readonly number[];
  /** Footprint outline (convex hull, [x, z] pairs) of the building and of each storey, for tests and drawing. */
  readonly footprint: ReadonlyArray<readonly [number, number]>;
}

const WALLS = new Set(['IfcWall', 'IfcWallStandardCase', 'IfcWallElementedCase', 'IfcCurtainWall']);
const OPENINGS = new Set(['IfcWindow', 'IfcDoor']);
const SLABS = new Set(['IfcSlab']);

export const WALL_CLASSES: readonly string[] = [...WALLS];
export const OPENING_CLASSES: readonly string[] = [...OPENINGS];

export const isWallClass = (c: string): boolean => WALLS.has(c);
export const isOpeningClass = (c: string): boolean => OPENINGS.has(c);

function asBool(v: unknown): boolean | undefined {
  if (typeof v === 'boolean') return v;
  if (typeof v === 'number') return v === 1 ? true : v === 0 ? false : undefined;
  if (typeof v === 'string') {
    const s = v.trim().toLowerCase();
    if (s === 'true' || s === '.t.' || s === 'yes' || s === '1') return true;
    if (s === 'false' || s === '.f.' || s === 'no' || s === '0') return false;
  }
  return undefined;
}

/** The element's IsExternal (`<Pset>.IsExternal`, a `*Common` set first), or undefined when it has none. */
export function isExternalProperty(props: Readonly<Record<string, string | number | boolean>> | undefined): boolean | undefined {
  if (!props) return undefined;
  let found: boolean | undefined;
  for (const [k, v] of Object.entries(props)) {
    if (!/(^|\.)isexternal$/i.test(k)) continue;
    const b = asBool(v);
    if (b === undefined) continue;
    if (/common\./i.test(k)) return b;
    found ??= b;
  }
  return found;
}

const predefined = (e: ExteriorElement): string => String(e.props?.['Attr.PredefinedType'] ?? '').toUpperCase();

// ---------------------------------------------------------------- footprint

type Pt = readonly [number, number];

/** Convex hull of 2D points (Andrew's monotone chain), counter-clockwise, no repeated first point. */
export function convexHull(points: readonly Pt[]): Pt[] {
  const p = [...points].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  if (p.length < 3) return p;
  const cross = (o: Pt, a: Pt, b: Pt): number => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const lower: Pt[] = [];
  for (const q of p) {
    while (lower.length >= 2 && cross(lower[lower.length - 2]!, lower[lower.length - 1]!, q) <= 0) lower.pop();
    lower.push(q);
  }
  const upper: Pt[] = [];
  for (let i = p.length - 1; i >= 0; i--) {
    const q = p[i]!;
    while (upper.length >= 2 && cross(upper[upper.length - 2]!, upper[upper.length - 1]!, q) <= 0) upper.pop();
    upper.push(q);
  }
  lower.pop();
  upper.pop();
  return [...lower, ...upper];
}

/** Signed distance from a point to the hull: positive inside (distance to the nearest edge), negative outside. */
export function hullDistance(hull: readonly Pt[], x: number, z: number): number {
  const n = hull.length;
  if (n < 3) return -1;
  let inside = true;
  let best = Infinity;
  for (let i = 0; i < n; i++) {
    const a = hull[i]!;
    const b = hull[(i + 1) % n]!;
    const ex = b[0] - a[0];
    const ez = b[1] - a[1];
    const len = Math.hypot(ex, ez) || 1e-9;
    const side = (ex * (z - a[1]) - ez * (x - a[0])) / len; // > 0: left of the edge = inside for a CCW hull
    if (side < 0) inside = false;
    const t = Math.max(0, Math.min(1, ((x - a[0]) * ex + (z - a[1]) * ez) / (len * len)));
    const d = Math.hypot(x - (a[0] + t * ex), z - (a[1] + t * ez));
    if (d < best) best = d;
  }
  return inside ? best : -best;
}

function corners(b: Box6): Pt[] {
  return [[b[0], b[2]], [b[3], b[2]], [b[3], b[5]], [b[0], b[5]]];
}

/** Is a wall's face on the outline? Probes the middle of both faces across its thin side. */
function wallOnOutline(b: Box6, hull: readonly Pt[], tol: number): boolean {
  const dx = b[3] - b[0];
  const dz = b[5] - b[2];
  const thin = Math.min(dx, dz);
  const long = Math.max(dx, dz);
  const cx = (b[0] + b[3]) / 2;
  const cz = (b[2] + b[5]) / 2;
  const probe = (x: number, z: number, ox: number, oz: number): boolean => {
    // the face point must sit within tol of the outline; the point just outside the face must be outside (or on) the outline
    const face = hullDistance(hull, x, z);
    if (Math.abs(face) > tol) return false;
    return hullDistance(hull, x + ox * (tol + 0.02), z + oz * (tol + 0.02)) <= 0 || face <= 0.02;
  };
  if (long > 1.5 * thin) {
    // axis aligned and elongated: the faces are the two long sides
    if (dx >= dz) return probe(cx, b[2], 0, -1) || probe(cx, b[5], 0, 1);
    return probe(b[0], cz, -1, 0) || probe(b[3], cz, 1, 0);
  }
  // squat in plan (a column-like wall, or a diagonal wall whose box is not thin): any corner on the outline
  return corners(b).some(([x, z]) => Math.abs(hullDistance(hull, x, z)) <= tol);
}

// ---------------------------------------------------------------- analysis

const NONE: ExteriorInfo = { kind: 'none', exterior: false, source: 'none' };

export function analyseExterior(elements: readonly ExteriorElement[], opts: ExteriorOptions = {}): ExteriorAnalysis {
  const tol = opts.tolerance ?? 0.15;
  const n = elements.length;
  const info: ExteriorInfo[] = new Array<ExteriorInfo>(n).fill(NONE);
  const byId = new Map<number, number>();
  elements.forEach((e, i) => byId.set(e.id, i));
  const at = (id: number): ExteriorElement | undefined => {
    const i = byId.get(id);
    return i === undefined ? undefined : elements[i];
  };

  // footprints: the building's and one per storey, from the walls (roofs overhang and slabs may stick out, the walls are the envelope); a
  // model with no walls uses its floor slabs
  const hasWalls = elements.some((e) => WALLS.has(e.ifcClass));
  const struct = (e: ExteriorElement): boolean => (hasWalls ? WALLS.has(e.ifcClass) : SLABS.has(e.ifcClass) && predefined(e) !== 'ROOF');
  const all: Pt[] = [];
  const perStorey = new Map<number, Pt[]>();
  let top = -Infinity;
  for (const e of elements) {
    if (!struct(e)) continue;
    const cs = corners(e.bounds);
    all.push(...cs);
    const s = e.storey;
    if (s !== null && s !== undefined) {
      let l = perStorey.get(s);
      if (!l) perStorey.set(s, (l = []));
      l.push(...cs);
    }
  }
  for (const e of elements) if (WALLS.has(e.ifcClass) || SLABS.has(e.ifcClass) || e.ifcClass === 'IfcRoof') top = Math.max(top, e.bounds[4]);
  const footprint = convexHull(all);
  const storeyHull = new Map<number, Pt[]>();
  for (const [s, pts] of perStorey) {
    const h = convexHull(pts);
    // a storey whose outline is much smaller than the building's (a lone wall, a stair core) is not a footprint: use the building's
    if (h.length >= 3 && area(h) >= 0.25 * area(footprint)) storeyHull.set(s, h);
  }

  const walls: number[] = [];
  const outerWalls: number[] = [];
  const roofs: number[] = [];
  const outerSlabs: number[] = [];
  const outerCoverings: number[] = [];
  const openings: number[] = [];
  const outerOpenings: number[] = [];
  const wallOpenings: number[] = [];

  // walls
  for (let i = 0; i < n; i++) {
    const e = elements[i]!;
    if (!WALLS.has(e.ifcClass)) continue;
    walls.push(e.id);
    const p = isExternalProperty(e.props);
    let ext: boolean;
    let source: ExteriorSource;
    if (p !== undefined) {
      ext = p;
      source = 'property';
    } else {
      const hull = (e.storey !== null && e.storey !== undefined ? storeyHull.get(e.storey) : undefined) ?? footprint;
      ext = hull.length >= 3 && wallOnOutline(e.bounds, hull, tol);
      source = 'geometry';
    }
    info[i] = { kind: 'wall', exterior: ext, source };
    if (ext) outerWalls.push(e.id);
  }

  // roofs, slabs, coverings
  const slabs = elements.filter((e) => SLABS.has(e.ifcClass));
  for (let i = 0; i < n; i++) {
    const e = elements[i]!;
    const pre = predefined(e);
    if (e.ifcClass === 'IfcRoof' || (SLABS.has(e.ifcClass) && pre === 'ROOF')) {
      info[i] = { kind: 'roof', exterior: true, source: 'type' };
      roofs.push(e.id);
    } else if (SLABS.has(e.ifcClass)) {
      const p = isExternalProperty(e.props);
      if (p !== undefined) {
        info[i] = { kind: 'slab', exterior: p, source: 'property' };
        if (p) outerSlabs.push(e.id);
      } else if (pre === 'BASESLAB') {
        info[i] = { kind: 'slab', exterior: true, source: 'type' };
        outerSlabs.push(e.id);
      } else if (isTopSlab(e, slabs, top, tol)) {
        info[i] = { kind: 'roof', exterior: true, source: 'geometry' };
        roofs.push(e.id);
      } else info[i] = { kind: 'slab', exterior: false, source: 'none' };
    } else if (e.ifcClass === 'IfcCovering') {
      const p = isExternalProperty(e.props);
      const roofing = pre === 'ROOFING' || pre === 'CLADDING' || pre === 'ROOF';
      const ext = p ?? roofing;
      info[i] = { kind: 'covering', exterior: ext, source: p !== undefined ? 'property' : roofing ? 'type' : 'none' };
      if (ext) outerCoverings.push(e.id);
    }
  }

  // windows and doors follow their wall
  const hostOf = new Map<number, number>();
  for (const [filler, host] of opts.hosts ?? []) hostOf.set(filler, host);
  const outerWallBoxes = outerWalls.map((id) => at(id)!.bounds);
  for (let i = 0; i < n; i++) {
    const e = elements[i]!;
    if (!OPENINGS.has(e.ifcClass)) continue;
    openings.push(e.id);
    const h = hostOf.get(e.id);
    const host = h === undefined ? undefined : at(h);
    let ext: boolean;
    let source: ExteriorSource;
    let inWall = false;
    if (host && WALLS.has(host.ifcClass)) {
      ext = info[byId.get(host.id)!]!.exterior;
      source = 'host';
      inWall = true;
    } else {
      const p = isExternalProperty(e.props);
      if (p !== undefined) {
        ext = p;
        source = 'property';
      } else {
        const c = center(e.bounds);
        ext = outerWallBoxes.some((b) => inside(b, c, 0.05));
        source = ext ? 'geometry' : 'none';
      }
      inWall = ext || elements.some((w) => WALLS.has(w.ifcClass) && inside(w.bounds, center(e.bounds), 0.05));
    }
    info[i] = { kind: 'opening', exterior: ext, source };
    if (ext) outerOpenings.push(e.id);
    if (inWall) wallOpenings.push(e.id);
  }

  return { info, walls, outerWalls, roofs, outerSlabs, outerCoverings, openings, outerOpenings, wallOpenings, footprint };
}

function area(h: readonly Pt[]): number {
  let a = 0;
  for (let i = 0; i < h.length; i++) {
    const p = h[i]!;
    const q = h[(i + 1) % h.length]!;
    a += p[0] * q[1] - q[0] * p[1];
  }
  return Math.abs(a) / 2;
}

const center = (b: Box6): [number, number, number] => [(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2];
const inside = (b: Box6, c: readonly [number, number, number], m: number): boolean =>
  c[0] >= b[0] - m && c[0] <= b[3] + m && c[1] >= b[1] - m && c[1] <= b[4] + m && c[2] >= b[2] - m && c[2] <= b[5] + m;

/** A slab with no IsExternal that is the roof: its top is the top of the building (within tolerance) and no other slab lies above its middle. */
function isTopSlab(e: ExteriorElement, slabs: readonly ExteriorElement[], top: number, tol: number): boolean {
  const b = e.bounds;
  if (b[4] < top - Math.max(tol, 0.3)) return false;
  const cx = (b[0] + b[3]) / 2;
  const cz = (b[2] + b[5]) / 2;
  for (const s of slabs) {
    if (s.id === e.id) continue;
    const o = s.bounds;
    if (o[1] >= b[4] - 1e-6 && cx >= o[0] && cx <= o[3] && cz >= o[2] && cz <= o[5]) return false;
  }
  return true;
}

// ---------------------------------------------------------------- cache

const cache = new WeakMap<object, ExteriorAnalysis>();

/** The analysis of a model, cached on the model's element array (a new array, such as a reloaded model, is analysed again). */
export function exteriorOf(model: { elements: readonly ExteriorElement[]; relations?: { hosts?: ReadonlyArray<readonly [number, number]> } }, opts: ExteriorOptions = {}): ExteriorAnalysis {
  const custom = opts.tolerance !== undefined;
  if (!custom) {
    const hit = cache.get(model.elements);
    if (hit) return hit;
  }
  const hosts = opts.hosts ?? model.relations?.hosts;
  const a = analyseExterior(model.elements, { ...opts, ...(hosts ? { hosts } : {}) });
  if (!custom) cache.set(model.elements, a);
  return a;
}
