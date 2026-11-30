// The set of IFC files behind one open model: per-source facts, the alignment check, and the state that survives a re-federation.
//
// Add model and Remove re-import every source together (the federation is one model, see ifcImport.ts), so element ids change.
// What the user had is therefore kept by GlobalId: `snapshotState` reads it from the old model, `resolveState` finds it again in the new
// one. The camera is kept in the IFC frame (the origin shift moves when the union of the files changes). Pure: no DOM, no three.js.

import type { ElementRecord, MapConversion } from '../types';

export type Vec3 = [number, number, number];
export type Box = [number, number, number, number, number, number];

/** A distance (m) above which two files that do not overlap count as far apart. */
export const FAR_METRES = 100;

export interface SourceStat {
  name: string;
  schema: string;
  elements: number;
  /** Union of the element bounds of this file, viewer frame; null when it has no elements. */
  bounds: Box | null;
  /** Metres per project length unit of the file (1 = metres). */
  lengthUnit?: number;
  mapConversion?: MapConversion;
}

export interface SourceFacts {
  fileName: string;
  schema: string;
  elements: number;
  lengthUnit?: number;
  mapConversion?: MapConversion;
}

/** Per-file element counts and bounds from the element records (ElementRecord.file), joined with what the reader said about each file. */
export function sourceStats(elements: readonly Pick<ElementRecord, 'file' | 'bounds'>[], facts: readonly SourceFacts[]): SourceStat[] {
  const boxes = new Map<string, Box>();
  const counts = new Map<string, number>();
  for (const e of elements) {
    const f = e.file ?? '';
    counts.set(f, (counts.get(f) ?? 0) + 1);
    const b = e.bounds;
    const cur = boxes.get(f);
    if (!cur) boxes.set(f, [...b] as Box);
    else for (let k = 0; k < 3; k++) { cur[k] = Math.min(cur[k]!, b[k]!); cur[k + 3] = Math.max(cur[k + 3]!, b[k + 3]!); }
  }
  return facts.map((s) => ({
    name: s.fileName,
    schema: s.schema,
    // the records are what is on screen: a duplicate skipped by the federation does not count for this file
    elements: counts.get(s.fileName) ?? 0,
    bounds: boxes.get(s.fileName) ?? null,
    ...(s.lengthUnit !== undefined ? { lengthUnit: s.lengthUnit } : {}),
    ...(s.mapConversion ? { mapConversion: s.mapConversion } : {}),
  }));
}

