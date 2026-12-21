// The `OpContext` of the `xray` CLI (docs/design/operators.md section 4): built from the files on the command line, no viewer, no DOM.
// Model: web-ifc read and merged the way `ledger/nodeModels.ts` does (the vertices are kept for the overhead plan); selection: starts from `--select`, lives for the
// run; issues: a bcfzip given with `--issues`. Files are read and written through the `HeadlessIo` the CLI gives (writes only under `--out`).
// Imported by the CLI bundle and the tests only: it needs the web-ifc wasm.

import { parseBcf } from '../bcf/parse';
import { emptyProject } from '../bcf/model';
import type { BcfProject, BcfTopic } from '../bcf/model';
import { sha256HexSync } from '../ledger/sha256';
import { buildMergedData } from '../model/ifcBuild';
import { createIfcApi, extractIfc } from '../model/ifcRaw';
import { spatialFromJson } from '../model/ifcSpatial';
import { authorRefMap, normaliseRecord, normaliseRelations } from '../model/loader';
import { runQuery } from '../query';
import { rememberProjectFile } from '../bcf/projectFile';
import type { ProjectFile } from '../bcf/projectFile';
import { keepVertices } from '../issues/overheadHull';
import { createPartitionRuntime } from '../partition/runtime';
import type { SceneModel } from '../types';
import { decodeScene, encodeScene, sceneCacheKey } from './sceneCache';
import type { SceneCachePort, SceneVertices } from './sceneCache';
import type { RenderPort } from '../issues/overheadRender';
import { createServices } from './services';
import type { IoPort, IssuesPort, ModelPort, OpContext, OpFileRef, OpVia, SelectionPort } from './types';

export interface HeadlessFile { name: string; bytes: Uint8Array }

export interface HeadlessOptions {
  files: readonly HeadlessFile[];
  /** Path of web-ifc-node.wasm. */
  wasmPath: string;
  /** Criteria text of `--select`. */
  select?: string;
  /** The bytes of `--issues`: a bcfzip. */
  issues?: Uint8Array;
  /**
   * A CSV or JSON issue list (the import formats, `xray issues.import --param file=...`) instead of a bcfzip: it is imported into an empty list
   * when the context is made, the summary goes to `log`. `import` are the parameters of `issues.import` (tagProp, mapping, unit, frame...).
   */
  issueList?: { name: string; bytes: Uint8Array; import?: Record<string, unknown> };
  /** More lists after `issueList` (one per system, `--issues` given again), imported in order into the same list, each under the source of its own file. */
  moreIssueLists?: Array<{ name: string; bytes: Uint8Array; import?: Record<string, unknown> }>;
  /** The scene already read from `files` (a watch run that keeps the model between runs): used instead of loading the files again. */
  scene?: SceneModel;
  io: IoPort;
  via?: OpVia;
  signal?: AbortSignal;
  progress?(done: number, total: number, what?: string): void;
  /** One line of console output (the CLI: standard error). */
  log?(line: string): void;
  hash?(b: Uint8Array): string;
  /** `--cache DIR`: the model cache (src/ops/sceneCache.ts); absent: nothing is read or written. */
  cache?: SceneCachePort;
  /** `--render`: the headless browser that draws the 3D pictures of issues.overhead (tools/xray/render.mjs). */
  render?: RenderPort;
}

export interface HeadlessContext {
  ctx: OpContext;
  /** The selection as it stands now (written as `selection.json` under `--out`). */
  selection(): string[];
  /** The issues as they stand now. */
  project(): BcfProject | null;
  /** The scene read from `files` (pass it as `scene` to a later context on the same files); null without a model. */
  scene(): SceneModel | null;
}

/** The kept vertices of each scene (what the cache stores next to it); the hulls are made from them on first use (`keepVertices`). */
const kept = new WeakMap<object, SceneVertices>();

export interface LoadSceneOptions {
  progress?: HeadlessOptions['progress'];
  /** Make vertex positions only (no crease normals, no merged GPU buffers): all the command line reads. `false` is the full path the viewer takes; tests compare the two. Default true. */
  positionsOnly?: boolean;
  cache?: SceneCachePort;
  hash?: (b: Uint8Array) => string;
  log?: (line: string) => void;
}

