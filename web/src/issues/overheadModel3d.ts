// The light 3D mini-model of a field page, the export side (docs/design/field-export-review.md section 5; the page side is src/field/view3d.ts, the
// packed format src/field/modelPack.ts). Pure apart from the loading of the mesh simplifier: no DOM, no three.js, so it runs in node tests.
//
// What goes in: the elements the issues are anchored to, at full detail and in the highlight colour; and every element whose box comes within
// R metres (plan distance) of a pin, on that pin's level band: from 0.5 m under the level's floor to the cut of the issue (`issueCutZ`: 1.5 m over
// the floor, never under the pin). An element that starts above the cut is left out; one that crosses it stays whole and the page cuts it with one
// clipping plane. Left out too: openings, spaces, other things that are no building part, and elements with a box diagonal under the cull size.
// The union over all issues, each element once. Elements of many triangles that are not anchored are decimated.
//
// Limit: 150,000 triangles (hard cap 300,000), because that is what a phone draws at a good frame rate; the size of the file is not limited. A ladder
// raises the decimation error, raises the cull size and last lowers R until the triangles fit; the dialog and the log say what was done.

import { ClusterBuilder, KIND_OTHER, KIND_ROOF, KIND_WALL, packedText, triangleCount, vertexCount } from '../field/modelPack';
import type { Box6, Xm1, XmKind, XmPin } from '../field/modelPack';
import { exteriorOf } from '../model/exterior';
import type { ExteriorElement } from '../model/exterior';
import { cleanMesh } from '../cleanup/simplify/mesh';
import { decimateMesh } from '../cleanup/simplify/decimate';
import { sourceMesh } from '../cleanup/simplify/types';
import type { GeometrySource, MeshData } from '../cleanup/simplify/types';
import { LEVEL_CUT, issueCutZ } from './overheadLook';

void LEVEL_CUT;

export { MODEL3D_RADII, MODEL3D_RADIUS_DEFAULT } from './fieldExport';
export const MODEL3D_MIN_RADIUS = 1;
export const MODEL3D_MAX_RADIUS = 30;

/** What the page draws: triangles, for the frame rate of a phone (not a limit on the size of the file). */
export interface Model3dBudget { triangles: number; hardTriangles: number }
export const MODEL3D_BUDGET: Model3dBudget = { triangles: 150_000, hardTriangles: 300_000 };

/** The longest side of a cluster of pins, metres: an int16 step is then under 2 mm. */
export const CLUSTER_SPAN = 100;
/** Metres under the floor of the level where the band starts. */
export const BAND_BELOW = 0.5;

/** The kinds of element that are no building part for a walk: left out unless an issue is anchored to them. */
const SKIP_CLASS = /^(IfcOpeningElement|IfcSpace|IfcVirtualElement|IfcAnnotation|IfcGrid|IfcGridAxis|IfcZone|IfcSite|IfcProject|IfcBuilding|IfcBuildingStorey)$/i;

// ---------------------------------------------------------------- the ladder

export interface Model3dStep {
  radius: number;
  /** Largest error of a decimated element, metres. */
  error: number;
  /** Elements whose box diagonal is under this are left out (not the anchored ones), metres. */
  cull: number;
  /** Elements with more triangles than this are decimated (not the anchored ones). */
  minTriangles: number;
}

/** From the best to the smallest: the error up, the cull size up, then the radius down. The first that fits the budget is used. */
export function model3dLadder(radius: number): Model3dStep[] {
  const r = Math.max(MODEL3D_MIN_RADIUS, radius);
  const steps: Model3dStep[] = [
    { radius: r, error: 0.02, cull: 0.05, minTriangles: 2000 },
    { radius: r, error: 0.05, cull: 0.15, minTriangles: 1000 },
    { radius: r, error: 0.1, cull: 0.3, minTriangles: 400 },
    { radius: r, error: 0.2, cull: 0.6, minTriangles: 150 },
  ];
  for (let q = Math.ceil(r) - 1; q >= 2; q--) steps.push({ radius: q, error: 0.2, cull: 0.6, minTriangles: 150 });
  if (r > 2 && steps[steps.length - 1]!.radius > 2) steps.push({ radius: 2, error: 0.2, cull: 0.6, minTriangles: 150 });
  return steps;
}

