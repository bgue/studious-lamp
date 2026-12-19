// Open your own files: a picker button and drag and drop for .ifc / .ifczip (parsed in the browser by web-ifc, see
// model/ifcImport.ts) and .glb with an optional xray-model/1 .json sidecar. The folder "Open model" sits at the top of
// the lil-gui panel. The previous model stays on screen until the new one is ready; any failure leaves it untouched.

import type { AppPlugin, ViewerApp } from '../app';
import { parseModel } from '../model/loader';
import type { LoadedModel } from '../model/loader';
import {
  AUTO_EDGES_MAX_ELEMENTS, IFC_READER_AVAILABLE, IfcReaderUnavailable, ImportCancelled, importIfc, isZip, prewarmIfcReader, unzipIfc,
} from '../model/ifcImport';
import type { EdgesOption, IfcInput, IfcProgress, StageTimings } from '../model/ifcImport';
import { IfcUnreadable, friendlyIfcError } from '../model/ifcErrors';
import { duplicatesOf, makeSource, sourcesOf } from '../ifcsave/source';
import type { IfcSource } from '../ifcsave/source';
import { alignmentLine, viewerDelta } from '../model/modelSet';
import type { StateSnapshot, Vec3 } from '../model/modelSet';
import { alignmentOf, captureAppState, carryFlythroughs, checkAlignment, factsOf, hiddenSources, restoreAppState, shiftSavedViews } from '../model/modelSetApp';
import { hashSources } from '../ledger/files';
import { registerTool } from '../tools/registry';
import { note, section } from '../tools/ui';
import { el } from '../ui/dom';
import { installDropZone } from '../ui/dropZone';
import { detectScheduleFormat } from '../schedule/read';
import { addTreeFiles, relink } from '../sourcetree/host';

/** Above this total size the loader warns (and carries on). */
export const LARGE_INPUT_BYTES = 100 * 1024 * 1024;
export const NO_IFC_READER_MESSAGE = 'This build does not include the IFC reader';

// ---------------------------------------------------------------- selection rules (pure, tested)

export interface FileLike {
  name: string;
  size: number;
}

export type OpenPlan<T extends FileLike> =
  | { kind: 'ifc'; ifc: T[]; ignored: string[]; name: string; totalBytes: number }
  | { kind: 'glb'; glb: T; sidecars: T[]; ignored: string[]; name: string; totalBytes: number }
  | { kind: 'error'; message: string };

/** A source tree file: `Clinic.tree.json`. */
const TREE_FILE = /\.tree\.json$/i;

const extOf = (name: string): string => {
  const i = name.lastIndexOf('.');
  return i < 0 ? '' : name.slice(i).toLowerCase();
};
export const baseNoExt = (name: string): string => {
  const i = name.lastIndexOf('.');
  return i <= 0 ? name : name.slice(0, i);
};

/** Model picker name: `file:<first name>` plus ` +N more` when several files are federated. */
export function modelNameFor(names: string[]): string {
  const first = names[0] ?? 'model';
  return names.length > 1 ? `file:${first} +${names.length - 1} more` : `file:${first}`;
}

/**
 * Decide what to do with a selection of files.
 *  - one or more .ifc/.ifczip: federated into one model (other files ignored)
 *  - one .glb, optionally with .json sidecar candidates
 *  - IFC mixed with glb, several glb, only .json, or nothing supported: an error with a one-line message
 */
export function planOpen<T extends FileLike>(files: T[]): OpenPlan<T> {
  if (files.length === 0) return { kind: 'error', message: 'No file selected' };
  const ifc: T[] = [];
  const glb: T[] = [];
  const json: T[] = [];
  const other: T[] = [];
  for (const f of files) {
    const e = extOf(f.name);
    if (e === '.ifc' || e === '.ifczip') ifc.push(f);
    else if (e === '.glb') glb.push(f);
    else if (e === '.json') json.push(f);
    else other.push(f);
  }
  const listNames = (l: T[]): string => (l.length <= 3 ? l.map((f) => f.name).join(', ') : `${l.slice(0, 3).map((f) => f.name).join(', ')} and ${l.length - 3} more`);
  if (ifc.length > 0 && glb.length > 0) {
    return { kind: 'error', message: 'Cannot open IFC and glb files together; drop either IFC files or one glb' };
  }
  if (ifc.length === 0 && glb.length === 0) {
    if (json.length > 0 && other.length === 0) {
      return { kind: 'error', message: `${listNames(json)}: a .json sidecar goes with its .glb file; select both` };
    }
    const bad = [...other, ...json];
    return {
      kind: 'error',
      message: `Unsupported file type: ${listNames(bad)}. Open .ifc, .ifczip or .glb files`,
    };
  }
  const empty = [...ifc, ...glb].find((f) => f.size === 0);
  if (empty) return { kind: 'error', message: `${empty.name} is empty` };
  if (glb.length > 1) return { kind: 'error', message: `Open one glb file at a time (${glb.length} selected)` };
  if (ifc.length > 0) {
    const ignored = [...other, ...json].map((f) => f.name);
    return { kind: 'ifc', ifc, ignored, name: modelNameFor(ifc.map((f) => f.name)), totalBytes: ifc.reduce((a, f) => a + f.size, 0) };
  }
  const g = glb[0]!;
  const base = baseNoExt(g.name).toLowerCase();
  const same = json.filter((j) => baseNoExt(j.name).toLowerCase() === base);
  const rest = json.filter((j) => !same.includes(j));
  return {
    kind: 'glb', glb: g, sidecars: [...same, ...rest], ignored: other.map((f) => f.name), name: modelNameFor([g.name]),
    totalBytes: g.size + json.reduce((a, f) => a + f.size, 0),
  };
}