/** The files as one scene model: the first element with a GlobalId wins; the vertices are kept for the overhead view's outlines. */
export async function loadHeadlessScene(files: readonly HeadlessFile[], wasmPath: string, o: LoadSceneOptions = {}): Promise<SceneModel> {
  const positionsOnly = o.positionsOnly ?? true;
  const label = files.map((f) => f.name).join(', ');
  let key = '';
  let keyText = '';
  if (o.cache) {
    const h = o.hash ?? sha256HexSync;
    keyText = sceneCacheKey(files.map((f) => ({ name: f.name, sha256: h(f.bytes) })), o.cache.buildId, positionsOnly ? 'positions' : 'full');
    key = h(new TextEncoder().encode(keyText));
    const bytes = o.cache.get(key);
    const hit = bytes ? decodeScene(bytes, keyText) : null;
    if (hit) {
      keepVertices(hit.scene, hit.vertices.position, hit.vertices.vertexRanges);
      kept.set(hit.scene, hit.vertices);
      o.log?.(`[cache] hit ${label}`);
      return hit.scene;
    }
  }
  const scene = await readScene(files, wasmPath, o.progress, positionsOnly);
  const v = kept.get(scene);
  if (o.cache && v) {
    try { o.cache.put(key, encodeScene(scene, v, keyText)); o.log?.(`[cache] stored ${label}`); } catch (e) { o.log?.(`[cache] not stored ${label}: ${(e as Error).message}`); }
  }
  return scene;
}

async function readScene(files: readonly HeadlessFile[], wasmPath: string, progress: HeadlessOptions['progress'], positionsOnly: boolean): Promise<SceneModel> {
  const api = await createIfcApi({ url: wasmPath });
  const raws = [];
  for (const [i, f] of files.entries()) { progress?.(i, files.length, f.name); raws.push(await extractIfc(api, f.bytes, f.name, { geometry: positionsOnly ? 'positions' : 'full' })); }
  const built = buildMergedData(raws, { edges: 'none', geometry: positionsOnly ? 'positions' : 'full' });
  const elements = built.records.map((r, i) => normaliseRecord(r, i));
  const byGlobalId = new Map<string, number>();
  for (const e of elements) if (!byGlobalId.has(e.globalId)) byGlobalId.set(e.globalId, e.id);
  const scene: SceneModel = {
    schema: 'xray-model/1', units: 'm', originShift: built.head.originShift ?? [0, 0, 0], storeys: built.head.storeys ?? [], elements,
    relations: normaliseRelations(built.head.relations), byGlobalId,
  };
  const ar = authorRefMap(built.head.authorRefs);
  if (ar) scene.authorRefs = ar;
  const sp = built.head.spatial ? spatialFromJson(built.head.spatial, elements.map((e) => e.globalId)) : null;
  if (sp) scene.spatial = sp;
  keepVertices(scene, built.arrays.position, built.arrays.vertexRanges);
  kept.set(scene, { position: built.arrays.position, vertexRanges: built.arrays.vertexRanges });
  if (built.head.mapConversion) scene.mapConversion = built.head.mapConversion;
  if (built.head.siteGeo) scene.siteGeo = built.head.siteGeo;
  return scene;
}