export interface Measured { triangles: number; bytes: number }
export interface Tried extends Measured { step: Model3dStep }

export interface LadderResult<T extends Measured> {
  /** The step that was used (the first that fits, else the smallest). */
  step: Model3dStep;
  value: T;
  /** Every step that was tried, in order. */
  tried: Array<Tried>;
  /** Within the triangle limit. */
  fits: boolean;
  /** Within the hard cap of triangles (a model over it is not written). */
  withinCap: boolean;
}

/** Walk the ladder with `make` (which builds the model of a step) until the budget is met. */
export async function walkLadder<T extends Measured>(radius: number, make: (s: Model3dStep) => Promise<T>, budget: Model3dBudget = MODEL3D_BUDGET, signal?: AbortSignal): Promise<LadderResult<T>> {
  const tried: Tried[] = [];
  let best: { step: Model3dStep; value: T } | null = null;
  for (const step of model3dLadder(radius)) {
    if (signal?.aborted) throw new DOMException('Stopped.', 'AbortError');
    const value = await make(step);
    tried.push({ step, triangles: value.triangles, bytes: value.bytes });
    best = { step, value };
    if (value.triangles <= budget.triangles) return { ...best, tried, fits: true, withinCap: true };
  }
  const v = best!.value;
  return { ...best!, tried, fits: false, withinCap: v.triangles <= budget.hardTriangles };
}

// ---------------------------------------------------------------- what is near

export interface Model3dPin {
  n: number;
  /** IFC frame, metres (x east, y north, z up). */
  x: number;
  y: number;
  z: number;
  /** The floor of the issue's level, when it has one. */
  levelZ?: number | null;
  /** Its anchored element (IfcGuid), when it has one. */
  element?: string;
}

export interface Model3dElement {
  id: number;
  ifcClass: string;
  globalId: string;
  /** Viewer frame (y up): [minx, miny, minz, maxx, maxy, maxz]. */
  bounds: Box6 | readonly number[];
  /** RGBA 0..1. */
  color: readonly number[];
  /** What the exterior analysis (src/model/exterior.ts) reads besides the class and the box: the storey and the properties (`IsExternal`). */
  storey?: number | null;
  props?: Readonly<Record<string, string | number | boolean>>;
}

/**
 * The kind of each element for the page's See through (the exterior analysis of the whole model, not of the part near the pins): exterior walls and
 * the windows and doors in them are `KIND_WALL`; roofs, exterior slabs and coverings `KIND_ROOF`; everything else is left out of the map (other).
 */
export function kindsOf(elements: readonly Model3dElement[], hosts?: ReadonlyArray<readonly [number, number]>, parts?: ReadonlyArray<readonly [number, number]>): Map<number, XmKind> {
  const out = new Map<number, XmKind>();
  try {
    const a = exteriorOf({ elements: elements as unknown as readonly ExteriorElement[], ...(hosts || parts ? { relations: { ...(hosts ? { hosts } : {}), ...(parts ? { parts } : {}) } } : {}) });
    for (const id of a.outerWalls) out.set(id, KIND_WALL);
    for (const id of a.outerFacade) out.set(id, KIND_WALL);
    for (const id of a.outerOpenings) out.set(id, KIND_WALL);
    for (const list of [a.roofs, a.outerSlabs, a.outerCoverings]) for (const id of list) out.set(id, KIND_ROOF);
  } catch { /* no analysis: nothing is exterior, the page has no See through */ }
  return out;
}

/** The band of an issue: from `lo` (under its level's floor) to its cut. */
export function bandOf(p: Pick<Model3dPin, 'z' | 'levelZ'>): { lo: number; cut: number } {
  const floor = p.levelZ !== undefined && p.levelZ !== null && Number.isFinite(p.levelZ) ? p.levelZ : p.z - 1;
  return { lo: floor - BAND_BELOW, cut: issueCutZ(p.z, p.levelZ) };
}

export interface Chosen {
  id: number;
  anchored: boolean;
  /** The pin it is nearest to (index into the pins) and the plan distance to it. */
  pin: number;
  dist: number;
}

