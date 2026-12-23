// Overhead view: everything the plan says, as data (`OverheadData`): the footprints, the grid, the partition outlines, the pins with their
// numbers and colours, the legend and the counts. The SVG and the HTML are written from it (overheadSvg.ts); the viewer view draws the
// same data. Pure: the viewer and `xray run` give it an `OverheadSource`. Tested in tests/issues-overhead.test.ts.
//
// Privacy: a pin carries number, type, status, priority, title, place and the chosen properties. Never comments, authors, labels or
// links. The assignee only with `people` (the Issues panel's assignee opt-in). A property that a template marks private (a `person`
// property is private unless the template says otherwise) is dropped from the table even when it is asked for. With `detail` (the HTML
// pages' properties panel) the data also holds `details`: description, dates, property sets and the like, under the rules of
// overheadDetail.ts (no person, no secret without the opt-in).

import type { LegendEntry, FieldTopic } from './fieldTypes';
import type { PartitionSet } from '../partition/types';
import type { SceneModel } from '../types';
import { captionBeyondNumber, captionPriority, captionText } from './issueCaption';
import { DEFAULT_MAX_RECTS, prepareFootprints } from './overheadFootprints';
import type { FootStats, PreparedPlan, Rect } from './overheadFootprints';
import { buildShapes, shapeNote } from './overheadShapes';
import type { ShapeSet } from './overheadShapes';
import type { PlanHulls } from './overheadHull';
import { cellExtents, placeText, regionText, resolveRegion, withQuad, withRect } from './overheadRegion';
import type { GridArea } from './overheadGrid';
import type { Region, RegionSpec } from './overheadRegion';
import { pinStyle } from './fieldStyle';
import { geoOf, planToLatLon } from './overheadGps';
import type { OverheadGeo } from './overheadGps';
import type { Georef } from '../map/geo';
import { LEVEL_CUT, cutHeight } from './overheadLook';
import { fadedElements, liveSeeThrough } from './overheadSeeThrough';
import { cutPass } from './walkCut';
import { levelOfZ } from './fieldLevel';
import type { Look } from './overheadLook';
import { displayModelName } from './modelTitle';
import { pinDetail } from './overheadDetail';
import { contextGroup, needsContext, shapesExtent } from './overheadContext';
import { tidyOutlines } from './overheadLabels';
import type { PinDetail } from './overheadDetail';
import { payloadOf } from './overheadPayload';
import type { PagePayload } from './overheadPayload';
import type { DispatchRole } from './overheadDispatch';
import { applyWalk } from './overheadWalk';
import type { DispatchData, WalkSettings } from './overheadWalk';
import { modelOfElement, sceneModels } from './modelFiles';
import { typeLabel } from './typeWords';

export interface OverheadIssueSet {
  /** The issues in scope. With the filter on: those that pass it, pin rules and legend hiding included, are the ones with a colour. */
  topics: readonly FieldTopic[];
  /** Guid -> colour of the pins that show. A topic without an entry is not drawn. */
  colours: ReadonlyMap<string, string>;
  legend: readonly LegendEntry[];
  /** "Pins by Type". */
  legendBy: string;
  /** The filter in words, for the title block. */
  filterText: string;
}

export interface OverheadSource {
  modelName: string;
  /** The names of the model files (the public payload lists them); absent: the model name alone. */
  modelFiles?: readonly string[];
  scene: SceneModel;
  partition: PartitionSet | null;
  /** The section box in the viewer frame, when one is on. */
  box: readonly [number, number, number, number, number, number] | null;
  /** The issues to draw: `filter` true takes the filter and the pin rules of the Issues panel, false takes every issue. */
  issues(filter: boolean): OverheadIssueSet;
  /** Is `Set.Prop` private (never exported)? */
  isPrivate(set: string, prop: string): boolean;
  /** The assignee column is allowed (the opt-in of the Issues panel). */
  people: boolean;
  /** The pin number shown for a topic. */
  numberOf(t: FieldTopic): number;
  /** Where the model is on Earth (the map's location: the file's own or the one set by hand), or null. Enables the GPS export. */
  georef?: Georef | null;
  /** The line that says where `georef` comes from ("From IfcSite", "Manual"). */
  geoStatus?: string;
  /** The outlines of the elements seen from above (overheadHull.ts), or null when the source keeps no mesh: the plan then draws bounds rectangles. */
  hulls?(): PlanHulls | null;
  /** The triangles of the loaded model (viewer frame), for the interactive 3D model of a field page (overheadModel3d.ts); absent where the source keeps none. */
  geometry?(): import('../cleanup/simplify/types').GeometrySource | null;
  /** The flattened photos of issues as small JPEGs (the `photos` export). Called only when the export asks for photos. */
  photoShots?(guids: readonly string[]): Promise<import('./overheadPhotos').PhotoShots>;
  /** The 4D plan of the 4D tab (the `progress` export without a plan file), or null when none is built. */
  progressPlan?(): import('../schedule/types').FourDPlan | null;
}

