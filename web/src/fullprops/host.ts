// The full property index of the models on screen: when a model with source files is open, a worker reads every property of the files in the
// background (read.ts) and the result is bound to the element records (store.ts) and given to the query table (query/table.ts), the Properties
// panel and the scripts. Until it is ready the 24-property record answers. State is per model and never serialised.
// A failure is a note, never an error: the page works as it did before.

import { sourcesOf } from '../ifcsave/source';
import type { LoadedModel } from '../model/loader';
import { setModelFullProps } from '../query/table';
import type { SceneModel } from '../types';
import { PropsCancelled, startPropsRead } from './client';
import type { PropJob, PropsResult } from './run';
import { FullPropIndex } from './store';

export type FullPropsStatus =
  /** No source file (a packed page, a glb with its sidecar): only the record. */
  | 'none'
  /** The setting `model.properties.full` is off. */
  | 'off'
  | 'building'
  | 'ready'
  | 'failed';

export interface FullPropsState {
  status: FullPropsStatus;
  /** 0 to 1 while building. */
  progress: number;
  /** One quiet line: what happened, or what was left out. Empty when all is well. */
  note: string;
  index: FullPropIndex | null;
  /** Files that were not read, with the reason. */
  skipped: Array<{ file: string; reason: string }>;
  /** Timings and sizes of the last build. */
  stats: { ms: number; objects: number; entries: number; keys: number } | null;
}

interface Entry extends FullPropsState {
  sig: string;
  cancel: (() => void) | null;
  done: Promise<void>;
  resolve: () => void;
}

const states = new WeakMap<SceneModel, Entry>();
const listeners = new Set<(model: SceneModel) => void>();

const NONE: FullPropsState = { status: 'none', progress: 0, note: '', index: null, skipped: [], stats: null };

/** The state of a model (never null). */
export function fullPropsOf(model: SceneModel | null | undefined): FullPropsState {
  return (model && states.get(model)) || NONE;
}

/** Runs `cb` when the state of any model changes (progress, ready, failed). Returns the unsubscribe function. */
export function onFullProps(cb: (model: SceneModel) => void): () => void {
  listeners.add(cb);
  return () => { listeners.delete(cb); };
}

function notify(model: SceneModel): void {
  for (const cb of [...listeners]) {
    try { cb(model); } catch { /* a listener must not stop the others */ }
  }
}

const mb = (n: number): string => `${Math.round(n / 1048576)} MB`;

/** The property of an element is unknown: the index cannot answer for it (not built yet, off, failed, or its file was not read). */
export function propertyUnknown(model: SceneModel, row: number): boolean {
  const s = states.get(model);
  return !(s?.status === 'ready' && s.index?.covers(row));
}

/** Jobs for the sources of a model: the express ids of its elements per file, so only they (and their types) are read. */
export function jobsOf(loaded: LoadedModel): PropJob[] {
  const sources = sourcesOf.get(loaded) ?? [];
  const els = loaded.model.elements;
  const single = sources.length === 1 ? sources[0]!.fileName : null;
  const ids = new Map<string, number[]>();
  for (const e of els) {
    const f = e.file ?? single;
    if (f === null || e.expressId === undefined) continue;
    let l = ids.get(f);
    if (!l) ids.set(f, (l = []));
    l.push(e.expressId);
  }
  return sources.map((s) => ({ fileName: s.fileName, blob: s.blob, wanted: Uint32Array.from(ids.get(s.fileName) ?? []) }));
}

/**
 * Start (or restart) the index of a model. Does nothing when the sources and the setting are the same as the last call.
 * `enabled` is the setting `model.properties.full`.
 */
