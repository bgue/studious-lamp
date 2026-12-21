// Overhead view: the region a plan covers and which issues and elements are in it. Pure. Tested in tests/issues-overhead.test.ts.
//
// A region is the whole model, a storey, a partition cell, the section box, or (in the viewer) a rectangle dragged in the overhead view
// on top of one of those. The text form is the operator's: `model`, `level:<storey name>`, `cell:<scheme>/<key>`, `box`.
//
// Frames: the plan is in the IFC project frame (x east, y north as the model says; the north arrow follows the site's TrueNorth).
// Element bounds are viewer frame (Y up, north is -Z) and are converted once by `prepareFootprints`. Pins are IFC already.

import { issuePath } from '../partition/path';
import type { PartitionScheme, PartitionSet } from '../partition/types';
import type { SceneModel } from '../types';
import type { FieldTopic } from './fieldTypes';
import type { PreparedPlan, Rect } from './overheadFootprints';
import { prepareFootprints } from './overheadFootprints';
import { mainBody } from '../cleanup/mainBody';
import { inQuad, quadBounds, rectHitsQuad } from './overheadGrid';
import type { GridArea } from './overheadGrid';

export type RegionSpec =
  | { kind: 'model' }
  | { kind: 'level'; name: string }
  | { kind: 'cell'; scheme: string; key: string }
  | { kind: 'box' }
  /** A rectangle of the plan, IFC x and y in metres: x0, y0, x1, y1 (any corner order). */
  | { kind: 'bbox'; rect: Rect };

/** The text of a region, as the operator takes it. */
export function regionText(r: RegionSpec): string {
  return r.kind === 'level' ? `level:${r.name}` : r.kind === 'cell' ? `cell:${r.scheme}/${r.key}` : r.kind === 'bbox' ? `bbox:${r.rect.map((n) => Math.round(n * 100) / 100).join(',')}` : r.kind;
}

/**
 * A plan rectangle from `x0,y0,x1,y1` (or four numbers), IFC metres, any corner order. Throws an Error with the sentence to show;
 * `what` starts it (`region: a bbox is bbox:x0,y0,x1,y1`, `bbox: an area is x0,y0,x1,y1`).
 */
export function parseBbox(v: string | readonly unknown[], what = 'bbox: an area is x0,y0,x1,y1', name = 'bbox'): Rect {
  const n = (typeof v === 'string' ? v.split(/[,\s]+/).filter(Boolean) : [...v]).map((x) => (typeof x === 'number' ? x : typeof x === 'string' && x.trim() ? Number(x) : NaN));
  if (n.length !== 4 || n.some((x) => !Number.isFinite(x))) throw new Error(`${what}, four numbers in metres (IFC x and y), such as ${name === 'region' ? 'bbox:' : ''}0,0,40,25`);
  const r: Rect = [Math.min(n[0]!, n[2]!), Math.min(n[1]!, n[3]!), Math.max(n[0]!, n[2]!), Math.max(n[1]!, n[3]!)];
  if (!(r[2] > r[0] && r[3] > r[1])) throw new Error(`${name === 'region' ? 'region: the bbox' : 'bbox: the area'} has no size (x0 = x1 or y0 = y1)`);
  return r;
}

/** The text of a plan rectangle for a label: `area 0, 0 to 40, 25 m`. */
export function rectText(r: Rect): string {
  const f = (n: number): number => Math.round(n * 10) / 10;
  return `area ${f(r[0])}, ${f(r[1])} to ${f(r[2])}, ${f(r[3])} m`;
}

/** Parse `model`, `level:<name>`, `cell:<scheme>/<key>`, `bbox:x0,y0,x1,y1` or `box`. Throws an Error with the sentence to show. */
export function parseRegion(text: string): RegionSpec {
  const s = (text ?? '').trim();
  if (!s || s.toLowerCase() === 'model') return { kind: 'model' };
  if (s.toLowerCase() === 'box') return { kind: 'box' };
  const bb = /^bbox:(.*)$/i.exec(s);
  if (bb) return { kind: 'bbox', rect: parseBbox(bb[1]!, 'region: a bbox is bbox:x0,y0,x1,y1', 'region') };
  const m = /^(level|cell):(.*)$/i.exec(s);
  if (m) {
    const rest = m[2]!.trim();
    if (!rest) throw new Error(`region: "${m[1]!.toLowerCase()}:" needs a ${m[1]!.toLowerCase() === 'level' ? 'storey name' : 'scheme and key, such as cell:storey/<key>'}`);
    if (m[1]!.toLowerCase() === 'level') return { kind: 'level', name: rest };
    const slash = rest.indexOf('/');
    if (slash <= 0 || slash === rest.length - 1) throw new Error('region: a cell is cell:<scheme>/<key>, such as cell:tagPrefix/20');
    return { kind: 'cell', scheme: rest.slice(0, slash).trim(), key: rest.slice(slash + 1).trim() };
  }
  throw new Error(`region: "${s}" is not model, level:<name>, cell:<scheme>/<key>, bbox:x0,y0,x1,y1 or box`);
}

