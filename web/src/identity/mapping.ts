// Coming back (concrete-export.md section 6, concrete-acceptance.md E): the pairs (Uid -> rebar detail) of a returned IFC or CSV become one
// status per element: mapped, unmapped, stale (shape or data changed since the export), conflict (two details, or a bare id of a duplicate
// group), orphan (an id the export never issued, or an old id whose element is gone), intentionally none (marked by hand, with a reason).
// Matching is an exact lookup in the manifest of that export id; a moved element is followed through `previousUid`, never through
// neighbour hashes. Pure.

import type { ConcreteManifest, ManifestElement } from './manifest';

export type MapStatus = 'mapped' | 'unmapped' | 'stale' | 'conflict' | 'orphan' | 'none';
export const STATUSES: readonly MapStatus[] = ['mapped', 'unmapped', 'stale', 'conflict', 'orphan', 'none'];
export const STATUS_LABEL: Record<MapStatus, string> = { mapped: 'Mapped', unmapped: 'Unmapped', stale: 'Stale', conflict: 'Conflict', orphan: 'Orphan', none: 'Intentionally none' };

export interface MappingRow {
  uid?: string;
  /** The rebar reference: a property value, or a short text of the rebar members. */
  detail: string;
  exportId?: string;
  /** Source file name, when the returned file says which file the element came from. */
  source?: string;
  globalId?: string;
}

export interface ParsedReturn {
  kind: 'ifc' | 'csv';
  rows: MappingRow[];
  /** True when the returned IFC carries XR_Identity on at least one element. */
  hadIdentity: boolean;
  notes: string[];
}

/** An element of the model open now, with the ids it has now. */
export interface CurrentElement {
  uid: string;
  previousUid: string;
  /** Source file name. */
  file: string;
  globalId: string;
  ifcClass: string;
  shapeKey: string;
  signature: string;
  role: string;
  level: string;
  /** Model element index, for select-in-model. */
  index?: number;
}

export class ImportRefused extends Error {
  constructor(message: string) { super(message); this.name = 'ImportRefused'; }
}

export interface CoverageItem {
  uid: string;
  globalId: string;
  file: string;
  status: MapStatus;
  reason: string;
  details: string[];
  role: string;
  level: string;
  ifcClass: string;
  index?: number;
  /** The shape differs and the kernel is another one: look again, do not call it stale. */
  recheck?: boolean;
}

export interface CoverageOrphan { uid: string; detail: string; reason: string; globalId?: string }

export interface Coverage {
  exportId: string;
  items: CoverageItem[];
  /** Rows that name an id the export never issued, and mapped manifest entries whose element is gone. */
  orphans: CoverageOrphan[];
  counts: Record<MapStatus, number> & { recheck: number };
  /** level -> role -> counts by status. */
  byLevelRole: Map<string, Map<string, Record<MapStatus, number>>>;
  /** Rows for elements that are not in the export at all and carry no id (not counted anywhere). */
  ignoredRows: number;
}

export interface ApplyOptions {
  /** The elements now. Omitted: the manifest's own elements (the model as exported). */
  current?: readonly CurrentElement[];
  /** Marks "intentionally none": id -> reason. */
  none?: ReadonlyMap<string, string>;
  /** The kernel of this viewer. A shape difference with another kernel is "recheck". */
  kernel?: { name: string; version: string };
}

const emptyCounts = (): Record<MapStatus, number> => ({ mapped: 0, unmapped: 0, stale: 0, conflict: 0, orphan: 0, none: 0 });

/**
 * The exact-lookup checks that refuse a file before anything is changed: every CSV row needs the export id of this manifest; an IFC
 * that carries ids needs it too.
 */
export function checkExportId(manifest: ConcreteManifest, ret: ParsedReturn): void {
  const ids = new Set(ret.rows.map((r) => r.exportId).filter((x): x is string => !!x));
  const missing = ret.rows.filter((r) => !r.exportId).length;
  if (ret.kind === 'csv' || ret.hadIdentity) {
    if (ids.size === 0) throw new ImportRefused(`The ${ret.kind === 'csv' ? 'CSV has no ExportId column' : 'file has ids without an ExportId'}. The import needs the export id ${manifest.exportId}. Nothing was changed.`);
    if (missing > 0 && ret.rows.some((r) => r.uid !== undefined && !r.exportId)) throw new ImportRefused(`${missing} rows have no ExportId. Every row must carry ${manifest.exportId}. Nothing was changed.`);
  }
  for (const id of ids) {
    if (id !== manifest.exportId) throw new ImportRefused(`The file was made for the export ${id}, not for ${manifest.exportId}. Open the manifest of that export. Nothing was changed.`);
  }
}

const fileOf = (m: ConcreteManifest, e: ManifestElement): string => m.sources[e.source]?.file ?? '';

