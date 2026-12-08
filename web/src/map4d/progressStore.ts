// Where the site progress records live between sessions: IndexedDB database `xray-4d-progress`, one record per model and schedule file
// (`<model identity key>|<schedule hash>`). Nothing here goes anywhere else. Without IndexedDB (a private window, node) the store keeps
// nothing. Same shape as scheduleStore.ts. Tested in tests/map4d-progress.test.ts.

import type { ProgressRecord } from '../schedule/progress';

export const PROGRESS_DB = 'xray-4d-progress';
const DB_VERSION = 1;
const RECORDS = 'sets';

export interface ProgressSet {
  schema: 'xray-4d-progress/1';
  key: string;
  saved: string;
  /** "Apply site progress"; absent: on when there are records. */
  apply?: boolean;
  records: ProgressRecord[];
}

export interface ProgressBackend {
  readonly persistent: boolean;
  get(key: string): Promise<ProgressSet | null>;
  put(rec: ProgressSet): Promise<void>;
  delete(key: string): Promise<void>;
}

export class MemoryProgressBackend implements ProgressBackend {
  readonly persistent = false;
  private readonly recs = new Map<string, ProgressSet>();
  async get(key: string): Promise<ProgressSet | null> { const r = this.recs.get(key); return r ? structuredClone(r) : null; }
  async put(rec: ProgressSet): Promise<void> { this.recs.set(rec.key, structuredClone(rec)); }
  async delete(key: string): Promise<void> { this.recs.delete(key); }
}

const req = <T,>(r: IDBRequest<T>): Promise<T> => new Promise((res, rej) => { r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error ?? new Error('IndexedDB request failed')); });

export async function openIdbProgressBackend(factory: IDBFactory | undefined = typeof indexedDB !== 'undefined' ? indexedDB : undefined): Promise<ProgressBackend | null> {
  if (!factory) return null;
  let db: IDBDatabase;
  try {
    db = await new Promise<IDBDatabase>((res, rej) => {
      const o = factory.open(PROGRESS_DB, DB_VERSION);
      o.onupgradeneeded = () => { o.result.createObjectStore(RECORDS); };
      o.onsuccess = () => res(o.result);
      o.onerror = () => rej(o.error ?? new Error('IndexedDB open failed'));
      o.onblocked = () => rej(new Error('IndexedDB blocked'));
    });
  } catch {
    return null;
  }
  const store = (mode: IDBTransactionMode): IDBObjectStore => db.transaction(RECORDS, mode).objectStore(RECORDS);
  return {
    persistent: true,
    async get(key) { const v = (await req(store('readonly').get(key))) as ProgressSet | undefined; return v && v.schema === 'xray-4d-progress/1' ? v : null; },
    async put(rec) { await req(store('readwrite').put(rec, rec.key)); },
    async delete(key) { await req(store('readwrite').delete(key)); },
  };
}

export class ProgressStore {
  private backend: ProgressBackend = new MemoryProgressBackend();
  private ready: Promise<void> | null = null;
  constructor(private readonly open: () => Promise<ProgressBackend | null> = () => openIdbProgressBackend()) {}
  get persistent(): boolean { return this.backend.persistent; }
  init(): Promise<void> {
    this.ready ??= (async () => { const b = await this.open().catch(() => null); if (b) this.backend = b; })();
    return this.ready;
  }
  async get(key: string): Promise<ProgressSet | null> { await this.init(); return this.backend.get(key).catch(() => null); }
  async put(rec: ProgressSet): Promise<boolean> {
    await this.init();
    try { await this.backend.put(rec); return this.backend.persistent; } catch { return false; }
  }
  async delete(key: string): Promise<void> { await this.init(); await this.backend.delete(key).catch(() => undefined); }
}
