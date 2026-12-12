// Gathers what "Export to Blender" needs and runs the generator. Works with a headless model (the `xray` CLI: the model records only, a 3/4 camera,
// the built-in presets) and with the live viewer (the camera, the selection and its classification, hidden and tinted elements, the saved presets).
// The operator `view.exportBlender` and the dialog both call buildBlenderExport.

import type { ViewerApp } from '../app';
import { VIEWER_VERSION, collectParams } from '../ui/params';
import type { ParamsApp } from '../ui/params';
import { BUILTIN_PRESETS } from '../presets/builtin';
import { findPreset } from '../presets/model';
import type { Preset } from '../presets/model';
import { densityForMaterial } from '../imaging/maths';
import type { SceneModel } from '../types';
import { DEFAULT_EXPORT_OPTIONS, generateBlenderScript, threeQuarterCamera } from './blenderScript';
import type { BlenderLookInput } from './blenderLook';
import type { BlenderExportOptions, BlenderSceneInput, BlenderScriptResult, Box6, ClassInfo, ResolvedGroup, Rgb, Vec3 } from './blenderScript';
import { LOOK_LABEL, lookOf, resolveStyle } from './blenderStyle';
import { captureLook, modelLook, quantColor } from './blenderLook';
import type { StyleDoc } from './blenderStyle';
import { collectionNames, effectiveGroups, factsUsed, matchGroups, readGroups } from './blenderGroups';
import type { BlenderGroup, GroupResult, MatchContext } from './blenderGroups';
import { savedGroups } from './blenderGroupsStore';
import { bundleNames, ifcHeaderName } from './blenderBundle';
import type { IfcContent } from './blenderBundle';
import { applySeeThroughToLook, collectFacts, seeThroughMask, issueAnchoredIds, liveMatchContext } from './blenderFacts';

export const CURRENT_VIEW = 'current';

export interface BlenderRequest extends Partial<BlenderExportOptions> {
  /** Preset id or name, or `current`. */
  preset?: string;
  /** Settings groups: a list of groups or their text form (blenderGroups.ts). Absent: the saved list of the project. An empty list: none. */
  groups?: unknown;
  /** Save the IFC with the script (one .zip in the viewer, two files on the command line). The script header names it. */
  ifc?: boolean;
  /** Which IFC: the file as opened, Save IFC with the viewer's data, or the cleaned copy. */
  ifcContent?: IfcContent;
}

export interface BlenderExport extends BlenderScriptResult {
  /** How each group fared (matched, taken, warnings); the dialog shows it. */
  groupResults: GroupResult[];
  name: string;
  id: string;
  fileName: string;
  presetId: string;
  /** The base name of the script and of the IFC that goes with it. */
  stem: string;
  /** The names of the IFC files of the bundle (empty when the request did not ask for the IFC). */
  ifcNames: string[];
  zipName: string;
}

function unionBox(boxes: Iterable<Box6>): Box6 | null {
  let out: Box6 | null = null;
  for (const b of boxes) {
    if (!out) out = [...b] as Box6;
    else for (let a = 0; a < 3; a++) {
      if (b[a]! < out[a]!) out[a] = b[a]!;
      if (b[a + 3]! > out[a + 3]!) out[a + 3] = b[a + 3]!;
    }
  }
  return out;
}

/** Per-class colour, density and count of a model. */
export function classInfos(scene: Pick<SceneModel, 'elements'>): ClassInfo[] {
  const acc = new Map<string, { n: number; r: number; g: number; b: number; d: number }>();
  for (const e of scene.elements) {
    const a = acc.get(e.ifcClass) ?? { n: 0, r: 0, g: 0, b: 0, d: 0 };
    a.n++;
    a.r += e.color[0];
    a.g += e.color[1];
    a.b += e.color[2];
    a.d += densityForMaterial(e.material);
    acc.set(e.ifcClass, a);
  }
  return [...acc.entries()].map(([ifcClass, a]) => ({ ifcClass, count: a.n, color: [a.r / a.n, a.g / a.n, a.b / a.n] as Rgb, density: a.d / a.n }));
}

export function slug(s: string): string {
  return s.toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40) || 'style';
}

/** The presets that can be exported: in the viewer the preset list (built-in and saved), else the built-ins. */
export function presetsOf(app: ViewerApp | null | undefined): Preset[] {
  const api = app?.services?.get('presets');
  if (api) {
    const out: Preset[] = [];
    for (const s of api.list()) {
      const p = api.get(s.id);
      if (p) out.push(p);
    }
    if (out.length) return out;
  }
  return BUILTIN_PRESETS;
}

interface Live {
  app: ViewerApp;
  doc: Record<string, unknown>;
}

function liveOf(app: ViewerApp | null | undefined): Live | null {
  if (!app || !app.controller || !app.loaded) return null;
  try {
    return { app, doc: collectParams(app as unknown as ParamsApp) as unknown as Record<string, unknown> };
  } catch {
    return null;
  }
}

