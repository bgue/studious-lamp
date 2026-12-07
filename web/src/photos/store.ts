// Where the pictures of the issues live: IndexedDB (database `xray-photos`), one record per photo, the pictures as Blobs. The issue (the
// topic in the work store, src/work) holds only a reference: the small IssuePhoto record. So the issue store stays small and a photo
// is loaded when it is shown. Nothing here goes anywhere else: not localStorage, not a URL, not a saved view, a preset or a packed page.
// Without IndexedDB (a private window, node) a memory backend keeps the photos for the session only.
// A delete is a tombstone first (so "Undo" brings it back) and the tombstones are purged when the store opens the next time.
// Tested in tests/photos-store.test.ts.

export const PHOTO_DB = 'xray-photos';
const DB_VERSION = 1;
const ROWS = 'photos';

export interface PhotoRow {
  id: string;
  /** Guid of the issue the photo belongs to. */
  issue: string;
  base: Blob;
  thumb: Blob;
  /** The picture with its marks burned in: what a thumbnail strip, an export and the report use. Absent when there are no marks. */
  flat?: Blob;
  /** Set while the photo is deleted but can still be brought back. */
  deleted?: boolean;
}

export type PhotoPart = 'base' | 'thumb' | 'flat';

export interface PhotoStoreApi {
  readonly persistent: boolean;
  put(row: PhotoRow): Promise<void>;
  get(id: string): Promise<PhotoRow | null>;
  /** Tombstone (`true`) or bring back (`false`). */
  setDeleted(id: string, deleted: boolean): Promise<boolean>;
  /** Remove for good. */
  remove(id: string): Promise<void>;
  ids(): Promise<string[]>;
  /** Photos and bytes held (tombstones count until they are purged). */
  usage(): Promise<{ count: number; bytes: number }>;
  purgeDeleted(): Promise<number>;
}

const rowBytes = (r: PhotoRow): number => r.base.size + r.thumb.size + (r.flat?.size ?? 0);

export class MemoryPhotoStore implements PhotoStoreApi {
  readonly persistent = false;
  private readonly rows = new Map<string, PhotoRow>();
  async put(row: PhotoRow): Promise<void> { this.rows.set(row.id, { ...row }); }
  async get(id: string): Promise<PhotoRow | null> { const r = this.rows.get(id); return r ? { ...r } : null; }
  async setDeleted(id: string, deleted: boolean): Promise<boolean> {
    const r = this.rows.get(id);
    if (!r) return false;
    if (deleted) r.deleted = true; else delete r.deleted;
    return true;
  }
  async remove(id: string): Promise<void> { this.rows.delete(id); }
  async ids(): Promise<string[]> { return [...this.rows.values()].filter((r) => !r.deleted).map((r) => r.id); }
  async usage(): Promise<{ count: number; bytes: number }> {
    let bytes = 0;
    for (const r of this.rows.values()) bytes += rowBytes(r);
    return { count: this.rows.size, bytes };
  }
  async purgeDeleted(): Promise<number> {
    let n = 0;
    for (const [k, r] of [...this.rows]) if (r.deleted) { this.rows.delete(k); n++; }
    return n;
  }
}

function req<T>(r: IDBRequest<T>): Promise<T> {
  return new Promise((res, rej) => {
    r.onsuccess = () => res(r.result);
    r.onerror = () => rej(r.error ?? new Error('IndexedDB request failed'));
  });
}