export interface RegionContext {
  scene: SceneModel;
  partition: PartitionSet | null;
  /** The section box in the VIEWER frame, when one is on. */
  box: readonly [number, number, number, number, number, number] | null;
}

export interface Region {
  spec: RegionSpec;
  /** For the title block: "Whole model", "Level Grade", "Cell Unit 20 (tagPrefix)". */
  label: string;
  /** For the file name: `model`, `level-Grade`, `cell-20`, `box`, plus `-area` for a dragged rectangle. */
  slug: string;
  /** The plan rectangle of the elements in the region (without the pins); null when it holds no element. */
  footprint: Rect | null;
  /** The element (index) is in the region. */
  element(i: number): boolean;
  /** The issue's pin is in the region. */
  issue(t: FieldTopic): boolean;
  /** The pin point (IFC frame) is in the region, for issues that have no level or location to go by. */
  point(x: number, y: number, z: number): boolean;
}

const slugOf = (s: string): string => s.replace(/[^\w.-]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40) || 'x';

/** Storeys in elevation order with the band of heights each owns (IFC z, metres): from half a metre under its level to half a metre under the next. */
export function levelBands(scene: SceneModel): Array<{ name: string; elevation: number; lo: number; hi: number }> {
  const st = [...scene.storeys].sort((a, b) => a.elevation - b.elevation);
  // Federated models name their levels differently ("Erdgeschoss", "00 groundfloor"): storeys at the same elevation (within 1 cm) share one band
  const lows = st.filter((s, i) => i === 0 || s.elevation - st[i - 1]!.elevation > 0.01).map((s) => s.elevation);
  return st.map((s) => {
    let k = 0;
    lows.forEach((e, i) => { if (e <= s.elevation + 0.01) k = i; });
    return { name: s.name, elevation: s.elevation, lo: k === 0 ? -Infinity : lows[k]! - 0.5, hi: k === lows.length - 1 ? Infinity : lows[k + 1]! - 0.5 };
  });
}

const extents = new WeakMap<object, Array<[number, number, number, number, number, number] | null>>();

/** The box of each cell of a scheme (minx, miny, minz, maxx, maxy, maxz, IFC frame): the cell's own, else the union of its members that are drawn. */
export function cellExtents(s: PartitionScheme, prep: PreparedPlan): Array<[number, number, number, number, number, number] | null> {
  const hit = extents.get(s);
  if (hit && hit.length === s.cells.length) return hit;
  const out: Array<[number, number, number, number, number, number] | null> = s.cells.map((c) => c.box ?? null);
  const own = new Set(s.cells.map((c, i) => (c.box ? i : -1)));
  for (let i = 0; i < prep.n && i < s.cellOf.length; i++) {
    const c = s.cellOf[i]!;
    if (c < 0 || own.has(c) || prep.kind[i] === 255) continue;
    const x0 = prep.rect[i * 4]!;
    const y0 = prep.rect[i * 4 + 1]!;
    const x1 = prep.rect[i * 4 + 2]!;
    const y1 = prep.rect[i * 4 + 3]!;
    const z0 = prep.z[i * 2]!;
    const z1 = prep.z[i * 2 + 1]!;
    const b = out[c];
    if (!b) out[c] = [x0, y0, z0, x1, y1, z1];
    else {
      if (x0 < b[0]) b[0] = x0;
      if (y0 < b[1]) b[1] = y0;
      if (z0 < b[2]) b[2] = z0;
      if (x1 > b[3]) b[3] = x1;
      if (y1 > b[4]) b[4] = y1;
      if (z1 > b[5]) b[5] = z1;
    }
  }
  extents.set(s, out);
  return out;
}

const inRect = (r: Rect, x: number, y: number): boolean => x >= r[0] && x <= r[2] && y >= r[1] && y <= r[3];

function cellOf(partition: PartitionSet | null, scheme: string, key: string): { scheme: PartitionScheme; index: number } | string {
  if (!partition) return 'the partitions are not computed (run partition.compute first)';
  const s = partition.schemes.find((x) => x.id.toLowerCase() === scheme.toLowerCase());
  if (!s) return `no scheme "${scheme}"; the schemes are ${partition.schemes.map((x) => x.id).join(', ')}`;
  const index = s.cells.findIndex((c) => c.key === key || c.name.toLowerCase() === key.toLowerCase());
  if (index < 0) return `no cell "${key}" in ${s.id}; some are ${s.cells.slice(0, 6).map((c) => c.key).join(', ')}`;
  return { scheme: s, index };
}

