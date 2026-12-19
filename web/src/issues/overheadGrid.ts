// Overhead view: an area of the plan named by grid lines (`grid=A-C/1-4`), the way a crew names a part of a floor. Pure. Tested in
// tests/issues-overhead-grid.test.ts.
//
// The text is `[<grid name>:]<from>-<to>[/<from>-<to>]`: two axes of one direction of an IfcGrid, and optionally two of the other.
// With one pair the area runs the whole length of the grid the other way. Axes are lines (the segment of the file, extended), so the
// area is the quadrilateral where they cross; for a grid that is not square to the plan it is turned with it. Tags compare without case.
// Frames: the axes of `GridRecord` are the IFC project frame, metres, as the pins and the element bounds of the plan.

import type { GridAxis, GridRecord } from '../partition/types';
import type { Rect } from './overheadFootprints';

/** A pin within this distance outside the area still belongs to it (it sits on a boundary axis), metres. */
export const GRID_EDGE = 0.3;

export type Pt = [number, number];

export interface GridArea {
  /** The four corners, in order round the area. */
  quad: [Pt, Pt, Pt, Pt];
  /** For the title and the table: `grid A–C / 1–3` (with the grid name when the model has more than one). */
  label: string;
  /** For the file name: `grid-A-C-1-3`. */
  slug: string;
}

interface Spec { grid?: string; first: [string, string]; second?: [string, string] }

const RANGE = /^\s*([^\s\-–—/:]+)\s*[-–—]\s*([^\s\-–—/:]+)\s*$/;
const USAGE = 'grid: an area between grid lines is <from>-<to>, such as A-C, or A-C/1-4 for both directions (optionally <grid name>:A-C/1-4)';

function parseSpec(text: string): Spec {
  let s = (text ?? '').trim();
  if (!s) throw new Error(USAGE);
  let grid: string | undefined;
  const colon = s.lastIndexOf(':');
  if (colon >= 0) { grid = s.slice(0, colon).trim(); s = s.slice(colon + 1).trim(); if (!grid) throw new Error(USAGE); }
  const parts = s.split('/');
  if (parts.length > 2) throw new Error(USAGE);
  const pair = (p: string): [string, string] => {
    const m = RANGE.exec(p);
    if (!m) throw new Error(/^\s*[^\s\-–—/:]+\s*$/.test(p) ? `grid: "${p.trim()}" is one axis; give two, such as ${p.trim()}-<next axis> (the area lies between them)` : USAGE);
    return [m[1]!, m[2]!];
  };
  const first = pair(parts[0]!);
  return { ...(grid ? { grid } : {}), first, ...(parts.length === 2 ? { second: pair(parts[1]!) } : {}) };
}

const same = (a: string, b: string): boolean => a.trim().toLowerCase() === b.trim().toLowerCase();
const axisOf = (axes: readonly GridAxis[], tag: string): GridAxis | undefined => axes.find((a) => same(a.tag, tag));

/** The two axes of a family farthest apart (along the normal of its first axis): the whole extent of the grid that way. */
function extremes(axes: readonly GridAxis[]): [GridAxis, GridAxis] | null {
  if (axes.length < 2) return null;
  const a0 = axes[0]!;
  const dx = a0.b[0] - a0.a[0], dy = a0.b[1] - a0.a[1];
  const l = Math.hypot(dx, dy);
  if (l < 1e-9) return null;
  const nx = -dy / l, ny = dx / l;
  const off = (a: GridAxis): number => (a.a[0] - a0.a[0]) * nx + (a.a[1] - a0.a[1]) * ny;
  let lo = a0, hi = a0;
  for (const a of axes) { if (off(a) < off(lo)) lo = a; if (off(a) > off(hi)) hi = a; }
  return lo === hi ? null : [lo, hi];
}

/** Where the lines through two axes cross, or null when they are parallel. */
function cross(p: GridAxis, q: GridAxis): Pt | null {
  const d1x = p.b[0] - p.a[0], d1y = p.b[1] - p.a[1], d2x = q.b[0] - q.a[0], d2y = q.b[1] - q.a[1];
  const den = d1x * d2y - d1y * d2x;
  if (Math.abs(den) < 1e-9 * Math.hypot(d1x, d1y) * Math.hypot(d2x, d2y)) return null;
  const t = ((q.a[0] - p.a[0]) * d2y - (q.a[1] - p.a[1]) * d2x) / den;
  return [p.a[0] + t * d1x, p.a[1] + t * d1y];
}

const tagsOf = (axes: readonly GridAxis[]): string => axes.map((a) => a.tag).join(' ');