export function ensureFullProps(loaded: LoadedModel, enabled: boolean): FullPropsState {
  const model = loaded.model;
  const sources = sourcesOf.get(loaded) ?? [];
  const sig = `${enabled ? 1 : 0}|${sources.map((s) => `${s.fileName}:${s.blob.size}`).join('|')}`;
  const old = states.get(model);
  if (old && old.sig === sig) return old;
  old?.cancel?.();
  old?.resolve();
  let resolve!: () => void;
  const done = new Promise<void>((r) => { resolve = r; });
  const entry: Entry = { ...NONE, sig, cancel: null, done, resolve };
  states.set(model, entry);
  setModelFullProps(model, null);
  if (sources.length === 0) {
    entry.status = 'none';
    resolve();
    notify(model);
    return entry;
  }
  if (!enabled) {
    entry.status = 'off';
    resolve();
    notify(model);
    return entry;
  }
  entry.status = 'building';
  const t0 = performance.now();
  const run = startPropsRead(jobsOf(loaded), (p) => {
    if (states.get(model) !== entry) return;
    entry.progress = p.done;
    notify(model);
  });
  entry.cancel = run.cancel;
  void run.promise.then((r: PropsResult) => {
    if (states.get(model) !== entry) return;
    entry.cancel = null;
    entry.skipped = r.skipped;
    if (r.read.length === 0) {
      entry.status = 'failed';
      entry.note = r.skipped.length > 0 ? `Not all properties were read: ${r.skipped[0]!.file}: ${r.skipped[0]!.reason}.` : 'No file could be read for its properties.';
    } else {
      const index = new FullPropIndex(r.table, model.elements, r.read);
      entry.index = index;
      entry.status = 'ready';
      entry.progress = 1;
      entry.stats = { ms: performance.now() - t0, objects: r.objects, entries: r.entries, keys: r.table.keys.length };
      if (r.skipped.length > 0) entry.note = `Properties of ${r.skipped.map((s) => s.file).join(', ')} were not read (${r.skipped[0]!.reason}); the 24 kept properties answer for them.`;
      setModelFullProps(model, index);
    }
    resolve();
    notify(model);
  }, (e: unknown) => {
    if (states.get(model) !== entry) return;
    entry.cancel = null;
    if (!(e instanceof PropsCancelled)) {
      entry.status = 'failed';
      entry.note = `All properties could not be read (${e instanceof Error ? e.message : 'unknown error'}); the 24 kept properties answer.`;
      console.info('[full-props] failed:', e instanceof Error ? e.message : String(e));
    }
    resolve();
    notify(model);
  });
  notify(model);
  return entry;
}

/** Stop reading and drop the index of a model (the setting went off, or the model is closed). */
export function dropFullProps(model: SceneModel): void {
  const s = states.get(model);
  if (!s) return;
  s.cancel?.();
  s.resolve();
  states.delete(model);
  setModelFullProps(model, null);
  notify(model);
}

/** Resolves when the model has no index building (ready, failed, off or none). Rejects with an AbortError when `signal` aborts first. */
export function whenFullPropsDone(model: SceneModel, signal?: AbortSignal): Promise<void> {
  const s = states.get(model);
  if (!s || s.status !== 'building') return Promise.resolve();
  if (!signal) return s.done;
  return new Promise<void>((resolve, reject) => {
    if (signal.aborted) { reject(new DOMException('Stopped', 'AbortError')); return; }
    const off = (): void => signal.removeEventListener('abort', onAbort);
    const onAbort = (): void => { off(); reject(new DOMException('Stopped', 'AbortError')); };
    signal.addEventListener('abort', onAbort, { once: true });
    void s.done.then(() => { off(); resolve(); });
  });
}

/** "Reading all properties… 40 %", or '' when nothing is building. */
export function progressText(model: SceneModel | null | undefined): string {
  const s = fullPropsOf(model);
  return s.status === 'building' ? `Reading all properties… ${Math.floor(s.progress * 100)} %` : '';
}

/** A short line for the details popover and the log: how the index went. */
export function describeFullProps(model: SceneModel | null | undefined, bytes = 0): string {
  const s = fullPropsOf(model);
  switch (s.status) {
    case 'none': return 'No source file: only the kept properties.';
    case 'off': return 'Reading all properties is off (setting model.properties.full).';
    case 'building': return progressText(model);
    case 'failed': return s.note;
    case 'ready': return `All properties read: ${s.stats?.keys ?? 0} keys, ${s.stats?.entries ?? 0} values in ${((s.stats?.ms ?? 0) / 1000).toFixed(1)} s${bytes ? ` (${mb(bytes)})` : ''}.${s.note ? ` ${s.note}` : ''}`;
  }
}