const planBox = (b: readonly number[], shift: readonly number[]): Box6 => [b[0]! + (shift[0] ?? 0), -b[5]! + (shift[1] ?? 0), b[1]! + (shift[2] ?? 0), b[3]! + (shift[0] ?? 0), -b[2]! + (shift[1] ?? 0), b[4]! + (shift[2] ?? 0)];

/** The elements for these pins at this ladder step. Pure. */
export function selectNear(elements: readonly Model3dElement[], pins: readonly Model3dPin[], shift: readonly number[], step: Pick<Model3dStep, 'radius' | 'cull'>, hasMesh: (id: number) => boolean = () => true): Chosen[] {
  const byGuid = new Map<string, number>();
  elements.forEach((e, i) => { if (!byGuid.has(e.globalId)) byGuid.set(e.globalId, i); });
  const anchor = new Map<number, number>();
  pins.forEach((p, i) => {
    if (!p.element) return;
    const at = byGuid.get(p.element.replace(/~\d+$/, ''));
    if (at !== undefined && !anchor.has(elements[at]!.id)) anchor.set(elements[at]!.id, i);
  });
  const bands = pins.map(bandOf);
  const out: Chosen[] = [];
  for (const e of elements) {
    if (!hasMesh(e.id)) continue;
    const a = anchor.get(e.id);
    if (a !== undefined) { out.push({ id: e.id, anchored: true, pin: a, dist: 0 }); continue; }
    if (SKIP_CLASS.test(e.ifcClass)) continue;
    const b = planBox(e.bounds, shift);
    if (Math.hypot(b[3] - b[0], b[4] - b[1], b[5] - b[2]) < step.cull) continue;
    let best = -1;
    let bd = Infinity;
    for (let i = 0; i < pins.length; i++) {
      const p = pins[i]!;
      const band = bands[i]!;
      if (b[5] < band.lo || b[2] >= band.cut) continue;
      const dx = Math.max(b[0] - p.x, 0, p.x - b[3]);
      const dy = Math.max(b[1] - p.y, 0, p.y - b[4]);
      const d = Math.hypot(dx, dy);
      if (d <= step.radius && d < bd) { bd = d; best = i; }
    }
    if (best >= 0) out.push({ id: e.id, anchored: false, pin: best, dist: bd });
  }
  return out;
}

/** Greedy clusters of pins: a pin joins the first cluster that stays within `CLUSTER_SPAN` metres (with the radius round it) on both axes. */
export function clusterPins(pins: readonly Model3dPin[], radius: number, span = CLUSTER_SPAN): number[] {
  const boxes: Array<[number, number, number, number]> = [];
  const of: number[] = [];
  for (const p of pins) {
    let at = -1;
    for (let k = 0; k < boxes.length; k++) {
      const b = boxes[k]!;
      if (Math.max(b[2], p.x + radius) - Math.min(b[0], p.x - radius) <= span && Math.max(b[3], p.y + radius) - Math.min(b[1], p.y - radius) <= span) { at = k; break; }
    }
    if (at < 0) { boxes.push([p.x - radius, p.y - radius, p.x + radius, p.y + radius]); at = boxes.length - 1; }
    else { const b = boxes[at]!; b[0] = Math.min(b[0], p.x - radius); b[1] = Math.min(b[1], p.y - radius); b[2] = Math.max(b[2], p.x + radius); b[3] = Math.max(b[3], p.y + radius); }
    of.push(at);
  }
  return of;
}

// ---------------------------------------------------------------- simplification

/** Reduces an element to an error in metres. Null: could not (the mesh stays as it is). */
export type Simplify = (m: MeshData, error: number) => MeshData | null;

let meshopt: Promise<Simplify | null> | null = null;

/** The simplifier of three.js (meshopt, WebAssembly, loaded only at export); the hand-written decimation where it cannot load. */
export function loadSimplifier(): Promise<Simplify> {
  meshopt ??= (async (): Promise<Simplify | null> => {
    try {
      const mod = await import('three/examples/jsm/libs/meshopt_simplifier.module.js');
      const s = mod.MeshoptSimplifier;
      await s.ready;
      if (!s.supported) return null;
      return (m, error) => {
        const w = cleanMesh(m, { weldTolerance: 1e-4, dropDuplicateFaces: false }).mesh;
        if (w.indices.length < 12) return null;
        const [idx] = s.simplify(w.indices, w.positions, 3, 0, error, ['ErrorAbsolute']);
        return { positions: w.positions, indices: idx };
      };
    } catch { return null; }
  })();
  return meshopt.then((s) => s ?? ((m, error) => { const r = decimateMesh(m, { maxError: error }); return r.changed ? r.mesh : null; }));
}

