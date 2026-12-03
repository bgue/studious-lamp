// What the IFC readers keep of the spatial structure (docs/design/partitions.md, section 2): the pure half. No web-ifc, no three.js,
// so tests need no WASM and the Node CLIs can import it. The web-ifc half is `readSpatial` in ifcRaw.ts; the Python half is
// `spatial_block` in tools/ifc2glb.py. All three write the same sidecar block, `spatial` (an optional key; `xray-model/1` stays).
//
// Two shapes: `RawSpatial` (one file, keyed by express id, what the reader returns), `SpatialJson` (the sidecar block, keyed by
// dense element index: no GlobalId is written twice, so 50,000 contained elements cost about 6 bytes each) and `SpatialData` (the
// contract of partition/types.ts, keyed by GlobalId, built at load by `spatialFromJson`). Lengths are metres, IFC project frame.

import type { AlignmentRecord, ContainerHow, GridRecord, SpatialData, SpatialNode } from '../partition/types';

/** One file's spatial structure as the reader found it. Express ids are only meaningful inside the file. */
export interface RawSpatial {
  /** Ordered by express id; `parent` indexes this list. */
  nodes: SpatialNode[];
  /** [element express id, node index, how], exported elements only. */
  contained: Array<[number, number, ContainerHow]>;
  grids: GridRecord[];
  alignments: AlignmentRecord[];
  /** `elements` are express ids of exported elements. */
  groups: Array<{ guid: string; ifcClass: string; name: string; nodes: number[]; elements: number[] }>;
}

/** The sidecar block. Element numbers are the dense indices of the sidecar's `elements`. */
export interface SpatialJson {
  nodes: SpatialNode[];
  /** [node index, how, element indices]. */
  containers: Array<[number, ContainerHow, number[]]>;
  grids: GridRecord[];
  alignments: AlignmentRecord[];
  groups: Array<{ guid: string; ifcClass: string; name: string; nodes: number[]; elements: number[] }>;
}

const isFiniteNum = (n: unknown): n is number => typeof n === 'number' && Number.isFinite(n);

export function rawSpatialIsEmpty(s: RawSpatial): boolean {
  return s.nodes.length === 0 && s.grids.length === 0 && s.alignments.length === 0 && s.groups.length === 0;
}

// ---------------------------------------------------------------- merging files into the sidecar block

/**
 * The spatial structures of the files of a model (in file order) as one sidecar block. `indexOf` maps an express id of that file to the
 * final element index (the build's `eidByExpress`). Node parents are shifted; every node, grid and alignment gets its `file` when there
 * is more than one file; a group of the same GlobalId and class in two files becomes one. Undefined when nothing is spatial.
 */
export function mergeSpatial(parts: ReadonlyArray<{ spatial: RawSpatial; file: string; indexOf: ReadonlyMap<number, number> }>): SpatialJson | undefined {
  const out: SpatialJson = { nodes: [], containers: [], grids: [], alignments: [], groups: [] };
  const multi = parts.length > 1;
  const byNodeHow = new Map<string, number[]>();
  const groupAt = new Map<string, number>();
  for (const { spatial: s, file, indexOf } of parts) {
    const base = out.nodes.length;
    for (const n of s.nodes) {
      const node: SpatialNode = { ...n, parent: n.parent >= 0 ? n.parent + base : -1 };
      if (multi) node.file = file;
      out.nodes.push(node);
    }
    for (const [eid, ni, how] of s.contained) {
      const e = indexOf.get(eid);
      if (e === undefined) continue;
      const key = `${ni + base}:${how}`;
      let list = byNodeHow.get(key);
      if (!list) { byNodeHow.set(key, (list = [])); out.containers.push([ni + base, how, list]); }
      list.push(e);
    }
    for (const g of s.grids) out.grids.push(multi ? { ...g, file } : g);
    for (const a of s.alignments) out.alignments.push(multi ? { ...a, file } : a);
    for (const g of s.groups) {
      const elements: number[] = [];
      for (const x of g.elements) { const e = indexOf.get(x); if (e !== undefined) elements.push(e); }
      const nodes = g.nodes.map((n) => n + base);
      if (elements.length === 0 && nodes.length === 0) continue;
      const key = `${g.ifcClass}|${g.guid}`;
      const at = g.guid ? groupAt.get(key) : undefined;
      if (at !== undefined) {
        const t = out.groups[at]!;
        t.nodes.push(...nodes);
        for (const e of elements) if (!t.elements.includes(e)) t.elements.push(e);
      } else {
        if (g.guid) groupAt.set(key, out.groups.length);
        out.groups.push({ guid: g.guid, ifcClass: g.ifcClass, name: g.name, nodes, elements });
      }
    }
  }
  if (out.nodes.length === 0 && out.grids.length === 0 && out.alignments.length === 0 && out.groups.length === 0) return undefined;
  return out;
}