export async function createHeadlessContext(o: HeadlessOptions): Promise<HeadlessContext> {
  const hash = o.hash ?? sha256HexSync;
  const loadOpts: LoadSceneOptions = { ...(o.progress ? { progress: o.progress } : {}), ...(o.cache ? { cache: o.cache, hash, ...(o.log ? { log: o.log } : {}) } : {}) };
  const portOf = async (fs: readonly HeadlessFile[]): Promise<ModelPort | null> => {
    if (!fs.length) return null;
    const scene = o.scene && fs === o.files ? o.scene : await loadHeadlessScene(fs, o.wasmPath, loadOpts);
    const files = fs.map((f) => ({ name: f.name, sha256: hash(f.bytes) }));
    return {
      modelSetId: sha256HexSync(files.map((f) => f.sha256).sort().join('\n')),
      scene,
      files,
      sourceFiles: () => Promise.resolve(fs.map((f) => ({ name: f.name, bytes: f.bytes }))),
      query(criteria) {
        const r = runQuery(scene, criteria);
        if (r.error) throw r.error;
        return r.ids.map((id) => scene.elements[id]!.globalId);
      },
    };
  };
  let current: readonly HeadlessFile[] = o.files;
  let model: ModelPort | null = await portOf(current);
  let selected: string[] = [];
  const selection: SelectionPort & { count(): number } = {
    count: () => selected.length,
    get: () => [...selected],
    set(ids) { const by = model?.scene.byGlobalId; selected = [...new Set(ids)].filter((g) => !by || by.has(g)); },
  };
  if (o.select !== undefined) {
    if (!model) throw new Error('--select needs a model file');
    selection.set(model.query(o.select));
  }
  let project: BcfProject | null = null;
  let issues: IssuesPort | null = null;
  let carried0: ProjectFile | undefined;
  if (o.issues && o.issueList) throw new Error('give the issues as a bcfzip or as a list, not both');
  if (o.issueList && !model) throw new Error('--issues LIST needs a model file');
  if (o.issues || o.issueList) {
    project = o.issues ? await parseBcf(o.issues) : emptyProject('2.1');
    carried0 = project.projectFile;
    const p = project;
    issues = {
      topics: () => p.topics,
      adopt(topics: readonly BcfTopic[]) {
        for (const t of topics) { const i = p.topics.findIndex((x) => x.guid === t.guid); if (i >= 0) p.topics[i] = t; else p.topics.push(t); }
      },
      remove(guids) { const drop = new Set(guids); const n = p.topics.length; p.topics = p.topics.filter((t) => !drop.has(t.guid)); return n - p.topics.length; },
    };
  }
  // partitions: computed on first use, in slices, kept for the run (nothing is stored)
  const partitionsOf = (m: ModelPort | null): ReturnType<typeof createPartitionRuntime> | null => (m ? createPartitionRuntime({ scene: m.scene, modelSetId: m.modelSetId, storage: null, yielder: () => Promise.resolve() }) : null);
  const partitions = partitionsOf(model);
  if (issues) rememberProjectFile(issues, carried0);
  if (partitions) for (const sp of carried0?.partitions ?? []) void partitions.applyStored(sp);
  const ctx: OpContext = {
    host: 'cli',
    via: o.via ?? 'cli',
    model,
    selection,
    issues,
    partitions,
    services: createServices(),
    io: o.io,
    viewer: null,
    signal: o.signal ?? new AbortController().signal,
    progress: (d, t, w) => o.progress?.(d, t, w),
    readModel: (f) => loadHeadlessScene([f], o.wasmPath, loadOpts),
    async setModelFiles(change) {
      const next = change(current).map((f) => ({ name: f.name, bytes: f.bytes }));
      const port = await portOf(next);
      current = next;
      ctx.model = port;
      ctx.partitions = partitionsOf(port);
      // what was selected stays only when the new model still has it
      const by = port?.scene.byGlobalId;
      selected = by ? selected.filter((g) => by.has(g)) : [];
    },
    ...(o.log ? { log: o.log } : {}),
    ...(o.render ? { render: o.render } : {}),
  };
  if (o.issueList) {
    // each list is imported the way `xray run issues.import` does, into the list of this run, in order; nothing is written. Several lists
    // (one per system) keep apart by their source, which each takes from its own file (source.name, else the file name).
    const { issuesImport } = await import('../issues/opsImpl');
    for (const list of [o.issueList, ...(o.moreIssueLists ?? [])]) {
      const quiet: IoPort = { read: async () => ({ name: list.name, bytes: list.bytes }), write: async () => undefined };
      const params = { tagProp: 'auto', unit: 'm', frame: 'ifc', defaultType: 'Punch', updateStatus: false, dryRun: false, file: { $file: list.name }, ...(list.import ?? {}) };
      // without a log (--json) the report is dropped, never printed to standard output where it would break the JSON
      const r = await issuesImport.execute({ ...ctx, io: quiet, log: o.log ?? (() => undefined) }, params as never);
      if (!r.ok) throw new Error(`could not import ${list.name}: ${r.error.message}`);
      o.log?.(`[issues] ${list.name}: ${r.summary ?? 'imported'}`);
    }
  } else if (o.moreIssueLists?.length) throw new Error('--issues: the further lists need a first list');
  return { ctx, selection: () => selection.get(), project: () => project, scene: () => ctx.model?.scene ?? null };
}

export type { OpFileRef };
