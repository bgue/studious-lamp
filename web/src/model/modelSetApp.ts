// The viewer side of the Models list: the sources of the open model, the per-source hide layer, and capture / restore of the user's
// state around a re-federation (Add model, Remove). The arithmetic is in modelSet.ts and tested there; this file reads and writes the app.

import type { ViewerApp } from '../app';
import type { LoadedModel } from './loader';
import { sourcesOf } from '../ifcsave/source';
import { loadViews, saveViews } from '../views/model';
import { flyStorageKey, parseFlyDoc, serializeFlyDoc } from '../anim/flythrough';
import { identityKey, loadedIdentity } from '../markup/scope';
import { modelIdentity } from '../markup/model';
import { addVec, alignmentCheck, alignmentLine, resolveState, shiftPose, shiftViewFrame, snapshotState, sourceStats, viewerDelta } from './modelSet';
import type { Alignment, SourceFacts, SourceStat, StateSnapshot, Vec3 } from './modelSet';

/** What the reader said about each file (length unit, map conversion), kept next to the sources of a loaded model. */
export const factsOf = new WeakMap<LoadedModel, SourceFacts[]>();
/** The alignment findings of the last federation. */
export const alignmentOf = new WeakMap<LoadedModel, Alignment[]>();

/** Source files hidden in the Models list. Cleared by a model that is not a re-federation of the open one. */
export const hiddenSources = new Set<string>();

/** File names of the open model in source order: its IFC sources, else the distinct `file` values of its elements. */
export function fileOrder(app: Pick<ViewerApp, 'loaded'>): string[] {
  const l = app.loaded;
  if (!l) return [];
  const src = sourcesOf.get(l);
  if (src && src.length > 0) return src.map((s) => s.fileName);
  const seen: string[] = [];
  const set = new Set<string>();
  for (const e of l.model.elements) if (e.file && !set.has(e.file)) { set.add(e.file); seen.push(e.file); }
  return seen;
}

/** Names of the IFC files of the open model (empty when it is not made of IFC files). Safe on a test double. */
export function sourceFileNames(app: { loaded?: object | null }): string[] {
  const l = app.loaded;
  return l && typeof l === 'object' ? (sourcesOf.get(l as LoadedModel) ?? []).map((s) => s.fileName) : [];
}

export function statsOf(app: Pick<ViewerApp, 'loaded'>): SourceStat[] {
  const l = app.loaded;
  if (!l) return [];
  const src = sourcesOf.get(l);
  const facts = factsOf.get(l);
  const list: SourceFacts[] = src
    ? src.map((s) => ({ ...(facts?.find((f) => f.fileName === s.fileName) ?? {}), fileName: s.fileName, schema: s.schema, elements: 0 }))
    : fileOrder(app).map((n) => ({ fileName: n, schema: '', elements: 0 }));
  return sourceStats(l.model.elements, list);
}

export const alignmentNote = (app: Pick<ViewerApp, 'loaded'>): string => (app.loaded ? alignmentLine(alignmentOf.get(app.loaded) ?? []) : '');

export function checkAlignment(app: Pick<ViewerApp, 'loaded'>): Alignment[] {
  const found = alignmentCheck(statsOf(app));
  if (app.loaded) alignmentOf.set(app.loaded, found);
  return found;
}

/** Recompute the hide layer from `hiddenSources` (element ids of the files named there). */
export function applyLayerHides(app: ViewerApp): void {
  const ov = app.controller.settings.overrides;
  const set = new Set<number>();
  if (hiddenSources.size > 0) for (const e of app.controller.model.elements) if (e.file && hiddenSources.has(e.file)) set.add(e.id);
  ov.layerHides = set;
  app.controller.refreshOverrides();
  app.runSightlinesNow();
}

// ---------------------------------------------------------------- re-federation