/** Names that are unique inside one federation: a second file of the same name becomes `name (2)` (ElementRecord.file must tell them apart). */
export function uniqueFileNames(names: readonly string[]): string[] {
  const seen = new Set<string>();
  return names.map((n) => {
    let out = n;
    for (let i = 2; seen.has(out.toLowerCase()); i++) out = n.replace(/(\.[^./\\]*)?$/, (ext) => ` (${i})${ext}`);
    seen.add(out.toLowerCase());
    return out;
  });
}

const mb = (bytes: number): string => `${(bytes / 1048576).toFixed(1)} MB`;

/** Status text for an IFC import progress event. `fileIndex`/`fileCount` add a "file n of m" suffix when federating. */
export function progressText(p: IfcProgress, fileCount = 1): string {
  switch (p.phase) {
    case 'read':
      return `Reading ${p.file}, ${mb(p.bytes)}`;
    case 'open':
      return `Opening ${p.file}, ${mb(p.bytes)}`;
    case 'meshing':
      return `Meshing ${p.done} of ${p.total}${fileCount > 1 ? ` (${p.file})` : ''}`;
    case 'relations':
      return `Reading relations${fileCount > 1 ? ` (${p.file})` : ''}`;
    case 'build':
      return 'Building model';
    case 'merge':
      return `Merging ${p.done} of ${p.total} elements`;
    case 'edges':
      if (p.skipped === 'auto') return `Edges skipped (auto: over ${AUTO_EDGES_MAX_ELEMENTS.toLocaleString('en-US')} elements)`;
      if (p.skipped === 'none') return 'Edges skipped (edges: none)';
      return `Edges ${p.done} of ${p.total} elements`;
    case 'bvh':
      return `BVH ${p.percent}% (${(p.triangles / 1e6).toFixed(2)} M triangles)`;
    case 'transfer':
      return 'Transferring geometry';
    case 'upload':
      return `Uploading ${p.elements} elements`;
  }
}

// ---------------------------------------------------------------- large-model options and stats

/** Large-model options of the `Open model` folder. They apply to the next IFC file opened. */
export interface LargeModelOptions {
  /** `auto` skips the edge geometry above 50,000 elements; `all` always builds it; `none` never does. */
  edges: EdgesOption;
  /** `common` reads the common property sets and attributes for hover cards; `none` skips property extraction. */
  properties: 'common' | 'none';
}

/** What the `largeModel` drawer and the `Model stats` line show. */
export interface ModelInfo {
  modelName: string;
  elements: number;
  triangles: number;
  vertices: number;
  edgeSegments: number;
  /** Typed-array bytes of the geometry buffers. */
  bufferBytes: number;
  /** Null when the model was not opened from a file in this session. */
  loadSeconds: number | null;
  edgesSkipped: boolean;
  bvh: 'worker' | 'lazy' | 'n/a';
  options: LargeModelOptions | null;
  /** Ordered stage name and milliseconds; empty when unknown. */
  stages: Array<[string, number]>;
}

export const formatBytesMb = (bytes: number): string => `${(bytes / 1048576).toFixed(1)} MB`;

export function statsLine(i: ModelInfo): string {
  const n = (x: number): string => Math.round(x).toLocaleString('en-US');
  return `${n(i.elements)} elements, ${n(i.triangles)} triangles, ${formatBytesMb(i.bufferBytes)} buffers, ${i.loadSeconds === null ? 'load time n/a' : `${i.loadSeconds.toFixed(1)} s`}`;
}

/** Stats of a model that is already in memory (a built-in model, a glb, or an IFC from an earlier load). */
export function infoFromLoaded(loaded: LoadedModel, modelName: string): ModelInfo {
  const g = loaded.geometry;
  const bytes = (a: { array: ArrayLike<number> & { byteLength: number } } | undefined): number => a?.array.byteLength ?? 0;
  const bufferBytes = bytes(g.geometry.getAttribute('position')) + bytes(g.geometry.getAttribute('normal')) + bytes(g.geometry.getAttribute('elementId'))
    + bytes(g.geometry.getIndex() ?? undefined) + bytes(g.edges.getAttribute('position')) + bytes(g.edges.getAttribute('elementId'));
  return {
    modelName,
    elements: loaded.model.elements.length,
    triangles: (g.geometry.getIndex()?.count ?? 0) / 3,
    vertices: g.geometry.getAttribute('position').count,
    edgeSegments: g.edges.getAttribute('position').count / 2,
    bufferBytes,
    loadSeconds: null,
    edgesSkipped: false,
    bvh: 'n/a',
    options: null,
    stages: [],
  };
}

