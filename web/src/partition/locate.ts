// Locate (design 4.8): the path of an element, a point or a tag text. Pure, no DOM.
//
// Order: the element's cells first; for roles still empty, the point (storey and band by z, bay and chainage by plan position, cluster by the
// nearest cluster bounds within `clusterGap`), then the tag. Spaces and facility parts have no bounds, so a bare point never gets them.
// A manual override of the user wins over all. Only schemes in the path are used; facets (zone, system) never.

import { buildPath } from './path';
import { applyTagRule } from './tagPrefix';
import { ROLE_OF_KIND } from './types';
import type { AssignHow, LocateQuery, LocationEntry, LocationPath, PartitionCell, PartitionInput, PartitionScheme, PartitionSet, SchemeRole } from './types';

/** The levelOfZ tolerance: an element belongs to the highest deck at or below its lowest point plus 0.3 m. */
export const LEVEL_TOLERANCE_M = 0.3;

/** A set as `compute` returns it: the tag rule is kept for the lookup of a tag text. */
export type LocatableSet = PartitionSet & { tagRule?: string | null };

/** Point lookups that need the file geometry (the P1 modules): the index of the cell in the scheme, or -1. */
export interface PointResolvers {
  gridBay?(scheme: PartitionScheme, x: number, y: number): number;
  chainage?(scheme: PartitionScheme, x: number, y: number): number;
}

export interface LocateContext {
  /** Manual overrides: GlobalId, scheme id, cell key (`StoredPartitions.overrides`). */
  overrides?: Record<string, Record<string, string>>;
  resolvers?: PointResolvers;
}

const planDist = (b: NonNullable<PartitionCell['box']>, x: number, y: number): number => Math.hypot(Math.max(0, b[0] - x, x - b[3]), Math.max(0, b[1] - y, y - b[4]));

function byLevel(cells: readonly PartitionCell[], idx: number[], z: number): number {
  let best = -1;
  let bz = -Infinity;
  let lowest = -1;
  let lz = Infinity;
  for (const k of idx) {
    const e = cells[k]!.elevation!;
    if (e < lz) { lz = e; lowest = k; }
    if (e <= z + LEVEL_TOLERANCE_M && e > bz) { bz = e; best = k; }
  }
  return best >= 0 ? best : lowest;
}

/** The three path slots; cheaper than a Map in the loop over thousands of issue points. */
class RoleSlots {
  private readonly v: Array<LocationEntry | undefined> = [undefined, undefined, undefined];
  private static ix(r: SchemeRole): number { return r === 'unit' ? 0 : r === 'part' ? 1 : r === 'cell' ? 2 : -1; }
  has(r: SchemeRole): boolean { const i = RoleSlots.ix(r); return i >= 0 && this.v[i] !== undefined; }
  get(r: SchemeRole): LocationEntry | undefined { const i = RoleSlots.ix(r); return i >= 0 ? this.v[i] : undefined; }
  set(r: SchemeRole, e: LocationEntry): void { const i = RoleSlots.ix(r); if (i >= 0) this.v[i] = e; }
  list(): LocationEntry[] { return this.v.filter((e): e is LocationEntry => e !== undefined); }
}

export interface Locator {
  /** Index of an element in the input, or -1. */
  indexOf(globalId: string): number;
  entries(q: LocateQuery): LocationEntry[];
  path(q: LocateQuery): LocationPath;
}

