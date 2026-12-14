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
//      exterior wall's or facade piece's bounds, else their face on the outline like a wall.
//   5. Facade pieces: IfcMember, IfcPlate, IfcBuildingElementPart and IfcBuildingElementProxy (curtain-wall frames and glass, cladding, or a model
//      whose facade is all proxies). Their own IsExternal first; a part with an aggregate parent in the model (relations `parts`) follows that
//      parent; otherwise the wall rule: a face on the outline. They also widen the outline (a curtain wall stands outside its walls), but only
//      the pieces that touch the building (in plan, within about a metre of a wall or slab, directly or through other pieces), so a fence,
//      a survey marker or a lone proxy far off does not stretch it. Walls are judged against the walls-only outline as before and against
//      the wider one, so adding facade pieces never takes an outer wall away.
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

export type ExteriorKind = 'wall' | 'roof' | 'slab' | 'covering' | 'opening' | 'facade' | 'none';
export type ExteriorSource = 'property' | 'geometry' | 'host' | 'type' | 'none';

export interface ExteriorOptions {
  /** How near the outline a wall face must be, m. Default 0.15. */
  tolerance?: number;
  /** [filler, host] pairs (SceneModel.relations.hosts): a window or door and the wall it sits in. */
  hosts?: ReadonlyArray<readonly [number, number]>;
  /** [part, parent] pairs (SceneModel.relations.parts): an element and the element it is aggregated into (IfcRelAggregates). */
  parts?: ReadonlyArray<readonly [number, number]>;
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
  /** Facade pieces (members, plates, parts, proxies) that are on the outside, and all of those that are candidates. */
  readonly outerFacade: readonly number[];
  readonly facade: readonly number[];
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
/** Pieces of a facade that are not walls: curtain-wall frames and glass, cladding parts, or a facade modelled as proxies. */
const FACADE = new Set(['IfcMember', 'IfcPlate', 'IfcBuildingElementPart', 'IfcBuildingElementProxy']);

export const WALL_CLASSES: readonly string[] = [...WALLS];
export const OPENING_CLASSES: readonly string[] = [...OPENINGS];

export const FACADE_CLASSES: readonly string[] = [...FACADE];
export const isFacadeClass = (c: string): boolean => FACADE.has(c);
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

/** A flat piece (a tile, a membrane, a kerb, a road marking): at least 25 cm across in both plan directions and lower than that. It lies in the floor or the ground, it is not an upright face; a thin horizontal bar (a transom) is not flat. */
const flat = (b: Box6): boolean => {
  const side = Math.min(b[3] - b[0], b[5] - b[2]);
  return side >= 0.25 && b[4] - b[1] < side;
};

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
  // model with no walls uses its floor slabs. A second, wider set also takes the facade pieces that touch the building.
  const hasWalls = elements.some((e) => WALLS.has(e.ifcClass));
  const struct = (e: ExteriorElement): boolean => (hasWalls ? WALLS.has(e.ifcClass) : SLABS.has(e.ifcClass) && predefined(e) !== 'ROOF');
  const admitted = admitFacade(elements, struct);
  const hulls = {
    narrow: { all: [] as Pt[], perStorey: new Map<number, Pt[]>() },
    wide: { all: [] as Pt[], perStorey: new Map<number, Pt[]>() },
  };
  let top = -Infinity;
  for (let i = 0; i < n; i++) {
    const e = elements[i]!;
    const isStruct = struct(e);
    if (!isStruct && !(admitted[i] && !flat(e.bounds))) continue;
    const cs = corners(e.bounds);
    const sets = isStruct ? [hulls.narrow, hulls.wide] : [hulls.wide];
    for (const h of sets) {
      h.all.push(...cs);
      const s = e.storey;
      if (s !== null && s !== undefined) {
        let l = h.perStorey.get(s);
        if (!l) h.perStorey.set(s, (l = []));
        l.push(...cs);
      }
    }
  }
  for (const e of elements) if (WALLS.has(e.ifcClass) || SLABS.has(e.ifcClass) || e.ifcClass === 'IfcRoof') top = Math.max(top, e.bounds[4]);
  const outlines = (h: { all: Pt[]; perStorey: Map<number, Pt[]> }): { footprint: Pt[]; storeyHull: Map<number, Pt[]> } => {
    const footprint = convexHull(h.all);
    const storeyHull = new Map<number, Pt[]>();
    for (const [s, pts] of h.perStorey) {
      const hh = convexHull(pts);
      // a storey whose outline is much smaller than the building's (a lone wall, a stair core) is not a footprint: use the building's
      if (hh.length >= 3 && area(hh) >= 0.25 * area(footprint)) storeyHull.set(s, hh);
    }
    return { footprint, storeyHull };
  };
  const narrow = outlines(hulls.narrow);
  const wide = hasFacade(elements) ? outlines(hulls.wide) : narrow;
  const footprint = wide.footprint.length >= 3 ? wide.footprint : narrow.footprint;
  /** Is the box on the outline of its storey, by the walls-only outline or the wider one? */
  const onOutline = (e: ExteriorElement, tolerance: number): boolean => {
    const key = e.storey !== null && e.storey !== undefined ? e.storey : undefined;
    for (const o of narrow === wide ? [narrow] : [narrow, wide]) {
      const hull = (key !== undefined ? o.storeyHull.get(key) : undefined) ?? o.footprint;
      if (hull.length >= 3 && wallOnOutline(e.bounds, hull, tolerance)) return true;
    }
    return false;
  };