export interface OverheadOptions {
  region: RegionSpec;
  /** A rectangle dragged in the view, plan frame, on top of the region. */
  rect?: Rect | null;
  /** How the label names `rect` (default "selected area"; the `bbox` parameter gives "area x0, y0 to x1, y1 m"). */
  rectLabel?: string;
  /** An area between grid lines (the `grid` parameter), applied on top of the region before `rect`. */
  gridArea?: GridArea;
  filter: boolean;
  grid?: boolean;
  units?: boolean;
  cells?: boolean;
  /** Property columns for the table, `Set.Prop`. */
  props?: readonly string[];
  maxRects?: number;
  date?: Date;
  /** The style of the plan (default solid). `cutaway` draws only what starts below the cut. */
  look?: Look;
  /** See-through: what is faded and how (default: the studio's mode when it is there, else the shell at 0.2 opacity and 0.8 colour loss). */
  seeThrough?: import('./overheadSeeThrough').ExportSeeThrough;
  /** Cutaway: the cut elevation (IFC z, metres); default the highest issue + 1.5 m. */
  cut?: number | null;
  /** A title that replaces the default one. */
  title?: string;
  /** The subset in words, shown in the title block. */
  subsetText?: string;
  /** Also what the properties panel of an HTML page shows of each pin (`OverheadData.details`). Off: the data holds no description, dates or property sets. */
  detail?: boolean;
  /** With `detail`: the links of each issue (format 2) in the panel. Default true. */
  links?: boolean;
  /** What the caption next to each pin says (issueCaption.ts); absent or null: no captions. */
  captions?: import('./issueCaption').CaptionSpec | null;
  /** Also the per-issue part of the public payload of the page (`OverheadData.payload`, overheadPayload.ts). Off: the pages carry no `xray-issues` block. Default: on with `detail` (the properties panel reads its data from that block). Every page the operators and the viewer write has it. */
  payload?: boolean;
  /** Dispatch mode: the role of each issue of the page (overheadDispatch.ts). The pins then carry `role`, tasks come first in the table and the opportunistic issues follow by distance. With `walk` the pins are ordered by walking route and carry the step, the work estimate and the clock (overheadWalk.ts). */
  dispatch?: { roles: ReadonlyMap<string, DispatchRole>; radius: number; levels: 'same' | 'all'; walk?: WalkSettings };
}

export interface OverheadPin {
  n: number;
  guid: string;
  /** IFC frame, metres. */
  x: number;
  y: number;
  /** Latitude and longitude, degrees, when the model has a location. */
  lat?: number;
  lon?: number;
  colour: string;
  /** The legend entry of the colour. */
  group: string;
  type: string;
  status: string;
  priority: string;
  /** Dispatch mode: a task (drawn large, solid) or an opportunistic issue (small, light, "if time"). */
  role?: 'task' | 'opportunistic';
  /** Opportunistic: the plan distance in metres to the nearest task, and that task's pin number. */
  distance?: number;
  nearTask?: number;
  /** Walking order only (overheadRoute.ts): the step of the route from its task, the plan metres of the leg to here, the walking minutes of it, the clock on arrival, the work estimate. */
  walkStep?: number;
  walkLeg?: number;
  walkMinutes?: number;
  atMinute?: number;
  beyondBudget?: boolean;
  estimate?: import('./overheadRoute').Estimate;
  /** With several models loaded together: the file of the element the issue is anchored to (empty when it has none). */
  model?: string;
  /** The name of the issue's level (empty without one): what "same level" in Nearby compares. */
  level?: string;
  /** The storey of the issue as a person reads it: its own level, else the storey its pin height falls in (empty without storeys). Shown in tags and the 3D level buttons; Nearby compares `level` only. */
  levelAt?: string;
  title: string;
  /** The short text next to the pin (number, identifier, tags, a chosen field, the title), when the export asks for captions. */
  caption?: string;
  /** Higher is placed first when captions crowd (selected and open issues, urgent ones). */
  capRank?: number;
  place: string;
  assignee: string;
  /** One cell per entry of `propNames`. */
  props: string[];
}

