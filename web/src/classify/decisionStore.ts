// The decision store: every certified classification or facet decision as an EVENT, keyed per element, not per model.
//
// Why events: a later "activity ledger" export will replay them (who or what decided what, when, on which element and file, against
// which schema), so an event is never edited and says everything a replay needs: time, action (confirm, correct, candidate, unsure,
// revert), the element key (GlobalId + source file identity), the element's signature at the time (see decisionSig.ts), the codes before
// and after, the schema id and version, an optional note. The reviewer's name is in an event only when the caller passes the existing
// opt-in (includeReviewers), like the IFC save and the 4D export; commit ids link an event to the review log, which keeps the author.
//
// Why per element: the review log (reviewLog.ts, format xray-classification-review/1, unchanged) is kept per model fingerprint, a hash of
// ALL GlobalIds, so the same element in a subset, a superset or a federated load started from nothing. Here an element is found by
// GlobalId (federation "~n" suffix removed) and file: same file name, or same content sketch when the file was renamed. Whether a found
// decision still applies is decided by the signature (reviewService.ts): a changed element's decision is stale, never applied.
// The log stays the commit history; commits (new, imported, carried, reverted, and old logs when their model opens) are turned into
// events by `eventsOfCommit`, with ids derived from the commit so doing it twice adds nothing. No DOM.

import type { KeyValueStorage } from './cache';
import { isCommittedSource, HUMAN_FACET_SOURCE } from './reviewLog';
import type { ReviewCommit, ReviewFacetState, ReviewState, ReviewVia } from './reviewLog';
import type { ElementSignature } from './decisionSig';
import { stripFederation, hash32 } from '../revision/snapshot';

export const DECISION_SCHEMA = 'xray-classification-decisions/1';
export const DECISION_LOCAL_KEY = 'xray.classify.decisions.v1';

export type DecisionAction = 'confirm' | 'correct' | 'candidate' | 'unsure' | 'revert';
export const DECISION_ACTIONS: readonly DecisionAction[] = ['confirm', 'correct', 'candidate', 'unsure', 'revert'];

/** The source file of an element: its name (ElementRecord.file) and, when known, a content sketch of the file. */
export interface FileIdentity {
  name: string;
  hash?: string;
}

/** The classification schema a decision was made against. */
export interface SchemaRef {
  id: string;
  version: string;
  hash?: string;
}

export type DecisionState = ReviewState | ReviewFacetState;
export const isFacetState = (s: DecisionState): s is ReviewFacetState => typeof (s as ReviewFacetState).code === 'string' && !('discipline' in s);

export interface DecisionEvent {
  /** Unique and stable: `<commit id>/<GlobalId>[/<facet>]` for events made from a commit. */
  id: string;
  time: string;
  action: DecisionAction;
  /** The element key: `<GlobalId>|<file name, lower case>`. */
  element: string;
  gid: string;
  file: FileIdentity;
  /** Set for a facet decision (Trade, Placement, ConcreteElement...); absent for the classification. */
  facet?: string;
  /** What the element was like when it was decided. Absent for an event migrated from an old log of a model that was not open. */
  signature?: ElementSignature;
  before: DecisionState;
  after: DecisionState;
  schema: SchemaRef;
  note?: string;
  reviewer?: string;
  commitId?: string;
  unsure?: true;
  via?: ReviewVia;
  /** Set when the event was made from a commit of an old per-model log. */
  migrated?: true;
}

export const elementKey = (gid: string, file: FileIdentity | string): string => `${stripFederation(gid)}|${(typeof file === 'string' ? file : file.name).toLowerCase()}`;

/** Does a decision of element `a` count for element `b`? Same file name, or (renamed file) same content sketch. */
export const sameFile = (a: FileIdentity, b: FileIdentity): boolean => a.name.toLowerCase() === b.name.toLowerCase() || (!!a.hash && a.hash === b.hash);