export function createLocator(set: LocatableSet, input: PartitionInput, ctx: LocateContext = {}): Locator {
  let byGid: Map<string, number> | null = null;
  const indexOf = (gid: string): number => {
    if (!byGid) { byGid = new Map(); input.globalIds.forEach((g, i) => { if (!byGid!.has(g)) byGid!.set(g, i); }); }
    return byGid.get(gid) ?? -1;
  };
  const liveCache = new Map<PartitionScheme, number[]>();
  const levelCache = new Map<string, number[]>();
  const live = (s: PartitionScheme): number[] => {
    let l = liveCache.get(s);
    if (!l) { l = s.cells.map((_c, k) => k).filter((k) => !s.cells[k]!.retired); liveCache.set(s, l); }
    return l;
  };
  /** Cells with a level, restricted by parent: `undefined` all, `null` those without a parent, a key those under it. */
  const levels = (s: PartitionScheme, parent: string | null | undefined): number[] => {
    const id = `${s.id}|${parent === undefined ? '*' : parent === null ? '-' : parent}`;
    let l = levelCache.get(id);
    if (!l) {
      l = live(s).filter((k) => s.cells[k]!.elevation !== undefined && (parent === undefined || (parent === null ? s.cells[k]!.parent === undefined : s.cells[k]!.parent?.key === parent)));
      levelCache.set(id, l);
    }
    return l;
  };
  const pathSchemes = set.schemes.filter((s) => s.inPath && ROLE_OF_KIND[s.kind] !== 'facet');
  const roleScheme: Record<SchemeRole, PartitionScheme | undefined> = { unit: undefined, part: undefined, cell: undefined, facet: undefined };
  for (const s of pathSchemes) roleScheme[ROLE_OF_KIND[s.kind]] ??= s;
  const tagScheme = pathSchemes.find((p) => p.kind === 'tagPrefix');
  const entry = (s: PartitionScheme, c: PartitionCell, how: AssignHow): LocationEntry => ({ scheme: s.id, kind: s.kind, key: c.key, name: c.name, how });
  const elementHow = (s: PartitionScheme): AssignHow => (s.origin === 'file' ? 'file' : s.kind === 'tagPrefix' ? 'tag' : 'geometry');

  function entries(q: LocateQuery): LocationEntry[] {
    const got = new RoleSlots();
    const gid = q.globalId;
    const i = gid !== undefined ? indexOf(gid) : -1;
    // the element, with its manual overrides first
    if (gid !== undefined) {
      const ov = ctx.overrides?.[gid];
      for (const s of pathSchemes) {
        const role = ROLE_OF_KIND[s.kind];
        const k = ov?.[s.id];
        if (k !== undefined) {
          const c = s.cells.find((x) => x.key === k);
          if (c) { got.set(role, entry(s, c, 'manual')); continue; }
        }
        if (i >= 0 && !got.has(role)) {
          const ci = s.cellOf[i]!;
          if (ci >= 0 && s.cells[ci]) got.set(role, entry(s, s.cells[ci]!, elementHow(s)));
        }
      }
    }
    // the point, for roles still empty
    const pt = q.point;
    if (pt && Number.isFinite(pt[0] + pt[1] + pt[2])) {
      const [x, y, z] = pt;
      for (const role of ['unit', 'part', 'cell'] as const) {
        if (got.has(role)) continue;
        const s = roleScheme[role];
        if (!s) continue;
        const withBoundsOnly = (): number[] => live(s);
        let ci = -1;
        if (s.kind === 'storey') {
          ci = byLevel(s.cells, levels(s, undefined), z);
        } else if (s.kind === 'elevationBand') {
          const unit = got.get('unit');
          let idx = unit?.key !== undefined ? levels(s, unit.key) : [];
          if (idx.length === 0) idx = levels(s, null);
          if (idx.length === 0) idx = levels(s, undefined);
          ci = byLevel(s.cells, idx, z);
        } else if (s.kind === 'xyCluster') {
          let bd = set.params.clusterGap;
          for (const k of withBoundsOnly()) {
            const b = s.cells[k]!.box;
            if (!b) continue;
            const d = planDist(b, x, y);
            if (d <= bd && (ci < 0 || d < bd)) { bd = d; ci = k; }
          }
        } else if (s.kind === 'gridBay') {
          if (ctx.resolvers?.gridBay) ci = ctx.resolvers.gridBay(s, x, y);
          else {
            let ba = Infinity;
            for (const k of withBoundsOnly()) {
              const b = s.cells[k]!.box;
              if (!b || x < b[0] || x > b[3] || y < b[1] || y > b[4]) continue;
              const a = (b[3] - b[0]) * (b[4] - b[1]);
              if (a < ba) { ba = a; ci = k; }
            }
          }
        } else if (s.kind === 'chainage') {
          if (ctx.resolvers?.chainage) ci = ctx.resolvers.chainage(s, x, y);
        }
        if (ci >= 0 && s.cells[ci]) got.set(role, entry(s, s.cells[ci]!, 'point'));
      }
    }
    // the tag, for the unit role still empty
    if (q.tag && !got.has('unit')) {
      const s = tagScheme;
      const rule = set.tagRule ?? set.params.tagPattern;
      if (s && rule) {
        const u = applyTagRule(rule, q.tag).unit;
        const c = u !== undefined ? s.cells.find((x) => x.key === u && !x.retired) : undefined;
        if (c) got.set('unit', entry(s, c, 'tag'));
      }
    }
    return got.list();
  }

  return { indexOf, entries, path: (q) => buildPath(entries(q)) };
}

/** One-shot form: `locate(set, input, query)`. For many queries use `createLocator` once. */
export const locate = (set: LocatableSet, input: PartitionInput, q: LocateQuery, ctx: LocateContext = {}): LocationPath => createLocator(set, input, ctx).path(q);