function liveScene(live: Live, scene: SceneModel, base: BlenderSceneInput): void {
  const { app } = live;
  const c = app.controller;
  const els = scene.elements;
  const gid = (id: number): string | undefined => els[id]?.globalId;
  const focus = [...c.classification.focus].map(gid).filter((x): x is string => !!x);
  const ctx = [...c.classification.host, ...c.classification.near].map(gid).filter((x): x is string => !!x);
  base.roleIds = { focus, context: ctx };
  base.hiddenIds = [...c.settings.overrides.userHides].map(gid).filter((x): x is string => !!x);
  for (const id of c.classification.focus) {
    const b = els[id]?.bounds;
    if (b) base.focusBox = unionBox([base.focusBox ?? (b as Box6), b as Box6]);
  }
  const cam = app.renderer.camera;
  const target = app.renderer.controls?.target;
  if (cam && target) {
    base.camera = { position: [cam.position.x, cam.position.y, cam.position.z], target: [target.x, target.y, target.z], fovY: cam.fov, aspect: cam.aspect || 1.6 };
  }
  const planes = app.services?.get('section')?.planes();
  base.planes = planes && planes.length ? planes : null;
  // tints: the colour the renderer draws now differs from the model colour (colour by discipline, class styles are not tints)
  const col = app.renderer.state?.color;
  if (col && col.length === els.length * 3) {
    for (let i = 0; i < els.length; i++) {
      const e = els[i]!;
      const st = c.styleOf(i)?.color;
      const exp = st ?? e.color;
      const r = col[i * 3]!;
      const g = col[i * 3 + 1]!;
      const b = col[i * 3 + 2]!;
      if (Math.abs(r - exp[0]!) + Math.abs(g - exp[1]!) + Math.abs(b - exp[2]!) > 0.04) base.tints[e.globalId] = [r, g, b];
    }
  }
}

/**
 * Every element's colour and opacity. In the viewer: what the renderer holds now (a preset that is not the current view keeps the colours and the roles but not
 * the opacities, which belong to the live settings). Headless: the model colours, the class styles, and no opacity (Blender works it out).
 */
function buildLook(scene: SceneModel, live: Live | null, otherPreset: boolean, o: BlenderExportOptions, style: StyleDoc, classes: ClassInfo[]): BlenderLookInput {
  const focusSet = new Set(style.focusClasses);
  const hasFocus = style.xray && scene.elements.some((e) => focusSet.has(e.ifcClass));
  const look = live ? captureLook(live.app, scene) : modelLook(scene, focusSet, hasFocus);
  const byClass = new Map(classes.map((c) => [c.ifcClass, c]));
  const clsOf = new Map(scene.elements.map((e) => [e.globalId, e.ifcClass]));
  for (const e of look.elements) {
    const cls = clsOf.get(e.gid) ?? '';
    const cs = style.classStyles[cls];
    if (!live && cs?.hidden) e.role = 'h';
    if (!live && cs?.color) e.color = quantColor(cs.color);
    if (!o.tints) {
      const c = cs?.color ?? byClass.get(cls)?.color;
      if (c) e.color = quantColor(c);
    }
    if (live && otherPreset) {
      e.alpha = 1;
      if (e.role === 'g') e.role = 'n';
    }
  }
  if (live && otherPreset) look.opacity = false;
  // See-through: the viewer's own look carries it; a preset or a run with no viewer gets it computed from the mode's settings
  if (style.seeThrough.enabled && (!live || otherPreset)) {
    applySeeThroughToLook(look, scene, style.seeThrough);
    look.opacity = true;
  }
  return look;
}

/** The groups of a request: its own, else the saved list; with the See-through group in front while that mode is on. Throws a plain message for a bad list. */
export function groupsOf(request: BlenderRequest, seeThroughOn: boolean): BlenderGroup[] {
  let list: BlenderGroup[];
  if (request.groups === undefined || request.groups === null) list = savedGroups();
  else {
    const r = readGroups(request.groups);
    if (r.problems.length) throw new Error(`groups: ${r.problems.slice(0, 3).join(' ')}`);
    list = r.groups;
  }
  return effectiveGroups(list, seeThroughOn);
}

export interface BuildInput {
  scene: SceneModel;
  app?: ViewerApp | null;
  request: BlenderRequest;
  /** Replaces the header date (tests). */
  now?: Date;
  /** Names the model in the header. */
  modelName?: string;
  /** How many IFC files the model was made from (names the IFC files of a bundle); 1 when absent. */
  ifcCount?: number;
}