// ---------------------------------------------------------------- sidecar block -> SpatialData

const HOW: readonly ContainerHow[] = ['contained', 'aggregate', 'referenced'];
const str = (v: unknown, max = 500): string => (typeof v === 'string' ? v.slice(0, max) : '');

function cleanAxis(a: unknown): { tag: string; a: [number, number]; b: [number, number] } | null {
  const r = a as { tag?: unknown; a?: unknown; b?: unknown } | null;
  if (!r || typeof r !== 'object' || !Array.isArray(r.a) || !Array.isArray(r.b)) return null;
  const pa = r.a as unknown[], pb = r.b as unknown[];
  if (pa.length !== 2 || pb.length !== 2 || ![...pa, ...pb].every(isFiniteNum)) return null;
  return { tag: str(r.tag, 80), a: [pa[0] as number, pa[1] as number], b: [pb[0] as number, pb[1] as number] };
}

/**
 * The sidecar block as the model's `SpatialData`, tolerant: a malformed part is dropped, never thrown on. `globalIds[i]` is the GlobalId
 * of element i. Undefined when there is nothing usable.
 */
export function spatialFromJson(v: unknown, globalIds: ReadonlyArray<string>): SpatialData | undefined {
  const j = v as Partial<SpatialJson> | null | undefined;
  if (!j || typeof j !== 'object') return undefined;
  const nodes: SpatialNode[] = [];
  for (const n of Array.isArray(j.nodes) ? j.nodes : []) {
    if (!n || typeof n !== 'object' || typeof n.guid !== 'string' || typeof n.ifcClass !== 'string') { nodes.push({ guid: '', ifcClass: 'IfcSpatialElement', name: '', parent: -1 }); continue; }
    const node: SpatialNode = { guid: n.guid, ifcClass: n.ifcClass, name: str(n.name), parent: Number.isInteger(n.parent) && n.parent >= -1 && n.parent < (j.nodes as unknown[]).length ? n.parent : -1 };
    if (typeof n.expressId === 'number') node.expressId = n.expressId;
    if (typeof n.longName === 'string' && n.longName) node.longName = str(n.longName);
    if (typeof n.predefinedType === 'string' && n.predefinedType) node.predefinedType = str(n.predefinedType, 80);
    if (isFiniteNum(n.elevation)) node.elevation = n.elevation;
    if (typeof n.file === 'string') node.file = n.file;
    nodes.push(node);
  }
  const containers: SpatialData['containers'] = new Map();
  for (const row of Array.isArray(j.containers) ? j.containers : []) {
    if (!Array.isArray(row) || !Number.isInteger(row[0]) || row[0] < 0 || row[0] >= nodes.length || !HOW.includes(row[1]) || !Array.isArray(row[2])) continue;
    // contained beats aggregate beats referenced; within a kind the first node wins
    for (const e of row[2] as number[]) {
      const g = globalIds[e];
      if (g === undefined) continue;
      const had = containers.get(g);
      if (had && HOW.indexOf(had.how) <= HOW.indexOf(row[1])) continue;
      containers.set(g, { node: row[0], how: row[1] });
    }
  }
  const grids: GridRecord[] = [];
  for (const g of Array.isArray(j.grids) ? j.grids : []) {
    if (!g || typeof g !== 'object' || typeof g.guid !== 'string') continue;
    const u = (Array.isArray(g.u) ? g.u : []).map(cleanAxis).filter((x): x is NonNullable<typeof x> => x !== null);
    const w = (Array.isArray(g.v) ? g.v : []).map(cleanAxis).filter((x): x is NonNullable<typeof x> => x !== null);
    grids.push({ guid: g.guid, name: str(g.name), u, v: w, ...(g.curved ? { curved: true } : {}), ...(typeof g.file === 'string' ? { file: g.file } : {}) });
  }
  const alignments: AlignmentRecord[] = [];
  for (const a of Array.isArray(j.alignments) ? j.alignments : []) {
    if (!a || typeof a !== 'object' || typeof a.guid !== 'string' || !Array.isArray(a.points) || a.points.length < 6 || a.points.length % 3 !== 0 || !a.points.every(isFiniteNum)) continue;
    alignments.push({ guid: a.guid, name: str(a.name), startStation: isFiniteNum(a.startStation) ? a.startStation : 0, points: a.points, ...(typeof a.file === 'string' ? { file: a.file } : {}) });
  }
  const groups: SpatialData['groups'] = [];
  for (const g of Array.isArray(j.groups) ? j.groups : []) {
    if (!g || typeof g !== 'object' || typeof g.ifcClass !== 'string') continue;
    const ns = (Array.isArray(g.nodes) ? g.nodes : []).filter((n): n is number => Number.isInteger(n) && n >= 0 && n < nodes.length);
    const es = (Array.isArray(g.elements) ? g.elements : []).map((e) => (Number.isInteger(e) ? globalIds[e as number] : undefined)).filter((x): x is string => x !== undefined);
    if (ns.length === 0 && es.length === 0) continue;
    groups.push({ guid: str(g.guid, 40), ifcClass: g.ifcClass, name: str(g.name), nodes: ns, elements: es });
  }
  if (nodes.length === 0 && grids.length === 0 && alignments.length === 0 && groups.length === 0) return undefined;
  return { nodes, containers, grids, alignments, groups };
}