export function captureAppState(app: ViewerApp): StateSnapshot {
  const r = app.renderer;
  const ov = app.controller.settings.overrides;
  const classify = (window as unknown as { __xrayClassify?: { colourBy(): string } }).__xrayClassify;
  const sec = (window as unknown as { __xraySection?: { config: { box: { min: Vec3 | null; max: Vec3 | null } } } }).__xraySection?.config.box;
  const snap = snapshotState(app.controller.model, { selection: app.controller.selection, hides: ov.userHides, pins: ov.userPins }, {
    hiddenSources, originShift: app.controller.model.originShift as Vec3, colourBy: classify?.colourBy() ?? 'Off',
    camera: {
      position: [r.camera.position.x, r.camera.position.y, r.camera.position.z], target: [r.controls.target.x, r.controls.target.y, r.controls.target.z],
      up: [r.camera.up.x, r.camera.up.y, r.camera.up.z], fov: r.camera.fov,
    },
  });
  if (sec?.min && sec.max) snap.section = { min: [...sec.min] as Vec3, max: [...sec.max] as Vec3 };
  return snap;
}

/**
 * Fly-throughs are stored under the model's identity key, which a re-federation changes (new element set). Copy the stored document of the
 * open model to the key the new model will have, the keyframes moved by `delta` like saved views. Call before the new model installs.
 */
export function carryFlythroughs(app: ViewerApp, loaded: LoadedModel, name: string, delta: Vec3): void {
  try {
    const s = window.localStorage;
    const old = loadedIdentity(app as never);
    if (!old) return;
    const els = loaded.model.elements;
    const next = modelIdentity(name, els.length, els.map((e) => e.globalId).filter((g): g is string => !!g));
    const from = flyStorageKey(identityKey(old)), to = flyStorageKey(identityKey(next));
    if (from === to) return;
    const doc = parseFlyDoc(s.getItem(from));
    if (!doc || doc.flythroughs.length === 0) return;
    for (const f of doc.flythroughs) for (const k of f.keyframes) k.view = shiftViewFrame(k.view, delta);
    s.setItem(to, serializeFlyDoc(doc));
  } catch { /* storage unavailable or full: the fly-throughs were not kept either */ }
}

/** Views are stored in the viewer frame, which a new origin shift moves: rewrite the stored views of `modelName` before the model installs. */
export function shiftSavedViews(modelName: string, delta: Vec3): void {
  if (delta[0] === 0 && delta[1] === 0 && delta[2] === 0) return;
  try {
    const s = window.localStorage;
    const stored = loadViews(s, modelName);
    if (stored.views.length > 0) saveViews(s, modelName, stored.views.map((v) => shiftViewFrame(v, delta)));
  } catch { /* storage unavailable: the views were not stored either */ }
}

/**
 * Put back what a re-federation replaced: selection, hides and pins by GlobalId, the hidden source files, the camera (moved by the change of
 * the origin shift), the colour-by choice. Returns how many selected, hidden or pinned elements are gone (they belonged to a removed file).
 */
export function restoreAppState(app: ViewerApp, snap: StateSnapshot): { lost: number } {
  const res = resolveState(snap, app.controller.model);
  const ov = app.controller.settings.overrides;
  ov.userHides.clear();
  ov.userPins.clear();
  for (const id of res.hides) ov.userHides.add(id);
  for (const id of res.pins) ov.userPins.add(id);
  hiddenSources.clear();
  const names = new Set(fileOrder(app));
  for (const n of snap.hiddenSources) if (names.has(n)) hiddenSources.add(n);
  applyLayerHides(app); // refreshes the overrides and the sightlines
  app.selectIds(res.selection);
  const c = snap.camera;
  if (c) {
    const p = shiftPose(c, viewerDelta(snap.originShift, app.controller.model.originShift as Vec3));
    const r = app.renderer;
    r.camera.position.set(...p.position);
    r.camera.up.set(...p.up);
    r.controls.target.set(...p.target);
    r.camera.fov = p.fov;
    r.camera.updateProjectionMatrix();
    r.controls.update();
    r.markDirty();
  }
  if (snap.section) {
    const api = (window as unknown as { __xraySection?: { config: { box: { min: Vec3 | null; max: Vec3 | null } }; set(p: unknown): string[] } }).__xraySection;
    if (api) {
      const d = viewerDelta(snap.originShift, app.controller.model.originShift as Vec3);
      api.config.box.min = addVec(snap.section.min, d);
      api.config.box.max = addVec(snap.section.max, d);
      api.set({});
    }
  }
  const classify = (window as unknown as { __xrayClassify?: { colourBy(m?: string): string } }).__xrayClassify;
  if (classify && snap.colourBy !== 'Off') classify.colourBy(snap.colourBy);
  return { lost: res.lost };
}