/** `label` is empty when the plan keeps the outline but not its text (overheadLabels.ts). `z`: the heights (IFC metres) of the cell's members, when known. */
export interface OverheadOutline { kind: 'unit' | 'cell'; label: string; rect: Rect; z?: [number, number] }
export interface OverheadAxis { tag: string; a: [number, number]; b: [number, number] }

/** The plan of one level: cut `cutZ` (IFC z, metres), floor at `z`. `pins`: the pin numbers that stand on it. */
export interface OverheadLevelPlan { level: string; z: number; cutZ: number; pins: number[]; shapes: ShapeSet }

export interface OverheadData {
  modelName: string;
  regionLabel: string;
  regionSlug: string;
  regionText: string;
  filterText: string;
  filtered: boolean;
  date: Date;
  /** The plan rectangle shown. */
  bounds: Rect;
  /** The plan: the elements as coloured outlines seen from above, painted low to high. */
  shapes: ShapeSet;
  footStats: FootStats;
  footNote: string;
  grid: OverheadAxis[];
  outlines: OverheadOutline[];
  pins: OverheadPin[];
  /** Dispatch mode: how many tasks and opportunistic issues the page has, and the settings. */
  dispatch?: DispatchData;
  /** The model files, when there are several (then each pin names its own): absent for one model. */
  models?: string[];
  /** Legend entries with the pins of this region only (empty groups left out). */
  legend: Array<{ label: string; colour: string; count: number }>;
  legendBy: string;
  byType: Array<[string, number]>;
  /** Issues of the region with no pin, so not on the plan or in the table. */
  noPin: number;
  propNames: string[];
  /** Properties that were asked for and left out as private or unknown. */
  droppedProps: string[];
  people: boolean;
  /** Degrees counter-clockwise from the top of the plan to true north. */
  northDeg: number;
  /** The place of the plan on Earth, when the model has one. */
  geo?: OverheadGeo;
  /** IFC z range (metres) of what the plan draws and of the pins: the 3D picture of the region frames it. */
  zRange: [number, number] | null;
  /** The pin point of each pin, IFC frame, metres (x, y, z) by pin number: where the 3D pictures put their numbers. */
  pinZ: Record<number, number>;
  /** The floor elevation (IFC metres) of the level of each pin that has one, by pin number (the cutaway cuts each issue's picture just above it). */
  pinLevelZ: Record<number, number>;
  /** The look the plan is drawn in. */
  look: Look;
  /** The look is see-through: how faded the faded shapes are. */
  seeThrough?: { opacity: number; desaturate: number };
  /** Cutaway: the elevation of the cut (IFC z, metres), else null. */
  cutZ: number | null;
  /** Cutaway with the levels of the issues known (two or more): the plan of each level, cut just above its floor, lowest first. `shapes` is the first. */
  levels?: OverheadLevelPlan[];
  /** With `levels`: the index of the level the page shows first, the one with most issues (the lowest of equals). */
  levelFirst?: number;
  /** How many drawn shapes are elements an issue is anchored to. */
  anchored: number;
  /** A title that replaces the default one of the title block and the page. */
  title?: string;
  /** The subset in words (where, near, group), for the title block; absent for the whole region. */
  subsetText?: string;
  /** By pin number: what the properties panel shows of the issue. Only when asked for (`detail`), and only for the pins of this data. */
  details?: Record<number, PinDetail>;
  /** Only with the `progress` export: the activities of the 4D plan and the ones near each pin (overheadProgress.ts). */
  progress?: import('./overheadProgress').PageProgress;
  /** The page lets a crew mark issues done or constrained (the `updates` export parameter). */
  updates?: import('./overheadUpdates').PageUpdates;
  /** Only with `since`: what is new, changed and no longer listed compared with an earlier pack (overheadSince.ts). Without it the pages are as they always were. */
  since?: import('./overheadSince').SinceInfo;
  /** Only with the `payload` option: what the public block `xray-issues` of the page says of each issue (overheadPayload.ts). */
  payload?: PagePayload;
}