// ---------------------------------------------------------------- curves

type P3 = [number, number, number];

/** A column-major 4x4 (web-ifc `GetWorldTransformMatrix`, IFC frame, file units) applied to local points, then scaled to metres. */
export function transformPoints(m: ArrayLike<number> | null, scale: number, pts: ReadonlyArray<P3>): P3[] {
  const ok = m !== null && m.length >= 16 && Array.from(m as ArrayLike<number>).every(isFiniteNum);
  return pts.map(([x, y, z]) => {
    if (!ok) return [x * scale, y * scale, z * scale];
    const a = m as ArrayLike<number>;
    return [
      (a[0]! * x + a[4]! * y + a[8]! * z + a[12]!) * scale,
      (a[1]! * x + a[5]! * y + a[9]! * z + a[13]!) * scale,
      (a[2]! * x + a[6]! * y + a[10]! * z + a[14]!) * scale,
    ];
  });
}

/** True when every point is within `tol` of the line through the first and the last. */
export function isStraight(pts: ReadonlyArray<P3>, tol = 1e-4): boolean {
  if (pts.length < 2) return false;
  const a = pts[0]!, b = pts[pts.length - 1]!;
  const dx = b[0] - a[0], dy = b[1] - a[1];
  const len = Math.hypot(dx, dy);
  if (len < 1e-9) return false;
  for (const p of pts) {
    const d = Math.abs((p[0] - a[0]) * dy - (p[1] - a[1]) * dx) / len;
    if (d > tol) return false;
    // no doubling back
    const t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (len * len);
    if (t < -1e-6 || t > 1 + 1e-6) return false;
  }
  return true;
}

/**
 * The points strictly after `a` up to and including `c` of the circular arc a-b-c (IfcArcIndex), cut so that no chord spans more than
 * `maxDeg` degrees. Collinear points give just `c`. Z is interpolated along the arc.
 */
