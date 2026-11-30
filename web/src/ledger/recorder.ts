// The recorder: keeps the session ledger in memory (and, through a `LedgerStorage`, in IndexedDB per model set id), with the cap rule of
// the spec: over the limit the oldest `settings.change` events thin out first; decisions, runs, saves and model changes are never dropped.
// Change points call the module-level `record()`; it does nothing until the plugin has installed a recorder, so a unit test of, say, the
// classify service never needs a ledger. No DOM.

import { configHash, hashInput } from '../config/canonical';
import { scrub } from './privacy';
import { sha256HexSync } from './sha256';
import { CONFIG_KINDS, KEEP_KINDS, LEDGER_SCHEMA } from './types';
import type { EventInput, LedgerHeader, ModelSetEntry } from './types';
import { toStored } from './jsonl';
import type { StoredEvent } from './jsonl';

/** Most events kept for one model set. Over it, settings events thin out (the oldest first). */
export const LEDGER_CAP = 20000;

/** The id of a model set: the sha256 of the sorted file hashes. */
export const modelSetIdOf = (files: readonly Pick<ModelSetEntry, 'sha256'>[]): string => sha256HexSync(files.map((f) => f.sha256).sort().join('\n'));

/**
 * Apply the cap: when there are more than `cap` events, drop `settings.change` events, oldest first, until the list fits or none are left.
 * Other kinds stay, so the list may stay above the cap. Returns a new array in the same order.
 */
export function capEvents<T extends { kind: string }>(events: readonly T[], cap = LEDGER_CAP): T[] {
  const over = events.length - cap;
  if (over <= 0) return [...events];
  let drop = over;
  const out: T[] = [];
  for (const e of events) {
    if (drop > 0 && !KEEP_KINDS.has(e.kind as never)) { drop--; continue; }
    out.push(e);
  }
  return out;
}

export interface StoredLedger {
  modelSetId: string;
  modelSet: ModelSetEntry[];
  created: string;
  events: StoredEvent[];
  settings: LedgerHeader['settings'];
  config?: Record<string, unknown>;
}

export interface LedgerStorage {
  load(modelSetId: string): Promise<StoredLedger | null>;
  save(doc: StoredLedger): Promise<void>;
}

export class MemoryLedgerStorage implements LedgerStorage {
  readonly docs = new Map<string, StoredLedger>();
  async load(id: string): Promise<StoredLedger | null> { const d = this.docs.get(id); return d ? JSON.parse(JSON.stringify(d)) as StoredLedger : null; }
  async save(doc: StoredLedger): Promise<void> { this.docs.set(doc.modelSetId, JSON.parse(JSON.stringify(doc)) as StoredLedger); }
}

const IDB_NAME = 'xray-activity-ledger';
const IDB_STORE = 'sessions';

/** One record per model set id, saved whole (debounced by the recorder). Fails soft: a storage that does not work leaves the ledger in memory. */
export function createIdbLedgerStorage(factory: IDBFactory | null = typeof indexedDB !== 'undefined' ? indexedDB : null): LedgerStorage {
  let db: Promise<IDBDatabase> | null = null;
  const open = (): Promise<IDBDatabase> => {
    if (!factory) return Promise.reject(new Error('no IndexedDB'));
    db ??= new Promise<IDBDatabase>((resolve, reject) => {
      const req = factory.open(IDB_NAME, 1);
      req.onupgradeneeded = () => { req.result.createObjectStore(IDB_STORE, { keyPath: 'modelSetId' }); };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error ?? new Error('IndexedDB could not be opened'));
      req.onblocked = () => reject(new Error('IndexedDB is blocked'));
    });
    db.catch(() => { db = null; });
    return db;
  };
  const tx = <T,>(mode: IDBTransactionMode, f: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> => open().then((d) => new Promise<T>((resolve, reject) => {
    const t = d.transaction(IDB_STORE, mode);
    const r = f(t.objectStore(IDB_STORE));
    t.oncomplete = () => resolve(r.result);
    t.onerror = () => reject(t.error ?? new Error('IndexedDB failed'));
    t.onabort = () => reject(t.error ?? new Error('IndexedDB aborted'));
  }));
  return {
    async load(id) {
      try { return ((await tx('readonly', (s) => s.get(id))) as StoredLedger | undefined) ?? null; } catch { return null; }
    },
    async save(doc) {
      try { await tx('readwrite', (s) => s.put(JSON.parse(JSON.stringify(doc)))); } catch { /* the ledger stays in memory */ }
    },
  };
}

export interface RecorderEnv {
  storage?: LedgerStorage | null;
  now?: () => Date;
  /** The effective settings now (params document and classifier settings); read when a session starts and at export. */
  settings?: () => LedgerHeader['settings'];
  viewer?: LedgerHeader['viewer'];
  includeReviewers?: () => boolean;
  /** The resolved configuration now (the viewer passes `configRegistry.collect()`). Its hash goes into the header and into every event of `CONFIG_KINDS`. */
  config?: () => Record<string, unknown>;
  cap?: number;
}

export class Ledger {
  private list: StoredEvent[] = [];
  modelSet: ModelSetEntry[] = [];
  modelSetId = '';
  created = '';
  private startSettings: LedgerHeader['settings'] | null = null;
  private startConfig: Record<string, unknown> | null = null;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private readonly listeners = new Set<(e: StoredEvent) => void>();
  private loading: Promise<void> = Promise.resolve();

