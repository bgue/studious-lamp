// Implementation of `issues.overhead`: the overhead view of the issues as a standalone SVG or a one-file HTML with a table. In the viewer
// it takes the live filter, colouring and section box through the `field` service; on the command line it reads the model's element
// bounds and the issues of `--issues` (every issue, coloured by type: there is no filter state headless). The page and its contents are
// described in overheadModel.ts and overheadSvg.ts.

import { headlessProjectData } from '../bcf/projectFile';
import type { FieldTopic } from './fieldTypes';
import { BUILTIN_TEMPLATES, isPrivateProp } from './fieldModel';
import type { OpContext, OpImpl, OpOutcome, OpValue } from '../ops/types';
import { buildOverhead, plainIssueSet } from './overheadModel';
import type { OverheadData, OverheadSource } from './overheadModel';
import { prepareFootprints } from './overheadFootprints';
import type { PreparedPlan, Rect } from './overheadFootprints';
import { parseCaptionSpec } from './issueCaption';
import { SubsetError, fileNameOf, groupTopics, parseJobs, subsetTopics, uniqueName } from './issueSubset';
import type { Job } from './issueSubset';
import { buildIndexHtml } from './overheadIndex';
import { DISPATCH_RADIUS_DEFAULT, dispatchTitle, planDispatch, withinText } from './overheadDispatch';
import { WALK_SPEED_DEFAULT, clockText, proformaTable } from './overheadRoute';
import type { WalkSettings } from './overheadWalk';
import type { DispatchPlan, DispatchSheet } from './overheadDispatch';
import { levelNameOf } from './issueSubset';
import type { IndexRow } from './overheadIndex';
import { parseBbox, parseRegion, rectText, regionText } from './overheadRegion';
import { gridArea } from './overheadGrid';
import type { GridArea } from './overheadGrid';
import type { RegionSpec } from './overheadRegion';
import { lookOfMode, parseLook, resolveLook } from './overheadLook';
import type { Look } from './overheadLook';
import { buildOverheadHtml, buildOverheadSvg } from './overheadSvg';
import { bytesOfDataUrl, buildSplitHtml, pngNames, renderJobOf, renderSettings } from './overheadRender';
import type { RenderResult } from './overheadRender';
import { hasShots } from './overheadShotsPage';
import { parseLayout } from './overheadDetail';
import { STATE_FILE, buildState, compare, issueKey, pageEntries, parseState, sinceText, stateText, totals } from './overheadSince';
import type { IssuesState, PageEntry, SinceInfo } from './overheadSince';
import { NEARBY_MAX, NEARBY_MIN, parseNearPin, parseNearby } from './overheadNearby';
import type { LayoutOptions } from './overheadDetail';
import { hullsOfScene } from './overheadHull';
import { resolveGeoref } from '../map/geo';
import type { MapConversion, SiteGeo } from '../types';
import { definedOnly, pickDefined } from '../util/pick';

const fail = (code: 'bad_params' | 'failed' | 'no_model' | 'cancelled', message: string): OpOutcome => ({ ok: false, error: { code, message } });

/** The source of the issues for an operator: the live one in the viewer (filter, colours, section box), the file's own on the command line. */
export function overheadSourceOf(ctx: OpContext): OverheadSource | null {
  const field = ctx.viewer ? ctx.services.get('field') : undefined;
  return field?.overhead ? field.overhead.source() : headlessSource(ctx);
}

/** The source on the command line: the files' element bounds, the issues of `--issues`, the partitions when they are computed. */
export function headlessSource(ctx: OpContext): OverheadSource | null {
  const m = ctx.model;
  if (!m) return null;
  const topics = (ctx.issues?.topics() ?? []) as readonly FieldTopic[];
  const templates = headlessProjectData(ctx.issues, null, BUILTIN_TEMPLATES).templates;
  const numbers = new Map<string, number>();
  const used = new Set<number>();
  for (const t of topics) if (t.pinNumber !== undefined && !used.has(t.pinNumber)) { used.add(t.pinNumber); numbers.set(t.guid, t.pinNumber); }
  let next = Math.max(0, ...used) + 1;
  for (const t of topics) if (!numbers.has(t.guid)) numbers.set(t.guid, next++);
  const loc = resolveGeoref({
    ...(m.scene.mapConversion ? { mapConversion: m.scene.mapConversion as MapConversion } : {}),
    ...(m.scene.siteGeo ? { siteGeo: m.scene.siteGeo as SiteGeo } : {}),
    shift: m.scene.originShift,
  });
  return {
    georef: loc.georef,
    geoStatus: loc.status,
    modelName: m.files.map((f) => f.name).join(', ') || 'model',
    modelFiles: m.files.map((f) => f.name),
    scene: m.scene,
    partition: ctx.partitions?.current() ?? null,
    box: null,
    issues: () => plainIssueSet(topics, m.scene),
    isPrivate: (s, p) => isPrivateProp(templates, s, p),
    people: false,
    // the photos of the topics of --issues: their stored pictures when they are already 1024 px or less (no decoder runs on the command line)
    async photoShots(guids) {
      const { pagePhoto } = await import('./overheadPhotos');
      const { PHOTO_PAGE_SIDE } = await import('../photos/model');
      const want = new Set(guids);
      const out = new Map<string, import('./overheadPhotos').PagePhoto[]>();
      for (const t of topics as readonly { guid: string; photos?: import('../photos/model').IssuePhoto[] }[]) {
        if (!want.has(t.guid)) continue;
        const list: import('./overheadPhotos').PagePhoto[] = [];
        for (const ph of t.photos ?? []) {
          const jpeg = ph.data?.flat ?? ph.data?.base;
          if (!jpeg || ph.mime !== 'image/jpeg') continue;
          if (Math.max(ph.width, ph.height) > PHOTO_PAGE_SIDE) { ctx.log?.(`[overhead] photo ${ph.id.slice(0, 8)} is ${ph.width}x${ph.height}: the command line cannot downsize it to ${PHOTO_PAGE_SIDE} px, so it is left out (the viewer export can)`); continue; }
          list.push(pagePhoto(jpeg, ph.width, ph.height, ph.caption, ph.takenAt, ph.lat, ph.lon));
        }
        if (list.length) out.set(t.guid, list);
      }
      return out;
    },
    numberOf: (t) => numbers.get(t.guid) ?? 0,
    hulls: () => hullsOfScene(m.scene),
  };
}