const unionOf = (boxes: Box[]): Box | null => {
  if (boxes.length === 0) return null;
  const u = [...boxes[0]!] as Box;
  for (const b of boxes) for (let k = 0; k < 3; k++) { u[k] = Math.min(u[k]!, b[k]!); u[k + 3] = Math.max(u[k + 3]!, b[k + 3]!); }
  return u;
};
const overlaps = (a: Box, b: Box): boolean => a[0] <= b[3] && b[0] <= a[3] && a[1] <= b[4] && b[1] <= a[4] && a[2] <= b[5] && b[2] <= a[5];
const centre = (b: Box): Vec3 => [(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2];

const UNIT_NAMES: Array<[number, string]> = [[1, 'metres'], [0.001, 'millimetres'], [0.01, 'centimetres'], [0.3048, 'feet'], [0.0254, 'inches']];
export function unitName(metresPerUnit: number): string {
  for (const [v, n] of UNIT_NAMES) if (Math.abs(metresPerUnit - v) < v * 1e-6) return n;
  return `${+metresPerUnit.toPrecision(4)} m per unit`;
}

const mapKey = (m: MapConversion | undefined): string => (m
  ? [m.crs.epsg ?? m.crs.name ?? '', m.eastings, m.northings, m.height, m.xAxisAbscissa, m.xAxisOrdinate, m.scale].map((x) => (typeof x === 'number' ? Math.round(x * 1000) / 1000 : x)).join('|')
  : 'none');

export interface Alignment {
  file: string;
  kind: 'far' | 'unit' | 'map';
  text: string;
}

/**
 * Sources that look misplaced next to the others: a bounding box that does not touch the union of the other files' boxes and whose centre is
 * more than FAR_METRES from that union's centre, a different IFC length unit, or a different map conversion. Nothing is moved. At most one
 * finding per file and kind, files in the order given. Fewer than two sources: none.
 */
export function alignmentCheck(stats: readonly SourceStat[]): Alignment[] {
  const out: Alignment[] = [];
  if (stats.length < 2) return out;
  // The reference of a property is the value most files share (a tie goes to the earlier file), so a lone odd file is the one named.
  const reference = <T,>(key: (s: SourceStat) => T | undefined): T | undefined => {
    const counts = new Map<T, number>();
    for (const s of stats) { const k = key(s); if (k !== undefined) counts.set(k, (counts.get(k) ?? 0) + 1); }
    let best: T | undefined;
    let n = 0;
    for (const [k, c] of counts) if (c > n) { best = k; n = c; }
    return best;
  };
  const unitKey = (s: SourceStat): number | undefined => (s.lengthUnit === undefined ? undefined : Math.round(s.lengthUnit * 1e9));
  const refUnit = reference(unitKey);
  const refMap = reference((s) => mapKey(s.mapConversion));
  for (const [i, s] of stats.entries()) {
    const others = stats.filter((o) => o !== s);
    const rest = unionOf(others.map((o) => o.bounds).filter((b): b is Box => !!b));
    // two files that do not touch are each other's outlier: the one added later is the one named
    if (s.bounds && rest && !overlaps(s.bounds, rest) && (stats.length > 2 || i > 0)) {
      const a = centre(s.bounds), c = centre(rest);
      const d = Math.hypot(a[0] - c[0], a[1] - c[1], a[2] - c[2]);
      if (d > FAR_METRES) out.push({ file: s.name, kind: 'far', text: `${s.name} is about ${Math.round(d).toLocaleString('en-US')} m from the other files and does not overlap them` });
    }
    const u = unitKey(s);
    if (u !== undefined && refUnit !== undefined && u !== refUnit) {
      out.push({ file: s.name, kind: 'unit', text: `${s.name} uses ${unitName(s.lengthUnit!)} as its length unit, the other files do not` });
    }
    if (mapKey(s.mapConversion) !== refMap) {
      out.push({ file: s.name, kind: 'map', text: `${s.name} has ${s.mapConversion ? 'a different' : 'no'} map conversion from the other files` });
    }
  }
  return out;
}

/** One plain status line for the findings (empty when all is well). Names the first file; says how many more. */
export function alignmentLine(found: readonly Alignment[]): string {
  if (found.length === 0) return '';
  const first = `${found[0]!.text}. Nothing was moved`;
  return found.length > 1 ? `${first}; ${found.length - 1} more alignment note${found.length === 2 ? '' : 's'}` : first;
}

// ---------------------------------------------------------------- colour by source

const SOURCE_COLOURS: Array<[number, number, number]> = [
  [0.27, 0.51, 0.71], [0.90, 0.55, 0.20], [0.35, 0.70, 0.40], [0.80, 0.33, 0.55], [0.55, 0.45, 0.80], [0.75, 0.68, 0.25], [0.30, 0.68, 0.72], [0.70, 0.40, 0.30],
];
/** Colour of the i-th source (0..1 rgb), the same in the Models list and in Colour by Source file. */
export const sourceColour = (i: number): [number, number, number] => SOURCE_COLOURS[i % SOURCE_COLOURS.length]!;
export const cssRgb = (c: readonly number[]): string => `rgb(${Math.round(c[0]! * 255)},${Math.round(c[1]! * 255)},${Math.round(c[2]! * 255)})`;

// ---------------------------------------------------------------- state that survives a re-federation

export interface CameraPose {
  position: Vec3;
  target: Vec3;
  up: Vec3;
  fov: number;
}

export interface StateSnapshot {
  selection: string[];
  hides: string[];
  pins: string[];
  /** Source file names hidden in the Models list. */
  hiddenSources: string[];
  camera: CameraPose | null;
  originShift: Vec3;
  /** Colour by mode of the classifier drawer ('Off' when none). */
  colourBy: string;
  /** The section box (viewer frame) when one is set; moved with the camera by the change of the origin shift. */
  section?: { min: Vec3; max: Vec3 } | null;
}

export interface IdSource {
  elements: ReadonlyArray<Pick<ElementRecord, 'id' | 'globalId'>>;
}

export function snapshotState(
  m: IdSource, s: { selection: Iterable<number>; hides: Iterable<number>; pins: Iterable<number> },
  extra: { hiddenSources: Iterable<string>; camera: CameraPose | null; originShift: Vec3; colourBy: string },
): StateSnapshot {
  const gid = (ids: Iterable<number>): string[] => {
    const out: string[] = [];
    for (const id of ids) { const g = m.elements[id]?.globalId; if (g) out.push(g); }
    return out;
  };
  return {
    selection: gid(s.selection), hides: gid(s.hides), pins: gid(s.pins), hiddenSources: [...extra.hiddenSources],
    camera: extra.camera, originShift: [...extra.originShift] as Vec3, colourBy: extra.colourBy,
  };
}

export interface ResolvedState {
  selection: number[];
  hides: number[];
  pins: number[];
  /** GlobalIds of the old selection, hides and pins that the new model does not have (a removed file). */
  lost: number;
}

export function resolveState(snap: StateSnapshot, m: IdSource): ResolvedState {
  const by = new Map<string, number>();
  for (const e of m.elements) if (e.globalId && !by.has(e.globalId)) by.set(e.globalId, e.id);
  let lost = 0;
  const map = (gids: string[]): number[] => {
    const out: number[] = [];
    for (const g of gids) { const id = by.get(g); if (id === undefined) lost++; else out.push(id); }
    return out;
  };
  return { selection: map(snap.selection), hides: map(snap.hides), pins: map(snap.pins), lost };
}

/** The shift that moves a viewer-frame point of the old model into the new one: IFC (x, y, z) shows as (x, z, -y) minus the origin shift. */
export function viewerDelta(oldShift: Vec3, newShift: Vec3): Vec3 {
  return [oldShift[0] - newShift[0], oldShift[2] - newShift[2], -(oldShift[1] - newShift[1])];
}

export const addVec = (a: Vec3, d: Vec3): Vec3 => [a[0] + d[0], a[1] + d[1], a[2] + d[2]];

export function shiftPose(p: CameraPose, delta: Vec3): CameraPose {
  return { position: addVec(p.position, delta), target: addVec(p.target, delta), up: [...p.up] as Vec3, fov: p.fov };
}

/** A saved view's camera and clip points moved by `delta` (views are stored in the viewer frame, which the new origin shift changes). */
export function shiftViewFrame<V extends { camera: { position: Vec3; target: Vec3 }; clip?: Array<{ normal: Vec3; point: Vec3 }> }>(v: V, delta: Vec3): V {
  if (delta[0] === 0 && delta[1] === 0 && delta[2] === 0) return v;
  return {
    ...v,
    camera: { ...v.camera, position: addVec(v.camera.position, delta), target: addVec(v.camera.target, delta) },
    ...(v.clip ? { clip: v.clip.map((c) => ({ normal: c.normal, point: addVec(c.point, delta) })) } : {}),
  };
}

// ---------------------------------------------------------------- the set of file names in views and links

/** File names as a short list for a share link or a saved view: names only, no paths, no contents. */
export function sourceNames(names: readonly string[]): string[] {
  return names.map((n) => n.split(/[\\/]/).pop() ?? n).filter((n) => n.length > 0).slice(0, 32).map((n) => n.slice(0, 120));
}

/** Compare the file set a view was made for with the open one. Empty string when they match or the view did not record one. */
export function setNote(recorded: readonly string[] | undefined, now: readonly string[]): string {
  if (!recorded || recorded.length === 0) return '';
  const a = new Set(recorded.map((n) => n.toLowerCase())), b = new Set(now.map((n) => n.toLowerCase()));
  const missing = recorded.filter((n) => !b.has(n.toLowerCase()));
  const extra = now.filter((n) => !a.has(n.toLowerCase()));
  if (missing.length === 0 && extra.length === 0) return '';
  const list = (l: string[]): string => (l.length <= 2 ? l.join(', ') : `${l.slice(0, 2).join(', ')} and ${l.length - 2} more`);
  const parts: string[] = [];
  if (missing.length) parts.push(`not open now: ${list(missing)}`);
  if (extra.length) parts.push(`open now but not when it was made: ${list(extra)}`);
  return `Made for a different set of files (${parts.join('; ')})`;
}
