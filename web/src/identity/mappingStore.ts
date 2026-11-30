// The saved rebar mapping status (concrete-export.md section 6): what Import rebar mapping found for each element, kept on this device so it
// survives a reload. A sibling of the decision store (classify/decisionStore.ts) and built the same way: one record per element, keyed by
// GlobalId (federation suffix removed) and source file name; IndexedDB first, localStorage when that is missing or fails; both injected, so
// a test passes memory fakes and this file never touches `localStorage` itself.
//
// A saved record says what the element was like when it was saved: the source file's hash, the element's Uid and ShapeKey. Whether it
// still applies is decided on load (`restore`): another source hash, another Uid or another ShapeKey makes the record STALE. A stale
// record is shown as stale and never applied as if it were current.
//
// The store is not a params section and not part of the decision events. Nothing here is offered to share links, saved views, presets
// or packed pages (they are built from the params document, which has no section for it; mappingStore.test.ts holds that). No DOM.

import type { KeyValueStorage } from '../classify/cache';
import { elementKey } from '../classify/decisionStore';
import type { Coverage, CoverageItem, CoverageOrphan, CurrentElement, MapStatus } from './mapping';
import { STATUSES } from './mapping';
import type { ConcreteManifest } from './manifest';

/** A federated GlobalId's `~N` suffix removed (as revision/snapshot.ts does; kept local so this store does not import the revision core). */
const stripFederation = (gid: string): string => (gid.indexOf('~') < 0 ? gid : gid.replace(/~\d+$/, ''));

export const MAPPING_SCHEMA = 'xray-rebar-mapping-status/1';
export const MAPPING_LOCAL_KEY = 'xray.identity.mapping.v1';

/** The saved state of one element. */
export interface MappingRecord {
  kind: 'element';
  /** `<GlobalId>|<file name, lower case>`, as in the decision store. */
  key: string;
  gid: string;
  file: string;
  /** Hash of the source file when it was saved ('' when it was not known). */
  sourceHash: string;
  exportId: string;
  uid: string;
  shapeKey: string;
  status: MapStatus;
  reason: string;
  details: string[];
  role: string;
  level: string;
  ifcClass: string;
  recheck?: true;
  savedAt: string;
}

/** The saved state of one import: the file, the counts, and the rows that matched no element. */
export interface ImportRecord {
  kind: 'import';
  key: string;
  exportId: string;
  input: 'ifc' | 'csv' | '';
  fileName: string;
  rows: number;
  orphans: CoverageOrphan[];
  ignoredRows: number;
  savedAt: string;
}

export type StoredRecord = MappingRecord | ImportRecord;

export const importKey = (exportId: string): string => `import|${exportId}`;
export const mappingKey = (gid: string, file: string): string => elementKey(gid, file);

// ---------------------------------------------------------------- records from a coverage

export interface SaveContext {
  manifest: ConcreteManifest;
  /** Hash of each source file now, by file name (case does not matter). */
  sourceHashes?: ReadonlyMap<string, string> | Record<string, string>;
  lastReturn?: { kind: 'ifc' | 'csv'; name: string; rows: number } | null;
  now?: Date;
}

const hashOf = (m: SaveContext['sourceHashes'], file: string): string => {
  if (!m) return '';
  const want = file.toLowerCase();
  const entries = m instanceof Map ? [...m.entries()] : Object.entries(m);
  for (const [k, v] of entries) if (k.toLowerCase() === want) return v;
  return '';
};