export type IssuesOverheadParams = {
  region?: string; /** A plan rectangle on top of the region: "x0,y0,x1,y1" (IFC metres) or four numbers (a job). */ bbox?: string | number[]; /** An area between grid lines: "A-C/1-4", "A-C", "<grid>:A-C/1-4". */ grid?: string; filter?: boolean; format?: 'svg' | 'html'; props?: string[]; gps?: boolean; look?: string; cut?: number;
  where?: string; near?: string; radius?: number; sameLevel?: boolean; splitBy?: string; title?: string; fileName?: string;
  /** Dispatch mode (overheadDispatch.ts): a where filter or number list that picks the task issues; the issues of the subset near a task are opportunistic. `splitBy = task`: one page per task. */
  dispatch?: string; dispatchRadius?: number; dispatchLevels?: string; /** Every other issue is if time, at any distance. */ dispatchAll?: boolean;
  /** `walk` (default): the if-time issues as a walking route with work and walking times (overheadRoute.ts); `distance`: by distance to the nearest task. The next four are for `walk`. */
  dispatchOrder?: string; walkSpeed?: number; timeBudget?: number; proforma?: string; estimateFrom?: string;
  /** The 3D pictures in the HTML: the viewer draws them with its own renderer, the command line (--render, tools/xray/render.mjs) with a headless browser, which also writes the PNG files next to each file. */
  render?: boolean; /** With render: the overview picture of the region in the HTML (default true). */ area?: boolean; png?: boolean; width?: number; height?: number; scale?: number; shots?: boolean; shotLimit?: number;
  /** HTML: the starting layout of the page: which panes show (both, plan, 3d) and the properties panel (open, closed, none). */
  panes?: string; panel?: string;
  /** HTML: embed the photos of the issues (flattened, 1024 px). Default false: nothing of a photo is read or written. */
  photos?: boolean;
  /** HTML with the panel: the links of each issue in the panel. Default true. */
  links?: boolean;
  /** HTML: field progress capture (the activities near each pin, marks saved as a .progress.json). Default false. */
  progress?: boolean;
  /** HTML: crews mark issues done, not done, constrained or question in the panel and save an updates file. Default false. */
  updates?: boolean;
  /** A 4D plan file (xray-4d plan) the progress activities come from; the plan of the 4D tab when absent. Implies progress. */
  progressPlan?: { $file: string };
  /** HTML with gps: the radius in metres (5 to 500) that the Nearby mode of the page starts with. */
  nearby?: number;
  /** HTML with gps: the pin number the page starts in Nearby on. */
  nearPin?: number;
  /** An earlier `issues-state.json` (written by issues.overheadBatch): the pages mark what is new and changed since it and list what is no longer listed. */
  since?: { $file: string };
  /** With since: keep only the new and changed issues on each page. */
  changedOnly?: boolean;
  /** Only these issues (pin numbers, #12, external ids or guids). */
  ids?: string[];
  /** Captions next to the pins: number, id, tags, title or a property (issueCaption.ts). */
  captions?: string[];
  /** HTML with gps: the compass (default true), start heading-up (false), the Nearby mode (true). */
  compass?: boolean; headingUp?: boolean; nearbyMode?: boolean;
  /** HTML with gps: people on site can mark and send back (default true). */
  marks?: boolean;
  /** HTML with gps: the interactive 3D model (`near`: the parts within `model3dRadius` metres of each pin, on its level, packed into the page; the viewer only). Default none. */
  model3d?: 'none' | 'near'; model3dRadius?: number;
  /** The plan's own layers: grid lines (default true), the outlines of the units and of the cells (default: when the model has partitions). The viewer's dialog sets them. */
  gridLines?: boolean; units?: boolean; cells?: boolean;
  /** With render, in the viewer: the camera of the area picture, framed on the region (default) or the current view. */
  areaCamera?: 'frame' | 'current';
};
export type IssuesOverheadBatchParams = { jobs?: OpValue[]; jobsFile?: { $file: string }; filter?: boolean; render?: boolean; area?: boolean; shots?: boolean; shotLimit?: number; panes?: string; panel?: string; photos?: boolean; links?: boolean; progress?: boolean; progressPlan?: { $file: string }; updates?: boolean; since?: { $file: string }; changedOnly?: boolean; nearby?: number; nearPin?: number; zipName?: string; model3d?: 'none' | 'near'; model3dRadius?: number };

/** A file written next to an output file: a PNG. */
type Extra = { name: string; data: Uint8Array };
type OutFile = { name: string; text: string; row: IndexRow; data: OverheadData; format: string; gps: boolean; look: Look; extras: Extra[]; entries: PageEntry[]; pictures?: { areaBytes: number; shotBytes: number; shots: number } };

/** Everything the jobs of one run share: the source, the prepared plan, the names taken and the files made so far. */
interface Run {
  ctx: OpContext;
  src: OverheadSource;
  plan: PreparedPlan;
  taken: Set<string>;
  files: OutFile[];
  date: Date;
  filter: boolean;
  /** `render` of the run when a job does not say (batch), and the picture choices of the run. */
  render: boolean;
  pictures?: { area?: boolean; shots?: boolean; shotLimit?: number };
  /** `panes` and `panel` of the run when a job does not say (batch). */
  panes?: string;
  panel?: string;
  /** `photos` of the run when a job does not say (batch). */
  photos?: boolean;
  /** `links` of the run when a job does not say (batch). */
  links?: boolean;
  /** `updates` of the run when a job does not say (batch). */
  updates?: boolean;
  /** `progress` and `progressPlan` of the run, and the plan once read. */
  progress?: boolean;
  progressPlan?: { $file: string };
  progressPlanData?: import('../schedule/types').FourDPlan | null;
  /** The baseline (`since`) and the keys of every issue of the source now; `changedOnly` of the run when a job does not say. */
  since?: IssuesState;
  listed?: Set<string>;
  changedOnly?: boolean;
  /** `nearby` and `nearPin` of the run when a job does not say (batch). */
  nearby?: number;
  nearPin?: number;
  /** `model3d` and `model3dRadius` of the run when a job does not say (batch). */
  model3d?: 'none' | 'near';
  model3dRadius?: number;
}

const asError = (e: unknown): OpOutcome => fail('bad_params', e instanceof Error ? e.message : String(e));

/** The columns of the properties a template marks private, as they occur in the issues: they must not show in an exported file. */
function privateWords(src: OverheadSource, topics: readonly FieldTopic[]): string[] {
  const out = new Set<string>();
  for (const t of topics) for (const s in t.field?.psets ?? {}) for (const p in t.field!.psets![s]!) if (src.isPrivate(s, p)) { out.add(`${s}.${p}`.toLowerCase()); out.add(p.toLowerCase()); }
  return [...out];
}

/** What a page carries of the interactive 3D model: the packed text (gzip, base64) and what it holds. */
export interface Model3dPart { text: string; runtime: string; triangles: number; bytes: number; elements: number }

/**
 * The model of one output file for `model3d = near`: the parts near the pins of the page. Says why there is none (the page has no live map, the source
 * keeps no triangles, nothing fits the limit). `view`: the source of the file's own issues.
 */
