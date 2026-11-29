// PreviousUid on a new revision (concrete-v2.md section 2.7). The ids of the new model are compared with the manifest of the earlier export:
//   1. the same Uid exists in the manifest: carried, nothing to record;
//   2. the revision matcher (src/revision/, GlobalId first, then signatures) paired the element with an earlier element that has a manifest
//      entry under another Uid: that Uid is the PreviousUid;
//   3. else the one manifest entry whose exact box (`boxUm`) lies within the tolerance on all six coordinates: its Uid is the PreviousUid;
//   none or several: nothing is carried (the old entry becomes an orphan, the new element is unmapped).
// Exact lookup first, then the box within a tolerance. No neighbour-cell hashes are ever computed. Linear: the tolerance search buckets the
// manifest by the min corner in tolerance-sized cells and looks at the 27 buckets around it (acceptance E8, G3). Pure.

import type { IdentityRecord } from './assign';
import type { ConcreteManifest, ManifestElement } from './manifest';

export interface PreviousOptions {
  /** Tolerance in micrometres on each of the six box coordinates. Default: the resolution (`identity.matchTolerance`). */
  toleranceUm?: number;
  /** The revision matcher's pairs: GlobalId of an element now -> GlobalId of its earlier element (`DiffEntry.head` -> `DiffEntry.base`). */
  pairs?: ReadonlyMap<string, string>;
}

export type PreviousHow = 'same' | 'pair' | 'box' | 'none';
export interface PreviousResult {
  /** Per record (same order): the earlier Uid, or ''. */
  previousUid: string[];
  how: PreviousHow[];
  /** Manifest entries that no element now carries or follows. */
  orphans: ManifestElement[];
}

const within = (a: readonly number[], b: readonly number[], tol: number): boolean => {
  for (let k = 0; k < 6; k++) if (Math.abs(a[k]! - b[k]!) > tol) return false;
  return true;
};

export function matchPrevious(records: readonly IdentityRecord[], prev: ConcreteManifest, o: PreviousOptions = {}): PreviousResult {
  const tol = o.toleranceUm ?? prev.identity.resolutionMm * 1000;
  const byUid = new Map<string, ManifestElement[]>();
  const byGid = new Map<string, ManifestElement[]>();
  for (const e of prev.elements) {
    (byUid.get(e.uid) ?? byUid.set(e.uid, []).get(e.uid)!).push(e);
    (byGid.get(e.globalId) ?? byGid.set(e.globalId, []).get(e.globalId)!).push(e);
  }
  const nowUids = new Set(records.map((r) => r.uid));
  const out: string[] = new Array(records.length).fill('');
  const how: PreviousHow[] = new Array(records.length).fill('none');
  const used = new Set<ManifestElement>();
  const open: number[] = [];
  for (let i = 0; i < records.length; i++) {
    const r = records[i]!;
    const same = byUid.get(r.uid);
    if (same) { how[i] = 'same'; for (const e of same) used.add(e); continue; }
    const baseGid = o.pairs?.get(r.globalId);
    const viaPair = baseGid !== undefined ? byGid.get(baseGid)?.find((e) => !nowUids.has(e.uid)) : undefined;
    if (viaPair) { out[i] = viaPair.uid; how[i] = 'pair'; used.add(viaPair); continue; }
    open.push(i);
  }
  // box tolerance among the manifest entries that nothing claimed yet
  const free = prev.elements.filter((e) => !used.has(e) && !nowUids.has(e.uid));
  const cellOf = (v: number): number => Math.floor(v / Math.max(1, tol));
  // a numeric bucket key (a collision only adds candidates: every candidate is checked against the box itself)
  const key = (x: number, y: number, z: number): number => (Math.imul(x, 73856093) ^ Math.imul(y, 19349663) ^ Math.imul(z, 83492791)) >>> 0;
  const grid = new Map<number, number[]>();
  for (let f = 0; f < free.length; f++) {
    const b = free[f]!.boxUm;
    const k = key(cellOf(b[0]!), cellOf(b[1]!), cellOf(b[2]!));
    const l = grid.get(k);
    if (l) l.push(f); else grid.set(k, [f]);
  }
  const claim = new Map<number, number[]>();
  for (const i of open) {
    const b = records[i]!.boxUm;
    const cx = cellOf(b[0]), cy = cellOf(b[1]), cz = cellOf(b[2]);
    let hit = -1, n = 0;
    for (let dx = -1; dx <= 1 && n < 2; dx++) for (let dy = -1; dy <= 1 && n < 2; dy++) for (let dz = -1; dz <= 1 && n < 2; dz++) {
      const l = grid.get(key(cx + dx, cy + dy, cz + dz));
      if (!l) continue;
      for (const f of l) if (within(b, free[f]!.boxUm, tol) && f !== hit) { hit = f; n++; }
    }
    if (n === 1) { const c = claim.get(hit); if (c) c.push(i); else claim.set(hit, [i]); }
  }
  for (const [f, who] of claim) {
    if (who.length !== 1) continue; // two new elements want one old entry: no carry for either
    const e = free[f]!;
    out[who[0]!] = e.uid;
    how[who[0]!] = 'box';
    used.add(e);
  }
  const orphans = prev.elements.filter((e) => !used.has(e) && !nowUids.has(e.uid));
  return { previousUid: out, how, orphans };
}