/** The records of a coverage: one per element, and one for the import. */
export function recordsOfCoverage(cov: Coverage, ctx: SaveContext): StoredRecord[] {
  const savedAt = (ctx.now ?? new Date()).toISOString();
  const shape = new Map<string, string>();
  for (const e of ctx.manifest.elements) shape.set(`${ctx.manifest.sources[e.source]?.file ?? ''}|${e.uid}`.toLowerCase(), e.shapeKey);
  const out: StoredRecord[] = [];
  for (const it of cov.items) {
    if (!it.globalId) continue;
    out.push({
      kind: 'element', key: mappingKey(it.globalId, it.file), gid: stripFederation(it.globalId), file: it.file, sourceHash: hashOf(ctx.sourceHashes, it.file),
      exportId: cov.exportId, uid: it.uid, shapeKey: shape.get(`${it.file}|${it.uid}`.toLowerCase()) ?? '', status: it.status, reason: it.reason, details: [...it.details],
      role: it.role, level: it.level, ifcClass: it.ifcClass, ...(it.recheck ? { recheck: true as const } : {}), savedAt,
    });
  }
  const r = ctx.lastReturn;
  out.push({ kind: 'import', key: importKey(cov.exportId), exportId: cov.exportId, input: r?.kind ?? '', fileName: r?.name ?? '', rows: r?.rows ?? 0, orphans: cov.orphans.map((o) => ({ ...o })), ignoredRows: cov.ignoredRows, savedAt });
  return out;
}

// ---------------------------------------------------------------- stale detection

export type StaleReason = 'source' | 'uid' | 'shape';

export interface RestoredMapping {
  record: MappingRecord;
  /** The element is still in the model. False: it is gone (the record is kept, not applied). */
  present: boolean;
  stale: boolean;
  reasons: StaleReason[];
}

export interface RestoreContext {
  /** The elements of the model now (their Uid and ShapeKey are today's). */
  current: readonly CurrentElement[];
  /** Hash of each source file now, by file name. Left out: the source is not compared. */
  sourceHashes?: ReadonlyMap<string, string> | Record<string, string>;
}

/** Compare the saved records with the model now. Only records of the export `exportId` when it is given. */
export function restore(records: readonly StoredRecord[], ctx: RestoreContext, exportId?: string): { items: RestoredMapping[]; imports: ImportRecord[] } {
  const now = new Map<string, CurrentElement>();
  for (const c of ctx.current) now.set(mappingKey(c.globalId, c.file), c);
  const items: RestoredMapping[] = [];
  const imports: ImportRecord[] = [];
  for (const r of records) {
    if (exportId !== undefined && r.exportId !== exportId) continue;
    if (r.kind === 'import') { imports.push(r); continue; }
    const c = now.get(r.key);
    const reasons: StaleReason[] = [];
    if (c) {
      const h = hashOf(ctx.sourceHashes, c.file);
      if (h && r.sourceHash && h !== r.sourceHash) reasons.push('source');
      if (c.uid !== r.uid) reasons.push('uid');
      if (r.shapeKey && c.shapeKey !== r.shapeKey) reasons.push('shape');
    }
    items.push({ record: r, present: !!c, stale: reasons.length > 0, reasons });
  }
  return { items, imports };
}

const WHY: Record<StaleReason, string> = { source: 'the source file changed since the status was saved', uid: 'the element has another id now', shape: 'the shape key changed since the status was saved' };

/** A coverage rebuilt from restored records: a stale record shows as `stale` (a mapped one) or keeps its status with a reason. */
export function coverageOfRestored(exportId: string, restored: { items: RestoredMapping[]; imports: ImportRecord[] }): Coverage {
  const items: CoverageItem[] = [];
  for (const { record: r, present, stale, reasons } of restored.items) {
    if (!present) continue;
    const why = reasons.map((x) => WHY[x]).join('; ');
    const status: MapStatus = stale && r.status === 'mapped' ? 'stale' : r.status;
    items.push({ uid: r.uid, globalId: r.gid, file: r.file, status, reason: stale ? `Saved status is out of date: ${why}` : r.reason, details: [...r.details], role: r.role, level: r.level, ifcClass: r.ifcClass, ...(r.recheck ? { recheck: true } : {}) });
  }
  const orphans = restored.imports.find((i) => i.exportId === exportId)?.orphans.map((o) => ({ ...o })) ?? [];
  const counts = { mapped: 0, unmapped: 0, stale: 0, conflict: 0, orphan: orphans.length, none: 0, recheck: 0 };
  const byLevelRole = new Map<string, Map<string, Record<MapStatus, number>>>();
  for (const it of items) {
    counts[it.status]++;
    if (it.recheck) counts.recheck++;
    const lv = it.level || '(no level)', rl = it.role || '(no role)';
    let m = byLevelRole.get(lv);
    if (!m) byLevelRole.set(lv, (m = new Map()));
    let c = m.get(rl);
    if (!c) m.set(rl, (c = { mapped: 0, unmapped: 0, stale: 0, conflict: 0, orphan: 0, none: 0 }));
    c[it.status]++;
  }
  return { exportId, items, orphans, counts, byLevelRole, ignoredRows: restored.imports.find((i) => i.exportId === exportId)?.ignoredRows ?? 0 };
}