  const walls: number[] = [];
  const outerWalls: number[] = [];
  const roofs: number[] = [];
  const outerSlabs: number[] = [];
  const outerCoverings: number[] = [];
  const facade: number[] = [];
  const outerFacade: number[] = [];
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
      ext = onOutline(e, tol);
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

  // facade pieces: their own IsExternal, else the parent they are aggregated into, else the wall rule (a face on the outline)
  const parentOf = new Map<number, number>();
  for (const [part, parent] of opts.parts ?? []) if (part !== parent) parentOf.set(part, parent);
  const done = new Uint8Array(n);
  const settleFacade = (i: number, depth: number): ExteriorInfo => {
    const e = elements[i]!;
    if (done[i] || !FACADE.has(e.ifcClass)) return info[i]!;
    done[i] = 1;
    facade.push(e.id);
    let r: ExteriorInfo;
    const p = isExternalProperty(e.props);
    const pi = parentOf.has(e.id) ? byId.get(parentOf.get(e.id)!) : undefined;
    if (p !== undefined) r = { kind: 'facade', exterior: p, source: 'property' };
    else if (pi !== undefined && pi !== i && depth < 8) {
      const up = FACADE.has(elements[pi]!.ifcClass) ? settleFacade(pi, depth + 1) : info[pi]!;
      r = up.kind === 'none' ? geometryFacade(e, i) : { kind: up.kind === 'wall' ? 'facade' : up.kind, exterior: up.exterior, source: 'host' };
    } else r = geometryFacade(e, i);
    info[i] = r;
    if (r.exterior) {
      if (r.kind === 'roof') roofs.push(e.id);
      else if (r.kind === 'slab') outerSlabs.push(e.id);
      else if (r.kind === 'covering') outerCoverings.push(e.id);
      else outerFacade.push(e.id);
    }
    return r;
  };
  const exposure = makeExposure(elements, (e) => {
    const key = e.storey !== null && e.storey !== undefined ? e.storey : undefined;
    return (key !== undefined ? wide.storeyHull.get(key) : undefined) ?? wide.footprint;
  });
  const geometryFacade = (e: ExteriorElement, i: number): ExteriorInfo => {
    const ext = admitted[i] === 1 && !flat(e.bounds) && (onOutline(e, tol) || exposure(e, parentOf.get(e.id)));
    return { kind: 'facade', exterior: ext, source: ext ? 'geometry' : 'none' };
  };
  for (let i = 0; i < n; i++) settleFacade(i, 0);
  facade.sort((x, y) => x - y);
  for (const list of [roofs, outerSlabs, outerCoverings, outerFacade]) list.sort((x, y) => x - y);

  // windows and doors follow their wall
  const hostOf = new Map<number, number>();
  for (const [filler, host] of opts.hosts ?? []) hostOf.set(filler, host);
  const outerWallBoxes = [...outerWalls, ...outerFacade].map((id) => at(id)!.bounds);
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
        ext = outerWallBoxes.some((b) => inside(b, c, 0.05)) || onOutline(e, tol);
        source = ext ? 'geometry' : 'none';
      }
      inWall = ext || elements.some((w) => WALLS.has(w.ifcClass) && inside(w.bounds, center(e.bounds), 0.05));
    }
    info[i] = { kind: 'opening', exterior: ext, source };
    if (ext) outerOpenings.push(e.id);
    if (inWall) wallOpenings.push(e.id);
  }

  return { info, walls, outerWalls, roofs, outerSlabs, outerCoverings, outerFacade, facade, openings, outerOpenings, wallOpenings, footprint };
}

const hasFacade = (elements: readonly ExteriorElement[]): boolean => elements.some((e) => FACADE.has(e.ifcClass));

/** How far outside the outline of its walls a facade piece may be centred: at least this many metres, or this share of the walls' diagonal. */
const FACADE_REACH_MIN = 15;
const FACADE_REACH_SHARE = 0.6;

