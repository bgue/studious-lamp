// The transient (read-only) comparison of two models: `snapshotOf` twice and `diffModels`, in memory only (docs/design/script-extensions.md
// A.8, D.2). Nothing is written: not the revision store (no snapshot, no session), not the ledger, not the screen. The revision walk
// (controller.ts) stores a snapshot of the earlier file and opens a session; this is the path for a script that only wants to know what
// changed. Pure apart from the two readers that touch the viewer's loaded model (`earlierFromFile`, `headSnapshotOf`) and the operator.

import type { LoadedModel } from '../model/loader';
import type { OpContext, OpFileRef, OpImpl, OpOutcome } from '../ops/types';
import type { SceneModel } from '../types';
import { diffModels } from './diff';
import { snapshotOf } from './snapshot';
import type { ModelSnapshot, RevisionDiff, RevisionOptions, SnapshotRecord } from './types';

/** The diff of two snapshots, nothing else happens. The earlier model is the base, the open one the head. */
export function compareTransient(base: ModelSnapshot, head: ModelSnapshot, opts: Partial<RevisionOptions> = {}): RevisionDiff {
  return diffModels(base, head, { geometryAffectsClassification: false, ...opts });
}

/** A snapshot of a scene read without geometry (the headless path: GlobalIds and attributes only, no move or reshape is seen). */
export const snapshotOfScene = (name: string, scene: SceneModel): ModelSnapshot => snapshotOf({ name, model: scene, schemaHash: '', reviewFingerprint: '' });

// ---------------------------------------------------------------- stored earlier models, by name, read only

/** What of the store a script may use: the two reads. A `RevisionStore` fits; a spy over it proves nothing else is called. */
export interface StoredReader {
  records(): Promise<ReadonlyArray<Pick<SnapshotRecord, 'key' | 'name'>>>;
  loadSnapshot(key: string): Promise<ModelSnapshot | null>;
}

/** The name as a person writes it: no `file:` prefix, no extension, lower case. */
export const stemOf = (name: string): string => name.replace(/^file:/i, '').replace(/\.(ifczip|ifc)$/i, '').trim().toLowerCase();
export const shownName = (name: string): string => name.replace(/^file:/i, '');

/** The stored earlier model a name means: equal as written, else equal without the `file:` prefix and the extension; never a guess among several. */
export async function earlierByName(store: StoredReader, name: string): Promise<{ snap: ModelSnapshot | null; names: string[] }> {
  const records = await store.records();
  const names = [...new Set(records.map((r) => shownName(r.name)))].sort((a, b) => a.localeCompare(b, 'en', { numeric: true }));
  const exact = records.filter((r) => r.name === name || shownName(r.name) === name);
  const hits = exact.length ? exact : records.filter((r) => stemOf(r.name) === stemOf(name));
  const keys = [...new Set(hits.map((r) => r.key))];
  if (keys.length !== 1) return { snap: null, names };
  return { snap: await store.loadSnapshot(keys[0]!), names };
}

// ---------------------------------------------------------------- the viewer's readers

/** Read an IFC file without showing it and take its snapshot, in memory (the revision controller's `startFromFile` minus the store). */
export async function earlierFromFile(file: { name: string; bytes: Uint8Array }): Promise<ModelSnapshot | null> {
  const { importIfc } = await import('../model/ifcImport');
  const { captureSnapshot } = await import('./capture');
  const data = file.bytes.buffer.slice(file.bytes.byteOffset, file.bytes.byteOffset + file.bytes.byteLength) as ArrayBuffer;
  const res = await importIfc([{ name: file.name, data }], { edges: 'none', props: 'common' });
  return captureSnapshot({ name: `file:${file.name}`, loaded: res.loaded, schemaHash: '', reviewFingerprint: '' });
}

/** The snapshot of the model on screen, in memory (the geometry signatures are cached per loaded model, so a second call is cheap). */
export async function headSnapshotOf(loaded: LoadedModel, name: string): Promise<ModelSnapshot | null> {
  const { captureSnapshot } = await import('./capture');
  return captureSnapshot({ name, loaded, schemaHash: '', reviewFingerprint: '' });
}

// ---------------------------------------------------------------- the operator

const failed = (message: string, code: 'failed' | 'poll_refused' | 'bad_params' = 'failed'): OpOutcome => ({ ok: false, error: { code, message } });
const msg = (e: unknown): string => (e instanceof Error ? e.message : String(e));
const MAX_ENTRIES = 500;

/** `revision.diff`: compare the model with an earlier IFC file and return the changes. Effect `read`: nothing is stored, nothing is recorded. */
export const revisionDiff: OpImpl<{ earlier?: { [key: string]: string } }> = {
  async execute(ctx: OpContext, p) {
    if (!p.earlier) return failed('earlier: give the earlier IFC file (on the command line --param earlier=path/to/earlier.ifc).', 'bad_params');
    if (!ctx.model) return failed('Open a model first: this compares it with an earlier one.', 'poll_refused');
    let base: ModelSnapshot | null;
    let head: ModelSnapshot | null;
    let geometry = false;
    try {
      const file = await ctx.io.read(p.earlier as unknown as OpFileRef);
      if (ctx.viewer) {
        base = await earlierFromFile(file);
        const loaded = ctx.viewer.app.loaded;
        head = loaded ? await headSnapshotOf(loaded, ctx.model.files.map((f) => f.name).join(' + ') || 'model') : null;
        geometry = true;
      } else {
        if (!ctx.readModel) return failed('Reading a second model is only possible on the command line.', 'poll_refused');
        base = snapshotOfScene(file.name, await ctx.readModel(file));
        head = snapshotOfScene(ctx.model.files.map((f) => f.name).join(' + ') || 'model', ctx.model.scene);
      }
    } catch (e) {
      return failed(`The earlier model could not be read: ${msg(e)}`);
    }
    if (!base || !head) return failed('The comparison did not start.');
    const diff = compareTransient(base, head);
    const c = diff.counts;
    const bi = new Map(base.globalId.map((g, i) => [g, i]));
    const hi = new Map(head.globalId.map((g, i) => [g, i]));
    const entries = diff.entries.slice(0, MAX_ENTRIES).map((e) => {
      const h = e.head !== undefined ? hi.get(e.head) : undefined;
      const s = h !== undefined ? head! : base!;
      const i = h ?? bi.get(e.base ?? '') ?? 0;
      return { category: e.category, flags: e.flags, ifcClass: s.ifcClass[i] ?? '', name: s.name[i] ?? '', ...(e.base ? { base: e.base } : {}), ...(e.head ? { head: e.head } : {}), ...(e.move !== undefined ? { move: e.move } : {}) };
    });
    return {
      ok: true,
      summary: `${c.new} new, ${c.deleted} deleted, ${c.changed + c.rematched} changed, ${c.unchanged} unchanged${geometry ? '' : ' (by GlobalId and attributes; geometry is not compared on the command line)'}`,
      facts: { new: c.new, deleted: c.deleted, changed: c.changed, rematched: c.rematched, unchanged: c.unchanged, geometryCompared: geometry },
      value: { base: { name: base.identity.name, elements: base.identity.elementCount }, head: { name: head.identity.name, elements: head.identity.elementCount }, counts: c, flags: diff.flagCounts, geometryCompared: geometry, entries, truncated: diff.entries.length > MAX_ENTRIES },
    };
  },
};