export function buildBlenderExport(inp: BuildInput): BlenderExport {
  const { scene, request } = inp;
  const options: BlenderExportOptions = { ...DEFAULT_EXPORT_OPTIONS };
  for (const k of Object.keys(DEFAULT_EXPORT_OPTIONS) as Array<keyof BlenderExportOptions>) if (request[k] !== undefined) (options as unknown as Record<string, unknown>)[k] = request[k];
  const live = liveOf(inp.app);
  const want = (request.preset ?? CURRENT_VIEW).trim() || CURRENT_VIEW;
  let preset: Preset | null = null;
  if (want.toLowerCase() !== CURRENT_VIEW) {
    const list = presetsOf(inp.app);
    preset = findPreset(list, want) ?? null;
    if (!preset) throw new Error(`no preset "${want}"; the ids are ${list.map((p) => p.id).join(', ')}, or "current"`);
  }
  const cin = (typeof window !== 'undefined' ? (window as unknown as { __cinematic?: { post?: { settings?: object }; dressing?: { settings?: object } } }).__cinematic : undefined) ?? undefined;
  const clearance = typeof window !== 'undefined' ? (window as unknown as { __xrayClearance?: { enabled?: boolean } }).__xrayClearance : undefined;
  // A saved preset with base "current" is layered over the live settings, a `defaults` one over the factory look; "current view" is the live settings.
  const style: StyleDoc = resolveStyle({
    preset,
    current: live ? live.doc : null,
    post: live ? (cin?.post?.settings as Record<string, never> | undefined) : null,
    dressing: live ? (cin?.dressing?.settings as Record<string, never> | undefined) : null,
    clearanceEnabled: live && typeof clearance?.enabled === 'boolean' ? clearance.enabled : null,
  });
  const bounds = unionBox(scene.elements.map((e) => e.bounds as Box6));
  const focusSet = new Set(style.focusClasses);
  const base: BlenderSceneInput = {
    modelName: inp.modelName ?? '',
    originShift: scene.originShift,
    bounds,
    classes: classInfos(scene),
    focusBox: unionBox(scene.elements.filter((e) => focusSet.has(e.ifcClass)).map((e) => e.bounds as Box6)),
    camera: null,
    planes: null,
    roleIds: null,
    hiddenIds: [],
    tints: {},
    look: null,
  };
  if (live) liveScene(live, scene, base);
  if (options.elements === 'ids') base.look = buildLook(scene, live, preset !== null, options, style, base.classes);
  if (!base.camera && bounds) base.camera = threeQuarterCamera(bounds);
  // settings groups: matched here (the script carries the GlobalIds of each), first match wins
  const groups = groupsOf(request, style.seeThrough.enabled);
  let groupResults: GroupResult[] = [];
  if (groups.length) {
    const lookForFacts = base.look ?? (live ? captureLook(live.app, scene) : modelLook(scene, focusSet, style.xray && scene.elements.some((e) => focusSet.has(e.ifcClass))));
    if (!base.look && style.seeThrough.enabled && (!live || preset !== null)) applySeeThroughToLook(lookForFacts, scene, style.seeThrough);
    const stApi = typeof window !== 'undefined' ? window.__xraySeeThrough : undefined;
    let seeIds: number[] | null = null;
    if (style.seeThrough.enabled) {
      if (live && preset === null && stApi) seeIds = [...stApi.ghostedIds()];
      else seeIds = Array.from(seeThroughMask(scene, style.seeThrough).entries()).filter(([, v]) => v).map(([i]) => i);
    }
    const facts = collectFacts({
      scene, look: lookForFacts, contextIds: base.roleIds?.context ?? null, focusIds: base.roleIds?.focus ?? null, hiddenIds: base.hiddenIds, tintedIds: Object.keys(base.tints),
      seeThroughIds: seeIds, issueIds: live ? issueAnchoredIds(live.app) : new Set(), needs: factsUsed(groups), focusClasses: focusSet, ctxClasses: new Set(style.ctxClasses),
    });
    const ctx: MatchContext = live ? liveMatchContext(live.app) : { sets: null, selection: null };
    groupResults = matchGroups(groups, facts, ctx);
    const cols = collectionNames(groups);
    base.groups = groupResults.map((r, i): ResolvedGroup => ({ name: r.group.name, match: r.label, enabled: r.group.enabled && !r.error, collection: cols[i]!, settings: r.group.settings, ids: [...r.ids].sort(), matched: r.matched }));
  }
  // A preset that is not the one in force: its cuts and view modes are not live, so the live planes would be wrong.
  if (preset) base.planes = null;
  const name = preset ? preset.name : 'Current view';
  const id = preset ? preset.id : CURRENT_VIEW;
  const date = (inp.now ?? new Date()).toISOString().slice(0, 10);
  const stem = `xray-${slug(id)}-${lookOf(style)}-blender`;
  const names = bundleNames(stem, request.ifc ? Math.max(1, inp.ifcCount ?? 1) : 0);
  const ifcFile = ifcHeaderName(names.ifc);
  const res = generateBlenderScript({ name, id, style, scene: base, options, viewerVersion: VIEWER_VERSION, date, ...(ifcFile ? { ifcFile } : {}) });
  return { ...res, groupResults, name, id, presetId: id, fileName: names.script, stem, ifcNames: names.ifc, zipName: names.zip };
}

export { LOOK_LABEL, lookOf };
export type { Vec3 };