/**
 * Which facade pieces may widen the outline: those whose place in plan is joined to a wall (or floor slab) through a chain of elements that
 * are less than about a metre apart. A fence panel across a car park, a survey marker or a lone proxy is joined to nothing and stays out.
 * With no walls or slabs at all, the largest joined group of pieces is the building.
 */
function admitFacade(elements: readonly ExteriorElement[], anchor: (e: ExteriorElement) => boolean): Uint8Array {
  const n = elements.length;
  const out = new Uint8Array(n);
  if (!hasFacade(elements)) return out;
  let x0 = Infinity, z0 = Infinity, x1 = -Infinity, z1 = -Infinity;
  const live: number[] = [];
  for (let i = 0; i < n; i++) {
    const b = elements[i]!.bounds;
    if (!b.every(Number.isFinite) || b[3] < b[0] || b[5] < b[2]) continue;
    live.push(i);
    x0 = Math.min(x0, b[0]); x1 = Math.max(x1, b[3]); z0 = Math.min(z0, b[2]); z1 = Math.max(z1, b[5]);
  }
  if (live.length === 0) return out;
  // 1 m cells, coarser for a very large site so an element covers a bounded number of cells
  const cell = Math.max(1, Math.max(x1 - x0, z1 - z0) / 300);
  const grow = Math.min(0.5, cell / 2);
  const parent = new Int32Array(n).map((_, i) => i);
  const find = (a: number): number => {
    while (parent[a] !== a) a = parent[a] = parent[parent[a]!]!;
    return a;
  };
  const owner = new Map<number, number>();
  const W = Math.ceil((x1 - x0) / cell) + 3;
  for (const i of live) {
    const b = elements[i]!.bounds;
    const ca = Math.floor((b[0] - grow - x0) / cell) + 1;
    const cb = Math.floor((b[3] + grow - x0) / cell) + 1;
    const ra = Math.floor((b[2] - grow - z0) / cell) + 1;
    const rb = Math.floor((b[5] + grow - z0) / cell) + 1;
    for (let r = ra; r <= rb; r++) for (let c = ca; c <= cb; c++) {
      const k = r * W + c;
      const o = owner.get(k);
      if (o === undefined) owner.set(k, i);
      else {
        const p = find(o), q = find(i);
        if (p !== q) parent[p] = q;
      }
    }
  }
  const anchored = new Set<number>();
  const count = new Map<number, number>();
  for (const i of live) {
    const r = find(i);
    if (anchor(elements[i]!)) anchored.add(r);
    if (FACADE.has(elements[i]!.ifcClass)) count.set(r, (count.get(r) ?? 0) + 1);
  }
  if (anchored.size === 0) {
    let best = -1, bc = 0;
    for (const [r, c] of count) if (c > bc) { best = r; bc = c; }
    if (best >= 0) anchored.add(best);
  }
  // and within reach of the walls (or slabs): a kerb, a fence or a marker across the site is joined to the building through the ground, not part of it
  const core: Pt[] = [];
  for (const i of live) if (anchor(elements[i]!)) core.push(...corners(elements[i]!.bounds));
  const hull = convexHull(core);
  let reach = Infinity;
  if (hull.length >= 3) {
    let hx0 = Infinity, hz0 = Infinity, hx1 = -Infinity, hz1 = -Infinity;
    for (const [x, z] of hull) { hx0 = Math.min(hx0, x); hx1 = Math.max(hx1, x); hz0 = Math.min(hz0, z); hz1 = Math.max(hz1, z); }
    reach = Math.max(FACADE_REACH_MIN, FACADE_REACH_SHARE * Math.hypot(hx1 - hx0, hz1 - hz0));
  }
  for (const i of live) {
    const e = elements[i]!;
    if (!FACADE.has(e.ifcClass) || !anchored.has(find(i))) continue;
    if (hull.length >= 3 && -hullDistance(hull, (e.bounds[0] + e.bounds[3]) / 2, (e.bounds[2] + e.bounds[5]) / 2) > reach) continue;
    out[i] = 1;
  }
  return out;
}

/** How far inside the outline a facade piece may sit and still count as the skin, and how far outside, m. */
const SKIN_IN = 3;
const SKIN_OUT = 0.5;

/**
 * "Is this piece on the skin?" for a building whose outline is not convex (the convex hull then passes outside the glass of a recessed
 * facade). The piece must lie within `SKIN_IN` of the outline, and from the middle of one of its four plan faces, at its mid height, a
 * line out of the building must meet no upright element on the way (a wall, a frame, a column, another facade piece). An interior piece
 * next to the glass meets the glass, so it is not the skin; the glass, the frames and a shading fin in front of it are.
 */