/** The most outlines of one kind: the cells with the most members first. */
const MAX_OUTLINES = 40;
const MAX_AXES = 120;

export function northOf(scene: SceneModel): number {
  const t = scene.siteGeo?.trueNorth;
  return typeof t === 'number' && Number.isFinite(t) ? t : 0;
}

function pad(r: Rect): Rect {
  const w = r[2] - r[0];
  const h = r[3] - r[1];
  const m = Math.max(2, 0.04 * Math.max(w, h));
  return [r[0] - m, r[1] - m, r[2] + m, r[3] + m];
}

const hits = (a: Rect, b: Rect): boolean => !(a[2] < b[0] || a[0] > b[2] || a[3] < b[1] || a[1] > b[3]);

/** Resolve a property name against the issues: exact `Set.Prop` first, then a bare name that only one set has. */
function resolveProps(topics: readonly FieldTopic[], asked: readonly string[], isPrivate: (s: string, p: string) => boolean): { names: string[]; dropped: string[] } {
  const keys = new Map<string, [string, string]>();
  for (const t of topics) {
    const ps = t.field?.psets;
    if (!ps) continue;
    for (const s in ps) for (const p in ps[s]!) keys.set(`${s}.${p}`.toLowerCase(), [s, p]);
  }
  const names: string[] = [];
  const dropped: string[] = [];
  for (const a of asked) {
    const l = a.trim().toLowerCase();
    if (!l) continue;
    let hit = keys.get(l);
    if (!hit) {
      const short = [...keys.entries()].filter(([k]) => k.endsWith(`.${l}`));
      if (short.length === 1) hit = short[0]![1];
    }
    if (!hit || isPrivate(hit[0], hit[1])) { dropped.push(a); continue; }
    const name = `${hit[0]}.${hit[1]}`;
    if (!names.includes(name)) names.push(name);
  }
  return { names, dropped };
}