/** The cells of a scheme, for a picker: key and name. */
export function cellChoices(partition: PartitionSet | null, scheme: string): Array<{ key: string; name: string }> {
  const s = partition?.schemes.find((x) => x.id === scheme);
  return s ? s.cells.filter((c) => !c.retired && c.count > 0).map((c) => ({ key: c.key, name: c.name })) : [];
}

/** Resolve a region against a model. Throws an Error with a plain sentence when it cannot be (unknown storey, cell, no box). */
export function resolveRegion(spec: RegionSpec, cx: RegionContext, plan?: PreparedPlan): Region {
  const { scene } = cx;
  const shift = scene.originShift ?? [0, 0, 0];
  const prep = plan ?? prepareFootprints(scene.elements, shift);
  let label = 'Whole model';
  let slug = 'model';
  let element: (i: number) => boolean = () => true;
  let issue: (t: FieldTopic) => boolean = () => true;
  let point: (x: number, y: number, z: number) => boolean = () => true;

  if (spec.kind === 'level') {
    const bands = levelBands(scene);
    // the exact name, else the name without a trailing elevation ("Grade" for "Grade +0.0"), else a name that starts so, when one does
    const bare = (n: string): string => n.toLowerCase().replace(/\s*[+-]?\d+(\.\d+)?\s*m?$/, '').trim();
    const want = spec.name.toLowerCase();
    const starts = bands.filter((b) => b.name.toLowerCase().startsWith(want));
    const band = bands.find((b) => b.name.toLowerCase() === want) ?? bands.find((b) => bare(b.name) === want && bands.filter((x) => bare(x.name) === want).length === 1) ?? (starts.length === 1 ? starts[0] : undefined);
    if (!band) throw new Error(`region: no storey "${spec.name}"; the storeys are ${bands.map((b) => b.name).join(', ') || '(none)'}`);
    label = `Level ${band.name}`;
    slug = `level-${slugOf(band.name)}`;
    // a slab belongs to the level whose floor it is (its top just under it); a wall, column or machine
    // belongs to the level it stands on: one that only touches the level above with its top is not part of that level
    element = (i) => (prep.kind[i] === 0
      ? prep.z[i * 2 + 1]! > band.lo + 0.1 && prep.z[i * 2]! < band.hi - 0.1
      : prep.z[i * 2 + 1]! > band.lo + 0.55 && prep.z[i * 2]! < band.hi + 0.25);
    point = (_x, _y, z) => z >= band.lo && z < band.hi;
    issue = (t) => {
      const lv = t.field?.level?.name;
      if (lv) return lv.toLowerCase() === band.name.toLowerCase();
      return !!t.pin && point(t.pin.position[0], t.pin.position[1], t.pin.position[2]);
    };
  } else if (spec.kind === 'cell') {
    const c = cellOf(cx.partition, spec.scheme, spec.key);
    if (typeof c === 'string') throw new Error(`region: ${c}`);
    const cell = c.scheme.cells[c.index]!;
    label = `${c.scheme.label} ${cell.name}`;
    slug = `cell-${slugOf(cell.name || cell.key)}`;
    const idx = c.index;
    element = (i) => c.scheme.cellOf[i] === idx || !!c.scheme.more?.get(i)?.includes(idx);
    const box = cellExtents(c.scheme, prep)[idx] ?? undefined;
    point = (x, y, z) => !box || (x >= box[0] && x <= box[3] && y >= box[1] && y <= box[4] && z >= box[2] - 0.5 && z <= box[5] + 0.5);
    issue = (t) => {
      const ent = t.field?.location?.entries.find((e) => e.scheme === c.scheme.id);
      if (ent) return ent.key === cell.key;
      if (c.scheme.kind === 'storey' && t.field?.level) return t.field.level.name === cell.name;
      return !!t.pin && !!box && point(t.pin.position[0], t.pin.position[1], t.pin.position[2]);
    };
  } else if (spec.kind === 'bbox') {
    const r = spec.rect;
    label = `Area ${r.map((n) => Math.round(n * 10) / 10).join(', ')} m`;
    slug = 'area';
    element = (i) => prep.rect[i * 4 + 2]! >= r[0] && prep.rect[i * 4]! <= r[2] && prep.rect[i * 4 + 3]! >= r[1] && prep.rect[i * 4 + 1]! <= r[3];
    point = (x, y) => inRect(r, x, y);
    issue = (t) => !!t.pin && inRect(r, t.pin.position[0], t.pin.position[1]);
  } else if (spec.kind === 'box') {
    const b = cx.box;
    if (!b) throw new Error('region: there is no section box (switch the section box on in the viewer first)');
    label = 'Section box';
    slug = 'box';
    const x0 = b[0] + shift[0];
    const x1 = b[3] + shift[0];
    const y0 = -b[5] + shift[1];
    const y1 = -b[2] + shift[1];
    const z0 = b[1] + shift[2];
    const z1 = b[4] + shift[2];
    element = (i) => prep.rect[i * 4 + 2]! >= x0 && prep.rect[i * 4]! <= x1 && prep.rect[i * 4 + 3]! >= y0 && prep.rect[i * 4 + 1]! <= y1 && prep.z[i * 2 + 1]! >= z0 && prep.z[i * 2]! <= z1;
    point = (x, y, z) => x >= x0 && x <= x1 && y >= y0 && y <= y1 && z >= z0 && z <= z1;
    issue = (t) => !!t.pin && point(t.pin.position[0], t.pin.position[1], t.pin.position[2]);
  }

  // the rectangle of the elements the region holds: the main body of them, without the few distant strays (a Revit origin marker 190 m away
  // would make the building a speck); a box or an area the person set is taken as it is
  const MAX_SPAN = 1e7;
  const idx: number[] = [];
  for (let i = 0; i < prep.n; i++) {
    if (prep.kind[i] === 255 || !element(i)) continue;
    if (Math.abs(prep.rect[i * 4]!) > MAX_SPAN || Math.abs(prep.rect[i * 4 + 1]!) > MAX_SPAN) continue;
    idx.push(i);
  }
  const flat = new Float64Array(idx.length * 6);
  idx.forEach((i, k) => {
    flat[k * 6] = prep.rect[i * 4]!; flat[k * 6 + 1] = prep.rect[i * 4 + 1]!; flat[k * 6 + 2] = prep.z[i * 2]!;
    flat[k * 6 + 3] = prep.rect[i * 4 + 2]!; flat[k * 6 + 4] = prep.rect[i * 4 + 3]!; flat[k * 6 + 5] = prep.z[i * 2 + 1]!;
  });
  const body = mainBody(flat, idx.length);
  const use = spec.kind === 'box' ? body.all : body.box;
  const fp: Rect | null = use ? [use[0], use[1], use[3], use[4]] : null;
  return { spec, label, slug, footprint: spec.kind === 'bbox' ? spec.rect : fp, element, issue, point };
}