/** The area that `text` names in the grids of the model. Throws an Error with the sentence to show. */
export function gridArea(grids: readonly GridRecord[], text: string): GridArea {
  const spec = parseSpec(text);
  if (!grids.length) throw new Error('grid: the model has no grid lines (no IfcGrid in the file)');
  const pool = spec.grid ? grids.filter((g) => same(g.name, spec.grid!)) : grids;
  if (!pool.length) throw new Error(`grid: no grid is called "${spec.grid}"; the grids are ${grids.map((g) => `"${g.name}"`).join(', ')}`);
  // the grids where the first pair is in one direction and the second (if any) in the other
  const hits: Array<{ g: GridRecord; a: readonly GridAxis[]; b: readonly GridAxis[] }> = [];
  for (const g of pool) {
    for (const [a, b] of [[g.u, g.v], [g.v, g.u]] as const) {
      if (!axisOf(a, spec.first[0]) || !axisOf(a, spec.first[1])) continue;
      if (spec.second && (!axisOf(b, spec.second[0]) || !axisOf(b, spec.second[1]))) continue;
      hits.push({ g, a, b });
      break;
    }
  }
  const want = `${spec.first.join('-')}${spec.second ? `/${spec.second.join('-')}` : ''}`;
  if (!hits.length) {
    const list = pool.slice(0, 5).map((g) => `"${g.name}": ${tagsOf(g.u)} / ${tagsOf(g.v)}`).join('; ');
    throw new Error(`grid: no grid has the axes ${want}${spec.second ? ' (the two pairs in different directions)' : ''}. The axes are ${list}`);
  }
  if (hits.length > 1) throw new Error(`grid: ${want} is in more than one grid (${hits.map((h) => `"${h.g.name}"`).join(', ')}); name it, such as ${hits[0]!.g.name}:${want}`);
  const { g, a, b } = hits[0]!;
  if (g.curved) throw new Error(`grid: "${g.name}" has curved axes; an area needs straight ones`);
  const p1 = axisOf(a, spec.first[0])!, p2 = axisOf(a, spec.first[1])!;
  if (p1 === p2) throw new Error(`grid: ${spec.first[0]}-${spec.first[1]} is one axis; the area lies between two`);
  let q: [GridAxis, GridAxis] | null;
  if (spec.second) {
    q = [axisOf(b, spec.second[0])!, axisOf(b, spec.second[1])!];
    if (q[0] === q[1]) throw new Error(`grid: ${spec.second[0]}-${spec.second[1]} is one axis; the area lies between two`);
  } else q = extremes(b);
  if (!q) throw new Error(`grid: "${g.name}" has fewer than two axes the other way`);
  const c = [cross(p1, q[0]), cross(p1, q[1]), cross(p2, q[1]), cross(p2, q[0])];
  if (c.some((x) => !x)) throw new Error(`grid: in "${g.name}" the axes of ${want} do not cross the other direction (parallel)`);
  const named = grids.length > 1 ? `${g.name} ` : '';
  const pairText = (p: [string, string]): string => `${p[0]}–${p[1]}`;
  const label = `grid ${named}${pairText([p1.tag, p2.tag])}${spec.second ? ` / ${pairText([q[0].tag, q[1].tag])}` : ''}`;
  const slug = `grid-${[p1.tag, p2.tag, ...(spec.second ? [q[0].tag, q[1].tag] : [])].join('-')}`.replace(/[^A-Za-z0-9.-]+/g, '-').slice(0, 60);
  return { quad: c as [Pt, Pt, Pt, Pt], label, slug };
}

export function quadBounds(q: readonly Pt[]): Rect {
  const xs = q.map((p) => p[0]), ys = q.map((p) => p[1]);
  return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
}

function segDist(p: Pt, a: Pt, b: Pt): number {
  const dx = b[0] - a[0], dy = b[1] - a[1];
  const l2 = dx * dx + dy * dy;
  const t = l2 ? Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2)) : 0;
  return Math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy));
}

/** Is the point inside the quadrilateral, or within `edge` metres of its boundary. */
export function inQuad(q: readonly Pt[], x: number, y: number, edge = GRID_EDGE): boolean {
  let inside = false;
  for (let i = 0, j = q.length - 1; i < q.length; j = i++) {
    const [xi, yi] = q[i]!, [xj, yj] = q[j]!;
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  if (inside) return true;
  for (let i = 0; i < q.length; i++) if (segDist([x, y], q[i]!, q[(i + 1) % q.length]!) <= edge) return true;
  return false;
}

/** Does the rectangle [x0, y0, x1, y1] overlap the convex quadrilateral (separating axes: x, y and the normals of its edges). */
export function rectHitsQuad(r: Rect, q: readonly Pt[]): boolean {
  const corners: Pt[] = [[r[0], r[1]], [r[2], r[1]], [r[2], r[3]], [r[0], r[3]]];
  const axes: Pt[] = [[1, 0], [0, 1]];
  for (let i = 0; i < q.length; i++) { const a = q[i]!, b = q[(i + 1) % q.length]!; axes.push([a[1] - b[1], b[0] - a[0]]); }
  for (const [ax, ay] of axes) {
    let a0 = Infinity, a1 = -Infinity, b0 = Infinity, b1 = -Infinity;
    for (const p of corners) { const d = p[0] * ax + p[1] * ay; a0 = Math.min(a0, d); a1 = Math.max(a1, d); }
    for (const p of q) { const d = p[0] * ax + p[1] * ay; b0 = Math.min(b0, d); b1 = Math.max(b1, d); }
    if (a1 < b0 || b1 < a0) return false;
  }
  return true;
}