export function buildOverhead(src: OverheadSource, o: OverheadOptions, plan?: PreparedPlan): OverheadData {
  const shift = src.scene.originShift ?? [0, 0, 0];
  const prep = plan ?? prepareFootprints(src.scene.elements, shift);
  let region: Region = resolveRegion(o.region, { scene: src.scene, partition: src.partition, box: src.box }, prep);
  if (o.gridArea) region = withQuad(region, o.gridArea, prep);
  if (o.rect) region = withRect(region, o.rect, prep, o.rectLabel);
  const set = src.issues(o.filter);

  // the issues of the region that have a pin and show
  const inRegion = set.topics.filter((t) => set.colours.has(t.guid) && region.issue(t));
  const placed = inRegion.filter((t) => t.pin);
  const noPin = inRegion.length - placed.length;
  const { names: propNames, dropped } = resolveProps(placed, o.props ?? [], src.isPrivate);

  const colourGroup = new Map<string, string>();
  for (const e of set.legend) if (!colourGroup.has(e.colour)) colourGroup.set(e.colour, e.label);
  const models = sceneModels(src.scene);
  const several = models.length > 1;
  const geo = src.georef ? geoOf(src.georef, shift, src.geoStatus ?? 'Location of the model') : undefined;
  const pins: OverheadPin[] = placed.map((t): OverheadPin => ({
    n: src.numberOf(t),
    guid: t.guid,
    x: t.pin!.position[0],
    y: t.pin!.position[1],
    ...(geo ? (() => { const [lat, lon] = planToLatLon(geo, t.pin!.position[0], t.pin!.position[1]); return { lat: Math.round(lat * 1e7) / 1e7, lon: Math.round(lon * 1e7) / 1e7 }; })() : {}),
    colour: set.colours.get(t.guid)!,
    group: colourGroup.get(set.colours.get(t.guid)!) ?? '',
    type: typeLabel(t.topicType),
    status: t.topicStatus,
    priority: t.priority ?? '',
    ...(several ? { model: modelOfElement(src.scene, t.pin!.elementGuid) ?? '' } : {}),
    ...(() => {
      const r = o.dispatch?.roles.get(t.guid);
      if (!r) return {};
      const near = r.nearTask ? set.topics.find((x) => x.guid === r.nearTask) : undefined;
      return { role: r.role, ...(r.distance !== undefined ? { distance: r.distance } : {}), ...(near ? { nearTask: src.numberOf(near) } : {}) };
    })(),
    level: t.field?.level?.name?.trim() ?? '',
    levelAt: t.field?.level?.name?.trim() || (typeof t.pin!.position[2] === 'number' ? levelOfZ(src.scene.storeys ?? [], t.pin!.position[2])?.name?.trim() ?? '' : ''),
    title: t.title,
    ...(o.captions ? (() => { const n = src.numberOf(t); const c = captionText(t, n, o.captions, { isPrivate: src.isPrivate }); return c && captionBeyondNumber(c, n) ? { caption: c, capRank: captionPriority({ open: !/closed|resolved|done/i.test(t.topicStatus), priority: t.priority ?? '', n }) } : {}; })() : {}),
    place: placeText(t),
    assignee: src.people ? (t.assignedTo ?? '') : '',
    props: propNames.map((k) => {
      const dot = k.indexOf('.');
      const v = t.field?.psets?.[k.slice(0, dot)]?.[k.slice(dot + 1)];
      return v === undefined ? '' : String(v);
    }),
  })).sort((a, b) => (o.dispatch ? (a.role === 'task' ? 0 : 1) - (b.role === 'task' ? 0 : 1) || (a.distance ?? 0) - (b.distance ?? 0) : 0) || a.n - b.n);

  // walking order: the routes are made from the pins that are on this page (a bbox or changedOnly may have left some out)
  const roles = { tasks: pins.filter((p) => p.role === 'task').length, opportunistic: pins.filter((p) => p.role === 'opportunistic').length };
  const walked = o.dispatch?.walk ? applyWalk(pins, placed, src, o.dispatch.walk, !(o.dispatch.radius > 0)) : null;

  // the rectangle: the dragged one, else the elements of the region and the pins
  let rect: Rect | null = o.rect ? region.footprint : null;
  if (!rect) {
    rect = region.footprint ? [...region.footprint] as Rect : null;
    for (const p of pins) {
      if (!rect) rect = [p.x, p.y, p.x, p.y];
      else {
        if (p.x < rect[0]) rect[0] = p.x;
        if (p.y < rect[1]) rect[1] = p.y;
        if (p.x > rect[2]) rect[2] = p.x;
        if (p.y > rect[3]) rect[3] = p.y;
      }
    }
    rect = rect ? pad(rect) : [0, 0, 10, 10];
  }
  const bounds = rect;
  // the heights (IFC z, metres) of the elements that are drawn here: the 3D picture of the region frames this box
  let zLo = Infinity;
  let zHi = -Infinity;
  for (let i = 0; i < prep.n; i++) {
    if (prep.kind[i] === 255 || !region.element(i)) continue;
    if (prep.rect[i * 4 + 2]! < bounds[0] || prep.rect[i * 4]! > bounds[2] || prep.rect[i * 4 + 3]! < bounds[1] || prep.rect[i * 4 + 1]! > bounds[3]) continue;
    if (prep.z[i * 2]! < zLo) zLo = prep.z[i * 2]!;
    if (prep.z[i * 2 + 1]! > zHi) zHi = prep.z[i * 2 + 1]!;
  }
  for (const p of pins) {
    const t = placed.find((x) => x.guid === p.guid);
    const z = t?.pin?.position[2];
    if (z !== undefined) { zLo = Math.min(zLo, z); zHi = Math.max(zHi, z); }
  }
  const zRange: [number, number] | null = Number.isFinite(zLo) && Number.isFinite(zHi) ? [zLo, zHi] : null;

  const maxOpt = o.maxRects !== undefined ? { maxRects: o.maxRects } : {};
  const hulls = src.hulls?.() ?? null;
  const look: Look = o.look ?? 'solid';
  const pinZs = placed.map((t) => t.pin?.position[2]).filter((z): z is number => typeof z === 'number');
  const cutZ = look === 'cutaway' ? cutHeight(pinZs, o.cut) : null;
  // the elements the issues are anchored to (by the plan index = the index in the scene's elements)
  const anchoredSet = new Set<number>();
  if (look !== 'solid') {
    const byGuid = new Map<string, number>();
    const want = new Set(placed.map((t) => t.pin?.elementGuid?.replace(/~\d+$/, '')).filter((g): g is string => !!g));
    if (want.size) src.scene.elements.forEach((e, i) => { if (e.globalId && want.has(e.globalId)) byGuid.set(e.globalId, i); });
    for (const g of want) { const i = byGuid.get(g); if (i !== undefined) anchoredSet.add(i); }
  }
  // see-through: what the plan fades (the outside of the building by the studio's target), never the elements of the issues
  const seeCfg = look === 'seethrough' ? o.seeThrough ?? liveSeeThrough() : null;
  const faded = seeCfg ? fadedElements(src.scene.elements, src.scene.relations?.hosts, seeCfg, anchoredSet, src.scene.relations?.parts) : undefined;
  let built = buildShapes(prep, hulls, shift, bounds, region.element, { ...maxOpt, anchored: anchoredSet, ...(faded ? { faded } : {}), cut: cutZ, layered: look === 'cutaway' });
  // the level of each pin: its floor elevation (the issue's own level, else the storey its height falls in)
  const pinLevelZ: Record<number, number> = {};
  const levelGroups = new Map<number, { level: string; z: number; pinZ: number[]; pins: number[] }>();
  for (const t of placed) {
    const z = t.pin?.position[2];
    const l = t.field?.level?.elevation !== undefined ? { name: t.field.level.name?.trim() ?? '', elevation: t.field.level.elevation } : typeof z === 'number' ? levelOfZ(src.scene.storeys ?? [], z) : null;
    if (!l || l.elevation === undefined || typeof z !== 'number') continue;
    const n = src.numberOf(t);
    pinLevelZ[n] = l.elevation;
    const k = Math.round(l.elevation * 100);
    const g = levelGroups.get(k) ?? { level: l.name, z: l.elevation, pinZ: [], pins: [] };
    g.pinZ.push(z);
    g.pins.push(n);
    levelGroups.set(k, g);
  }
  // cutaway (no explicit cut height): the plan of each level the issues are on, cut LEVEL_CUT above its floor (or just above its highest pin), the floor slab and the
  // walls of that level only
  let levels: OverheadLevelPlan[] | undefined;
  if (look === 'cutaway' && levelGroups.size && (o.cut === undefined || o.cut === null)) {
    const plans = [...levelGroups.values()].sort((a, b) => a.z - b.z).map((g) => {
      const cut = Math.max(g.z + LEVEL_CUT, ...g.pinZ.map((z) => z + 0.3));
      const slice = cutPass(prep, g.z, cut - g.z);
      const b = buildShapes(prep, hulls, shift, bounds, (i) => region.element(i) && slice(i), { ...maxOpt, anchored: anchoredSet, layered: true });
      return { level: g.level, z: g.z, cutZ: cut, pins: g.pins.sort((a, b2) => a - b2), shapes: b.shapes, stats: b.stats };
    });
    built = { shapes: plans[0]!.shapes, stats: plans[0]!.stats };
    if (plans.length > 1) levels = plans.map(({ stats: _s, ...rest }) => rest);
  }
  // a cutaway that leaves the footprint bare (a model of proxies, parts and members where the cut level holds few walls and slabs): the other
  // building elements go under it as light outlines, so that the building is recognisable and the pins stand on something (overheadContext.ts)
  if (look === 'cutaway') {
    const foot = region.footprint ?? bounds;
    const under = (drawn: (i: number) => boolean, set: ShapeSet): { set: ShapeSet; n: number } => {
      if (!needsContext(shapesExtent(set), foot, pins)) return { set, n: 0 };
      const g = buildShapes(prep, hulls, shift, bounds, (i) => prep.ctx[i] === 1 && region.element(i) && !drawn(i), { maxRects: Math.min(maxOpt.maxRects ?? DEFAULT_MAX_RECTS, 2500) });
      const grp = contextGroup(g.shapes.groups);
      return grp ? { set: { ...set, groups: [grp, ...set.groups] }, n: grp.count } : { set, n: 0 };
    };
    if (levels) {
      const lv = levels.map((l) => {
        const slice = cutPass(prep, l.z, l.cutZ - l.z);
        const r = under((i) => slice(i), l.shapes);
        return { ...l, shapes: r.set, n: r.n };
      });
      levels = lv.map(({ n: _n, ...rest }) => rest);
      built = { shapes: levels[0]!.shapes, stats: { ...built.stats, ...(lv[0]!.n ? { context: lv[0]!.n } : {}) } };
    } else {
      const r = under((i) => cutZ === null || prep.z[i * 2]! < cutZ, built.shapes);
      built = { shapes: r.set, stats: { ...built.stats, ...(r.n ? { context: r.n } : {}) } };
    }
  }
  // the level the page shows first: the one with most issues
  let levelFirst: number | undefined;
  if (levels) {
    let n = 0;
    levels.forEach((l, i) => { if (l.pins.length > n) { n = l.pins.length; levelFirst = i; } });
  }

  // grid axes inside the rectangle
  const grid: OverheadAxis[] = [];
  if (o.grid) {
    for (const g of src.scene.spatial?.grids ?? []) {
      for (const ax of [...g.u, ...g.v]) {
        const box: Rect = [Math.min(ax.a[0], ax.b[0]), Math.min(ax.a[1], ax.b[1]), Math.max(ax.a[0], ax.b[0]), Math.max(ax.a[1], ax.b[1])];
        if (hits(box, bounds) && grid.length < MAX_AXES) grid.push({ tag: ax.tag, a: [ax.a[0], ax.a[1]], b: [ax.b[0], ax.b[1]] });
      }
    }
  }

  // partition outlines: the unit and cell schemes of the path
  let outlines: OverheadOutline[] = [];
  const outline = (role: 'unit' | 'cell'): void => {
    const s = src.partition?.schemes.find((x) => x.role === role && x.inPath) ?? src.partition?.schemes.find((x) => x.role === role);
    if (!s) return;
    const ext = cellExtents(s, prep);
    for (const [ci, c] of [...s.cells.entries()].sort((a, b) => b[1].count - a[1].count || a[0] - b[0])) {
      const box = ext[ci];
      if (!box || c.retired || !c.count || outlines.length >= MAX_OUTLINES * 2) continue;
      const r: Rect = [box[0], box[1], box[3], box[4]];
      if (hits(r, bounds) && outlines.filter((x) => x.kind === role).length < MAX_OUTLINES) outlines.push({ kind: role, label: c.name, rect: r, ...(Number.isFinite(box[2]) && Number.isFinite(box[5]) ? { z: [box[2], box[5]] as [number, number] } : {}) });
    }
  };
  if (o.units) outline('unit');
  if (o.cells) outline('cell');
  // a whole-model plan keeps the cells of one storey and no element names as labels; labels that collide are dropped (overheadLabels.ts)
  outlines = tidyOutlines(outlines, { whole: o.region.kind === 'model' && !o.rect, bounds, storeys: src.scene.storeys ?? [], pinZ: pinZs });

  // legend: the entries of the pins that are here
  const counts = new Map<string, number>();
  for (const p of pins) counts.set(p.colour, (counts.get(p.colour) ?? 0) + 1);
  const seen = new Set<string>();
  const legend: OverheadData['legend'] = [];
  for (const e of set.legend) {
    const n = counts.get(e.colour) ?? 0;
    if (n && !seen.has(e.colour)) { seen.add(e.colour); legend.push({ label: e.label, colour: e.colour, count: n }); }
  }
  const byTypeMap = new Map<string, number>();
  for (const p of pins) byTypeMap.set(p.type, (byTypeMap.get(p.type) ?? 0) + 1);

  return {
    modelName: displayModelName(src.modelName),
    regionLabel: region.label,
    regionSlug: region.slug,
    regionText: `${regionText(o.region)}${o.gridArea ? `+${o.gridArea.slug}` : ''}${o.rect ? '+area' : ''}`,
    filterText: set.filterText,
    filtered: o.filter,
    date: o.date ?? new Date(),
    bounds,
    shapes: built.shapes,
    footStats: built.stats,
    footNote: shapeNote(built.stats, !!hulls),
    grid,
    outlines,
    pins,
    ...(o.dispatch ? { dispatch: { ...roles, radius: o.dispatch.radius, levels: o.dispatch.levels, ...(walked ?? {}) } } : {}),
    ...(several ? { models: [...models] } : {}),
    legend,
    legendBy: set.legendBy,
    byType: [...byTypeMap.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])),
    noPin,
    propNames,
    droppedProps: dropped,
    people: src.people,
    zRange,
    look,
    ...(seeCfg ? { seeThrough: { opacity: seeCfg.opacity, desaturate: seeCfg.desaturate } } : {}),
    cutZ,
    anchored: built.shapes.groups.reduce((a, g) => a + (g.anchor ? g.count : 0), 0),
    pinZ: Object.fromEntries(pins.map((p) => [p.n, placed.find((x) => x.guid === p.guid)?.pin?.position[2] ?? 0])),
    pinLevelZ,
    ...(levels ? { levels, ...(levelFirst ? { levelFirst } : {}) } : {}),
    northDeg: src.georef ? src.georef.rotation : northOf(src.scene),
    ...(geo ? { geo } : {}),
    ...(o.title ? { title: o.title } : {}),
    ...(o.subsetText ? { subsetText: o.subsetText } : {}),
    ...(o.detail ? { details: Object.fromEntries(placed.map((t) => [src.numberOf(t), pinDetail(t, src.people, src.isPrivate, o.links !== false)])) } : {}),
    ...((o.payload ?? o.detail) ? { payload: payloadSet(src, o, placed, pins, propNames) } : {}),
  };
}

