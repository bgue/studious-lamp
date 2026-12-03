// The partitions of one loaded model, computed on first use (docs/design/partitions.md section 3, "When"): not on load, on the main
// thread, in slices. Shared by the viewer (plugins/partitions.ts) and the `xray` CLI (ops/headlessContext.ts). No DOM.
//
// `compute` drives the generator of `compute.ts` and yields to the host whenever a slice has used its budget, so a 50,000-element model
// never blocks longer than a slice (the core itself yields every 10,000 elements). The result is attached to the model for the query
// columns (`setModelPartitions`) and the stored form is kept in storage, keyed by the model set id.

import type { IssueLocator } from '../issues/fieldLocation';
import { setModelPartitions } from '../query/table';
import type { StorageLike } from '../selectionSets';
import type { SceneModel } from '../types';
import { bayOfPoint, prepareGrids } from './gridBays';
import type { PreparedGrid } from './gridBays';
import { prepareAlignment, stationOfPoint } from './chainage';
import type { PreparedAlignment } from './chainage';
import { computeSteps } from './compute';
import type { ComputeExtras, ComputedSet } from './compute';
import { partitionInputFromModel } from './fromModel';
import { createLocator } from './locate';
import type { Locator, PointResolvers } from './locate';
import { mergeStored, parseStored, safeTagPattern, serializeStored, toStored } from './store';
import { DEFAULT_PARTITION_PARAMS } from './types';
import type { LocateQuery, LocationPath, PartitionInput, PartitionParams, PartitionReport, StoredPartitions } from './types';

export const PARTITIONS_KEY_PREFIX = 'xray.partitions.';
/** A slice of the main thread, ms. The design allows 40 ms; the core yields at least that often. */
export const SLICE_MS = 12;

export interface RuntimeOptions {
  scene: SceneModel;
  modelSetId: string;
  storage?: StorageLike | null;
  /** Gives the main thread back (default: a macrotask). */
  yielder?(): Promise<void>;
  sliceMs?: number;
  /** The property key of the engineering tag confirmed in a field-issue import (`Pset.Prop`), read at each compute. */
  tagKey?(): string | undefined;
  /** Progress of a compute, 0..1 per step. */
  onProgress?(what: string): void;
}

export interface ComputeRun {
  set: ComputedSet;
  report: PartitionReport;
  extras: ComputeExtras;
  /** The longest slice of this run, ms. */
  maxSliceMs: number;
  slices: number;
}

export interface PartitionRuntime {
  readonly modelSetId: string;
  current(): ComputedSet | null;
  last(): ComputeRun | null;
  /** The parameters in force: the last run's, else the stored ones, else the defaults. */
  params(): PartitionParams;
  /** Compute with these parameters on top of the current ones (serialised: a second call waits for the first). */
  compute(patch?: Partial<PartitionParams>): Promise<ComputeRun>;
  /** The set, computed on first use. */
  ensure(): Promise<ComputedSet>;
  /** Sync locator, or null while nothing is computed. */
  locator(): IssueLocator | null;
  locate(q: LocateQuery): LocationPath;
  /** Rename a cell: the name is the user's from now on and survives re-runs. False for an unknown cell or an empty name. */
  rename(scheme: string, key: string, name: string): boolean;
  stored(): StoredPartitions | null;
  /**
   * Take the stored form that came with a file (a BCF zip): params, tag rule, renames and stable keys of the file win, local cells it does not
   * name stay. False when the file is of another model set. A computed set is recomputed; otherwise the next compute starts from it.
   */
  applyStored(incoming: StoredPartitions): Promise<boolean>;
  onChange(cb: () => void): () => void;
  /** Forget the result (the model changed). */
  dispose(): void;
}

const macrotask = (): Promise<void> => new Promise((r) => setTimeout(r, 0));
const now = (): number => (typeof performance !== 'undefined' ? performance.now() : Date.now());
const NAME_MAX = 120;

function resolversOf(input: PartitionInput, params: PartitionParams): PointResolvers {
  let grids: PreparedGrid[] | null = null;
  let aligns: PreparedAlignment[] | null = null;
  return {
    gridBay(scheme, x, y) {
      grids ??= prepareGrids(input.spatial?.grids ?? []).grids;
      const hit = bayOfPoint(grids, x, y);
      return hit ? scheme.cells.findIndex((c) => c.key === hit.key && !c.retired) : -1;
    },
    chainage(scheme, x, y) {
      aligns ??= (input.spatial?.alignments ?? []).map((a, i) => prepareAlignment(a, i, params.corridor)).filter((p): p is PreparedAlignment => p !== null);
      const h = stationOfPoint(aligns, x, y, params.corridor);
      if (!h) return -1;
      const guid = aligns.find((p) => p.index === h.alignment)?.guid;
      return scheme.cells.findIndex((c) => !c.retired && !!c.station && h.station >= c.station[0] && h.station < c.station[1] && (aligns!.length < 2 || c.key.startsWith(`${guid}:`)));
    },
  };
}