/** The IndexedDB store; null when IndexedDB is missing or cannot be opened. */
export async function openIdbPhotoStore(factory: IDBFactory | undefined = typeof indexedDB !== 'undefined' ? indexedDB : undefined): Promise<PhotoStoreApi | null> {
  if (!factory) return null;
  let db: IDBDatabase;
  try {
    db = await new Promise<IDBDatabase>((res, rej) => {
      const o = factory.open(PHOTO_DB, DB_VERSION);
      o.onupgradeneeded = () => { o.result.createObjectStore(ROWS, { keyPath: 'id' }); };
      o.onsuccess = () => res(o.result);
      o.onerror = () => rej(o.error ?? new Error('IndexedDB open failed'));
      o.onblocked = () => rej(new Error('IndexedDB blocked'));
    });
  } catch {
    return null;
  }
  const os = (mode: IDBTransactionMode): IDBObjectStore => db.transaction(ROWS, mode).objectStore(ROWS);
  const api: PhotoStoreApi = {
    persistent: true,
    async put(row) { await req(os('readwrite').put(row)); },
    async get(id) { return ((await req(os('readonly').get(id))) as PhotoRow | undefined) ?? null; },
    async setDeleted(id, deleted) {
      const r = await api.get(id);
      if (!r) return false;
      if (deleted) r.deleted = true; else delete r.deleted;
      await req(os('readwrite').put(r));
      return true;
    },
    async remove(id) { await req(os('readwrite').delete(id)); },
    async ids() { return ((await req(os('readonly').getAll())) as PhotoRow[]).filter((r) => !r.deleted).map((r) => r.id); },
    async usage() {
      const all = (await req(os('readonly').getAll())) as PhotoRow[];
      return { count: all.length, bytes: all.reduce((n, r) => n + rowBytes(r), 0) };
    },
    async purgeDeleted() {
      const all = (await req(os('readonly').getAll())) as PhotoRow[];
      let n = 0;
      for (const r of all) if (r.deleted) { await req(os('readwrite').delete(r.id)); n++; }
      return n;
    },
  };
  return api;
}

/** Storage the browser allows: `usage` and `quota` of the whole origin, when it says. */
export async function storageEstimate(): Promise<{ usage: number; quota: number } | null> {
  try {
    const e = await navigator.storage?.estimate?.();
    if (e && typeof e.quota === 'number' && e.quota > 0) return { usage: e.usage ?? 0, quota: e.quota };
  } catch { /* none */ }
  return null;
}

/** "12.3 MB". */
export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1048576) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / 1048576).toFixed(n < 10485760 ? 1 : 0)} MB`;
}

/** The note that goes with the storage line: empty, or a warning once the origin is over 80% of its quota. */
export function quotaWarning(e: { usage: number; quota: number } | null): string {
  if (!e) return '';
  const f = e.usage / e.quota;
  if (f >= 0.95) return 'Storage is nearly full. New photos may not be kept: export the issues as BCF and delete old photos.';
  if (f >= 0.8) return 'Storage is running low. Export the issues as BCF and delete photos you no longer need.';
  return '';
}

/** A store whose database opens in the background: calls wait for it. Falls back to memory when IndexedDB cannot be opened. */
export class DeferredPhotoStore implements PhotoStoreApi {
  private inner: PhotoStoreApi = new MemoryPhotoStore();
  readonly ready: Promise<PhotoStoreApi>;
  constructor(open: () => Promise<PhotoStoreApi | null> = () => openIdbPhotoStore()) {
    this.ready = open().then(async (s) => {
      if (s) { this.inner = s; try { await s.purgeDeleted(); } catch { /* keep going */ } }
      return this.inner;
    }, () => this.inner);
  }
  get persistent(): boolean { return this.inner.persistent; }
  async put(row: PhotoRow): Promise<void> { return (await this.ready).put(row); }
  async get(id: string): Promise<PhotoRow | null> { return (await this.ready).get(id); }
  async setDeleted(id: string, d: boolean): Promise<boolean> { return (await this.ready).setDeleted(id, d); }
  async remove(id: string): Promise<void> { return (await this.ready).remove(id); }
  async ids(): Promise<string[]> { return (await this.ready).ids(); }
  async usage(): Promise<{ count: number; bytes: number }> { return (await this.ready).usage(); }
  async purgeDeleted(): Promise<number> { return (await this.ready).purgeDeleted(); }
}