/** The per-issue part of the public payload: the topics of the pins, under the same filters as the page (privacy: overheadPayload.ts). */
function payloadSet(src: OverheadSource, o: OverheadOptions, placed: readonly FieldTopic[], pins: readonly OverheadPin[], propNames: readonly string[]): PagePayload {
  const issues: PagePayload['issues'] = {};
  const byGuid = new Map(placed.map((t) => [t.guid, t]));
  for (const p of pins) {
    const t = byGuid.get(p.guid);
    if (!t) continue;
    const det = o.detail ? pinDetail(t, src.people, src.isPrivate, o.links !== false) : undefined;
    issues[p.n] = payloadOf(t, p, det, { people: src.people, isPrivate: src.isPrivate, propNames, links: o.links !== false });
  }
  return { issues, files: [...(src.modelFiles?.length ? src.modelFiles : [displayModelName(src.modelName)])] };
}

/** The issue set of a source that has no filter of its own (the command line): every issue, coloured by type. */
export function plainIssueSet(topics: readonly FieldTopic[], scene: SceneModel | null): OverheadIssueSet {
  const st = pinStyle(topics, 'type', new Set(), scene);
  return { topics, colours: st.colours, legend: st.legend, legendBy: 'Type', filterText: 'No filter (all issues)' };
}

/** `<model>-issues-<region>.<ext>`: the model name without its extension, safe characters only. */
export function overheadFileName(modelName: string, regionSlug: string, ext: 'svg' | 'html'): string {
  const m = displayModelName(modelName).replace(/[^\w.-]+/g, '-').replace(/^-+|-+$/g, '') || 'model';
  return `${m}-issues-${regionSlug}.${ext}`;
}