/** Is the decision of an event a certified one (classification: confirmed or corrected, facet: human)? A revert back to a rule or model result is not. */
export const isCommittedEvent = (e: DecisionEvent): boolean => (e.facet ? e.after.source === HUMAN_FACET_SOURCE : isCommittedSource(e.after.source as ReviewState['source']));

const cmp = (a: DecisionEvent, b: DecisionEvent): number => (a.time < b.time ? -1 : a.time > b.time ? 1 : 0);

/** The events, in memory. Append only; the latest event of an element and facet is its decision. */
export class DecisionStore {
  private list: DecisionEvent[] = [];
  private readonly ids = new Set<string>();
  private index: { byKey: Map<string, Map<string, DecisionEvent>>; rank: Map<string, number> } | null = null;

  constructor(events: readonly DecisionEvent[] = []) {
    this.add(events);
  }

  get size(): number {
    return this.list.length;
  }
  all(): readonly DecisionEvent[] {
    return this.list;
  }
  has(id: string): boolean {
    return this.ids.has(id);
  }

  /** Add events; those whose id is known already are skipped. Returns the ones that were added. */
  add(events: readonly DecisionEvent[]): DecisionEvent[] {
    const added: DecisionEvent[] = [];
    for (const e of events) {
      if (this.ids.has(e.id)) continue;
      this.ids.add(e.id);
      this.list.push(Object.freeze(JSON.parse(JSON.stringify(e)) as DecisionEvent));
      added.push(e);
    }
    if (added.length) this.index = null;
    return added;
  }

  private ensure(): NonNullable<DecisionStore['index']> {
    if (this.index) return this.index;
    const sorted = this.list.map((e, i) => ({ e, i })).sort((a, b) => cmp(a.e, b.e) || a.i - b.i).map((x) => x.e);
    const byKey = new Map<string, Map<string, DecisionEvent>>();
    const rank = new Map<string, number>();
    const put = (k: string, e: DecisionEvent): void => {
      let m = byKey.get(k);
      if (!m) byKey.set(k, (m = new Map()));
      m.set(e.facet ?? '', e);
    };
    sorted.forEach((e, i) => {
      rank.set(e.id, i);
      put(elementKey(e.gid, e.file), e);
      if (e.file.hash) put(`${stripFederation(e.gid)}|#${e.file.hash}`, e);
    });
    return (this.index = { byKey, rank });
  }

  /** The latest event of each facet ('' is the classification) for an element of a file. */
  forElement(gid: string, file: FileIdentity): Map<string, DecisionEvent> {
    const { byKey, rank } = this.ensure();
    const a = byKey.get(elementKey(gid, file));
    const b = file.hash ? byKey.get(`${stripFederation(gid)}|#${file.hash}`) : undefined;
    if (!b) return a ? new Map(a) : new Map();
    if (!a) return new Map(b);
    const out = new Map(a);
    for (const [f, e] of b) {
      const cur = out.get(f);
      if (!cur || rank.get(e.id)! > rank.get(cur.id)!) out.set(f, e);
    }
    return out;
  }

  /** Every event of an element (any facet), oldest first. For tests and the ledger. */
  history(gid: string, file: FileIdentity): DecisionEvent[] {
    return this.list.filter((e) => stripFederation(e.gid) === stripFederation(gid) && sameFile(e.file, file)).sort(cmp);
  }

  toDoc(o: { includeReviewers?: boolean; now?: Date } = {}): DecisionDoc {
    return { schema: DECISION_SCHEMA, exportedAt: (o.now ?? new Date()).toISOString(), events: this.list.map((e) => forExport(e, o.includeReviewers === true)) };
  }
}

export interface DecisionDoc {
  schema: typeof DECISION_SCHEMA;
  exportedAt: string;
  events: DecisionEvent[];
}

/** An event for export: the reviewer is left out unless the opt-in is on. */
export function forExport(e: DecisionEvent, includeReviewers: boolean): DecisionEvent {
  const { reviewer, ...rest } = e;
  return includeReviewers && reviewer ? { ...rest, reviewer } : rest;
}