  constructor(private readonly env: RecorderEnv = {}) {}

  private now(): Date { return (this.env.now ?? (() => new Date()))(); }

  get events(): readonly StoredEvent[] { return this.list; }
  get size(): number { return this.list.length; }

  onEvent(cb: (e: StoredEvent) => void): () => void { this.listeners.add(cb); return () => this.listeners.delete(cb); }

  /** Add an event. The data is scrubbed (no key-like fields, no data URLs, no pictures, no reviewer names without the opt-in). */
  /** Called with every input before it is stored (the plugin adds the decisions digest to saves). */
  decorate: ((i: EventInput) => void) | null = null;

  record(i: EventInput): StoredEvent {
    this.decorate?.(i);
    if (CONFIG_KINDS.has(i.kind) && i.data?.['configHash'] === undefined) {
      const h = this.configNow()?.hash;
      if (h) i.data = { ...(i.data ?? {}), configHash: h };
    }
    const e = toStored(i, () => this.now());
    if (e.data) e.data = scrub(e.data, { includeReviewers: this.env.includeReviewers?.() === true });
    this.list.push(e);
    if (this.list.length > (this.env.cap ?? LEDGER_CAP) * 1.1) this.list = capEvents(this.list, this.env.cap ?? LEDGER_CAP);
    for (const l of this.listeners) l(e);
    this.schedule();
    return e;
  }

  /** The configuration now and its hash; null without a config source or when it cannot be hashed (it never throws into a recording). */
  private configNow(): { config: Record<string, unknown>; hash: string } | null {
    try {
      const c = this.env.config?.();
      if (!c) return null;
      const config = hashInput(JSON.parse(JSON.stringify(c)) as Record<string, unknown>);
      return { config, hash: configHash(config) };
    } catch { return null; }
  }

  /** The settings the session started with (header). Taken once per session unless `restart`. */
  private settingsNow(): LedgerHeader['settings'] {
    const s = this.env.settings?.() ?? { params: {}, classify: {} };
    return scrub(s, { includeReviewers: false });
  }

  /**
   * A model was opened (not a re-federation): the model set is `files`. A ledger stored for the same set is taken up again; otherwise the
   * session starts empty with the settings of now.
   */
  async begin(files: ModelSetEntry[], opts: { keep?: boolean } = {}): Promise<void> {
    const id = modelSetIdOf(files);
    const run = async (): Promise<void> => {
      this.modelSet = files;
      if (opts.keep) { this.modelSetId = id; this.schedule(); return; }
      const stored = id && this.env.storage ? await this.env.storage.load(id).catch(() => null) : null;
      this.modelSetId = id;
      if (stored) {
        const fresh = this.list;
        this.list = [...stored.events, ...fresh];
        this.created = stored.created;
        this.startSettings = stored.settings;
        this.startConfig = stored.config ?? null;
      } else {
        this.created = this.now().toISOString();
        this.startSettings = this.settingsNow();
        this.startConfig = this.configNow()?.config ?? null;
      }
      this.schedule();
    };
    this.loading = this.loading.then(run, run);
    await this.loading;
  }

  /** Forget the session (a model that is not a re-federation of the open one starts a new ledger). */
  reset(): void {
    this.list = [];
    this.modelSet = [];
    this.modelSetId = '';
    this.created = '';
    this.startSettings = null;
    this.startConfig = null;
  }

  ready(): Promise<void> { return this.loading; }

  /** The header of an export now. */
  header(): LedgerHeader {
    const v = this.env.viewer ?? { version: '', release: null, commit: null };
    const cfg = this.startConfig ?? this.configNow()?.config ?? null;
    return {
      schema: LEDGER_SCHEMA, created: this.created || this.now().toISOString(), viewer: v,
      modelSet: this.modelSet, modelSetId: this.modelSetId,
      settings: this.startSettings ?? this.settingsNow(), configHash: cfg ? configHash(cfg) : null, ...(cfg ? { config: cfg } : {}),
    };
  }

  private schedule(): void {
    if (!this.env.storage || !this.modelSetId) return;
    if (this.timer) clearTimeout(this.timer);
    this.timer = setTimeout(() => { this.timer = null; void this.flush(); }, 800);
  }

  /** Write the session to storage now. */
  async flush(): Promise<void> {
    if (!this.env.storage || !this.modelSetId) return;
    this.list = capEvents(this.list, this.env.cap ?? LEDGER_CAP);
    await this.env.storage.save({ modelSetId: this.modelSetId, modelSet: this.modelSet, created: this.created, events: this.list, settings: this.startSettings ?? this.settingsNow(), ...(this.startConfig ? { config: this.startConfig } : {}) });
  }
}

// ---------------------------------------------------------------- the session's recorder

let active: Ledger | null = null;

export function installLedger(l: Ledger | null): void { active = l; }
export const activeLedger = (): Ledger | null => active;

/** Record an event on the session ledger. Does nothing when there is none, and never throws: the ledger must not break the action it records. */
export function record(i: EventInput): void {
  try { active?.record(i); } catch (e) { console.info('[ledger] could not record', i.kind, e instanceof Error ? e.message : String(e)); }
}