// ---------------------------------------------------------------- parsing (untrusted input)

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const text = (v: unknown): v is string => typeof v === 'string';
const strs = (v: unknown): string[] => (Array.isArray(v) ? v.filter(text) : []);

/** Check one stored record. Null when it is not usable. */
export function parseRecord(v: unknown): StoredRecord | null {
  if (!isObj(v) || !text(v['key']) || !v['key'] || !text(v['exportId']) || !text(v['savedAt'])) return null;
  if (v['kind'] === 'import') {
    const orphans = Array.isArray(v['orphans']) ? v['orphans'].filter(isObj).filter((o) => text(o['uid']) && text(o['detail']) && text(o['reason'])).map((o) => ({ uid: o['uid'] as string, detail: o['detail'] as string, reason: o['reason'] as string, ...(text(o['globalId']) ? { globalId: o['globalId'] } : {}) })) : [];
    return { kind: 'import', key: v['key'], exportId: v['exportId'], input: v['input'] === 'ifc' || v['input'] === 'csv' ? v['input'] : '', fileName: text(v['fileName']) ? v['fileName'] : '', rows: typeof v['rows'] === 'number' ? v['rows'] : 0, orphans, ignoredRows: typeof v['ignoredRows'] === 'number' ? v['ignoredRows'] : 0, savedAt: v['savedAt'] };
  }
  if (v['kind'] !== 'element' || !text(v['gid']) || !v['gid'] || !text(v['file']) || !text(v['uid']) || !STATUSES.includes(v['status'] as MapStatus)) return null;
  return {
    kind: 'element', key: v['key'], gid: v['gid'], file: v['file'], sourceHash: text(v['sourceHash']) ? v['sourceHash'] : '', exportId: v['exportId'], uid: v['uid'],
    shapeKey: text(v['shapeKey']) ? v['shapeKey'] : '', status: v['status'] as MapStatus, reason: text(v['reason']) ? v['reason'] : '', details: strs(v['details']),
    role: text(v['role']) ? v['role'] : '', level: text(v['level']) ? v['level'] : '', ifcClass: text(v['ifcClass']) ? v['ifcClass'] : '',
    ...(v['recheck'] === true ? { recheck: true as const } : {}), savedAt: v['savedAt'],
  };
}

/** The usable records of a doc, a list or text. Never throws. */
export function parseRecords(input: unknown): StoredRecord[] {
  let v: unknown = input;
  if (typeof input === 'string') {
    try { v = JSON.parse(input); } catch { return []; }
  }
  const list = Array.isArray(v) ? v : isObj(v) && Array.isArray(v['records']) ? v['records'] : [];
  return (list as unknown[]).map(parseRecord).filter((r): r is StoredRecord => !!r);
}

// ---------------------------------------------------------------- storage

export interface MappingPersistence {
  loadAll(): Promise<StoredRecord[]>;
  /** Add or replace records by key (the latest status of an element wins). */
  put(records: readonly StoredRecord[]): Promise<{ where: 'indexeddb' | 'localstorage' }>;
  /** Remove every record of an export. */
  clear(exportId: string): Promise<void>;
}

const IDB_NAME = 'xray-rebar-mapping';
const IDB_STORE = 'records';

function withTimeout<T>(p: Promise<T>, ms: number, what: string): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const t = setTimeout(() => reject(new Error(`${what} did not answer`)), ms);
    p.then((v) => { clearTimeout(t); resolve(v); }, (e) => { clearTimeout(t); reject(e); });
  });
}

function idbOpen(factory: IDBFactory): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = factory.open(IDB_NAME, 1);
    req.onupgradeneeded = () => { req.result.createObjectStore(IDB_STORE, { keyPath: 'key' }); };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error ?? new Error('IndexedDB could not be opened'));
    req.onblocked = () => reject(new Error('IndexedDB is blocked'));
  });
}

