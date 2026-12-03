// Spatial-tree schemes (docs/design/partitions.md, 4.1): facility, storey, facility part, space, and the facet schemes zone and system.
// Pure: a function of `PartitionInput`. Every cell is stated by the file (`origin: 'file'`); nothing here looks at geometry.
//
// An element's cells: climb from its container (`spatial.containers`) to the root; the first node of each class family gives the cell.
// Models without `spatial` (sidecars written before this build) get the storey scheme from `storeys` and `storeyOf` only.

import { ROLE_OF_KIND } from './types';
import type { PartitionCell, PartitionInput, PartitionScheme, SchemeKind, SkippedScheme, SpatialData } from './types';

/** What a scheme builder returns: the schemes it made and, for kinds it tried and could not make, a plain sentence why. */
export interface SchemeResult { schemes: PartitionScheme[]; skipped: SkippedScheme[] }

export const FACILITY_CLASSES: ReadonlySet<string> = new Set(['ifcbuilding', 'ifcbridge', 'ifcroad', 'ifcrailway', 'ifcmarinefacility', 'ifcfacility']);
export const FACILITY_PART_CLASSES: ReadonlySet<string> = new Set(['ifcfacilitypart', 'ifcbridgepart', 'ifcroadpart', 'ifcrailwaypart', 'ifcmarinepart', 'ifcfacilitypartcommon']);
const STOREY = 'ifcbuildingstorey';
const SPACE = 'ifcspace';
const ZONE = 'ifczone';

export const LABELS: Readonly<Partial<Record<SchemeKind, string>>> = {
  facility: 'Facility', storey: 'Storey', facilityPart: 'Part', space: 'Space', zone: 'Zone', system: 'System', gridBay: 'Bay', chainage: 'Chainage',
};

/** An empty scheme of a kind, origin `file`. */
export function newScheme(kind: SchemeKind, n: number, exclusive = true): PartitionScheme {
  return {
    id: kind, kind, role: ROLE_OF_KIND[kind], origin: 'file', label: LABELS[kind] ?? kind, exclusive, inPath: false,
    cells: [], cellOf: new Int32Array(n).fill(-1), coverage: 0,
  };
}

const lower = (s: string): string => s.toLowerCase();

/** Per node, the nearest ancestor (or itself) of each family; -1 for none. Memoised walk, O(nodes). */
function families(sp: SpatialData): { facility: Int32Array; storey: Int32Array; part: Int32Array; space: Int32Array } {
  const n = sp.nodes.length;
  const out = { facility: new Int32Array(n).fill(-2), storey: new Int32Array(n).fill(-2), part: new Int32Array(n).fill(-2), space: new Int32Array(n).fill(-2) };
  const visit = (i: number, depth: number): void => {
    if (out.storey[i] !== -2) return;
    const node = sp.nodes[i]!;
    const p = node.parent >= 0 && node.parent < n && node.parent !== i && depth < 64 ? node.parent : -1;
    if (p >= 0) visit(p, depth + 1);
    const c = lower(node.ifcClass);
    out.facility[i] = FACILITY_CLASSES.has(c) ? i : p >= 0 ? out.facility[p]! : -1;
    out.storey[i] = c === STOREY ? i : p >= 0 ? out.storey[p]! : -1;
    out.part[i] = FACILITY_PART_CLASSES.has(c) ? i : p >= 0 ? out.part[p]! : -1;
    out.space[i] = c === SPACE ? i : p >= 0 ? out.space[p]! : -1;
  };
  for (let i = 0; i < n; i++) visit(i, 0);
  // a cycle can leave -2 behind
  for (const a of [out.facility, out.storey, out.part, out.space]) for (let i = 0; i < n; i++) if (a[i] === -2) a[i] = -1;
  return out;
}

const cmpStr = (a: string, b: string): number => (a < b ? -1 : a > b ? 1 : 0);
const nodeName = (n: { name: string; longName?: string; ifcClass: string }): string => n.name || n.longName || n.ifcClass;

/**
 * The spatial-tree schemes of an input. `storey` (file cells keyed by GlobalId; storeys of the same name and elevation within 1 cm
 * share a cell, as the build merges them), `facility` (only when the file has two or more), `facilityPart`, `space`, and the facets
 * `zone` and `system` (not exclusive: `more` holds the further cells of an element).
 */
