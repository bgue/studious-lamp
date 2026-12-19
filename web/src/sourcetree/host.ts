// The source trees of the model on screen: read the files, link them once the model and its full property index are ready, give the query
// table its `source.*` columns, and tell the panel. State is per page and never serialised: not in params, share links, saved views, presets,
// packed pages, field pages or the ledger. A new model clears it (a tree is dropped again after a reload); adding or removing an IFC file
// of the same model keeps it and links again.

import { fullPropsOf, onFullProps, whenFullPropsDone } from '../fullprops/host';
import { clearExtColumns, fullPropsIndexOf } from '../query/table';
import { readStored } from '../settings/stored';
import type { SceneModel } from '../types';
import { readTreeFile } from './client';
import { attachSourceColumns, SOURCE_NS } from './columns';
import { envOfModel } from './env';
import { describeRoot, linkTree } from './link';
import { SourceIndex } from './store';
import type { LinkedTree } from './store';
import type { SourceTree } from './types';

export type SourceStatus = 'none' | 'waiting' | 'ready';

export interface SourceState {
  status: SourceStatus;
  /** One plain line for each linked part of each tree, with the technical detail alongside. */
  lines: string[];
  /** Notes and problems: a file that could not be read, a part that linked nothing. */
  problems: string[];
  /** How many files were read (a second file for the same root replaces the first). */
  trees: number;
  index: SourceIndex | null;
  /** "Reading all properties… 40 %" while the link waits for them. */
  waiting: string;
}

const EMPTY: SourceState = { status: 'none', lines: [], problems: [], trees: 0, index: null, waiting: '' };

let held: SourceTree[] = [];
let heldWarnings: string[] = [];
let readErrors: string[] = [];
let modelOf: SceneModel | null = null;
let nameOf = '';
let state: SourceState = EMPTY;
let epoch = 0;
const indexes = new WeakMap<SceneModel, SourceIndex>();
const listeners = new Set<() => void>();

/** The state of the source trees (never null). */
export const sourceState = (): SourceState => state;

/** The linked index of a model, or null when it has no tree. */
export const sourceIndexOf = (model: SceneModel | null | undefined): SourceIndex | null => (model ? indexes.get(model) ?? null : null);

/** Runs `cb` when the trees, their link or their status change. Returns the unsubscribe function. */
export function onSourceTree(cb: () => void): () => void {
  listeners.add(cb);
  return () => { listeners.delete(cb); };
}

function emit(): void {
  for (const cb of [...listeners]) {
    try { cb(); } catch { /* a listener must not stop the others */ }
  }
}

const rootKey = (t: SourceTree): string[] => t.roots.map((r) => t.name[r]!.toLowerCase());

/** The setting `model.sourceTree.linkField`. */
export const linkFieldSetting = (): string => {
  const v = readStored('model.sourceTree.linkField');
  return typeof v === 'string' ? v.trim() : '';
};

/** Keep a tree: one for the same root file replaces the first, trees of other files add. */
export function holdTree(tree: SourceTree): void {
  const roots = new Set(rootKey(tree));
  held = [...held.filter((t) => !rootKey(t).some((r) => roots.has(r))), tree];
}

/** Forget every tree (a new model, or the person asked). */
export function clearTrees(model?: SceneModel | null): void {
  epoch++;
  held = [];
  heldWarnings = [];
  readErrors = [];
  if (model) {
    clearExtColumns(model, SOURCE_NS);
    indexes.delete(model);
  }
  if (modelOf && modelOf !== model) {
    clearExtColumns(modelOf, SOURCE_NS);
    indexes.delete(modelOf);
  }
  state = EMPTY;
  emit();
}