// ---------------------------------------------------------------- events from commits

export interface CommitContext {
  /** The file of an element, by GlobalId. */
  file(globalId: string): FileIdentity;
  /** The signature of the element now (the commit was made on it), when it can be built. */
  signature(globalId: string): ElementSignature | undefined;
  schema: SchemaRef;
  /** The existing opt-in: put the author of the commit into the events. */
  includeReviewers?: boolean;
  /** Mark the events as made from an old log (migration). */
  migrated?: boolean;
}

const actionOf = (c: { action: 'confirm' | 'correct'; unsure?: true; via?: ReviewVia }, revert: boolean): DecisionAction => (revert ? 'revert' : c.unsure ? 'unsure' : c.via ? 'candidate' : c.action);

/** The events of one commit: one per change and one per facet change. Ids come from the commit, so converting twice gives the same ids. */
export function eventsOfCommit(c: ReviewCommit, ctx: CommitContext): DecisionEvent[] {
  const out: DecisionEvent[] = [];
  const schema: SchemaRef = { ...ctx.schema, ...(c.schemaEdition ? { version: c.schemaEdition } : {}) };
  const base = (gid: string, ch: { comment?: string; unsure?: true; via?: ReviewVia }): Pick<DecisionEvent, 'time' | 'element' | 'gid' | 'file' | 'schema' | 'commitId'> & Partial<DecisionEvent> => {
    const file = ctx.file(gid);
    const sig = ctx.signature(gid);
    return {
      time: c.time, element: elementKey(gid, file), gid, file, schema, commitId: c.id,
      ...(sig ? { signature: sig } : {}),
      ...(ch.comment ? { note: ch.comment } : {}),
      ...(ctx.includeReviewers && c.author ? { reviewer: c.author } : {}),
      ...(ch.unsure ? { unsure: true as const } : {}),
      ...(ch.via ? { via: ch.via } : {}),
      ...(ctx.migrated ? { migrated: true as const } : {}),
    };
  };
  const isRevert = !!c.reverts;
  for (const ch of c.changes) out.push({ ...base(ch.globalId, ch), id: `${c.id}/${ch.globalId}`, action: actionOf(ch, isRevert), before: { ...ch.before }, after: { ...ch.after } } as DecisionEvent);
  for (const ch of c.facetChanges ?? []) out.push({ ...base(ch.globalId, ch), id: `${c.id}/${ch.globalId}/${ch.facet}`, facet: ch.facet, action: actionOf(ch, isRevert), before: { ...ch.before }, after: { ...ch.after } } as DecisionEvent);
  return out;
}

// ---------------------------------------------------------------- parsing (untrusted input)

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const text = (v: unknown): v is string => typeof v === 'string';

function parseSig(v: unknown): ElementSignature | undefined {
  if (!isObj(v) || typeof v['a'] !== 'string' || typeof v['v'] !== 'number') return undefined;
  const st = isObj(v['st']) && text(v['st']['name']) && typeof v['st']['elevation'] === 'number' ? { name: v['st']['name'], elevation: v['st']['elevation'] } : null;
  const g = Array.isArray(v['g']) && v['g'].length === 11 && v['g'].every((x) => typeof x === 'number') ? (v['g'] as number[]) : undefined;
  return { v: v['v'], a: v['a'], p: text(v['p']) ? v['p'] : null, st, ...(g ? { g } : {}) };
}

function parseState(v: unknown): DecisionState | null {
  if (!isObj(v) || !text(v['source']) || typeof v['confidence'] !== 'number') return null;
  if (text(v['discipline'])) {
    const opt = (k: string): string | null => (text(v[k]) ? (v[k] as string) : null);
    return { discipline: v['discipline'], subDiscipline: opt('subDiscipline'), division: opt('division'), source: v['source'] as ReviewState['source'], confidence: v['confidence'] };
  }
  return text(v['code']) ? { code: v['code'], source: v['source'], confidence: v['confidence'] } : null;
}