export function arcPoints(a: P3, b: P3, c: P3, maxDeg = 5): P3[] {
  const ax = a[0], ay = a[1], bx = b[0], by = b[1], cx = c[0], cy = c[1];
  const d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by));
  if (Math.abs(d) < 1e-12) return [c];
  const ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d;
  const uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d;
  const r = Math.hypot(ax - ux, ay - uy);
  const a0 = Math.atan2(ay - uy, ax - ux);
  const a1 = Math.atan2(by - uy, bx - ux);
  const a2 = Math.atan2(cy - uy, cx - ux);
  // sweep from a through b to c: pick the direction in which b lies between
  const TWO = Math.PI * 2;
  const norm = (x: number): number => ((x % TWO) + TWO) % TWO;
  const ccwB = norm(a1 - a0), ccwC = norm(a2 - a0);
  const ccw = ccwB <= ccwC;
  const sweep = ccw ? ccwC : -norm(a0 - a2);
  const n = Math.max(1, Math.ceil(Math.abs(sweep) / ((maxDeg * Math.PI) / 180) - 1e-9));
  const out: P3[] = [];
  for (let i = 1; i < n; i++) {
    const t = i / n;
    const ang = a0 + sweep * t;
    out.push([ux + r * Math.cos(ang), uy + r * Math.sin(ang), a[2] + (c[2] - a[2]) * t]);
  }
  out.push(c);
  return out;
}

/**
 * IfcIndexedPolyCurve to a polyline: `pts` are the curve's points (1-based indices in `segments`), `segments` the IfcLineIndex and
 * IfcArcIndex lists (`arc` true for three-point arcs); null segments connect all points in order. Indices out of range drop the curve.
 */
export function indexedPolyCurvePoints(pts: ReadonlyArray<P3>, segments: ReadonlyArray<{ arc: boolean; idx: number[] }> | null, maxDeg = 5): P3[] | null {
  const segs = segments && segments.length ? segments : [{ arc: false, idx: pts.map((_, i) => i + 1) }];
  const out: P3[] = [];
  for (const s of segs) {
    if (s.idx.some((i) => !Number.isInteger(i) || i < 1 || i > pts.length)) return null;
    const p = s.idx.map((i) => pts[i - 1]!);
    if (p.length === 0) continue;
    if (out.length === 0) out.push(p[0]!);
    else if (!same(out[out.length - 1]!, p[0]!)) out.push(p[0]!);
    if (s.arc && p.length === 3) out.push(...arcPoints(p[0]!, p[1]!, p[2]!, maxDeg));
    else for (let i = 1; i < p.length; i++) out.push(p[i]!);
  }
  return out.length >= 2 ? out : null;
}

const same = (a: P3, b: P3): boolean => Math.abs(a[0] - b[0]) < 1e-9 && Math.abs(a[1] - b[1]) < 1e-9 && Math.abs(a[2] - b[2]) < 1e-9;

/** Join pieces end to end, dropping a repeated joint; a piece is reversed when `reverse[i]` is set. */
export function joinPieces(pieces: ReadonlyArray<ReadonlyArray<P3>>, reverse: ReadonlyArray<boolean> = []): P3[] {
  const out: P3[] = [];
  pieces.forEach((p, i) => {
    const q = reverse[i] ? [...p].reverse() : p;
    for (const pt of q) if (out.length === 0 || !same(out[out.length - 1]!, pt)) out.push(pt);
  });
  return out;
}

/** Plan length of a polyline (x, y, z interleaved), metres. */
export function planLength(points: ReadonlyArray<number>): number {
  let len = 0;
  for (let i = 3; i < points.length; i += 3) len += Math.hypot(points[i]! - points[i - 3]!, points[i + 1]! - points[i - 2]!);
  return len;
}

/** Interleave points for `AlignmentRecord.points`, rounded to 1 mm. */
export function flatPoints(pts: ReadonlyArray<P3>): number[] {
  const out: number[] = [];
  for (const p of pts) out.push(Math.round(p[0] * 1000) / 1000, Math.round(p[1] * 1000) / 1000, Math.round(p[2] * 1000) / 1000);
  return out;
}

/** A straight axis from its flattened points, rounded to 1 mm; null when the curve is not straight. */
export function straightAxis(tag: string, pts: ReadonlyArray<P3> | null): { tag: string; a: [number, number]; b: [number, number] } | null {
  if (!pts || !isStraight(pts)) return null;
  const a = pts[0]!, b = pts[pts.length - 1]!;
  const r = (x: number): number => Math.round(x * 1000) / 1000;
  return { tag, a: [r(a[0]), r(a[1])], b: [r(b[0]), r(b[1])] };
}