// ---------------------------------------------------------------- building the model

export interface Model3dInput {
  elements: readonly Model3dElement[];
  /** The geometry of the loaded model (viewer frame). */
  geometry: GeometrySource;
  /** The origin shift of the model (viewer to IFC frame). */
  shift: readonly number[];
  pins: readonly Model3dPin[];
  /** [filler, host] pairs of the model (`SceneModel.relations.hosts`): a window or door and its wall. */
  hosts?: ReadonlyArray<readonly [number, number]>;
  /** [part, parent] pairs (`SceneModel.relations.parts`). */
  parts?: ReadonlyArray<readonly [number, number]>;
  simplify?: Simplify;
}

export interface Model3dResult extends Measured {
  xm1: Xm1;
  step: Model3dStep;
  elements: number;
  anchored: number;
  vertices: number;
  /** Elements that were decimated, and the triangles the model would have had without it. */
  decimated: number;
  before: number;
  /** The packed model as the page stores it: gzip, then base64. */
  text: string;
  /** Bytes of the gzip itself. */
  gz: number;
  /** The largest step of a cluster, metres. */
  maxStep: number;
}

/** The colour of an element as 0xRRGGBB: five bits a channel (a house has a dozen colours, so batches stay few), glass blended into pale grey. */
export function rgbOf(c: readonly number[]): number {
  const a = Math.min(1, Math.max(0, c[3] ?? 1));
  const mix = (v: number): number => Math.round(Math.min(31, Math.max(0, (v * a + 0.92 * (1 - a)) * 31)) * 255 / 31);
  return (mix(c[0] ?? 0.7) << 16) | (mix(c[1] ?? 0.7) << 8) | mix(c[2] ?? 0.7);
}
export const HIGHLIGHT_RGB = 0xe5322d;