/** IndexedDB first, localStorage when it is missing, blocked or fails; the same rules as the decision store. */
export function createMappingPersistence(env: { indexedDB?: IDBFactory | null; local?: KeyValueStorage | null } = {}): MappingPersistence {
  const factory = env.indexedDB === undefined ? (typeof indexedDB !== 'undefined' ? indexedDB : null) : env.indexedDB;
  const local = env.local === undefined ? null : env.local;
  let db: Promise<IDBDatabase> | null = null;
  const open = (): Promise<IDBDatabase> => {
    if (!factory) return Promise.reject(new Error('no IndexedDB'));
    db ??= withTimeout(idbOpen(factory), 3000, 'IndexedDB');
    db.catch(() => { db = null; });
    return db;
  };
  const readLocal = (): StoredRecord[] => {
    try {
      const t = local?.getItem(MAPPING_LOCAL_KEY);
      return t ? parseRecords(t) : [];
    } catch { return []; }
  };
  const writeLocal = (list: StoredRecord[]): void => {
    if (!local) throw new Error('The mapping status could not be stored: IndexedDB and localStorage are both unavailable.');
    try { local.setItem(MAPPING_LOCAL_KEY, JSON.stringify({ schema: MAPPING_SCHEMA, records: list })); } catch (e) {
      throw new Error(`The mapping status could not be stored: ${e instanceof Error ? e.message : String(e)}`);
    }
  };
  const tx = <T>(mode: IDBTransactionMode, run: (s: IDBObjectStore) => IDBRequest | void): Promise<T> => open().then((d) => withTimeout(new Promise<T>((resolve, reject) => {
    const t = d.transaction(IDB_STORE, mode);
    const req = run(t.objectStore(IDB_STORE));
    t.oncomplete = () => resolve((req ? req.result : undefined) as T);
    t.onerror = () => reject(t.error ?? new Error('IndexedDB failed'));
    t.onabort = () => reject(t.error ?? new Error('IndexedDB aborted'));
  }), 5000, 'IndexedDB'));
  return {
    async loadAll() {
      let fromIdb: StoredRecord[] = [];
      try { fromIdb = (await tx<unknown[]>('readonly', (s) => s.getAll())).map(parseRecord).filter((r): r is StoredRecord => !!r); } catch { /* fall back to localStorage */ }
      const seen = new Set(fromIdb.map((r) => r.key));
      return [...fromIdb, ...readLocal().filter((r) => !seen.has(r.key))];
    },
    async put(records) {
      if (records.length === 0) return { where: factory ? 'indexeddb' : 'localstorage' };
      try {
        await tx<void>('readwrite', (s) => { for (const r of records) s.put(JSON.parse(JSON.stringify(r))); });
        return { where: 'indexeddb' as const };
      } catch { /* try localStorage */ }
      const by = new Map(readLocal().map((r) => [r.key, r] as const));
      for (const r of records) by.set(r.key, r);
      writeLocal([...by.values()]);
      return { where: 'localstorage' as const };
    },
    async clear(exportId) {
      try {
        const all = (await tx<unknown[]>('readonly', (s) => s.getAll())).map(parseRecord).filter((r): r is StoredRecord => !!r && r.exportId === exportId);
        await tx<void>('readwrite', (s) => { for (const r of all) s.delete(r.key); });
      } catch { /* the other place */ }
      if (local) {
        const have = readLocal();
        if (have.some((r) => r.exportId === exportId)) writeLocal(have.filter((r) => r.exportId !== exportId));
      }
    },
  };
}

/** The records in memory, for tests and for a host with no storage. */
export function createMemoryMappingPersistence(): MappingPersistence & { records: Map<string, StoredRecord> } {
  const records = new Map<string, StoredRecord>();
  return {
    records,
    async loadAll() { return JSON.parse(JSON.stringify([...records.values()])) as StoredRecord[]; },
    async put(rs) { for (const r of rs) records.set(r.key, JSON.parse(JSON.stringify(r)) as StoredRecord); return { where: 'indexeddb' as const }; },
    async clear(id) { for (const [k, r] of records) if (r.exportId === id) records.delete(k); },
  };
}