/** Stage list shown by the drawer, in pipeline order (zero entries are dropped, except the ones that always apply). */
export function stageList(t: Partial<StageTimings> & { uploadMs?: number }): Array<[string, number]> {
  const rows: Array<[string, number | undefined]> = [
    ['Reading files', t.readMs], ['Opening IFC', t.openMs], ['Meshing', t.meshMs], ['Relations and properties', t.relationsMs],
    ['Releasing web-ifc', t.releaseMs], ['Preparing (storeys, dedupe)', t.prepareMs], ['Merging', t.mergeMs], ['Edges', t.edgesMs],
    ['BVH (worker)', t.bvhMs], ['Transfer and wrap', t.handoffMs], ['GPU upload to first frames', t.uploadMs], ['Total', t.totalMs],
  ];
  return rows.filter((r): r is [string, number] => r[1] !== undefined && (r[1] > 0 || r[0] === 'Total'));
}

// ---------------------------------------------------------------- plugin

interface SidecarCandidate { name: string; json: unknown }

async function readSidecar<T extends File>(glb: T, sidecars: T[]): Promise<unknown> {
  const base = baseNoExt(glb.name).toLowerCase();
  const candidates: SidecarCandidate[] = [];
  for (const s of sidecars) {
    const isSame = baseNoExt(s.name).toLowerCase() === base;
    let json: unknown;
    try {
      json = JSON.parse(await s.text());
    } catch {
      if (isSame) throw new Error(`${s.name} is not valid JSON`);
      continue;
    }
    const schema = (json as { schema?: unknown } | null)?.schema;
    if (schema === 'xray-model/1') candidates.push({ name: s.name, json });
    else if (isSame) throw new Error(`${s.name} is not an xray-model/1 sidecar`);
  }
  return candidates[0]?.json;
}

/** One file as a short word for status messages. */
const plural = (n: number, w: string): string => `${n} ${w}${n === 1 ? '' : 's'}`;

const LARGE_ICON = '<svg viewBox="0 0 20 20" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 3 3 6.5l7 3.5 7-3.5z"/><path d="M3 10l7 3.5 7-3.5"/><path d="M3 13.5l7 3.5 7-3.5"/></svg>';

/** What the Models list calls. Set by the plugin's install(). */
export interface FileLoaderApi {
  /** Open files as the model (the drop and the Open file button do the same). */
  open(files: File[]): Promise<LoadOutcome>;
  add(files: File[]): Promise<void>;
  /** Add files to the open model and say how it went (the operator model.add). */
  addChecked(files: File[]): Promise<LoadOutcome>;
  removeChecked(name: string): Promise<LoadOutcome>;
  pickAdd(): void;
  remove(name: string): Promise<void>;
  busy(): boolean;
}
/** How the last load ended: `ok` false carries the sentence the status bar showed. */
export interface LoadOutcome { ok: boolean; text: string }
export let fileLoaderApi: FileLoaderApi | null = null;

/** "Add to the open model?" card for IFC files dropped on an open IFC model: Add, Replace, or Cancel (Escape). */
function askPrompt(count: number, choose: (what: 'add' | 'open' | null) => void): () => void {
  const box = el('div', 'xray-add-prompt', { role: 'alertdialog', 'aria-label': 'Add to the open model?', 'data-role': 'add-prompt' });
  box.style.cssText = 'position:fixed;left:50%;bottom:48px;transform:translateX(-50%);z-index:70;display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:center;max-width:calc(100vw - 32px);padding:10px 14px;border-radius:10px;background:rgba(14,22,36,0.94);color:#eaf2ff;font:13px system-ui,sans-serif;box-shadow:0 4px 18px rgba(0,0,0,0.4)';
  const done = (v: 'add' | 'open' | null): void => { cleanup(); choose(v); };
  const btn = (label: string, v: 'add' | 'open' | null, role: string): HTMLButtonElement => {
    const b = el('button', 'btn', { type: 'button', 'data-act': role }, label);
    b.addEventListener('click', () => done(v));
    return b;
  };
  const addB = btn('Add', 'add', 'add');
  box.append(el('span', undefined, undefined, `Add ${count === 1 ? 'this file' : `these ${count} files`} to the open model?`), addB, btn('Replace it', 'open', 'replace'), btn('Cancel', null, 'cancel'));
  const onKey = (ev: KeyboardEvent): void => { if (ev.key === 'Escape') { ev.preventDefault(); done(null); } };
  const cleanup = (): void => { document.removeEventListener('keydown', onKey, true); box.remove(); };
  document.addEventListener('keydown', onKey, true);
  document.body.appendChild(box);
  addB.focus();
  return cleanup;
}