function makeExposure(
  elements: readonly ExteriorElement[],
  hullOf: (e: ExteriorElement) => readonly Pt[],
): (e: ExteriorElement, parentId?: number) => boolean {
  const blockers: ExteriorElement[] = [];
  const cellsOf = new Map<number, number[]>();
  const CELL = 2;
  const key = (c: number, r: number): number => r * 100003 + c;
  for (const e of elements) {
    const b = e.bounds;
    if (!(WALLS.has(e.ifcClass) || FACADE.has(e.ifcClass) || e.ifcClass === 'IfcColumn' || e.ifcClass === 'IfcBeam')) continue;
    if (!b.every(Number.isFinite) || flat(b) || b[3] - b[0] > 400 || b[5] - b[2] > 400) continue;
    const bi = blockers.length;
    blockers.push(e);
    for (let r = Math.floor(b[2] / CELL); r <= Math.floor(b[5] / CELL); r++) for (let c = Math.floor(b[0] / CELL); c <= Math.floor(b[3] / CELL); c++) {
      const k = key(c, r);
      const l = cellsOf.get(k);
      if (l) l.push(bi);
      else cellsOf.set(k, [bi]);
    }
  }
  const DIRS: ReadonlyArray<readonly [number, number]> = [[1, 0], [-1, 0], [0, 1], [0, -1]];
  return (e, parentId) => {
    const hull = hullOf(e);
    const b = e.bounds;
    if (hull.length < 3 || !b.every(Number.isFinite)) return false;
    const cx = (b[0] + b[3]) / 2, cz = (b[2] + b[5]) / 2, y = (b[1] + b[4]) / 2;
    const near = hullDistance(hull, cx, cz);
    if (near > SKIN_IN + Math.max(b[3] - b[0], b[5] - b[2]) / 2 || near < -SKIN_OUT - 1) return false;
    for (const [dx, dz] of DIRS) {
      const ox = dx > 0 ? b[3] : dx < 0 ? b[0] : cx;
      const oz = dz > 0 ? b[5] : dz < 0 ? b[2] : cz;
      // where the line leaves the outline (plus a little), at most SKIN_IN + 1 m out
      let t = 0;
      const maxT = SKIN_IN + SKIN_OUT + 1;
      while (t < maxT && hullDistance(hull, ox + dx * t, oz + dz * t) > 0) t += 0.25;
      if (t >= maxT) continue;
      const reach = t + SKIN_OUT;
      const ex = ox + dx * reach, ez = oz + dz * reach;
      let free = true;
      const seen = new Set<number>();
      const c0 = Math.floor(Math.min(ox, ex) / CELL), c1 = Math.floor(Math.max(ox, ex) / CELL);
      const r0 = Math.floor(Math.min(oz, ez) / CELL), r1 = Math.floor(Math.max(oz, ez) / CELL);
      for (let r = r0; r <= r1 && free; r++) for (let c = c0; c <= c1 && free; c++) {
        for (const bi of cellsOf.get(key(c, r)) ?? []) {
          if (seen.has(bi)) continue;
          seen.add(bi);
          const o = blockers[bi]!;
          if (o.id === e.id || o.id === parentId) continue;
          const ob = o.bounds;
          if (y < ob[1] - 0.05 || y > ob[4] + 0.05) continue;
          // distance along the line to the blocker's near face; a blocker that holds the line's start does not count
          const near1 = dx > 0 ? ob[0] - ox : dx < 0 ? ox - ob[3] : dz > 0 ? ob[2] - oz : oz - ob[5];
          if (near1 < 0.02 || near1 > reach) continue;
          const across = dx !== 0 ? oz : ox;
          const lo = dx !== 0 ? ob[2] : ob[0];
          const hi = dx !== 0 ? ob[5] : ob[3];
          if (across >= lo - 0.02 && across <= hi + 0.02) free = false;
        }
      }
      if (free) return true;
    }
    return false;
  };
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
export function exteriorOf(model: { elements: readonly ExteriorElement[]; relations?: { hosts?: ReadonlyArray<readonly [number, number]>; parts?: ReadonlyArray<readonly [number, number]> } }, opts: ExteriorOptions = {}): ExteriorAnalysis {
  const custom = opts.tolerance !== undefined;
  if (!custom) {
    const hit = cache.get(model.elements);
    if (hit) return hit;
  }
  const hosts = opts.hosts ?? model.relations?.hosts;
  const parts = opts.parts ?? model.relations?.parts;
  const a = analyseExterior(model.elements, { ...opts, ...(hosts ? { hosts } : {}), ...(parts ? { parts } : {}) });
  if (!custom) cache.set(model.elements, a);
  return a;
}