export async function modelPart(ctx: OpContext, src: OverheadSource, view: OverheadSource, data: OverheadData, filter: boolean, live: boolean, radiusIn: number | undefined, signal: AbortSignal): Promise<{ part: Model3dPart | null; notes: string[] }> {
  if (!live) return { part: null, notes: ['model3d: the interactive 3D model is for the live page (a model with a location and gps = true), so this file has none.'] };
  const geometry = src.geometry?.() ?? null;
  if (!geometry) return { part: null, notes: ['model3d: this source keeps no triangles (the viewer does), so the file has no interactive 3D model.'] };
  const { makeModel3d, MODEL3D_RADIUS_DEFAULT } = await import('./overheadModel3d');
  const elementOf = new Map<string, string>();
  for (const t of view.issues(filter).topics) { const e = t.pin?.elementGuid; if (e) elementOf.set(t.guid, e); }
  const pins = data.pins.map((q) => ({ n: q.n, x: q.x, y: q.y, z: data.pinZ[q.n] ?? 0, ...(data.pinLevelZ[q.n] !== undefined ? { levelZ: data.pinLevelZ[q.n]! } : {}), ...(elementOf.get(q.guid) ? { element: elementOf.get(q.guid)! } : {}) }));
  ctx.progress(0, 0, 'Making the interactive 3D model...');
  const out = await makeModel3d({ elements: src.scene.elements, geometry, shift: src.scene.originShift ?? [0, 0, 0], pins, ...(src.scene.relations?.hosts ? { hosts: src.scene.relations.hosts } : {}), ...(src.scene.relations?.parts ? { parts: src.scene.relations.parts } : {}) }, radiusIn ?? MODEL3D_RADIUS_DEFAULT, signal);
  const m = out.model;
  const notes = [...out.notes];
  if (m) notes.push(`model3d: ${m.elements} parts (${m.anchored} anchored), ${m.triangles.toLocaleString('en')} triangles, ${(m.bytes / 1024).toFixed(0)} KB in the file, radius ${m.step.radius} m.`);
  const runtime = m ? (await import('../field/field3d.gen')).FIELD3D_GZ_B64 : '';
  return { part: m ? { text: m.text, runtime, triangles: m.triangles, bytes: m.bytes, elements: m.elements } : null, notes };
}