/** Read the dropped files. A bad file is a plain sentence in `problems` and nothing else changes. Returns the summary line for the status bar. */
export async function addTreeFiles(files: ReadonlyArray<Blob & { name: string }>): Promise<{ ok: boolean; text: string }> {
  const out: string[] = [];
  let okCount = 0;
  for (const f of files) {
    const r = await readTreeFile(f, f.name);
    if (!r.ok) {
      readErrors = [...readErrors.filter((e) => !e.startsWith(f.name)), r.error];
      out.push(r.error);
      continue;
    }
    readErrors = readErrors.filter((e) => !e.startsWith(f.name));
    holdTree(r.tree);
    heldWarnings = [...heldWarnings.filter((w) => !w.startsWith(`${f.name}:`)), ...r.warnings.map((w) => `${f.name}: ${w}`)];
    okCount++;
    out.push(`Read the source tree ${f.name}: ${r.tree.count.toLocaleString('en-US')} nodes`);
  }
  if (!modelOf) {
    state = { ...EMPTY, trees: held.length, problems: [...readErrors, ...heldWarnings] };
    emit();
  }
  return { ok: okCount > 0 && readErrors.length === 0, text: out.join('; ') };
}

/** A model is on screen (a new one, or the same one with files added or removed): link the held trees. */
export function setSourceModel(model: SceneModel, name: string): void {
  if (modelOf !== model) {
    // a different model name is a different model: its trees do not belong to this one
    if (nameOf !== name && modelOf) {
      clearExtColumns(modelOf, SOURCE_NS);
      indexes.delete(modelOf);
      held = [];
      heldWarnings = [];
      readErrors = [];
    }
    if (modelOf) {
      clearExtColumns(modelOf, SOURCE_NS);
      indexes.delete(modelOf);
    }
  }
  modelOf = model;
  nameOf = name;
  void relink(model);
}

/** Link the held trees to the model. Waits for the full property index when it is being built. */
export async function relink(model: SceneModel): Promise<void> {
  const mine = ++epoch;
  if (held.length === 0) {
    clearExtColumns(model, SOURCE_NS);
    indexes.delete(model);
    state = { ...EMPTY, problems: [...readErrors] };
    emit();
    return;
  }
  const waiting = fullPropsOf(model).status === 'building';
  if (waiting) {
    state = { ...EMPTY, status: 'waiting', trees: held.length, waiting: 'Waiting for the model properties before linking the source tree.', problems: [...readErrors, ...heldWarnings] };
    emit();
    try { await whenFullPropsDone(model); } catch { return; }
    if (mine !== epoch || modelOf !== model) return;
  }
  const t0 = performance.now();
  const full = fullPropsIndexOf(model);
  linkedWithFull = full !== null;
  const env = envOfModel(model, full);
  const field = linkFieldSetting();
  const linked: LinkedTree[] = held.map((tree) => ({ tree, link: linkTree(tree, env, field ? { linkField: field } : {}) }));
  const index = new SourceIndex(linked, model.elements.length);
  indexes.set(model, index);
  attachSourceColumns(model, index);
  const lines: string[] = [];
  const problems: string[] = [...readErrors, ...heldWarnings];
  for (const lt of linked) {
    for (const r of lt.link.roots) {
      lines.push(describeRoot(r));
      if (r.keyed > 0 && r.found === 0 && r.tried.length > 0) problems.push(`${r.rootName}: other fields matched ${r.tried.slice(0, 3).map((x) => `${x.field} ${x.matches}`).join(', ')}; the setting model.sourceTree.linkField can name one.`);
    }
    if (lt.link.onlyInIfc.length > 0) lines.push(`${lt.tree.file}: ${lt.link.onlyInIfc.length.toLocaleString('en-US')} elements of the IFC are in no node (under "Only in the IFC"); ${lt.link.notInIfc.length.toLocaleString('en-US')} nodes reached no element.`);
  }
  state = { status: 'ready', lines, problems, trees: held.length, index, waiting: '' };
  console.info(`[source-tree] linked ${linked.length} tree(s) in ${Math.round(performance.now() - t0)} ms`);
  emit();
}

// The index changes when the full property index becomes ready: the link is made again with it.
let wired = false;
let linkedWithFull = false;
export function wireSourceTree(): void {
  if (wired) return;
  wired = true;
  onFullProps((model) => {
    if (model !== modelOf || held.length === 0) return;
    const s = fullPropsOf(model).status;
    if (s === 'building') return;
    // linked before the index was there (it started after the link): link again so the property fields count
    if (state.status === 'ready' && fullPropsIndexOf(model) !== null && !linkedWithFull) void relink(model);
  });
}
