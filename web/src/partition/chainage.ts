// Chainage (docs/design/partitions.md, 4.3): the station of an element along the alignments of the file, in bins.
// Pure. Plan only (the vertical alignment is not in this build), IFC project frame, metres.
//
// The alignment is a plan polyline. Its segments are indexed in a uniform grid (cell size 1.25 x `corridor`, segments sampled every
// corridor / 4) so that the 3 x 3 cells around a point hold every segment within `corridor` of it. Per element: the nearest segment
// of the nearest alignment, station = `startStation` + length to the foot point, offset = distance; over `corridor` there is no cell.
// Cell key: the bin start in metres (`<alignmentGuid>:<bin start>` when the file has several alignments); name `Ch 1+200–1+300`.

import { centreXY, growBox } from './gridBays';
import { newScheme } from './spatialTree';
import type { SchemeResult } from './spatialTree';
import type { AlignmentRecord, Box6, PartitionCell, PartitionInput, PartitionParams } from './types';

/** Bin sizes tried in order for `chainageBin: null`, metres. */
export const BIN_SIZES: readonly number[] = [10, 20, 25, 50, 100, 200, 500, 1000];
const MAX_BINS = 200;

interface Seg { x0: number; y0: number; x1: number; y1: number; len: number; before: number }
export interface PreparedAlignment {
  guid: string;
  name: string;
  index: number;
  start: number;
  length: number;
  segs: Seg[];
  cell: number;
  grid: Map<number, number[]>;
}

const cellKey = (ix: number, iy: number): number => (ix + 1048576) * 2097152 + (iy + 1048576);

/** Index an alignment for nearest-segment queries within `corridor`. */
export function prepareAlignment(a: AlignmentRecord, index: number, corridor: number): PreparedAlignment | null {
  const p = a.points;
  const segs: Seg[] = [];
  let before = 0;
  for (let i = 3; i + 2 < p.length; i += 3) {
    const x0 = p[i - 3]!, y0 = p[i - 2]!, x1 = p[i]!, y1 = p[i + 1]!;
    const len = Math.hypot(x1 - x0, y1 - y0);
    if (len < 1e-9) continue;
    segs.push({ x0, y0, x1, y1, len, before });
    before += len;
  }
  if (segs.length === 0) return null;
  const cell = Math.max(corridor, 0.01) * 1.25;
  const step = Math.max(corridor, 0.01) / 4;
  const grid = new Map<number, number[]>();
  segs.forEach((s, si) => {
    const k = Math.max(1, Math.ceil(s.len / step));
    let lastKey = NaN;
    for (let j = 0; j <= k; j++) {
      const t = j / k;
      const key = cellKey(Math.floor((s.x0 + (s.x1 - s.x0) * t) / cell), Math.floor((s.y0 + (s.y1 - s.y0) * t) / cell));
      if (key === lastKey) continue;
      lastKey = key;
      const list = grid.get(key);
      if (!list) grid.set(key, [si]);
      else if (list[list.length - 1] !== si) list.push(si);
    }
  });
  return { guid: a.guid, name: a.name, index, start: a.startStation, length: before, segs, cell, grid };
}

export interface StationHit { alignment: number; station: number; offset: number }

/** The station and offset of a plan point on one alignment, or null when it is further than `corridor`. */
export function stationOnAlignment(pa: PreparedAlignment, x: number, y: number, corridor: number): StationHit | null {
  const cx = Math.floor(x / pa.cell), cy = Math.floor(y / pa.cell);
  let bestD = Infinity, bestStation = 0;
  const seen = new Set<number>();
  for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) {
    const list = pa.grid.get(cellKey(cx + dx, cy + dy));
    if (!list) continue;
    for (const si of list) {
      if (seen.has(si)) continue;
      seen.add(si);
      const s = pa.segs[si]!;
      const ux = s.x1 - s.x0, uy = s.y1 - s.y0;
      let t = ((x - s.x0) * ux + (y - s.y0) * uy) / (s.len * s.len);
      t = t < 0 ? 0 : t > 1 ? 1 : t;
      const d = Math.hypot(x - (s.x0 + ux * t), y - (s.y0 + uy * t));
      if (d < bestD) { bestD = d; bestStation = pa.start + s.before + t * s.len; }
    }
  }
  return bestD <= corridor ? { alignment: pa.index, station: bestStation, offset: bestD } : null;
}

