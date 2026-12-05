// Pin groups: pins that overlap merge into a count bubble, split by colour like a pie. One module for the viewer's plan, the 3D overlay and
// the maths the exported page runs (GPS_MATH_JS in overheadGps.ts holds the same algorithm as plain JavaScript; tests/issues-split.test.ts
// evaluates both on the same input, so they cannot drift). Pure: points in any unit (plan metres, screen pixels) and a radius in that unit.

export interface ClusterPoint {
  n: number;
  x: number;
  y: number;
  c?: string;
}
export interface PinGroup {
  x: number;
  y: number;
  /** Pin numbers, ascending. */
  ns: number[];
  /** All members within half a unit of the first: they share a point, so zooming in cannot split them. */
  same: boolean;
}
export interface Grouping {
  /** Biggest group first. */
  groups: PinGroup[];
  /** Pins alone. The excluded pin is in neither list: the caller draws it on top. */
  singles: number[];
}

/** Group the points that lie within `r` of each other (single link through a grid of cells `r` wide). `ex`: a pin that never joins a group (the selected one). */
export function groupPins(ps: readonly ClusterPoint[], r: number, ex: number | null = null): Grouping {
  const grid = new Map<string, ClusterPoint[]>();
  const list: ClusterPoint[] = [];
  const cell = (v: number): number => Math.floor(v / r);
  for (const p of ps) {
    if (p.n === ex) continue;
    list.push(p);
    const key = `${cell(p.x)},${cell(p.y)}`;
    const g = grid.get(key);
    if (g) g.push(p); else grid.set(key, [p]);
  }
  const used = new Set<number>();
  const out: Grouping = { groups: [], singles: [] };
  for (const p of list) {
    if (used.has(p.n)) continue;
    used.add(p.n);
    const m = [p];
    const cx = cell(p.x);
    const cy = cell(p.y);
    for (let dx = -1; dx <= 1; dx++) {
      for (let dy = -1; dy <= 1; dy++) {
        for (const q of grid.get(`${cx + dx},${cy + dy}`) ?? []) {
          if (used.has(q.n)) continue;
          if (Math.hypot(q.x - p.x, q.y - p.y) <= r) { used.add(q.n); m.push(q); }
        }
      }
    }
    if (m.length === 1) { out.singles.push(p.n); continue; }
    let sx = 0;
    let sy = 0;
    let same = true;
    for (const q of m) { sx += q.x; sy += q.y; if (Math.hypot(q.x - p.x, q.y - p.y) > 0.5) same = false; }
    m.sort((a, b) => a.n - b.n);
    out.groups.push({ x: sx / m.length, y: sy / m.length, ns: m.map((a) => a.n), same });
  }
  out.groups.sort((a, b) => b.ns.length - a.ns.length || a.ns[0]! - b.ns[0]!);
  return out;
}

/** The pie of a bubble: one wedge per colour (at most three and "other"), as SVG paths around 0,0 with radius `r`. */
export function pieSvg(cols: readonly string[], r: number): string {
  const m = new Map<string, number>();
  for (const c of cols) m.set(c, (m.get(c) ?? 0) + 1);
  let list = [...m.entries()].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1));
  if (list.length > 4) {
    const rest = list.slice(3).reduce((s, e) => s + e[1], 0);
    list = [...list.slice(0, 3), ['#9aa3af', rest]];
  }
  if (list.length === 1) return `<circle r="${r}" fill="${list[0]![0]}"/>`;
  let a0 = -Math.PI / 2;
  let out = '';
  for (const [col, k] of list) {
    const a1 = a0 + (2 * Math.PI * k) / cols.length;
    out += `<path d="M0 0L${(r * Math.cos(a0)).toFixed(2)} ${(r * Math.sin(a0)).toFixed(2)}A${r} ${r} 0 ${a1 - a0 > Math.PI ? 1 : 0} 1 ${(r * Math.cos(a1)).toFixed(2)} ${(r * Math.sin(a1)).toFixed(2)}z" fill="${col}"/>`;
    a0 = a1;
  }
  return out;
}

/** The radius of a bubble in pixels for `count` pins. */
export const bubbleRadius = (count: number): number => (count < 10 ? 12 : count < 100 ? 14 : 16);

/** A stable key of a grouping, to redraw only when it changed. */
export const groupingKey = (g: Grouping): string => `${g.groups.map((x) => x.ns.join('.')).join('|')}/${g.singles.length}`;
