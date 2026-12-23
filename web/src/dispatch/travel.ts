// Walking on a site: along the two directions of the building grid (Manhattan), never a straight line and never roads or aisles. The planner and the
// walking order of the issue pages (issues/overheadRoute.ts) use the same rule, so a plan and a page never disagree. Pure.

/** Metres added for each level up or down: to the stairs and up them. */
export const LEVEL_CHANGE_METRES = 30;
export const WALK_SPEED = 1;

/** The distance along the grid plus the distance across it. `angle`: degrees the grid is turned, counter-clockwise. */
export function manhattan(ax: number, ay: number, bx: number, by: number, angle = 0): number {
  const dx = bx - ax, dy = by - ay;
  if (!angle) return Math.abs(dx) + Math.abs(dy);
  const r = (angle * Math.PI) / 180, c = Math.cos(r), s = Math.sin(r);
  return Math.abs(dx * c + dy * s) + Math.abs(dy * c - dx * s);
}

/**
 * The angle of the building grid from its axes: the direction most metres of axis run in, folded into -45 to 45 degrees (both directions of a square
 * grid count as one). 0 without axes.
 */
export function gridAngle(axes: ReadonlyArray<{ a: readonly number[]; b: readonly number[] }>): number {
  const bins = new Map<number, { w: number; sum: number }>();
  for (const { a, b } of axes) {
    const dx = b[0]! - a[0]!, dy = b[1]! - a[1]!, w = Math.hypot(dx, dy);
    if (!(w > 0.01)) continue;
    let d = ((Math.atan2(dy, dx) * 180) / Math.PI) % 90;
    if (d > 45) d -= 90; else if (d <= -45) d += 90;
    const k = Math.round(d) === -45 ? 45 : Math.round(d);
    const v = bins.get(k) ?? { w: 0, sum: 0 };
    v.w += w; v.sum += d * w;
    bins.set(k, v);
  }
  const best = [...bins.values()].sort((p, q) => q.w - p.w)[0];
  const deg = best ? Math.round((best.sum / best.w) * 100) / 100 : 0;
  return Math.abs(deg) < 0.05 ? 0 : deg;
}