/** Check one stored or imported event. Null when it is not usable. */
export function parseEvent(v: unknown): DecisionEvent | null {
  if (!isObj(v) || !text(v['id']) || !v['id'] || !text(v['time']) || Number.isNaN(Date.parse(v['time'])) || !text(v['gid']) || !v['gid']) return null;
  if (!DECISION_ACTIONS.includes(v['action'] as DecisionAction)) return null;
  const f = v['file'];
  const file: FileIdentity = isObj(f) && text(f['name']) ? { name: f['name'], ...(text(f['hash']) && f['hash'] ? { hash: f['hash'] } : {}) } : { name: '' };
  const before = parseState(v['before']);
  const after = parseState(v['after']);
  const s = v['schema'];
  if (!before || !after || !isObj(s) || !text(s['id']) || !text(s['version'])) return null;
  const sig = parseSig(v['signature']);
  const via = v['via'] === 'runner-up' || v['via'] === 'candidate' ? v['via'] : undefined;
  return {
    id: v['id'], time: v['time'], action: v['action'] as DecisionAction, element: elementKey(v['gid'], file), gid: v['gid'], file,
    ...(text(v['facet']) && v['facet'] ? { facet: v['facet'] } : {}),
    ...(sig ? { signature: sig } : {}), before, after,
    schema: { id: s['id'], version: s['version'], ...(text(s['hash']) && s['hash'] ? { hash: s['hash'] } : {}) },
    ...(text(v['note']) && v['note'] ? { note: v['note'] } : {}),
    ...(text(v['reviewer']) && v['reviewer'] ? { reviewer: v['reviewer'] } : {}),
    ...(text(v['commitId']) && v['commitId'] ? { commitId: v['commitId'] } : {}),
    ...(v['unsure'] === true ? { unsure: true as const } : {}),
    ...(via ? { via } : {}),
    ...(v['migrated'] === true ? { migrated: true as const } : {}),
  };
}

/** The usable events of a doc, a list or text. Never throws. */
export function parseDecisionEvents(input: unknown): DecisionEvent[] {
  let v: unknown = input;
  if (typeof input === 'string') {
    try { v = JSON.parse(input); } catch { return []; }
  }
  const list = Array.isArray(v) ? v : isObj(v) && Array.isArray(v['events']) ? v['events'] : [];
  return (list as unknown[]).map(parseEvent).filter((e): e is DecisionEvent => !!e);
}

// ---------------------------------------------------------------- file identity

const SKETCH_BYTES = 64 * 1024;

/**
 * A cheap content sketch of a file: its size and a hash of its first and last 64 KB. It tells a renamed copy of a file from another file
 * without reading hundreds of megabytes; it is not a checksum of every byte.
 */
export async function contentSketch(blob: Blob): Promise<string> {
  const read = async (b: Blob): Promise<Uint8Array> => new Uint8Array(await b.arrayBuffer());
  const head = await read(blob.slice(0, SKETCH_BYTES));
  const tail = blob.size > SKETCH_BYTES ? await read(blob.slice(Math.max(SKETCH_BYTES, blob.size - SKETCH_BYTES))) : new Uint8Array(0);
  const h = (u: Uint8Array): number => { let x = 0x811c9dc5; for (let i = 0; i < u.length; i++) x = Math.imul(x ^ u[i]!, 0x01000193); return x >>> 0; };
  return `${blob.size.toString(36)}-${h(head).toString(16)}${h(tail).toString(16)}-${hash32(`${blob.size}`).toString(16)}`;
}

// ---------------------------------------------------------------- storage

export interface DecisionPersistence {
  loadAll(): Promise<DecisionEvent[]>;
  append(events: readonly DecisionEvent[]): Promise<{ where: 'indexeddb' | 'localstorage' }>;
}

const IDB_NAME = 'xray-classification-decisions';
const IDB_STORE = 'events';

