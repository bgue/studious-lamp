// The rows of the clash collection: penetration rows and clearance results of the open model, as the fields a script reads.
// Pure; the engine (engine.ts) supplies what the checks found.

import { viewerToIfc } from '../../../../bcf/model';
import { clashKey } from '../../../../issues/clash';
import type { ClashCheck, ClashResult } from '../../../../issues/clash';
import { penetrationResult, STATUS_TEXT } from '../../../../penetrations/clash';
import type { Penetration } from '../../../../penetrations/analysis';
import type { SceneModel } from '../../../../types';

export interface ClashRow {
  key: string;
  title: string;
  check: ClashCheck;
  /** Larger is worse. */
  severity: number;
  priority: string;
  /** `opening`, `no opening` or `unknown` for a penetration; empty for a clearance clash. */
  status: string;
  /** Smallest clearance between the element and its opening, mm (a clearance clash: its distance); null when unknown. */
  gap: number | null;
  storey: string;
  /** The elevation of that storey, metres; null when unknown. */
  elevation: number | null;
  /** The two GlobalIds, the MEP (or focus) element first. */
  first: string;
  second: string;
  /** Where the two meet, IFC metres. */
  x: number;
  y: number;
  z: number;
  /** The same point in the viewer frame (for ordering by distance on the screen's axes it is not used; kept for the camera). */
  at: [number, number, number];
}

export interface ClashData {
  checks: ClashCheck[];
  rows: ClashRow[];
  /** Per element: how many clashes it is in and the worst severity. */
  byElement: Map<string, { count: number; worst: number }>;
}

const label = (scene: SceneModel, id: number): string => {
  const e = scene.elements[id];
  if (!e) return `#${id}`;
  return e.name && e.name.trim() ? e.name : `${e.ifcClass.replace(/^Ifc/, '')} #${id}`;
};

/** The rows of a penetration analysis. A row with no GlobalId on one of its elements is left out, as in the Penetrations panel's raise. */
export function penetrationRows(rows: readonly Penetration[], scene: SceneModel): ClashRow[] {
  const out: ClashRow[] = [];
  const storeyName = (s: number | null): string => (s === null ? '-' : (scene.storeys[s]?.name ?? String(s)));
  for (const p of rows) {
    const r = penetrationResult(p, { guid: (id) => scene.elements[id]?.globalId || undefined, label: (id) => label(scene, id), storeyName });
    if (!r) continue;
    out.push(rowOf(r, scene, STATUS_TEXT[p.status], p.gapMm, p.storey));
  }
  return out;
}

/** The rows of the results a clearance run holds. */
export function clearanceRows(results: readonly ClashResult[], scene: SceneModel): ClashRow[] {
  return results.map((r) => rowOf(r, scene, '', r.attach.kind === 'measurement' ? Math.round(r.attach.distanceM * 1000) : null, storeyOfPair(scene, r.a, r.b)));
}

function storeyOfPair(scene: SceneModel, a: string, b: string): number | null {
  for (const g of [a, b]) {
    const id = scene.byGlobalId.get(g);
    const s = id === undefined ? null : scene.elements[id]?.storey ?? null;
    if (s !== null && scene.storeys[s]) return s;
  }
  return null;
}

function rowOf(r: ClashResult, scene: SceneModel, status: string, gap: number | null, storeyIx: number | null): ClashRow {
  const [x, y, z] = viewerToIfc(r.location, scene.originShift);
  const st = storeyIx === null ? undefined : scene.storeys[storeyIx];
  return {
    key: `clash:${clashKey(r.check, r.a, r.b)}`, title: r.title, check: r.check, severity: r.severity, priority: r.priority, status, gap, storey: st?.name ?? '-', elevation: st ? st.elevation : null,
    first: r.a, second: r.b, x, y, z, at: [r.location[0], r.location[1], r.location[2]],
  };
}

/** Worst first; ties by title, so the order never depends on the engine. */
export function bySeverity(rows: readonly ClashRow[]): ClashRow[] {
  return [...rows].sort((a, b) => b.severity - a.severity || a.title.localeCompare(b.title, 'en', { numeric: true }) || (a.key < b.key ? -1 : 1));
}

export function dataOf(rows: ClashRow[], checks: ClashCheck[]): ClashData {
  const sorted = bySeverity(rows);
  const byElement = new Map<string, { count: number; worst: number }>();
  for (const r of sorted) {
    for (const g of [r.first, r.second]) {
      const e = byElement.get(g);
      if (e) {
        e.count++;
        if (r.severity > e.worst) e.worst = r.severity;
      } else byElement.set(g, { count: 1, worst: r.severity });
    }
  }
  return { checks, rows: sorted, byElement };
}

/** The elements of every clash, each once, in the order of the rows. */
export function clashingElements(d: ClashData): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const r of d.rows) {
    for (const g of [r.first, r.second]) {
      if (!seen.has(g)) {
        seen.add(g);
        out.push(g);
      }
    }
  }
  return out;
}

/** The elements that clash with any of `of` (the partners; an element of `of` is in the answer only when it clashes with another one). */
export function partnersOf(d: ClashData, of: ReadonlySet<string>): Set<string> {
  const out = new Set<string>();
  for (const r of d.rows) {
    if (of.has(r.first)) out.add(r.second);
    if (of.has(r.second)) out.add(r.first);
  }
  return out;
}

const dist2 = (a: readonly number[], b: readonly number[]): number => (a[0]! - b[0]!) ** 2 + (a[1]! - b[1]!) ** 2 + (a[2]! - b[2]!) ** 2;

/** A walk that always goes to the nearest clash left, starting at the worst one. */
export function nearestChain(rows: readonly ClashRow[]): ClashRow[] {
  const left = bySeverity(rows);
  const out: ClashRow[] = [];
  let at: readonly number[] | null = null;
  while (left.length) {
    let best = 0;
    if (at) {
      let bd = Infinity;
      for (let i = 0; i < left.length; i++) {
        const d = dist2(at, left[i]!.at);
        if (d < bd - 1e-12) {
          bd = d;
          best = i;
        }
      }
    }
    const [next] = left.splice(best, 1);
    out.push(next!);
    at = next!.at;
  }
  return out;
}