export const fileLoaderPlugin: AppPlugin = (() => {
  let app: ViewerApp | null = null;
  let loading = false;
  let abort: AbortController | null = null;
  const ui = { open: (): void => undefined, add: (): void => undefined, cancel: (): void => undefined, status: 'Ready. Drop .ifc or .glb files on the viewer', stats: 'No model yet' };
  /** Applied to the next IFC file opened. */
  const large: LargeModelOptions = { edges: 'auto', properties: 'common' };
  let info: ModelInfo | null = null;
  let statsCtl: { updateDisplay(): unknown; domElement: HTMLElement } | null = null;
  const infoListeners = new Set<() => void>();
  const setInfo = (next: ModelInfo): void => {
    info = next;
    ui.stats = statsLine(next);
    statsCtl?.updateDisplay();
    const input = statsCtl?.domElement.querySelector('input');
    if (input) input.title = ui.stats;
    for (const l of infoListeners) l();
  };
  let statusCtl: { updateDisplay(): unknown; domElement: HTMLElement } | null = null;
  let cancelCtl: { disable(d?: boolean): unknown } | null = null;
  let messageTimer: ReturnType<typeof setTimeout> | null = null;
  let input: HTMLInputElement | null = null;
  let addInput: HTMLInputElement | null = null;

  const setStatus = (text: string): void => {
    ui.status = text;
    statusCtl?.updateDisplay(); // the bound object already holds `text`, so setValue() would see no change
    const el = statusCtl?.domElement.querySelector('input');
    if (el) el.title = text;
  };
  const setLoading = (on: boolean): void => {
    loading = on;
    cancelCtl?.disable(!on);
  };
  /** Red banner on top of the viewer, cleared after a while so it does not outlive its news. */
  const banner = (text: string | null, ms = 10000): void => {
    app?.showMessage(text);
    if (messageTimer) clearTimeout(messageTimer);
    messageTimer = null;
    if (text) {
      messageTimer = setTimeout(() => {
        messageTimer = null;
        app?.showMessage(null);
      }, ms);
    }
  };
  let outcome: LoadOutcome | null = null;
  const fail = (text: string): void => {
    outcome = { ok: false, text };
    setStatus(text);
    banner(text);
  };

  /** A name the model picker does not list yet (opening the same file twice adds " (2)"). */
  const uniqueName = (name: string): string => {
    const taken = new Set(app?.pickerValues() ?? []);
    if (!taken.has(name)) return name;
    for (let i = 2; ; i++) if (!taken.has(`${name} (${i})`)) return `${name} (${i})`;
  };

  let promptOff: (() => void) | null = null;
  const askAdd = (files: File[]): void => {
    promptOff?.();
    promptOff = askPrompt(files.length, (what) => { promptOff = null; if (what) void openFiles(files, what); });
  };

  /** A schedule (.xer, Microsoft Project .xml, a schedule .csv) or a .4d.json dropped or picked: the schedule workflow of the 4D tab reads it. */
  async function openSchedule(files: File[]): Promise<void> {
    const api = window.__xray4dSchedule;
    if (!api) { fail('This build has no 4D tab'); return; }
    api.open('schedule');
    for (const f of files) {
      if (!/\.4d\.json$/i.test(f.name)) {
        const r = api.load(new Uint8Array(await f.arrayBuffer()), f.name);
        setStatus(r.message);
      } else {
        const r = api.loadConfig(await f.text());
        setStatus(r.config ? `Read the 4D configuration ${f.name}` : r.problems[0] ?? 'Not a 4D configuration');
      }
    }
  }

  /** An .xml or .csv file is a schedule only when its content says so (a CSV may be an issue list, an XML anything): the first 64 kB are tested. */
  async function isScheduleFile(f: File): Promise<boolean> {
    try {
      return detectScheduleFormat(new Uint8Array(await f.slice(0, 65536).arrayBuffer())) !== null;
    } catch { return false; }
  }

  /** How a load relates to the open model: a plain open replaces it; add and remove re-federate its sources and keep the user's state. */
  type LoadMode = 'open' | 'add' | 'remove';

  async function openFiles(files: File[], mode: LoadMode = 'open'): Promise<void> {
    if (!app) return;
    // a schedule (.xer, or an .xml / .csv whose content is one) and a 4D configuration (.4d.json) go to the 4D tab; the other files open as a model
    const maybe = files.filter((f) => /\.(xml|csv)$/i.test(f.name));
    const sniffed = new Set<File>();
    for (const f of maybe) if (await isScheduleFile(f)) sniffed.add(f);
    const sched = files.filter((f) => /\.xer$/i.test(f.name) || /\.4d\.json$/i.test(f.name) || sniffed.has(f));
    if (sched.length > 0) {
      void openSchedule(sched);
      files = files.filter((f) => !sched.includes(f));
      if (files.length === 0) return;
    }
    // a source tree (.tree.json) is read after the model is up: it links to the elements of the model
    const treeFiles = files.filter((f) => TREE_FILE.test(f.name));
    if (treeFiles.length > 0) {
      files = files.filter((f) => !treeFiles.includes(f));
      if (files.length === 0) {
        if (loading) { outcome = { ok: false, text: 'Still loading; press Cancel load first' }; setStatus('Still loading; press Cancel load first'); return; }
        await openTrees(treeFiles);
        return;
      }
    }
    if (loading) {
      outcome = { ok: false, text: 'Still loading; press Cancel load first' };
      setStatus('Still loading; press Cancel load first');
      return;
    }
    const plan = planOpen(files);
    if (plan.kind === 'error') {
      fail(plan.message);
      return;
    }
    let existing: IfcSource[] | undefined;
    if (mode === 'add') {
      const cur = app.loaded ? sourcesOf.get(app.loaded) : undefined;
      if (plan.kind !== 'ifc') { fail('Add model takes IFC files; a glb opens on its own'); return; }
      if (cur && cur.length > 0) existing = cur;
    }
    await runLoad(plan, existing);
    if (treeFiles.length > 0 && outcome?.ok) await openTrees(treeFiles);
  }

  /** Read source trees (`*.tree.json`) and link them to the open model (src/sourcetree). */
  async function openTrees(treeFiles: File[]): Promise<void> {
    if (!app) return;
    if (!app.loaded) { fail('Open the IFC model first, then drop its source tree (.tree.json)'); return; }
    const r = await addTreeFiles(treeFiles);
    await relink(app.loaded.model);
    if (r.ok) { setStatus(r.text); outcome = { ok: true, text: r.text }; } else fail(r.text);
  }

  /** Re-federate the open sources without the one called `name` (the Models list). */
  async function removeSource(name: string): Promise<void> {
    if (!app || !app.loaded) return;
    if (loading) { outcome = { ok: false, text: 'Still loading; press Cancel load first' }; setStatus('Still loading; press Cancel load first'); return; }
    const cur = sourcesOf.get(app.loaded);
    const keep = (cur ?? []).filter((s) => s.fileName !== name);
    if (!cur || keep.length === cur.length) { fail(`${name} is not one of the open files`); return; }
    if (keep.length === 0) { fail('The last file cannot be removed; open another model instead'); return; }
    const total = keep.reduce((a, s) => a + s.blob.size, 0);
    await runLoad({ kind: 'ifc', ifc: [], ignored: [], name: app.modelName, totalBytes: total }, keep, `Removed ${name}`);
  }

  async function runLoad(plan: Exclude<OpenPlan<File>, { kind: 'error' }>, existing?: IfcSource[], doneNote?: string): Promise<void> {
    if (!app) return;
    const t0 = performance.now();
    let readMs = 0;
    let importTimings: Partial<StageTimings> = {};
    let importInfo: Pick<ModelInfo, 'edgesSkipped' | 'bvh' | 'edgeSegments'> | null = null;
    abort = new AbortController();
    const signal = abort.signal;
    setLoading(true);
    banner(null);
    const warn = plan.totalBytes > LARGE_INPUT_BYTES ? `Large input (${mb(plan.totalBytes)}); this may be slow or run out of memory. ` : '';
    if (warn) banner(warn.trim(), 8000);
    try {
      let loaded: LoadedModel;
      if (plan.kind === 'glb') {
        setStatus(`${warn}Reading ${plan.glb.name}, ${mb(plan.glb.size)}`);
        const buf = await plan.glb.arrayBuffer();
        if (buf.byteLength < 12 || new DataView(buf).getUint32(0, true) !== 0x46546c67) {
          throw new Error(`${plan.glb.name} is not a valid glb file`);
        }
        const sidecar = await readSidecar(plan.glb as File, plan.sidecars as File[]);
        if (signal.aborted) throw new ImportCancelled();
        setStatus('Building model');
        await new Promise((r) => setTimeout(r, 0));
        try {
          loaded = await parseModel(buf, sidecar);
        } catch (e) {
          throw new Error(`${plan.glb.name} could not be read as glb (${e instanceof Error ? e.message : String(e)})`);
        }
        if (loaded.model.elements.length === 0) throw new Error(`${plan.glb.name} contains no meshes`);
      } else {
        if (!IFC_READER_AVAILABLE) throw new IfcReaderUnavailable();
        const inputs: IfcInput[] = [];
        const blobs: Blob[] = [];
        // the files already open come first (their elements keep their GlobalIds in a federation), then the new ones
        const items: Array<{ name: string; size: number; blob: Blob }> = [
          ...(existing ?? []).map((s) => ({ name: s.fileName, size: s.blob.size, blob: s.blob })),
          ...plan.ifc.map((f) => ({ name: f.name, size: f.size, blob: f as Blob })),
        ];
        const fileNames = uniqueFileNames(items.map((f) => f.name));
        for (const [fi, f] of items.entries()) {
          if (signal.aborted) throw new ImportCancelled();
          setStatus(`${warn}Reading ${f.name}, ${mb(f.size)}`);
          let bytes: Uint8Array = new Uint8Array(await f.blob.arrayBuffer());
          let name = fileNames[fi]!;
          let blob: Blob = f.blob; // the user's File: a disk-backed handle that costs no memory
          if (isZip(bytes)) {
            try {
              const z = await unzipIfc(bytes);
              bytes = z.bytes;
              name = uniqueFileNames([...fileNames.slice(0, fi), z.name.split('/').pop() ?? f.name]).pop()!;
              blob = new Blob([z.bytes as BlobPart]); // before the buffer is transferred away
            } catch (e) {
              throw new Error(`${f.name} could not be unzipped (${e instanceof Error ? e.message : String(e)})`);
            }
          } else if (extOf(f.name) === '.ifczip') {
            throw new Error(`${f.name} is not a valid zip archive`);
          }
          blobs.push(blob);
          // transferable copy that is exactly the file (a zip entry may be a view)
          inputs.push({ name, data: bytes.byteOffset === 0 && bytes.byteLength === bytes.buffer.byteLength ? (bytes.buffer as ArrayBuffer) : (bytes.slice().buffer as ArrayBuffer) });
        }
        readMs = performance.now() - t0;
        let res: Awaited<ReturnType<typeof importIfc>>;
        try {
          res = await importIfc(inputs, {
            signal, onProgress: (p) => setStatus(progressText(p, inputs.length)),
            edges: large.edges, props: large.properties,
          });
        } catch (e) {
          if (e instanceof ImportCancelled || e instanceof IfcReaderUnavailable || signal.aborted) throw e;
          // web-ifc's internal message means nothing to a user: one friendly line, the raw text in the console.
          const f = friendlyIfcError(e, inputs.length === 1 ? inputs[0]!.name : undefined);
          if (f instanceof IfcUnreadable) console.info('[open-file] IFC reader detail:', f.detail);
          throw f;
        }
        loaded = res.loaded;
        // keep the source files for Save IFC (design 1.3); names match ElementRecord.file
        const sources: IfcSource[] = res.raws.map((r, i) => makeSource(inputs[i]?.name ?? r.fileName, blobs[i]!, r.schema, r.saveInfo, r.lengthUnit));
        sourcesOf.set(loaded, sources);
        // a source that was open before keeps its hash; the others are streamed after the model is up (the ledger waits for them)
        if (existing) for (const old of existing) { const same = sources.find((x) => x.fileName === old.fileName && x.blob === old.blob); if (same && old.sha256) same.sha256 = old.sha256; }
        factsOf.set(loaded, res.raws.map((r, i) => ({
          fileName: inputs[i]?.name ?? r.fileName, schema: r.schema, elements: r.elements,
          ...(r.lengthUnit !== undefined ? { lengthUnit: r.lengthUnit } : {}), ...(r.mapConversion ? { mapConversion: r.mapConversion } : {}),
        })));
        if (res.report.duplicatesSkipped > 0) duplicatesOf.set(loaded, res.report.duplicatesSkipped);
        importTimings = res.timings;
        importInfo = { edgesSkipped: res.stats.edgesSkipped, bvh: res.stats.bvh, edgeSegments: res.stats.edgeSegments };
        console.info('[ifc-import]', JSON.stringify({
          files: inputs.length, mode: res.mode, extractMs: Math.round(res.extractMs), buildMs: Math.round(res.buildMs),
          elements: loaded.model.elements.length, edges: large.edges, properties: large.properties,
          stages: Object.fromEntries(Object.entries(res.timings).map(([k, v]) => [k, Math.round(v)])), ...res.report,
        }));
        if (res.report.duplicatesSkipped > 0 || res.report.renamed > 0) {
          console.info(`IFC federation: ${res.report.duplicatesSkipped} duplicate elements skipped, ${res.report.renamed} GlobalId clashes renamed`);
        }
      }
      if (signal.aborted) throw new ImportCancelled();
      // a re-federation keeps the model's name: sets, views, class styles and decisions are stored under it
      const name = existing || doneNote ? app.modelName : uniqueName(plan.name);
      const keep = !!(existing || doneNote) && plan.kind === 'ifc';
      if (plan.kind === 'ifc') {
        setStatus(progressText({ phase: 'upload', elements: loaded.model.elements.length }));
        await new Promise((r) => setTimeout(r, 0)); // let the text paint before the geometry is handed to the renderer
        if (signal.aborted) throw new ImportCancelled();
      }
      const tUp = performance.now();
      let snap: StateSnapshot | null = null;
      let lost = 0;
      if (keep) {
        snap = captureAppState(app);
        const delta = viewerDelta(snap.originShift, loaded.model.originShift as Vec3);
        shiftSavedViews(app.modelName, delta);
        carryFlythroughs(app, loaded, name, delta);
      } else hiddenSources.clear();
      const prevNames = (app.loaded ? sourcesOf.get(app.loaded) : undefined)?.map((s) => s.fileName) ?? [];
      app.openLoaded(loaded, name);
      if (snap) lost = restoreAppState(app, snap).lost;
      const aligned = plan.kind === 'ifc' ? alignmentLine(checkAlignment(app)) : '';
      window.dispatchEvent(new Event('xray-model-set'));
      if (plan.kind === 'ifc') {
        // the ledger: hash the files (streamed), then it records model.load / model.add / model.remove
        const srcs = sourcesOf.get(loaded) ?? [];
        const before = new Set(prevNames);
        const mode: 'open' | 'add' | 'remove' = doneNote ? 'remove' : existing ? 'add' : 'open';
        void hashSources(srcs).then(() => {
          window.dispatchEvent(new Event('xray-model-set'));
          window.dispatchEvent(new CustomEvent('xray-ledger-model', { detail: { mode, added: srcs.filter((s) => !before.has(s.fileName)).map((s) => s.fileName), removed: [...before].filter((n) => !srcs.some((s) => s.fileName === n)), loaded } }));
        }, (e) => console.info('[ledger] could not hash the sources:', e instanceof Error ? e.message : String(e)));
      }
      const secs = (performance.now() - t0) / 1000;
      const base = infoFromLoaded(loaded, name);
      const next: ModelInfo = {
        ...base, loadSeconds: secs, options: plan.kind === 'ifc' ? { ...large } : null,
        edgeSegments: importInfo?.edgeSegments ?? base.edgeSegments, edgesSkipped: importInfo?.edgesSkipped ?? false, bvh: importInfo?.bvh ?? 'n/a',
        stages: stageList({ ...importTimings, readMs, uploadMs: performance.now() - tUp, totalMs: performance.now() - t0 }),
      };
      setInfo(next);
      // the geometry reaches the GPU on the first frames; add that to the drawer once they have run
      requestAnimationFrame(() => requestAnimationFrame(() => {
        if (info !== next) return;
        next.stages = stageList({ ...importTimings, readMs, uploadMs: performance.now() - tUp, totalMs: performance.now() - t0 });
        for (const l of infoListeners) l();
      }));
      const ignored = plan.ignored.length > 0 ? `; ignored ${plural(plan.ignored.length, 'unsupported file')}` : '';
      const files = sourcesOf.get(loaded)?.length ?? 1;
      const head = keep
        ? `${doneNote ?? `Added ${plural(plan.ifc.length, 'file')}`}: ${files} files, ${loaded.model.elements.length} elements in ${secs.toFixed(1)} s${lost > 0 ? `; ${plural(lost, 'selected, hidden or pinned element')} left with the removed file` : ''}`
        : `Loaded ${loaded.model.elements.length} elements in ${secs.toFixed(1)} s${ignored}`;
      setStatus(aligned ? `${head}. ${aligned}` : head);
      outcome = { ok: true, text: aligned ? `${head}. ${aligned}` : head };
      banner(null);
    } catch (e) {
      if (e instanceof ImportCancelled || signal.aborted) { outcome = { ok: false, text: 'Load cancelled' }; setStatus('Load cancelled'); }
      else if (e instanceof IfcReaderUnavailable) fail(NO_IFC_READER_MESSAGE);
      else {
        const text = e instanceof Error ? e.message : String(e);
        console.info('[open-file] failed:', e instanceof Error ? e.stack ?? e.message : e); // expected for bad input: not a console warning
        fail(text.replace(/\s+/g, ' ').trim());
      }
    } finally {
      abort = null;
      setLoading(false);
    }
  }

  /** Drawer of the `largeModel` tool: stats and stage timings of the last load. */
  function largePanel(box: HTMLElement): () => void {
    const body = el('div');
    box.append(body);
    const render = (): void => {
      body.textContent = '';
      if (!info) {
        body.append(note('No model loaded yet.'));
        return;
      }
      const n = (x: number): string => Math.round(x).toLocaleString('en-US');
      const table = (rows: Array<[string, string]>): HTMLElement => {
        const t = el('table', 'xt-table');
        for (const [k, v] of rows) {
          const tr = el('tr');
          tr.append(el('td', undefined, undefined, k), el('td', undefined, { style: 'text-align:right' }, v));
          t.append(tr);
        }
        return t;
      };
      body.append(
        section('Model'),
        table([
          ['Name', info.modelName],
          ['Elements', n(info.elements)],
          ['Triangles', n(info.triangles)],
          ['Vertices', n(info.vertices)],
          ['Edge segments', info.edgesSkipped ? 'skipped' : n(info.edgeSegments)],
          ['Buffers', formatBytesMb(info.bufferBytes)],
          ['BVH', info.bvh === 'worker' ? 'built in the worker' : info.bvh === 'lazy' ? 'built on first use' : 'built on first use'],
          ['Load time', info.loadSeconds === null ? 'n/a' : `${info.loadSeconds.toFixed(2)} s`],
          ...(info.options ? [['edges', info.options.edges], ['properties', info.options.properties]] as Array<[string, string]> : []),
        ]),
      );
      if (info.stages.length > 0) {
        body.append(section('Stages of the last load'), table(info.stages.map(([k, ms]) => [k, ms >= 1000 ? `${(ms / 1000).toFixed(2)} s` : `${Math.round(ms)} ms`] as [string, string])));
      } else {
        body.append(note('No stage timings: this model was not opened from a file in this session.'));
      }
      body.append(note(`edges: auto skips the edge lines above ${AUTO_EDGES_MAX_ELEMENTS.toLocaleString('en-US')} elements. Options apply to the next IFC file you open.`));
    };
    infoListeners.add(render);
    render();
    return () => { infoListeners.delete(render); };
  }

  return {
    name: 'fileLoader',
    onModel(a) {
      // a model that did not come from a file load (picker, built-in): numbers without timings
      if (a.loaded && (!info || info.modelName !== a.modelName)) setInfo(infoFromLoaded(a.loaded, a.modelName));
    },
    install(a) {
      app = a;
      const gui = a.panel;
      if (!gui) return;
      input = document.createElement('input');
      input.type = 'file';
      input.id = 'xray-open-file-input';
      input.multiple = true;
      input.accept = '.ifc,.ifczip,.glb,.json';
      input.style.display = 'none';
      input.addEventListener('change', () => {
        const files = input ? Array.from(input.files ?? []) : [];
        if (input) input.value = ''; // the same file can be opened again
        if (files.length > 0) void openFiles(files);
      });
      document.body.appendChild(input);
      addInput = document.createElement('input');
      addInput.type = 'file';
      addInput.id = 'xray-add-file-input';
      addInput.multiple = true;
      addInput.accept = '.ifc,.ifczip,.json';
      addInput.style.display = 'none';
      addInput.addEventListener('change', () => {
        const files = addInput ? Array.from(addInput.files ?? []) : [];
        if (addInput) addInput.value = '';
        if (files.length > 0) void openFiles(files, 'add');
      });
      document.body.appendChild(addInput);

      const folder = gui.addFolder('Open model');
      ui.open = () => {
        prewarmIfcReader(); // wasm start-up overlaps with the file dialog
        input?.click();
      };
      ui.cancel = () => abort?.abort();
      ui.add = () => {
        prewarmIfcReader();
        addInput?.click();
      };
      folder.add(ui, 'open').name('Open IFC or glb file');
      folder.add(ui, 'add').name('Add IFC model...');
      const cancel = folder.add(ui, 'cancel').name('Cancel load');
      cancel.disable(true);
      cancelCtl = cancel;
      const status = folder.add(ui, 'status').name('Load status');
      status.disable();
      statusCtl = status as unknown as typeof statusCtl;
      folder.add(large, 'edges', ['auto', 'all', 'none']).name('edges');
      folder.add(large, 'properties', ['common', 'none']).name('properties');
      const stats = folder.add(ui, 'stats').name('Model stats');
      stats.disable();
      statsCtl = stats as unknown as typeof statsCtl;
      // the folder goes first in the panel, above the model picker
      const children = (gui as unknown as { $children: HTMLElement }).$children;
      children.insertBefore(folder.domElement, children.firstChild);

      registerTool({
        id: 'largeModel', label: 'Large model', title: 'Size, buffers and per-stage timings of the model opened last',
        icon: LARGE_ICON, order: 95, drawerWidth: 340, panel: (box) => largePanel(box),
      });

      const checked = async (run: () => Promise<void>): Promise<LoadOutcome> => {
        outcome = null;
        await run();
        return outcome ?? { ok: true, text: 'Done' };
      };
      fileLoaderApi = {
        open: (files) => checked(() => openFiles(files)),
        add: (files) => openFiles(files, 'add'),
        addChecked: (files) => checked(() => openFiles(files, 'add')),
        removeChecked: (name) => checked(() => removeSource(name)),
        pickAdd: () => ui.add(),
        remove: (name) => removeSource(name),
        busy: () => loading,
      };
      installDropZone({
        text: 'Drop IFC or glb files to open',
        onFiles: (files, e) => {
          const models = files.filter((f) => !TREE_FILE.test(f.name));
          const ifcOnly = models.length > 0 && models.every((f) => /\.(ifc|ifczip)$/i.test(f.name));
          const open = a.loaded ? sourcesOf.get(a.loaded) : undefined;
          if (!ifcOnly || !open || open.length === 0) void openFiles(files);
          else if (e?.shiftKey) void openFiles(files, 'add');
          else askAdd(files);
        },
        onDragStart: prewarmIfcReader,
      });
    },
  };
})();
