// Overhead view: which partition outlines and labels a plan keeps. A whole-model plan of a multi-storey building draws the outlines of every storey on top
// of one another, and a Revit model names its tag-prefix units after walls ("Basic Wall:YV 21.1:4090343"): the page printed "2C12C10" and wall names over
// the plan. Rules (pure, tested in tests/issues-overhead-real.test.ts):
//   - never label a unit or cell with an element name (it holds a colon or starts with a wall or floor family);
//   - in a whole-model plan keep the cells of ONE storey (the one with most issues, else the lowest above grade); a cell that spans several storeys stays;
//   - drop a label (keep its outline) when it would collide with another label or with the scale bar, at the size of a phone screen; in a crowded
//     whole-model plan (over 12 outlines) the outlines left without a label go too.

import type { Rect } from './overheadFootprints';
import { levelOfZ } from './fieldLevel';
import type { StoreyRecord } from '../types';

/** An outline as the plan holds it, with the heights (IFC z, metres) of the cell's members when known. */
export interface LabelOutline { kind: 'unit' | 'cell'; label: string; rect: Rect; z?: [number, number] }

/** Does a label read as the name of an element ("Basic Wall:YV 21.1:4090343", "Wall - Exterior") rather than a place? */
export function looksLikeElementName(label: string): boolean {
  const s = label.trim();
  return /:/.test(s) || /^(basic |curtain |generic |compound |stacked )?(wall|floor|roof|slab|ceiling)\b/i.test(s) || /^ifc[a-z]{3,}/i.test(s);
}

/**
 * The storey a whole-model plan shows the spaces of: the one with most pins (the storey a pin's height falls in, as the level of an issue is), else the
 * lowest at or above grade, else the lowest. Null when the model has no storeys.
 */
export function pickStorey(storeys: readonly StoreyRecord[], pinZ: readonly number[]): { name: string; elevation: number } | null {
  const sorted = [...storeys].sort((a, b) => a.elevation - b.elevation);
  if (!sorted.length) return null;
  const counts = new Map<number, number>();
  for (const z of pinZ) {
    const l = levelOfZ(sorted, z);
    if (l && l.elevation !== undefined) counts.set(l.elevation, (counts.get(l.elevation) ?? 0) + 1);
  }
  let best: number | null = null;
  let n = 0;
  for (const [e, c] of [...counts].sort((a, b) => a[0] - b[0])) if (c > n) { n = c; best = e; }
  const s = (best !== null ? sorted.find((x) => x.elevation === best) : undefined) ?? sorted.find((x) => x.elevation >= -0.01) ?? sorted[0]!;
  return { name: s.name, elevation: s.elevation };
}

/** Does a cell belong to a single storey other than `keep`? A cell whose heights span more than one storey (a grid bay, a whole building) is not tied to one. */
function onOtherStorey(o: LabelOutline, storeys: readonly StoreyRecord[], keep: { elevation: number }): boolean {
  if (!o.z) return false;
  const sorted = [...storeys].sort((a, b) => a.elevation - b.elevation);
  const mid = (o.z[0] + o.z[1]) / 2;
  const lv = levelOfZ(sorted, mid);
  if (!lv || lv.elevation === undefined) return false;
  const at = sorted.findIndex((s) => s.elevation === lv.elevation);
  const h = sorted[at + 1] ? sorted[at + 1]!.elevation - sorted[at]!.elevation : 6;
  if (o.z[1] - o.z[0] > Math.max(h * 1.2, 1)) return false;
  return lv.elevation !== keep.elevation;
}

/** Pixel size of the plan the labels are laid out for (a phone screen). */
export const LABEL_VIEW_PX = 360;
const LABEL_H = 13;
/** More outlines than this in a whole-model plan: the ones without a label are left out. */
export const CROWDED = 12;
const labelW = (s: string): number => 6 * Math.min(s.length, 26) + 8;

/**
 * The outlines of a plan after the rules. `whole`: a whole-model plan (the rules about storeys and element names apply). `bounds`: the plan rectangle.
 * A dropped label is the empty string; the outline stays. Order and count are kept.
 */
export function tidyOutlines<T extends LabelOutline>(outlines: readonly T[], o: { whole: boolean; bounds: Rect; storeys: readonly StoreyRecord[]; pinZ: readonly number[] }): T[] {
  if (!outlines.length) return [];
  const keep = o.whole ? pickStorey(o.storeys, o.pinZ) : null;
  let list = outlines.map((x) => ({ ...x }));
  if (o.whole) {
    list = list.filter((x) => !(keep && x.kind === 'cell' && o.storeys.length > 1 && onOtherStorey(x, o.storeys, keep)));
    for (const x of list) if (looksLikeElementName(x.label)) x.label = '';
  }
  // labels at the size of a phone: bigger outlines first (they name the larger places), a label that collides with a placed one or with the scale bar goes
  const w = Math.max(o.bounds[2] - o.bounds[0], 1e-6);
  const h = Math.max(o.bounds[3] - o.bounds[1], 1e-6);
  const upx = Math.max(w, h) / LABEL_VIEW_PX;
  const viewH = h / upx;
  const placed: Array<[number, number, number, number]> = [[0, viewH - 52, 170, viewH]]; // the scale bar, bottom left
  const order = list.map((x, i) => i).sort((a, b) => (list[b]!.rect[2] - list[b]!.rect[0]) * (list[b]!.rect[3] - list[b]!.rect[1]) - (list[a]!.rect[2] - list[a]!.rect[0]) * (list[a]!.rect[3] - list[a]!.rect[1]) || a - b);
  for (const i of order) {
    const x = list[i]!;
    if (!x.label) continue;
    const px = (x.rect[0] - o.bounds[0]) / upx + 3;
    const py = (o.bounds[3] - x.rect[3]) / upx;
    const box: [number, number, number, number] = [px, py, px + labelW(x.label), py + LABEL_H];
    if (placed.some((b) => box[0] < b[2] && box[2] > b[0] && box[1] < b[3] && box[3] > b[1])) { x.label = ''; continue; }
    placed.push(box);
  }
  // a crowded whole-model plan: an outline whose text had to go says nothing, so it goes too
  return o.whole && list.length > CROWDED ? list.filter((x) => x.label) : list;
}