export function applyReturn(manifest: ConcreteManifest, ret: ParsedReturn, o: ApplyOptions = {}): Coverage {
  checkExportId(manifest, ret);
  const byUid = new Map<string, ManifestElement[]>();
  const byGid = new Map<string, ManifestElement[]>();
  const byBase = new Map<string, ManifestElement[]>();
  const push = (m: Map<string, ManifestElement[]>, k: string, e: ManifestElement): void => { let l = m.get(k); if (!l) m.set(k, (l = [])); l.push(e); };
  for (const e of manifest.elements) {
    push(byUid, e.uid, e);
    push(byGid, e.globalId, e);
    if (e.uid !== e.baseUid) push(byBase, e.baseUid, e);
  }
  const pick = (list: ManifestElement[] | undefined, source: string | undefined): ManifestElement | 'many' | null => {
    if (!list || list.length === 0) return null;
    if (list.length === 1) return list[0]!;
    const f = source ? list.filter((e) => fileOf(manifest, e).toLowerCase() === source.toLowerCase()) : [];
    return f.length === 1 ? f[0]! : 'many';
  };
  const key = (e: ManifestElement): string => `${e.source}|${e.uid}`;
  const details = new Map<string, Set<string>>();
  const conflictRows = new Map<string, string>(); // manifest key -> reason
  const orphans: CoverageOrphan[] = [];
  let ignored = 0;
  const bareConflicts: Array<{ uid: string; detail: string; entries: ManifestElement[] }> = [];
  for (const r of ret.rows) {
    if (!r.detail) continue;
    let e: ManifestElement | 'many' | null = null;
    if (r.uid) {
      const list = byUid.get(r.uid);
      if (!list) {
        const grp = byBase.get(r.uid);
        if (grp) { bareConflicts.push({ uid: r.uid, detail: r.detail, entries: grp }); continue; }
        orphans.push({ uid: r.uid, detail: r.detail, reason: 'The export never issued this id', ...(r.globalId ? { globalId: r.globalId } : {}) });
        continue;
      }
      e = pick(list, r.source);
      if (e === 'many') { for (const x of list) conflictRows.set(key(x), 'The id belongs to elements of more than one file; the row does not say which'); continue; }
    } else if (r.globalId) {
      e = pick(byGid.get(r.globalId), r.source);
      // a reference on an element that was never exported (a window with a `Reference` of its own) is none of our business
      if (e === 'many' || e === null) { ignored++; continue; }
    }
    if (!e || typeof e === 'string') continue;
    if (e.reference && r.detail === e.reference) continue; // the value the element already had at export is not a mapping
    let s = details.get(key(e));
    if (!s) details.set(key(e), (s = new Set()));
    s.add(r.detail);
  }
  for (const b of bareConflicts) for (const e of b.entries) conflictRows.set(key(e), `The returned id ${b.uid} is the bare id of a group of ${b.entries.length} elements; the discriminated id is needed`);

  const cur: readonly CurrentElement[] = o.current ?? manifest.elements.map((e, i) => ({
    uid: e.uid, previousUid: '', file: fileOf(manifest, e), globalId: e.globalId, ifcClass: e.ifcClass, shapeKey: e.shapeKey, signature: e.signature,
    role: e.role, level: e.level ?? '', index: i,
  }));
  const kernelDiffers = !!o.kernel && (o.kernel.name !== manifest.identity.kernel.name || o.kernel.version !== manifest.identity.kernel.version);
  const items: CoverageItem[] = [];
  const claimed = new Set<string>();
  const counts = { ...emptyCounts(), recheck: 0 };
  for (const c of cur) {
    const direct = pick(byUid.get(c.uid), c.file);
    const viaPrev = !direct || direct === 'many' ? (c.previousUid ? pick(byUid.get(c.previousUid), c.file) : null) : null;
    const m = direct && direct !== 'many' ? direct : viaPrev && viaPrev !== 'many' ? viaPrev : null;
    const item: CoverageItem = { uid: c.uid, globalId: c.globalId, file: c.file, status: 'unmapped', reason: m ? 'No rebar detail came back' : 'New since the export', details: [], role: c.role, level: c.level, ifcClass: c.ifcClass, ...(c.index !== undefined ? { index: c.index } : {}) };
    if (m) {
      const k = key(m);
      claimed.add(k);
      const ds = [...(details.get(k) ?? [])].sort();
      item.details = ds;
      const moved = m.uid !== c.uid;
      if (conflictRows.has(k)) { item.status = 'conflict'; item.reason = conflictRows.get(k)!; }
      else if (ds.length > 1) { item.status = 'conflict'; item.reason = `${ds.length} different details on one id`; }
      else if (ds.length === 1) {
        if (moved) { item.status = 'stale'; item.reason = 'The element moved (new id, PreviousUid set): review the mapping again'; }
        else if (m.shapeKey !== c.shapeKey) {
          if (kernelDiffers) { item.status = 'mapped'; item.recheck = true; item.reason = 'The shape key differs and the export came from another kernel: recheck'; }
          else { item.status = 'stale'; item.reason = 'shape: the shape changed since the export'; }
        } else if (m.signature !== c.signature) { item.status = 'stale'; item.reason = 'data: the classification or specification changed since the export'; }
        else { item.status = 'mapped'; item.reason = ''; }
      } else {
        const none = o.none?.get(c.uid) ?? o.none?.get(m.uid);
        if (none !== undefined) { item.status = 'none'; item.reason = none || 'Marked intentionally without rebar'; }
      }
    } else {
      const none = o.none?.get(c.uid);
      if (none !== undefined) { item.status = 'none'; item.reason = none || 'Marked intentionally without rebar'; }
    }
    counts[item.status]++;
    if (item.recheck) counts.recheck++;
    items.push(item);
  }
  // mapped entries of the export whose element is gone from the model now
  for (const e of manifest.elements) {
    const k = key(e);
    if (claimed.has(k) || !details.has(k)) continue;
    orphans.push({ uid: e.uid, detail: [...details.get(k)!].sort().join('; '), reason: 'The element is gone or moved too far to follow', globalId: e.globalId });
  }
  counts.orphan = orphans.length;
  const byLevelRole = new Map<string, Map<string, Record<MapStatus, number>>>();
  for (const it of items) {
    const lv = it.level || '(no level)', rl = it.role || '(no role)';
    let m = byLevelRole.get(lv);
    if (!m) byLevelRole.set(lv, (m = new Map()));
    let c = m.get(rl);
    if (!c) m.set(rl, (c = emptyCounts()));
    c[it.status]++;
  }
  return { exportId: manifest.exportId, items, orphans, counts, byLevelRole, ignoredRows: ignored };
}
