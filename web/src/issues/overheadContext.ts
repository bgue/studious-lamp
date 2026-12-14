// Overhead view: a plan of a model built from proxies, parts and members. The usual layers (walls, slabs, spaces) may cover only a corner of the
// building: the cutaway of one level of a model whose facade is hundreds of IfcBuildingElementProxy and IfcBuildingElementPart draws a box where the
// building is much larger, and the pins stand outside anything drawn. When the drawn shapes do not cover the footprint, the other elements that tell what
// the building is (`CONTEXT` in overheadFootprints.ts: proxies, parts, members, plates, columns, beams, curtain walls) go under them as light outlines.
// MEP and furniture never do. Pure. Tested in tests/issues-overhead-real.test.ts.

import type { Rect } from './overheadFootprints';
import type { ShapeGroup, ShapeSet } from './overheadShapes';

/** The drawn shapes cover less than this share of the footprint: the plan looks empty. */
export const MIN_COVER = 0.5;
/** A pin this many metres outside the drawn shapes counts as outside anything drawn. */
export const PIN_SLACK = 1.5;

/** The rectangle of all outlines of a shape set (plan frame), or null when it has none. Ghost (context) groups are not counted when `skipContext`. */
export function shapesExtent(set: Pick<ShapeSet, 'groups'>, skipContext = true): Rect | null {
  let r: Rect | null = null;
  for (const g of set.groups) {
    if (skipContext && g.ctx) continue;
    for (let i = 0; i < g.polys.length;) {
      const k = g.polys[i++]!;
      for (let j = 0; j < k; j++, i += 2) {
        const x = g.polys[i]!;
        const y = g.polys[i + 1]!;
        if (!r) r = [x, y, x, y];
        else { if (x < r[0]) r[0] = x; if (y < r[1]) r[1] = y; if (x > r[2]) r[2] = x; if (y > r[3]) r[3] = y; }
      }
    }
  }
  return r;
}

/**
 * Does the plan look empty: the drawn rectangle covers under half of the footprint (`bounds`, pins excluded by the caller), or a pin lies outside it?
 * Nothing drawn at all counts as empty. `bounds` is the plan rectangle that is shown.
 */
export function needsContext(drawn: Rect | null, footprint: Rect | null, pins: ReadonlyArray<{ x: number; y: number }>): boolean {
  if (!footprint) return false;
  if (!drawn) return true;
  const area = (r: Rect): number => Math.max(0, r[2] - r[0]) * Math.max(0, r[3] - r[1]);
  const ix: Rect = [Math.max(drawn[0], footprint[0]), Math.max(drawn[1], footprint[1]), Math.min(drawn[2], footprint[2]), Math.min(drawn[3], footprint[3])];
  const total = area(footprint);
  if (total > 0 && area(ix) / total < MIN_COVER) return true;
  return pins.some((p) => p.x < drawn[0] - PIN_SLACK || p.x > drawn[2] + PIN_SLACK || p.y < drawn[1] - PIN_SLACK || p.y > drawn[3] + PIN_SLACK);
}

/** The shapes of the context elements as ONE group of light outlines (no fill), to be painted before the others. Null when there are none. */
export function contextGroup(groups: readonly ShapeGroup[]): ShapeGroup | null {
  const polys: number[] = [];
  let count = 0;
  for (const g of groups) { for (const v of g.polys) polys.push(v); count += g.count; }
  return count ? { band: 0, fill: '#8a94a3', stroke: '#8a94a3', alpha: 1, kind: 2, anchor: false, ctx: true, polys, count } : null;
}