function withTimeout<T>(p: Promise<T>, ms: number, what: string): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const t = setTimeout(() => reject(new Error(`${what} did not answer`)), ms);
    p.then((v) => { clearTimeout(t); resolve(v); }, (e) => { clearTimeout(t); reject(e); });
  });
}

function idbOpen(factory: IDBFactory): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = factory.open(IDB_NAME, 1);
    req.onupgradeneeded = () => { req.result.createObjectStore(IDB_STORE, { keyPath: 'id' }); };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error ?? new Error('IndexedDB could not be opened'));
    req.onblocked = () => reject(new Error('IndexedDB is blocked'));
  });
}

/** IndexedDB first, localStorage when it is missing, blocked or fails. A load that fails answers with what the other place has. */
export function createDecisionPersistence(env: { indexedDB?: IDBFactory | null; local?: KeyValueStorage | null } = {}): DecisionPersistence {
  const factory = env.indexedDB === undefined ? (typeof indexedDB !== 'undefined' ? indexedDB : null) : env.indexedDB;
  const local = env.local === undefined ? null : env.local;
  let db: Promise<IDBDatabase> | null = null;
  const open = (): Promise<IDBDatabase> => {
    if (!factory) return Promise.reject(new Error('no IndexedDB'));
    db ??= withTimeout(idbOpen(factory), 3000, 'IndexedDB');
    db.catch(() => { db = null; });
    return db;
  };
  const readLocal = (): DecisionEvent[] => {
    try {
      const t = local?.getItem(DECISION_LOCAL_KEY);
      return t ? parseDecisionEvents(t) : [];
    } catch { return []; }
  };
  return {
    async loadAll() {
      let fromIdb: DecisionEvent[] = [];
      try {
        const d = await open();
        const raw = await withTimeout(new Promise<unknown[]>((resolve, reject) => {
          const tx = d.transaction(IDB_STORE, 'readonly');
          const req = tx.objectStore(IDB_STORE).getAll();
          tx.oncomplete = () => resolve(req.result as unknown[]);
          tx.onerror = () => reject(tx.error ?? new Error('IndexedDB failed'));
          tx.onabort = () => reject(tx.error ?? new Error('IndexedDB aborted'));
        }), 5000, 'IndexedDB');
        fromIdb = raw.map(parseEvent).filter((e): e is DecisionEvent => !!e);
      } catch { /* fall back to localStorage */ }
      const seen = new Set(fromIdb.map((e) => e.id));
      return [...fromIdb, ...readLocal().filter((e) => !seen.has(e.id))];
    },
    async append(events) {
      if (events.length === 0) return { where: factory ? 'indexeddb' : 'localstorage' };
      try {
        const d = await open();
        await withTimeout(new Promise<void>((resolve, reject) => {
          const tx = d.transaction(IDB_STORE, 'readwrite');
          const s = tx.objectStore(IDB_STORE);
          for (const e of events) s.put(JSON.parse(JSON.stringify(e)));
          tx.oncomplete = () => resolve();
          tx.onerror = () => reject(tx.error ?? new Error('IndexedDB failed'));
          tx.onabort = () => reject(tx.error ?? new Error('IndexedDB aborted'));
        }), 5000, 'IndexedDB');
        return { where: 'indexeddb' as const };
      } catch { /* try localStorage */ }
      if (!local) throw new Error('The decisions could not be stored: IndexedDB and localStorage are both unavailable.');
      try {
        const have = readLocal();
        const seen = new Set(have.map((e) => e.id));
        local.setItem(DECISION_LOCAL_KEY, JSON.stringify({ schema: DECISION_SCHEMA, events: [...have, ...events.filter((e) => !seen.has(e.id))] }));
        return { where: 'localstorage' as const };
      } catch (e) {
        throw new Error(`The decisions could not be stored: ${e instanceof Error ? e.message : String(e)}`);
      }
    },
  };
}