/** Apply a dragged rectangle on top of a region: elements and issues must also be inside it. */
export function withRect(base: Region, rect: Rect, plan: PreparedPlan, label = 'selected area'): Region {
  const norm: Rect = [Math.min(rect[0], rect[2]), Math.min(rect[1], rect[3]), Math.max(rect[0], rect[2]), Math.max(rect[1], rect[3])];
  return {
    ...base,
    label: `${base.label}, ${label}`,
    slug: `${base.slug}-area`,
    footprint: norm,
    element: (i) => base.element(i) && plan.rect[i * 4 + 2]! >= norm[0] && plan.rect[i * 4]! <= norm[2] && plan.rect[i * 4 + 3]! >= norm[1] && plan.rect[i * 4 + 1]! <= norm[3],
    issue: (t) => base.issue(t) && !!t.pin && inRect(norm, t.pin.position[0], t.pin.position[1]),
  };
}

/** Apply an area between grid lines on top of a region (overheadGrid.ts): elements that overlap it, issues inside it or on its edge. */
export function withQuad(base: Region, area: GridArea, plan: PreparedPlan): Region {
  const q = area.quad;
  const fp = quadBounds(q);
  return {
    ...base,
    label: `${base.label}, ${area.label}`,
    slug: `${base.slug}-${area.slug}`,
    footprint: fp,
    element: (i) => base.element(i) && rectHitsQuad([plan.rect[i * 4]!, plan.rect[i * 4 + 1]!, plan.rect[i * 4 + 2]!, plan.rect[i * 4 + 3]!], q),
    issue: (t) => base.issue(t) && !!t.pin && inQuad(q, t.pin.position[0], t.pin.position[1]),
    point: (x, y, z) => base.point(x, y, z) && inQuad(q, x, y),
  };
}

/** The place text of an issue for the table: level and location in role order ("Unit 20 › Level 2 › Bay C-D"). */
export function placeText(t: FieldTopic): string {
  return issuePath(t.field?.level?.name, t.field?.location).text;
}