/** The guids of the topics in the order of `ids` (pin numbers, external ids or guids). */
function inGivenOrder(topics: readonly FieldTopic[], ids: readonly string[]): string[] {
  const at = new Map(ids.map((id, i) => [id.trim().replace(/^#(?=\d+$)/, '').toLowerCase(), i]));
  const place = (t: FieldTopic): number => at.get(t.guid.toLowerCase()) ?? at.get(t.field?.externalId?.toLowerCase() ?? '') ?? at.get(String(t.pinNumber)) ?? Infinity;
  return [...topics].sort((a, b) => place(a) - place(b)).map((t) => t.guid);
}

/** Render one job (one operator call, or one entry of a job file) into `run.files`. Returns an outcome only on failure. */
async function renderJob(run: Run, p: IssuesOverheadParams & { name?: string }): Promise<OpOutcome | null> {
  const { ctx, src } = run;
  let region: RegionSpec;
  try { region = parseRegion(p.region ?? 'model'); } catch (e) { return asError(e); }
  let area: Rect | undefined;
  if (p.bbox !== undefined) {
    if (region.kind === 'bbox') return fail('bad_params', 'bbox: the region is already a bbox; give the area once (region=level:<name> with bbox=x0,y0,x1,y1 for part of a level)');
    try { area = parseBbox(p.bbox); } catch (e) { return asError(e); }
  }
  let gArea: GridArea | undefined;
  if (p.grid !== undefined && String(p.grid).trim()) {
    if (area || region.kind === 'bbox') return fail('bad_params', 'grid: give the area once, by grid lines or by bbox, not both');
    try { gArea = gridArea(src.scene.spatial?.grids ?? [], String(p.grid)); } catch (e) { return asError(e); }
  }
  const format = p.format ?? 'svg';
  if (format !== 'svg' && format !== 'html') return fail('bad_params', 'format: svg or html');
  let choice;
  try { choice = parseLook(p.look); } catch (e) { return asError(e); }
  if (p.cut !== undefined && !(typeof p.cut === 'number' && Number.isFinite(p.cut))) return fail('bad_params', 'cut: a number of metres (IFC z).');
  // `current`: the display mode of the viewer, solid on the command line
  let nowLook: Look | null = null;
  if (choice === 'current' && ctx.viewer && typeof window !== 'undefined') {
    try { nowLook = lookOfMode((window as unknown as { __xrayTopBar?: { active(): string | null } }).__xrayTopBar?.active() ?? null); } catch { nowLook = null; }
  }
  const look = resolveLook(choice, nowLook);
  const gps = p.gps === true;
  let capSpec: import('./issueCaption').CaptionSpec | null;
  try { capSpec = parseCaptionSpec(p.captions); } catch (e) { return asError(e); }
  if (gps && format !== 'html') return fail('bad_params', 'gps is for format html');
  // the starting layout of the page (html): panes and panel, from the job or else the defaults of the run
  let layout: LayoutOptions;
  try { layout = parseLayout({ panes: p.panes ?? run.panes, panel: p.panel ?? run.panel }); } catch (e) { return asError(e); }
  // the radius the Nearby mode of the GPS page starts with
  const nearbyIn = p.nearby ?? run.nearby;
  const nearby = nearbyIn === undefined ? undefined : parseNearby(nearbyIn);
  if (nearbyIn !== undefined && nearby === null) return fail('bad_params', `nearby: a radius in metres from ${NEARBY_MIN} to ${NEARBY_MAX} (got ${JSON.stringify(nearbyIn)}); where the Nearby mode of a GPS page starts`);
  const pinIn = p.nearPin ?? run.nearPin;
  const nearPin = pinIn === undefined ? undefined : parseNearPin(pinIn);
  if (pinIn !== undefined && nearPin === null) return fail('bad_params', `nearPin: a pin number, a whole number from 1 (got ${JSON.stringify(pinIn)}); the issue a GPS page starts in Nearby on`);
  const changedOnly = p.changedOnly ?? run.changedOnly ?? false;
  if (changedOnly && !run.since) return fail('bad_params', 'changedOnly: needs since, the issues-state.json of an earlier pack to compare with (on the command line --since FILE|DIR)');
  // ---- the 3D pictures (command line, --render)
  const wantRender = p.render ?? run.render;
  const renderKeys = (['area', 'png', 'width', 'height', 'scale', 'shots', 'shotLimit'] as const).filter((k) => p[k] !== undefined);
  if (!wantRender && renderKeys.length) return fail('bad_params', `${renderKeys.join(', ')}: these are for the 3D pictures; add render = true (on the command line --render)`);
  if (wantRender && !ctx.render) return fail('bad_params', 'render: no renderer here. The viewer draws the 3D pictures with its own renderer once the field issues are installed and a model is open; the command line draws them with a headless browser (xray run issues.overhead --render).');
  // the viewer writes no PNG files (it cannot screenshot a page): its pictures are the ones inside the HTML
  if (wantRender && ctx.host === 'viewer' && p.png === true) return fail('bad_params', 'png: the PNG files are made on the command line (xray run issues.overhead --render); the viewer draws the pictures inside the HTML only.');
  const areaCamera = p.areaCamera ?? 'frame';
  if (areaCamera !== 'frame' && areaCamera !== 'current') return fail('bad_params', 'areaCamera: frame or current');
  if (areaCamera === 'current' && ctx.host !== 'viewer') return fail('bad_params', 'areaCamera: current is the camera of the viewer; on the command line the area picture is always framed on the region.');
  let rs;
  try { rs = renderSettings({ ...(run.pictures ?? {}), ...(ctx.host === 'viewer' ? { png: false } : {}), ...definedOnly(p) }); } catch (e) { return asError(e); }
  // the partitions are computed on first use when the region is a cell, a unit or a part is asked for; the outlines only show when they are there already
  if (ctx.partitions && (region.kind === 'cell' || /\b(unit|part|cell|zone|system|location)\b/i.test(`${p.where ?? ''} ${p.splitBy ?? ''}`))) await ctx.partitions.ensure();

  // ---- the subset: where, near, then the groups
  const base = src.issues(run.filter);
  let subset;
  try { subset = subsetTopics(base.topics, src.scene, pickDefined(p, SUBSET_KEYS)); } catch (e) { return asError(e); }
  const priv = privateWords(src, base.topics);
  const words = (t: string): boolean => priv.some((w) => t.toLowerCase().includes(w));
  const subsetText = words(subset.text) ? 'a filter on private properties' : subset.text;
  // ---- dispatch: the tasks of the subset and what is opportunistic round them
  const splitBy = (p.splitBy ?? '').trim();
  const dispatchText = p.dispatch === undefined ? undefined : String(p.dispatch);
  const bySheet = splitBy.toLowerCase() === 'task';
  let dplan: DispatchPlan | null = null;
  if (dispatchText === undefined) {
    const keys = (['dispatchRadius', 'dispatchLevels', 'dispatchAll', 'dispatchOrder'] as const).filter((k) => p[k] !== undefined && p[k] !== false);
    if (keys.length) return fail('bad_params', `${keys.join(', ')}: these are for dispatch mode; add dispatch = a filter that picks the task issues`);
    if (bySheet) return fail('bad_params', 'splitBy=task: one page per task needs dispatch, a filter that picks the task issues (dispatch="Type = \'Fire damper\'" or dispatch="12, 15")');
  } else {
    if (p.near !== undefined && String(p.near).trim()) return fail('bad_params', 'dispatch: not with near (both pick issues by their distance; dispatch frames the tasks and dispatchRadius, near frames one point). Use where or ids to narrow the subset, and dispatchRadius for the distance.');
    if (p.sameLevel) return fail('bad_params', 'sameLevel: is for near; with dispatch use dispatchLevels = same or all');
    if (splitBy && !bySheet) return fail('bad_params', `splitBy: with dispatch only splitBy=task is possible (one page per task), not ${splitBy}`);
    if (words(dispatchText)) return fail('bad_params', 'dispatch: the filter uses a private property, which is not exported');
    try { dplan = planDispatch(subset.topics, src.scene, { dispatch: dispatchText, ...(p.dispatchRadius !== undefined ? { radius: p.dispatchRadius } : {}), ...(p.dispatchLevels !== undefined ? { levels: p.dispatchLevels } : {}), ...(p.dispatchAll || p.dispatchOrder === 'given' ? { all: true } : {}) }); } catch (e) { return asError(e); }
    if (dplan.unplaced) ctx.log?.(`[overhead] dispatch: ${dplan.unplaced} task issue${dplan.unplaced === 1 ? ' has' : 's have'} no pin and cannot be placed, so ${dplan.unplaced === 1 ? 'it is' : 'they are'} left off`);
  }
  // the walking order and its times; the values are checked also when nothing uses them, so that a typo in the defaults of a job list is told
  const orderText = (p.dispatchOrder ?? 'walk').trim() || 'walk';
  if (orderText !== 'walk' && orderText !== 'distance' && orderText !== 'given') return fail('bad_params', `dispatchOrder: walk (a walking route), given (the order of ids) or distance, not ${orderText}`);
  if (orderText === 'given' && !p.ids?.length) return fail('bad_params', 'dispatchOrder=given: needs ids, the issues in the order to do them');
  if (p.walkSpeed !== undefined && !(Number.isFinite(p.walkSpeed) && p.walkSpeed >= 0.1 && p.walkSpeed <= 5)) return fail('bad_params', `walkSpeed: metres per second, from 0.1 to 5 (got ${String(p.walkSpeed)}); default ${WALK_SPEED_DEFAULT}`);
  if (p.timeBudget !== undefined && !(Number.isFinite(p.timeBudget) && p.timeBudget > 0 && p.timeBudget <= 100000)) return fail('bad_params', `timeBudget: minutes, greater than 0 (got ${String(p.timeBudget)}), for example 240`);
  let table: Record<string, number>;
  try { table = proformaTable(p.proforma); } catch (e) { return fail('bad_params', e instanceof Error ? e.message : 'proforma: not readable'); }
  const estimateFrom = p.estimateFrom?.trim() || undefined;
  if (estimateFrom !== undefined) {
    const dot = estimateFrom.indexOf('.');
    if (dot < 1 || dot === estimateFrom.length - 1) return fail('bad_params', `estimateFrom: a property as Set.Name (for example Work.Hours planned), not ${estimateFrom}`);
    if (words(estimateFrom) || src.isPrivate(estimateFrom.slice(0, dot), estimateFrom.slice(dot + 1))) return fail('bad_params', 'estimateFrom: a private property is not exported');
  }
  let walk: WalkSettings | undefined;
  if (dplan && orderText !== 'distance') walk = { ...(orderText === 'given' ? { given: inGivenOrder(subset.topics, p.ids!) } : {}), walkSpeed: p.walkSpeed ?? WALK_SPEED_DEFAULT, proforma: table, ...(p.timeBudget !== undefined ? { timeBudget: p.timeBudget } : {}), ...(estimateFrom ? { estimateFrom } : {}) };
  else {
    const unused = (['walkSpeed', 'timeBudget', 'proforma', 'estimateFrom'] as const).filter((k) => p[k] !== undefined);
    if (unused.length) ctx.log?.(`[overhead] ${unused.join(', ')}: for dispatch with dispatchOrder=walk; not used here`);
  }
  type GroupLike = { key: string; label: string; slug: string; topics: readonly FieldTopic[] };
  const loop: Array<{ g: GroupLike | null; sheet?: DispatchSheet }> = [];
  if (dplan && bySheet) {
    for (const sh of dplan.perTask()) {
      const t = sh.tasks[0]!;
      const n = src.numberOf(t);
      loop.push({ g: { key: String(n), label: `Task #${n}`, slug: `task-${n}`, topics: [...sh.tasks, ...sh.opportunistic] }, sheet: sh });
    }
  } else if (dplan) loop.push({ g: null, sheet: dplan.sheet });
  else if (splitBy) {
    if (words(splitBy)) return fail('bad_params', `splitBy: "${splitBy}" is a private property and is not exported`);
    let groups: GroupLike[];
    try { groups = groupTopics(subset.topics, src.scene, splitBy); } catch (e) { return asError(e); }
    for (const g of groups) loop.push({ g });
  } else loop.push({ g: null });

  // the neighbourhood: the plan of a `near` is the square around the point
  let rect: Rect | undefined = area;
  if (subset.centre && p.radius) {
    const sq: Rect = [subset.centre[0] - p.radius, subset.centre[1] - p.radius, subset.centre[0] + p.radius, subset.centre[1] + p.radius];
    // with bbox too, the plan is where both overlap
    rect = area ? [Math.max(area[0], sq[0]), Math.max(area[1], sq[1]), Math.min(area[2], sq[2]), Math.min(area[3], sq[3])] : sq;
    if (!(rect[2] > rect[0] && rect[3] > rect[1])) return fail('bad_params', `bbox: the square of near (radius ${p.radius} m) is outside the area ${p.bbox}`);
  }
  const rectLabel = area ? (rect === area ? rectText(area) : `${rectText(area)} near ${p.near}`) : undefined;

  for (const { g, sheet } of loop) {
    const keep = sheet ? new Set(sheet.roles.keys()) : g ? new Set(g.topics.map((t) => t.guid)) : new Set(subset.topics.map((t) => t.guid));
    let view: OverheadSource = { ...src, issues: (f) => { const s = src.issues(f); return { ...s, topics: s.topics.filter((t) => keep.has(t.guid)) }; } };
    // splitBy=level on the whole model draws the level's own plan
    let rg = region;
    if (g && g.key !== 'none' && /^level$|^storey$/i.test(splitBy) && region.kind === 'model') rg = { kind: 'level', name: g.key };
    // dispatch: the plan frames the tasks of the sheet and their radius (inside bbox, when given); on the level of the tasks when they share one
    let rectG = rect;
    let rectLabelG = rectLabel;
    let dispatchOpt: { roles: ReadonlyMap<string, import('./overheadDispatch').DispatchRole>; radius: number; levels: 'same' | 'all'; walk?: WalkSettings } | undefined;
    let dispatchTitleText: string | undefined;
    if (sheet && dplan) {
      const r = dplan.radius;
      if (r > 0) {
        const ps = sheet.tasks.map((t) => t.pin!.position);
        const sq: Rect = [Math.min(...ps.map((q) => q[0]!)) - r, Math.min(...ps.map((q) => q[1]!)) - r, Math.max(...ps.map((q) => q[0]!)) + r, Math.max(...ps.map((q) => q[1]!)) + r];
        rectG = area ? [Math.max(area[0], sq[0]), Math.max(area[1], sq[1]), Math.min(area[2], sq[2]), Math.min(area[3], sq[3])] : sq;
        if (!(rectG[2] > rectG[0] && rectG[3] > rectG[1])) return fail('bad_params', `bbox: the area ${p.bbox} does not reach the tasks of this page`);
        rectLabelG = `${r} m round ${sheet.tasks.length === 1 ? `task #${src.numberOf(sheet.tasks[0]!)}` : `${sheet.tasks.length} tasks`}`;
      }
      if (rg.kind === 'model' && dplan.levels === 'same') {
        const lv = [...new Set(sheet.tasks.map((t) => levelNameOf(t, src.scene) ?? ''))];
        if (lv.length === 1 && lv[0]) rg = { kind: 'level', name: lv[0] };
      }
      dispatchOpt = { roles: sheet.roles, radius: r, levels: dplan.levels, ...(walk ? { walk } : {}) };
      dispatchTitleText = dispatchTitle(sheet.tasks, sheet.opportunistic.length, src.numberOf);
    }
    const dText = sheet && dplan ? [subsetText, `dispatch ${dispatchText!.trim()}: ${sheet.tasks.length} task${sheet.tasks.length === 1 ? '' : 's'}, ${sheet.opportunistic.length} if time${withinText(dplan.radius, dplan.levels === 'same' ? ' on the task level' : '')}`].filter(Boolean).join('; ') : subsetText;
    const text = [dText, g?.label].filter(Boolean).join('; ');
    const title = p.title ? p.title.replace(/\{group\}/g, g?.label ?? '').replace(/\{model\}/g, src.modelName).replace(/\{job\}/g, p.name ?? '').trim() : dispatchTitleText;
    const opt = { region: rg, payload: true, ...(gArea ? { gridArea: gArea } : {}), ...(rectG ? { rect: rectG } : {}), ...(rectLabelG ? { rectLabel: rectLabelG } : {}), ...(dispatchOpt ? { dispatch: dispatchOpt } : {}), filter: run.filter, ...(format === 'html' && layout.panel !== 'none' ? { detail: true, links: p.links ?? run.links ?? true } : {}), grid: p.gridLines !== false, ...(capSpec ? { captions: capSpec } : {}), units: p.units ?? !!src.partition, cells: p.cells ?? !!src.partition, props: p.props ?? [], date: run.date, look, ...(p.cut !== undefined ? { cut: p.cut } : {}), ...(title ? { title } : {}), ...(text ? { subsetText: text } : {}) };
    let data: OverheadData;
    try { data = buildOverhead(view, opt, run.plan); } catch (e) {
      // a storey that has no plan of its own (a level of the issues the model does not have): the issues alone, in the whole model
      if (rg !== region) { try { data = buildOverhead(view, { ...opt, region }, run.plan); } catch (e2) { return asError(e2); } } else return asError(e);
    }
    let name;
    try { name = fileNameOf({ model: src.modelName, region: data.regionSlug, ...(g ? { group: g.slug } : sheet ? { group: 'dispatch' } : {}), look, ...(p.name ? { job: p.name } : {}), ...(g ? { split: splitBy } : {}), n: run.files.length + 1 }, format, p.fileName); } catch (e) { return asError(e); }
    name = uniqueName(name, run.taken);
    // since: what is new, changed and no longer listed compared with the earlier pack; changedOnly drops the rest from the page (the state file keeps them)
    const entries: PageEntry[] = pageEntries(data, new Map(base.topics.map((t) => [t.guid, t])));
    if (run.since) {
      const info = compare(run.since, entries, name, run.listed ?? new Set());
      if (changedOnly) {
        const only = new Set(entries.filter((e) => info.marks[e.n] || sheet?.roles.get(e.guid)?.role === 'task').map((e) => e.guid));
        const was = view;
        view = { ...was, issues: (f) => { const s = was.issues(f); return { ...s, topics: s.topics.filter((t) => only.has(t.guid)) }; } };
        try { data = buildOverhead(view, opt, run.plan); } catch (e) {
          if (rg !== region) { try { data = buildOverhead(view, { ...opt, region }, run.plan); } catch (e2) { return asError(e2); } } else return asError(e);
        }
      }
      data.since = info;
    }
    if (data.payload) data.payload.file = name;
    // the photos: only when asked for, on an HTML page with the panel; the source reads and downsizes them
    const wantPhotos = p.photos ?? run.photos ?? false;
    if (wantPhotos && format !== 'html') return fail('bad_params', 'photos is for format html');
    if (wantPhotos && data.details) {
      if (!src.photoShots) ctx.log?.('[overhead] photos: this source has no photos');
      else {
        try {
          const { attachPhotos } = await import('./overheadPhotos');
          const n = attachPhotos(data, await src.photoShots(data.pins.map((x) => x.guid)));
          ctx.log?.(`[overhead] ${n} photo${n === 1 ? '' : 's'} embedded`);
        } catch (e) { return fail('failed', `The photos could not be read: ${e instanceof Error ? e.message : String(e)}`); }
      }
    } else if (wantPhotos) ctx.log?.('[overhead] photos: the page has no properties panel (panel = none), so no photo is embedded');
    // status sync back: only when asked for; the buttons live in the properties panel of an HTML page
    const wantUpdates = p.updates ?? run.updates ?? false;
    if (wantUpdates) {
      if (format !== 'html') return fail('bad_params', 'updates is for format html');
      if (!data.details || (p.panel ?? run.panel) === 'none') return fail('bad_params', 'updates needs the properties panel (panel = closed or open)');
      const { progressPageId } = await import('./overheadProgress');
      // one id per page made: a new page does not pick up the marks an older one left on the phone
      data.updates = { id: progressPageId(src.modelName, `${name}|${data.date.toISOString()}`), name: name.replace(/\.html?$/i, '') };
    }
    // field progress capture: only when asked for, HTML only; the activities come from a 4D plan
    const planFile = p.progressPlan ?? run.progressPlan;
    const wantProgress = p.progress ?? run.progress ?? planFile !== undefined;
    if (wantProgress && format !== 'html') return fail('bad_params', 'progress is for format html');
    if (wantProgress) {
      let plan = run.progressPlanData;
      if (plan === undefined) {
        if (planFile) {
          try {
            const f = await ctx.io.read(planFile as never);
            plan = JSON.parse(new TextDecoder().decode(f.bytes)) as import('../schedule/types').FourDPlan;
          } catch (e) { return fail('bad_params', `progressPlan: ${e instanceof Error ? e.message : 'could not be read'}`); }
          if (!plan || !Array.isArray(plan.tasks) || !Array.isArray(plan.elements)) return fail('bad_params', 'progressPlan: this is not a 4D plan (xray-4d plan makes one)');
        } else plan = src.progressPlan?.() ?? null;
        run.progressPlanData = plan;
      }
      if (!plan) return fail('bad_params', 'progress needs a 4D plan: build one in the 4D tab (open a schedule, link it, press Play) or give progressPlan=build.4d.json (xray-4d plan)');
      const { pageProgressFrom, progressPageId } = await import('./overheadProgress');
      const pp = pageProgressFrom(plan, src.scene, data.pins, progressPageId(src.modelName, plan.schedule.sourceHash), src.modelName);
      if (pp) { data.progress = pp; ctx.log?.(`[overhead] progress: ${pp.acts.length} activities, ${Object.keys(pp.pin).length} pins with activities near them`); } else ctx.log?.('[overhead] progress: the plan has no activity to mark');
    }
    if (gps && nearPin && !data.pins.some((x) => x.n === nearPin)) ctx.log?.(`[overhead] ${p.name ?? data.regionLabel}: nearPin=${nearPin}: no issue #${nearPin} with a pin on this page, so it starts without an anchor`);
    if (gps && !data.geo) return fail('bad_params', 'The model has no location (no IfcMapConversion in a UTM system and no IfcSite latitude and longitude), so gps is not possible. In the viewer, set a map location (Settings > Map > Align manually) and export from there.');
    // the interactive 3D model (viewer, live page only): built before the pictures
    let m3d: Model3dPart | undefined;
    const want3d = (p.model3d ?? run.model3d ?? 'none') === 'near';
    if (want3d) {
      const r3 = await modelPart(ctx, src, view, data, run.filter, format === 'html' && gps, p.model3dRadius ?? run.model3dRadius, ctx.signal);
      if (r3.part) m3d = r3.part;
      for (const n of r3.notes) ctx.log?.(`[overhead] ${n}`);
    }
    const htmlOpt = { gps, layout, ...(nearby ? { nearby } : {}), ...(nearPin ? { nearPin } : {}), ...(p.compass !== undefined ? { compass: p.compass } : {}), ...(p.headingUp ? { headingUp: true } : {}), ...(p.nearbyMode !== undefined ? { nearbyMode: p.nearbyMode } : {}), ...(p.marks === false ? { marks: false } : {}), ...(m3d ? { model3d: m3d } : {}) };
    // the pictures of this file, drawn by the browser: the same renderShots as the viewer's HTML export
    let rr: RenderResult | null = null;
    const t0 = Date.now();
    if (wantRender && ctx.render) {
      const pinElements = new Map<string, string>();
      for (const t of view.issues(run.filter).topics) { const e = t.pin?.elementGuid; if (e) pinElements.set(t.guid, e); }
      const job = renderJobOf(data, { settings: rs, html: format === 'html', ...(areaCamera === 'current' ? { areaCamera } : {}), ...(choice === 'current' && ctx.host === 'viewer' ? { lookCurrent: true } : {}), base: format === 'html' ? buildOverheadHtml(data, htmlOpt).length : 0, pinElements });
      if (job.area || job.shots || job.pictures.length) {
        ctx.log?.(`[render] ${name}: drawing ${[job.area ? 'the area picture' : '', job.pictures.length ? 'PNG pictures' : '', job.shots ? `up to ${Math.min(job.shotLimit, job.pins.length)} shots` : ''].filter(Boolean).join(', ')}...`);
        const say = (text: string): void => { const m = /(\d+) of (\d+)/.exec(text); ctx.progress(m ? Number(m[1]) : 0, m ? Number(m[2]) : 0, m ? `Drawing 3D pictures ${m[1]}/${m[2]}...` : 'Drawing the 3D overview...'); };
        try { rr = await ctx.render.pack(job, say, ctx.signal); } catch (e) { if (ctx.signal.aborted) return fail('cancelled', 'Stopped.'); return fail('failed', `${name}: the 3D pictures could not be drawn: ${e instanceof Error ? e.message : String(e)}`); }
        if (rs.shots && job.pins.length > job.shotLimit) ctx.log?.(`[render] ${name}: ${job.pins.length} issues, pictures of the first ${job.shotLimit} (shotLimit)`);
      }
    }
    const tPack = Date.now() - t0;
    const out = format === 'html' ? buildOverheadHtml(data, { ...htmlOpt, ...(rr && hasShots(rr.shots) ? { shots: rr.shots } : {}) }) : buildOverheadSvg(data);
    if (format === 'html' && layout.panes === '3d' && !(rr && hasShots(rr.shots))) ctx.log?.(`[overhead] ${name}: panes=3d but this file has no 3D picture (render = true draws it), so the page starts with the plan`);
    const extras: Extra[] = [];
    let thumb: string | undefined;
    const images: Array<{ file: string; label: string }> = [];
    if (rr && rs.png && ctx.render) {
      const t1 = Date.now();
      const pn = pngNames(name);
      const three = rr.pictures['3d'];
      const split = rr.pictures['split'];
      try {
        if (three) { extras.push({ name: pn.three, data: bytesOfDataUrl(three.src) }); images.push({ file: pn.three, label: '3D view (PNG)' }); }
        if (split) {
          const png = await ctx.render.screenshot(buildSplitHtml(data, { width: rs.width, height: rs.height, threeSrc: split.src }), { width: rs.width, height: rs.height, scale: rs.scale });
          extras.push({ name: pn.split, data: png });
          images.unshift({ file: pn.split, label: 'Plan and 3D side by side (PNG)' });
          thumb = await ctx.render.thumbnail(png, 360);
        }
        for (const [n, src] of Object.entries(rr.shotPngs)) extras.push({ name: pn.shot(Number(n)), data: bytesOfDataUrl(src) });
      } catch (e) { return fail('failed', `${name}: the PNG files could not be made: ${e instanceof Error ? e.message : String(e)}`); }
      ctx.log?.(`[render] ${name}: 3D ${(tPack / 1000).toFixed(1)} s, PNG files ${extras.length} in ${((Date.now() - t1) / 1000).toFixed(1)} s${rs.shots ? `, ${Object.keys(rr.shotPngs).length} shots` : ''}`);
    } else if (rr) ctx.log?.(`[render] ${name}: 3D ${(tPack / 1000).toFixed(1)} s`);
    run.files.push({ name, text: out, row: { file: name, label: sheet ? dispatchTitleText! : g?.label ?? p.name ?? data.regionLabel, issues: data.pins.length, bytes: out.length, detail: [data.regionLabel, dText].filter(Boolean).join(' · '), ...(data.dispatch ? { dispatch: { tasks: data.dispatch.tasks, opportunistic: data.dispatch.opportunistic } } : {}), ...(data.since ? { since: data.since.counts } : {}), ...(thumb ? { thumb } : {}), ...(images.length ? { images } : {}) }, data, format, gps, look, extras, entries, ...(rr ? { pictures: rr.report } : {}) });
    ctx.log?.(`[overhead] ${name}: ${data.regionLabel}${g ? `, ${g.label}` : ''}, ${data.pins.length} issues, ${(out.length / 1024).toFixed(0)} KB. ${data.footNote}${data.since ? ` ${sinceText(data.since)}.` : ''}`);
    if (data.dispatch?.walk && data.dispatch.time) ctx.log?.(`[overhead] ${name}: walk ${data.dispatch.order === 'given' ? data.pins.length : data.dispatch.time.stopsFitted} stops, about ${Math.round(data.dispatch.order === 'given' ? data.pins.reduce((a, q) => a + (q.walkLeg ?? 0), 0) : data.dispatch.walk.reduce((a, w) => a + w.metres, 0))} m (along the building grid), ${clockText(data.dispatch.time.totalMinutes)} total${data.dispatch.time.stopsBeyond ? `, ${data.dispatch.time.stopsBeyond} beyond the budget` : ''}`);
    if (data.dispatch?.unreadable) ctx.log?.(`[overhead] ${name}: the estimate of ${data.dispatch.unreadable.map((n) => `#${n}`).join(', ')} could not be read (minutes or a duration such as PT45M): pro forma used`);
    if (data.droppedProps.length) ctx.log?.(`[overhead] properties left out (private or on no issue): ${data.droppedProps.join(', ')}`);
  }
  if (!loop.length) ctx.log?.(`[overhead] nothing to write: no issue passes ${subsetText || 'the filter'}${splitBy ? `, so there is nothing to split by ${splitBy}` : ''}`);
  return null;
}

/** The options of a subset, of a batch's defaults for the pictures, and of its defaults for the pages: copied when set, in one place each. */
const SUBSET_KEYS = ['ids', 'where', 'near', 'radius', 'sameLevel'] as const;
const PICTURE_KEYS = ['area', 'shots', 'shotLimit'] as const;
const LAYOUT_KEYS = ['panes', 'panel', 'nearby', 'nearPin', 'photos', 'links', 'progress', 'progressPlan', 'updates', 'model3d', 'model3dRadius'] as const;

/** Start a run: the source of the viewer or the command line, and the plan of the elements prepared once. */
async function startRun(ctx: OpContext, filter: boolean, render = false, layout: { area?: boolean; shots?: boolean; shotLimit?: number; panes?: string; panel?: string; photos?: boolean; links?: boolean; progress?: boolean; progressPlan?: { $file: string }; updates?: boolean; nearby?: number; nearPin?: number; model3d?: 'none' | 'near'; model3dRadius?: number } = {}): Promise<Run | OpOutcome> {
  if (!ctx.model) return fail('no_model', 'No model is loaded.');
  const src = overheadSourceOf(ctx);
  if (!src) return fail('failed', 'The field issues are not installed.');
  const pictures = pickDefined(layout, PICTURE_KEYS);
  return { ctx, src, plan: prepareFootprints(src.scene.elements, src.scene.originShift ?? [0, 0, 0]), taken: new Set(['index.html']), files: [], date: new Date(), filter, render, ...(Object.keys(pictures).length ? { pictures } : {}), ...pickDefined(layout, LAYOUT_KEYS) };
}

/** Write the files of a run: one by one (command line: into --out), or as one zip when the viewer has several. Returns the result. */
async function finishRun(run: Run, label: string, multi: boolean, zipName?: string, batch = false): Promise<OpOutcome> {
  const { ctx, src, files } = run;
  if (!files.length) return { ok: true, value: { files: [], count: 0, issues: 0, bytes: 0 }, summary: 'Nothing to write: no issue passes the subset', facts: { files: 0, issues: 0, bytes: 0 } };
  const total = files.reduce((a, f) => a + f.text.length, 0);
  const issues = files.reduce((a, f) => a + f.row.issues, 0);
  const sinceTotals = run.since ? totals(run.since, files.map((f) => ({ entries: f.entries, since: f.data.since! }))) : null;
  const sinceLine = sinceTotals ? `; since ${sinceTotals.date}: ${sinceTotals.new} new, ${sinceTotals.changed} changed, ${sinceTotals.gone} no longer listed` : '';
  const list = files.map((f) => ({ file: f.name, label: f.row.label, issues: f.row.issues, bytes: f.text.length, ...(f.row.dispatch ? { tasks: f.row.dispatch.tasks, opportunistic: f.row.dispatch.opportunistic } : {}), ...(f.row.since ? { since: f.row.since } : {}), ...(f.extras.length ? { images: f.extras.map((e) => e.name) } : {}) }));
  const images = files.reduce((a, f) => a + f.extras.length, 0);
  const mimeOf = (n: string): string => (n.endsWith('.png') ? 'image/png' : n.endsWith('.json') ? 'application/json' : n.endsWith('.html') ? 'text/html;charset=utf-8' : 'image/svg+xml;charset=utf-8');
  const writeFile = async (f: OutFile): Promise<void> => {
    await ctx.io.write(f.name, f.text, mimeOf(f.name));
    for (const e of f.extras) await ctx.io.write(e.name, e.data, 'image/png');
  };
  if (files.length === 1 && !multi) {
    const f = files[0]!;
    await writeFile(f);
    const d = f.data;
    return {
      ok: true,
      value: { file: f.name, region: d.regionText, issues: d.pins.length, withoutPin: d.noPin, bytes: f.text.length, look: f.look, shapes: d.footStats.drawn, elements: d.footStats.input, filter: d.filtered ? d.filterText : 'none', types: Object.fromEntries(d.byType), files: list, count: 1, ...(d.dispatch ? { dispatch: d.dispatch } : {}), ...(f.pictures ? { rendered: f.pictures } : {}), ...(images ? { images: f.extras.map((e) => e.name) } : {}), ...(sinceTotals ? { since: sinceTotals } : {}) },
      summary: `Wrote ${f.name}${images ? ` and ${images} PNG file${images === 1 ? '' : 's'}` : ''}: ${d.pins.length} issue${d.pins.length === 1 ? '' : 's'}, ${d.regionLabel}, ${(f.text.length / 1024).toFixed(0)} KB${sinceLine}`,
      facts: { issues: d.pins.length, bytes: f.text.length, shapes: d.footStats.drawn, format: f.format, gps: f.gps, look: f.look },
    };
  }
  const index = buildIndexHtml({ title: `${src.modelName} · issues overhead views`, modelName: src.modelName, date: run.date, rows: files.map((f) => f.row), ...(run.since ? { sinceDate: run.since.made.slice(0, 10) } : {}) });
  const enc = new TextEncoder();
  // the baseline of the next pack: what these pages show of each issue (batch only)
  const state = batch ? stateText(buildState(files.map((f) => ({ file: f.name, entries: f.entries })), src.modelName, run.date)) : null;
  let where: string;
  if (ctx.host === 'viewer') {
    // several files in the viewer: one zip, one download
    const { writeZip } = await import('../bcf/zip');
    const zip = await writeZip([...files.map((f) => ({ name: f.name, data: enc.encode(f.text) })), { name: 'index.html', data: enc.encode(index) }, ...(state ? [{ name: STATE_FILE, data: enc.encode(state) }] : [])]);
    where = zipName ? `${slugBase(zipName)}.zip` : `${slugBase(src.modelName)}-issues-${slugBase(label)}.zip`;
    await ctx.io.write(where, zip, 'application/zip');
  } else {
    for (const f of files) await writeFile(f);
    await ctx.io.write('index.html', index, 'text/html;charset=utf-8');
    if (state) await ctx.io.write(STATE_FILE, state, 'application/json');
    where = 'index.html';
  }
  return {
    ok: true,
    value: { file: where, index: 'index.html', files: list, count: files.length, issues, bytes: total, ...(files.some((f) => f.row.dispatch) ? { tasks: files.reduce((a, f) => a + (f.row.dispatch?.tasks ?? 0), 0) } : {}), ...(images ? { images } : {}), ...(sinceTotals ? { since: sinceTotals } : {}) },
    summary: `Wrote ${files.length} files${images ? `, ${images} PNG files` : ''} and index.html${state ? ` and ${STATE_FILE}` : ''}: ${issues} issue${issues === 1 ? '' : 's'} in all, ${(total / 1024).toFixed(0)} KB${ctx.host === 'viewer' ? ` (one zip, ${where})` : ''}${sinceLine}`,
    facts: { files: files.length, issues, bytes: total },
  };
}

const slugBase = (s: string): string => s.replace(/\.[a-z0-9]+$/i, '').replace(/[^\w.-]+/g, '-').replace(/^-+|-+$/g, '') || 'model';

/** Read the baseline of `since` into the run. Returns an outcome only on failure. */
async function attachSince(run: Run, ref: { $file: string } | undefined, changedOnly: boolean | undefined): Promise<OpOutcome | null> {
  if (changedOnly && !ref) return fail('bad_params', 'changedOnly: needs since, the issues-state.json of an earlier pack to compare with (on the command line --since FILE|DIR)');
  if (changedOnly !== undefined) run.changedOnly = changedOnly;
  if (!ref) return null;
  let f;
  try { f = await run.ctx.io.read(ref); } catch (e) { return fail('bad_params', `since: could not read the earlier issues-state.json: ${e instanceof Error ? e.message : 'error'}`); }
  try { run.since = parseState(new TextDecoder('utf-8').decode(f.bytes)); } catch (e) { return asError(e); }
  run.listed = new Set(run.src.issues(run.filter).topics.map((t) => issueKey(t)));
  if (run.since.model && run.since.model !== run.src.modelName) run.ctx.log?.(`[overhead] since: the earlier pack was made from ${run.since.model}, this one from ${run.src.modelName}; comparing the issues anyway`);
  return null;
}

export const issuesOverhead: OpImpl<IssuesOverheadParams> = {
  async execute(ctx, p): Promise<OpOutcome> {
    if (p.changedOnly && !p.since) return fail('bad_params', 'changedOnly: needs since, the issues-state.json of an earlier pack to compare with (on the command line --since FILE|DIR)');
    const run = await startRun(ctx, p.filter !== false);
    if (!('files' in run)) return run;
    const sb = await attachSince(run, p.since, undefined);
    if (sb) return sb;
    const bad = await renderJob(run, p);
    if (bad) return bad;
    const split = !!(p.splitBy ?? '').trim();
    // a split run is a pack: it writes issues-state.json too, the baseline of the next one
    return finishRun(run, p.splitBy ?? p.region ?? 'model', split, undefined, split);
  },
};

export const issuesOverheadBatch: OpImpl<IssuesOverheadBatchParams> = {
  async execute(ctx, p): Promise<OpOutcome> {
    let jobs: Job[];
    try {
      if (p.jobs && p.jobsFile) return fail('bad_params', 'give jobs or jobsFile, not both');
      if (p.jobsFile) {
        let f;
        try { f = await ctx.io.read(p.jobsFile); } catch (e) { return fail('bad_params', `Could not read the job file: ${e instanceof Error ? e.message : 'error'}`); }
        jobs = parseJobs(new TextDecoder('utf-8').decode(f.bytes));
      } else if (p.jobs) jobs = parseJobs(p.jobs);
      else return fail('bad_params', 'jobs: give the list of jobs, or --param jobsFile=jobs.json');
    } catch (e) { return asError(e); }
    if (p.changedOnly && !p.since) return fail('bad_params', 'changedOnly: needs since, the issues-state.json of an earlier pack to compare with (on the command line --since FILE|DIR)');
    const run = await startRun(ctx, p.filter !== false, p.render === true, p);
    if (!('files' in run)) return run;
    const sb = await attachSince(run, p.since, p.changedOnly);
    if (sb) return sb;
    for (const [i, job] of jobs.entries()) {
      const bad = await renderJob(run, { ...job, name: job.name ?? `job${i + 1}` });
      if (bad) return bad.ok ? bad : { ok: false, error: { ...bad.error, message: `jobs[${i}]${job.name ? ` (${job.name})` : ''}: ${bad.error.message}` } };
    }
    return finishRun(run, 'batch', true, p.zipName, true);
  },
};

export { SubsetError, regionText };