/** One step of the ladder: select, simplify, quantise, pack. */
export async function buildModel3d(inp: Model3dInput, step: Model3dStep, cache: Map<string, MeshData | null> = new Map()): Promise<Model3dResult> {
  const { pins, shift } = inp;
  const simplify = inp.simplify ?? (await loadSimplifier());
  const byId = new Map(inp.elements.map((e) => [e.id, e] as const));
  const kinds = kindsOf(inp.elements, inp.hosts, inp.parts);
  const chosen = selectNear(inp.elements, pins, shift, step, (id) => (inp.geometry.ranges[id]?.count ?? 0) >= 3);
  const ox = Math.round(pins.reduce((a, p) => a + p.x, 0) / Math.max(1, pins.length));
  const oy = Math.round(pins.reduce((a, p) => a + p.y, 0) / Math.max(1, pins.length));
  const oz = Math.floor(Math.min(...pins.map((p) => p.z)));
  const clusterOf = clusterPins(pins, step.radius);
  const nCl = Math.max(0, ...clusterOf) + 1;
  // the triangles of each element in the frame of the model (x east, y north, z up, relative to the origin)
  type Piece = { c: Chosen; pos: Float32Array; idx: Uint32Array; box: Box6 };
  const pieces: Piece[][] = Array.from({ length: nCl }, () => []);
  let decimated = 0;
  let before = 0;
  for (const c of chosen) {
    const e = byId.get(c.id)!;
    let m: MeshData | null = sourceMesh(inp.geometry, c.id, false);
    if (!m) continue;
    before += m.indices.length / 3;
    if (!c.anchored && m.indices.length / 3 > step.minTriangles) {
      const err = step.error * (c.dist > step.radius / 2 ? 2.5 : 1);
      const key = `${c.id}|${err}`;
      let r = cache.get(key);
      if (r === undefined) { r = simplify(m, err); cache.set(key, r); }
      if (r && r.indices.length < m.indices.length) { m = r; decimated++; }
    }
    const n = m.positions.length / 3;
    const pos = new Float32Array(n * 3);
    const box: Box6 = [Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity];
    for (let i = 0; i < n; i++) {
      const vx = m.positions[i * 3]!, vy = m.positions[i * 3 + 1]!, vz = m.positions[i * 3 + 2]!;
      const x = vx + (shift[0] ?? 0) - ox, y = -vz + (shift[1] ?? 0) - oy, z = vy + (shift[2] ?? 0) - oz;
      pos[i * 3] = x; pos[i * 3 + 1] = y; pos[i * 3 + 2] = z;
      if (x < box[0]) box[0] = x; if (y < box[1]) box[1] = y; if (z < box[2]) box[2] = z;
      if (x > box[3]) box[3] = x; if (y > box[4]) box[4] = y; if (z > box[5]) box[5] = z;
    }
    pieces[clusterOf[c.pin]!]!.push({ c, pos, idx: m.indices, box });
  }
  const clusters = [];
  let maxStep = 0;
  for (const list of pieces) {
    if (!list.length) continue;
    const box: Box6 = [Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity];
    for (const p of list) for (let k = 0; k < 3; k++) { box[k] = Math.min(box[k]!, p.box[k]!); box[k + 3] = Math.max(box[k + 3]!, p.box[k + 3]!); }
    maxStep = Math.max(maxStep, ...[0, 1, 2].map((k) => (box[k + 3]! - box[k]!) / 65535));
    const cb = new ClusterBuilder(box);
    for (const p of list) cb.add(p.c.anchored ? HIGHLIGHT_RGB : rgbOf(byId.get(p.c.id)!.color), p.c.anchored, p.pos, p.idx, p.c.anchored ? KIND_OTHER : kinds.get(p.c.id) ?? KIND_OTHER);
    clusters.push(cb.finish());
  }
  const xpins: XmPin[] = pins.map((p) => ({ n: p.n, x: p.x - ox, y: p.y - oy, z: p.z - oz, cut: bandOf(p).cut - oz }));
  const xm1: Xm1 = { origin: [ox, oy, oz], pins: xpins, clusters };
  const packed = await packedText(xm1);
  const triangles = triangleCount(xm1);
  return {
    xm1, step, elements: chosen.length, anchored: chosen.filter((c) => c.anchored).length, vertices: vertexCount(xm1), decimated, before,
    triangles, bytes: packed.text.length, text: packed.text, gz: packed.gz, maxStep,
  };
}

export interface Model3dOutcome {
  /** The model, or null when it could not be made within the hard cap. */
  model: Model3dResult | null;
  /** Sentences for the log and the dialog: what was done. */
  notes: string[];
  tried: Tried[];
}

/** The model for these pins within the budget, walking the ladder; says what it did. */
export async function makeModel3d(inp: Model3dInput, radius: number, signal?: AbortSignal, budget = MODEL3D_BUDGET): Promise<Model3dOutcome> {
  const notes: string[] = [];
  if (!inp.pins.length) return { model: null, notes: ['The 3D model needs at least one issue with a pin.'], tried: [] };
  const cache = new Map<string, MeshData | null>();
  const r = await walkLadder(radius, (s) => buildModel3d(inp, s, cache), budget, signal);
  const kb = (b: number): string => `${Math.round(b / 1024)} KB`;
  const first = r.tried[0]!.step;
  if (!r.withinCap) {
    notes.push(`The interactive 3D model is left out: ${r.value.triangles.toLocaleString('en')} triangles are over the limit of triangles even at ${r.step.radius} m. Try fewer issues.`);
    return { model: null, notes, tried: r.tried };
  }
  if (r.tried.length > 1) {
    const s = r.step;
    const parts = [s.radius < first.radius ? `radius ${first.radius} m lowered to ${s.radius} m` : '', `error up to ${Math.round(s.error * 100)} cm`, `parts under ${Math.round(s.cull * 100)} cm left out`].filter(Boolean);
    notes.push(`The interactive 3D model had too many triangles (${r.tried[0]!.triangles.toLocaleString('en')}) for a phone, so it was made smaller in ${r.tried.length - 1} step${r.tried.length === 2 ? '' : 's'}: ${parts.join(', ')}.${r.fits ? '' : ' It is still over the usual limit but under the hard one.'}`);
  }
  return { model: r.value, notes, tried: r.tried };
}