export function createPartitionRuntime(o: RuntimeOptions): PartitionRuntime {
  const yielder = o.yielder ?? macrotask;
  const budget = o.sliceMs ?? SLICE_MS;
  const key = PARTITIONS_KEY_PREFIX + o.modelSetId;
  const listeners = new Set<() => void>();
  let set: ComputedSet | null = null;
  let run: ComputeRun | null = null;
  let input: PartitionInput | null = null;
  let stored: StoredPartitions | null = null;
  let nextNumber: Record<string, number> = {};
  let locator: Locator | null = null;
  let issueLocator: IssueLocator | null = null;
  let chain: Promise<unknown> = Promise.resolve();
  let first: Promise<ComputedSet> | null = null;
  let gone = false;

  // the stored result of an earlier session: parameters, stable keys, user names
  try {
    const raw = o.storage?.getItem(key);
    if (raw) {
      const p = parseStored(raw);
      if (p.value && p.value.modelSetId === o.modelSetId) { stored = p.value; nextNumber = { ...p.value.nextNumber }; }
    }
  } catch { stored = null; }

  const changed = (): void => { for (const l of [...listeners]) l(); };
  const params = (): PartitionParams => ({ ...(set?.params ?? stored?.params ?? DEFAULT_PARTITION_PARAMS), off: [...(set?.params.off ?? stored?.params.off ?? [])], on: [...(set?.params.on ?? stored?.params.on ?? [])] });

  const persist = (): void => {
    try { if (stored) o.storage?.setItem(key, serializeStored(stored)); } catch { /* storage full or blocked: the result stays in memory */ }
  };

  async function doCompute(patch: Partial<PartitionParams>): Promise<ComputeRun> {
    const p: PartitionParams = { ...params(), ...patch };
    if (patch.tagPattern !== undefined) p.tagPattern = safeTagPattern(patch.tagPattern);
    const inp = partitionInputFromModel(o.scene, { modelSetId: o.modelSetId, ...(o.tagKey?.() ? { tagKey: o.tagKey() as string } : {}) });
    const g = computeSteps(inp, p, { prior: stored });
    let maxSlice = 0;
    let slices = 0;
    let sliceStart = now();
    for (;;) {
      const r = g.next();
      if (r.done) {
        maxSlice = Math.max(maxSlice, now() - sliceStart);
        slices++;
        const res = r.value;
        if (gone) throw new Error('The model changed while the partitions were being computed.');
        input = inp;
        set = res.set;
        nextNumber = res.nextNumber;
        stored = res.stored;
        locator = null;
        issueLocator = null;
        setModelPartitions(o.scene, res.set);
        persist();
        run = { set: res.set, report: res.report, extras: res.extras, maxSliceMs: maxSlice, slices };
        changed();
        return run;
      }
      if (now() - sliceStart >= budget) {
        maxSlice = Math.max(maxSlice, now() - sliceStart);
        slices++;
        await yielder();
        if (gone) throw new Error('The model changed while the partitions were being computed.');
        sliceStart = now();
      }
    }
  }

  const rt: PartitionRuntime = {
    modelSetId: o.modelSetId,
    current: () => set,
    last: () => run,
    params,
    compute(patch = {}) {
      const next = chain.then(() => doCompute(patch));
      chain = next.catch(() => undefined);
      return next;
    },
    ensure() {
      if (set) return Promise.resolve(set);
      first ??= rt.compute().then((r) => r.set, (e) => { first = null; throw e; });
      return first;
    },
    locator() {
      if (!set || !input) return null;
      if (!issueLocator) {
        locator = createLocator(set, input, { ...(stored?.overrides ? { overrides: stored.overrides } : {}), resolvers: resolversOf(input, set.params) });
        const loc = locator;
        const cur = set;
        issueLocator = { hash: cur.hash, path: (q) => loc.path(q), nameOf: (scheme, k) => cur.schemes.find((x) => x.id === scheme)?.cells.find((c) => c.key === k)?.name };
      }
      return issueLocator;
    },
    locate(q) {
      const l = rt.locator();
      return l ? l.path(q) : { entries: [], text: '' };
    },
    rename(scheme, cellKey, name) {
      const n = name.trim().replace(/\s+/g, ' ').slice(0, NAME_MAX);
      const s = set?.schemes.find((x) => x.id === scheme);
      const cell = s?.cells.find((c) => c.key === cellKey);
      if (!set || !s || !cell || !n) return false;
      cell.name = n;
      cell.naming = 'user';
      stored = toStored(set, nextNumber, stored?.overrides);
      locator = null;
      issueLocator = null;
      persist();
      changed();
      return true;
    },
    stored: () => stored,
    async applyStored(incoming) {
      if (incoming.modelSetId !== o.modelSetId) return false;
      stored = mergeStored(stored, incoming);
      nextNumber = { ...stored.nextNumber };
      persist();
      if (set) await rt.compute({ ...incoming.params });
      else changed();
      return true;
    },
    onChange(cb) { listeners.add(cb); return () => listeners.delete(cb); },
    dispose() { gone = true; set = null; run = null; input = null; locator = null; issueLocator = null; setModelPartitions(o.scene, null); },
  };
  return rt;
}