export function spatialTreeSchemes(input: PartitionInput): SchemeResult {
  const n = input.globalIds.length;
  const schemes: PartitionScheme[] = [];
  const skipped: SkippedScheme[] = [];
  const sp = input.spatial;

  // ---- node -> cell index of each family (cells in a stable order, only those with members, except storeys)
  const nodeCell = (kind: 'facility' | 'facilityPart' | 'space'): { cells: PartitionCell[]; cellOfNode: Int32Array; of: Int32Array } | null => {
    if (!sp) return null;
    const fam = families(sp);
    const arr = kind === 'facility' ? fam.facility : kind === 'facilityPart' ? fam.part : fam.space;
    const cellOfNode = new Int32Array(sp.nodes.length).fill(-1);
    const cells: PartitionCell[] = [];
    const of = new Int32Array(n).fill(-1);
    for (let e = 0; e < n; e++) {
      const c = sp.containers.get(input.globalIds[e]!);
      if (!c) continue;
      const target = arr[c.node]!;
      if (target < 0) continue;
      if (cellOfNode[target]! < 0) {
        cellOfNode[target] = cells.length;
        const node = sp.nodes[target]!;
        cells.push({ key: node.guid, name: nodeName(node), naming: 'file', count: 0 });
      }
      of[e] = cellOfNode[target]!;
      cells[of[e]!]!.count++;
    }
    return { cells, cellOfNode, of };
  };

  // ---- storey
  {
    const s = newScheme('storey', n);
    interface Src { guid?: string; name: string; elevation: number }
    const sources: Src[] = sp ? sp.nodes.filter((x) => lower(x.ifcClass) === STOREY).map((x) => ({ guid: x.guid, name: nodeName(x), elevation: x.elevation ?? 0 })) : [];
    const fromNodes = sources.length > 0;
    if (!fromNodes) for (const x of input.storeys) sources.push({ guid: x.guid, name: x.name, elevation: x.elevation });
    if (fromNodes) for (const x of input.storeys) sources.push({ guid: x.guid, name: x.name, elevation: x.elevation }); // guessed storeys may name more
    // cells: one per (name, elevation within 1 cm), the first source's GlobalId as key, sorted by elevation
    const reps: Src[] = [];
    for (const x of sources) if (!reps.some((r) => r.name === x.name && Math.abs(r.elevation - x.elevation) <= 0.01)) reps.push(x);
    reps.sort((a, b) => a.elevation - b.elevation || cmpStr(a.name, b.name) || cmpStr(a.guid ?? '', b.guid ?? ''));
    const cellOfSrc = (x: Src): number => reps.findIndex((r) => r.name === x.name && Math.abs(r.elevation - x.elevation) <= 0.01);
    for (const r of reps) s.cells.push({ key: r.guid || `${r.name}@${r.elevation.toFixed(3)}`, name: r.name, naming: 'file', count: 0, elevation: r.elevation });
    const nodeCell = new Map<number, number>();
    if (sp) sp.nodes.forEach((x, i) => { if (lower(x.ifcClass) === STOREY) nodeCell.set(i, cellOfSrc({ name: nodeName(x), elevation: x.elevation ?? 0 })); });
    const storeyCell = new Map<number, number>(); // input storey id -> cell
    for (const x of input.storeys) storeyCell.set(x.id, cellOfSrc(x));
    const fam = sp ? families(sp) : null;
    let stated = 0;
    for (let e = 0; e < n; e++) {
      let ci = -1;
      if (sp && fam) {
        const c = sp.containers.get(input.globalIds[e]!);
        const st = c ? fam.storey[c.node]! : -1;
        if (st >= 0) { ci = nodeCell.get(st) ?? -1; if (ci >= 0) stated++; }
      }
      if (ci < 0 && input.storeyOf[e]! >= 0) ci = storeyCell.get(input.storeyOf[e]!) ?? -1; // guessed by height, or no spatial block
      if (ci >= 0) { s.cellOf[e] = ci; s.cells[ci]!.count++; }
    }
    if (s.cells.length === 0) skipped.push({ kind: 'storey', reason: 'the file has no IfcBuildingStorey' });
    else {
      const assigned = s.cellOf.reduce((a, c) => a + (c >= 0 ? 1 : 0), 0);
      // guessed storeys count for display only: coverage is the share the file states
      const statedShare = fromNodes ? stated : assigned;
      s.coverage = statedShare / Math.max(1, n);
      if (fromNodes && assigned > stated) s.confidence = Math.round((stated / Math.max(1, assigned)) * 1000) / 1000;
      schemes.push(s);
    }
  }

  // ---- facility, facility part, space
  const facilityNodes = sp ? sp.nodes.filter((x) => FACILITY_CLASSES.has(lower(x.ifcClass))).length : 0;
  const tree: Array<['facility' | 'facilityPart' | 'space', string]> = [
    ['facility', 'the file has fewer than two facilities (IfcBuilding, IfcBridge, ...)'],
    ['facilityPart', 'the file has no facility part (IfcBridgePart, ...)'],
    ['space', 'the file has no IfcSpace with elements in it'],
  ];
  for (const [kind, why] of tree) {
    if (!sp) { skipped.push({ kind, reason: 'the model has no spatial structure (read before this build)' }); continue; }
    if (kind === 'facility' && facilityNodes < 2) { skipped.push({ kind, reason: why }); continue; }
    const r = nodeCell(kind);
    if (!r || r.cells.length === 0) { skipped.push({ kind, reason: why }); continue; }
    const s = newScheme(kind, n);
    s.cells = r.cells;
    s.cellOf = r.of;
    s.coverage = r.of.reduce((a, c) => a + (c >= 0 ? 1 : 0), 0) / Math.max(1, n);
    schemes.push(s);
  }

  // ---- zone, system: elements by GlobalId, nodes through their descendants
  if (sp) {
    const idx = new Map<string, number>();
    input.globalIds.forEach((g, i) => idx.set(g, i));
    for (const kind of ['zone', 'system'] as const) {
      const groups = sp.groups.filter((g) => (lower(g.ifcClass) === ZONE) === (kind === 'zone'));
      const members: number[][] = groups.map(() => []);
      const ofNode = new Map<number, number[]>();
      groups.forEach((g, gi) => { for (const nd of g.nodes) (ofNode.get(nd) ?? ofNode.set(nd, []).get(nd)!).push(gi); });
      const sets: Array<Set<number>> = groups.map((g) => new Set(g.elements.map((x) => idx.get(x)).filter((x): x is number => x !== undefined)));
      if (ofNode.size) {
        for (let e = 0; e < n; e++) {
          const c = sp.containers.get(input.globalIds[e]!);
          for (let nd = c ? c.node : -1, d = 0; nd >= 0 && d < 64; nd = sp.nodes[nd]!.parent, d++) for (const gi of ofNode.get(nd) ?? []) sets[gi]!.add(e);
        }
      }
      groups.forEach((_, gi) => { members[gi] = [...sets[gi]!].sort((a, b) => a - b); });
      const used = groups.map((_, gi) => gi).filter((gi) => members[gi]!.length > 0);
      if (used.length === 0) { skipped.push({ kind, reason: kind === 'zone' ? 'the file has no IfcZone with elements in it' : 'the file has no IfcSystem with elements in it' }); continue; }
      const s = newScheme(kind, n, false);
      const more = new Map<number, number[]>();
      used.forEach((gi, ci) => {
        const g = groups[gi]!;
        s.cells.push({ key: g.guid || `${kind}:${g.name}`, name: g.name || g.ifcClass, naming: 'file', count: members[gi]!.length });
        for (const e of members[gi]!) {
          if (s.cellOf[e]! < 0) s.cellOf[e] = ci;
          else (more.get(e) ?? more.set(e, []).get(e)!).push(ci);
        }
      });
      if (more.size) s.more = more;
      s.coverage = s.cellOf.reduce((a, c) => a + (c >= 0 ? 1 : 0), 0) / Math.max(1, n);
      schemes.push(s);
    }
  } else {
    skipped.push({ kind: 'zone', reason: 'the model has no spatial structure (read before this build)' }, { kind: 'system', reason: 'the model has no spatial structure (read before this build)' });
  }
  return { schemes, skipped };
}