/** The nearest alignment's hit (ties: the earlier alignment). */
export function stationOfPoint(list: readonly PreparedAlignment[], x: number, y: number, corridor: number): StationHit | null {
  let best: StationHit | null = null;
  for (const pa of list) {
    const h = stationOnAlignment(pa, x, y, corridor);
    if (h && (!best || h.offset < best.offset - 1e-9)) best = h;
  }
  return best;
}

/** The bin size: `chainageBin`, else the smallest of 10, 20, 25, ... 1000 m giving at most 200 bins over `span`, else a multiple of 1000. */
export function binSize(span: number, chainageBin: number | null): number {
  if (chainageBin !== null && chainageBin > 0) return chainageBin;
  for (const b of BIN_SIZES) if (span / b <= MAX_BINS) return b;
  return Math.ceil(span / MAX_BINS / 1000) * 1000;
}

const pad3 = (v: number): string => { const s = String(v); return s.length >= 3 ? s : '0'.repeat(3 - s.length) + s; };
/** 1200 -> `1+200`, 1250.5 -> `1+250.5`, -50 -> `-0+050`. */
export function stationText(m: number): string {
  const neg = m < 0;
  const a = Math.abs(Math.round(m * 1000) / 1000);
  const km = Math.floor(a / 1000);
  const rest = a - km * 1000;
  const r = Number.isInteger(rest) ? pad3(rest) : (rest < 100 ? '0' : '') + (rest < 10 ? '0' : '') + String(rest);
  return `${neg ? '-' : ''}${km}+${r}`;
}

/** The `chainage` scheme of an input, or the reason there is none. */
export function chainageScheme(input: PartitionInput, params: Pick<PartitionParams, 'chainageBin' | 'corridor'>): SchemeResult {
  const sp = input.spatial;
  if (!sp || sp.alignments.length === 0) return { schemes: [], skipped: [{ kind: 'chainage', reason: 'the file has no IfcAlignment' }] };
  const prep = sp.alignments.map((a, i) => prepareAlignment(a, i, params.corridor)).filter((x): x is PreparedAlignment => x !== null);
  if (prep.length === 0) return { schemes: [], skipped: [{ kind: 'chainage', reason: 'no IfcAlignment has an axis this reader can flatten' }] };
  const n = input.globalIds.length;
  const lo = Math.min(...prep.map((p) => p.start)), hi = Math.max(...prep.map((p) => p.start + p.length));
  const bin = binSize(hi - lo, params.chainageBin);
  const several = prep.length > 1;
  const found = new Map<string, { guid: string; from: number; members: number[] }>();
  for (let e = 0; e < n; e++) {
    const c = centreXY(input.boxes, e);
    if (!c) continue;
    const h = stationOfPoint(prep, c[0], c[1], params.corridor);
    if (!h) continue;
    const from = Math.floor((h.station + 0.001) / bin) * bin; // 1 mm: an element on a bin edge must not flip on float noise
    const guid = prep[prep.findIndex((p) => p.index === h.alignment)]!.guid;
    const key = several ? `${guid}:${from}` : String(from);
    const f = found.get(key);
    if (f) f.members.push(e); else found.set(key, { guid, from, members: [e] });
  }
  if (found.size === 0) return { schemes: [], skipped: [{ kind: 'chainage', reason: `no element lies within ${params.corridor} m of an alignment` }] };
  const s = newScheme('chainage', n);
  const list = [...found.entries()].sort((a, b) => a[1].from - b[1].from || (a[0] < b[0] ? -1 : 1));
  let covered = 0;
  list.forEach(([key, f], ci) => {
    let box: Box6 | undefined;
    for (const e of f.members) { s.cellOf[e] = ci; box = growBox(box, input.boxes, e); }
    covered += f.members.length;
    const cell: PartitionCell = { key, name: `Ch ${stationText(f.from)}–${stationText(f.from + bin)}`, naming: 'auto', count: f.members.length, station: [f.from, f.from + bin] };
    if (box) cell.box = box;
    s.cells.push(cell);
  });
  s.coverage = covered / Math.max(1, n);
  return { schemes: [s], skipped: [] };
}
