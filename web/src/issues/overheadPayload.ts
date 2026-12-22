// The public payload of the issue pages: ONE versioned block that another app can read, `xray-issues-page/1`. Pure; tested in
// tests/issues-payload.test.ts. The format is described in docs-features/issue-pages-data.md and in public/schemas/xray-issues-page-1.schema.json.
//
//   HTML:  <script type="application/json" id="xray-issues" data-format="xray-issues-page/1">{...}</script>
//   SVG:   <metadata id="xray-issues" data-format="xray-issues-page/1">{...}</metadata>   (the same JSON, escaped as XML text)
//
// The block holds exactly what the page shows of each issue, no more (the same filters the page applies): no private property, a person only
// when the export opted in to people, no comments, no token or key, no source tree, no property index, never the position of a GPS device.
// Pictures are not copied: an image entry points (`ref`) at the element of the page that already holds the bytes.
//
// `buildOverhead` makes the per-issue part (`PagePayload`, from the topics: guid, key, typed values); the page builders add what depends on
// the page: the pictures, the "what is new" marks and the page header (`buildPayload`).

import type { FieldTopic, FieldValue } from './fieldTypes';
import type { OverheadData, OverheadPin } from './overheadModel';
import type { PinDetail } from './overheadDetail';
import { MAX_VALUE, shownSets } from './overheadDetail';
import { issueKey } from './overheadSince';
import { mayShowProp } from './personField';
import { typeOf } from './propsModel';
import type { ShotsData } from './overheadShotsPage';
import { RELEASE } from '../whatsnew/release';
import { escAttr, escText } from '../util/escape';

export const PAYLOAD_FORMAT = 'xray-issues-page/1';
export const PAYLOAD_ID = 'xray-issues';

export interface PayloadProp { set: string; name: string; value: FieldValue; type?: string; unit?: string }
export interface PayloadLink { label: string; kind: string; url: string }
export interface PayloadImage {
  id: string;
  kind: 'photo' | 'shot' | 'overview';
  /** `#<element id>` of the element that holds the bytes, with `/<json pointer>` after it when the element is a JSON block. */
  ref: string;
  mime: string;
  width: number;
  height: number;
  takenAt?: string;
  lat?: number;
  lon?: number;
  caption?: string;
}

/** What every page type shows of an issue (the table's cells and the pin). */
export interface PayloadCore {
  n: number;
  guid: string;
  key: string;
  source?: string;
  externalId?: string;
  title: string;
  type: string;
  status: string;
  priority?: string;
  level?: string;
  place?: string;
  /** Dispatch mode: `task` (the must-do issue) or `opportunistic` (near a task, "if time"). */
  role?: 'task' | 'opportunistic';
  /** Opportunistic: the plan distance in metres to the nearest task, and that task's `n`. */
  distance?: number;
  nearTask?: number;
  /** Walking order (overheadRoute.ts): see the schema. */
  walkStep?: number;
  walkLeg?: number;
  walkMinutes?: number;
  atMinute?: number;
  beyondBudget?: boolean;
  estimate?: { minutes: number; basis: 'issue' | 'proforma'; rule?: string };
  /** With several models: the file of the element the issue is anchored to. */
  model?: string;
  assignee?: string;
  position: { x: number; y: number; z: number };
  lat?: number;
  lon?: number;
  elements?: string[];
  /** The property columns of the table. */
  properties?: PayloadProp[];
}
/** What the properties panel adds (only on a page that has the panel). */
export interface PayloadMore {
  due?: string;
  created?: string;
  modified?: string;
  createdBy?: string;
  modifiedBy?: string;
  /** The place in the partitions other than the level ("Unit 20 › Bay C-D"). */
  area?: string;
  stage?: string;
  description?: string;
  properties?: PayloadProp[];
  links?: PayloadLink[];
}
/** The per-issue part kept in `OverheadData.payload`, by pin number. */
export interface PagePayload {
  issues: Record<number, { core: PayloadCore; more?: PayloadMore }>;
  /** The model files the issues are placed on. */
  files: string[];
  /** The page's own file name, when known (a batch run). */
  file?: string;
}

const r3 = (v: number): number => Math.round(v * 1000) / 1000;
const cutText = (s: string, n: number): string => (s.length > n ? `${s.slice(0, n - 1)}…` : s);
const valueOf = (v: FieldValue): FieldValue => (typeof v === 'string' ? cutText(v, MAX_VALUE) : v);
const prop = (set: string, name: string, value: FieldValue, type?: string, unit?: string): PayloadProp => ({ set, name, value: valueOf(value), ...(type ? { type } : {}), ...(unit ? { unit } : {}) });

/** The part of one issue that comes from its topic. `det`: what the panel shows of it (absent: the page has no panel). `propNames`: `Set.Prop` columns of the table. */
export function payloadOf(t: FieldTopic, p: OverheadPin, det: PinDetail | undefined, o: { people: boolean; isPrivate: (set: string, prop: string) => boolean; propNames: readonly string[]; links: boolean }): { core: PayloadCore; more?: PayloadMore } {
  const f = t.field;
  const pos = t.pin!.position;
  const element = t.pin?.elementGuid?.replace(/~\d+$/, '');
  // the columns of the table: typed, under the same filters as the panel (a private property, a person without the opt-in, a secret are left out)
  const columns: PayloadProp[] = [];
  for (const k of o.propNames) {
    const dot = k.indexOf('.');
    const set = k.slice(0, dot);
    const name = k.slice(dot + 1);
    const v = f?.psets?.[set]?.[name];
    const meta = f?.propMeta?.[set]?.[name];
    if (v === undefined || v === '' || !mayShowProp(set, name, v, o.people, o.isPrivate) || (!o.people && meta?.type === 'person')) continue;
    columns.push(prop(set, name, v, meta?.type ?? typeOf(v), meta?.unit));
  }
  const core: PayloadCore = {
    n: p.n,
    guid: t.guid,
    key: issueKey(t),
    ...(f?.source?.trim() ? { source: f.source.trim() } : {}),
    ...(f?.externalId?.trim() ? { externalId: f.externalId.trim() } : {}),
    title: t.title,
    type: p.type,
    status: p.status,
    ...(p.priority ? { priority: p.priority } : {}),
    ...(p.level ? { level: p.level } : {}),
    ...(p.place ? { place: p.place } : {}),
    ...(p.model ? { model: p.model } : {}),
    ...(p.role ? { role: p.role } : {}),
    ...(p.distance !== undefined ? { distance: p.distance } : {}),
    ...(p.nearTask !== undefined ? { nearTask: p.nearTask } : {}),
    ...(p.walkStep !== undefined ? { walkStep: p.walkStep } : {}),
    ...(p.walkLeg !== undefined ? { walkLeg: p.walkLeg } : {}),
    ...(p.walkMinutes !== undefined ? { walkMinutes: p.walkMinutes } : {}),
    ...(p.atMinute !== undefined ? { atMinute: p.atMinute } : {}),
    ...(p.beyondBudget ? { beyondBudget: true } : {}),
    ...(p.estimate ? { estimate: p.estimate } : {}),
    ...(o.people && t.assignedTo?.trim() ? { assignee: t.assignedTo.trim() } : {}),
    position: { x: r3(pos[0]), y: r3(pos[1]), z: r3(pos[2]) },
    ...(p.lat !== undefined && p.lon !== undefined ? { lat: p.lat, lon: p.lon } : {}),
    ...(element ? { elements: [element] } : {}),
    ...(columns.length ? { properties: columns } : {}),
  };
  if (!det) return { core };
  const sets: PayloadProp[] = [];
  for (const v of shownSets(t, o.people, o.isPrivate)) for (const r of v.rows) sets.push(prop(v.set, r.name, r.value, r.type, r.unit));
  const more: PayloadMore = {
    ...(det.du ? { due: det.du } : {}),
    ...(det.cr ? { created: det.cr } : {}),
    ...(det.mo ? { modified: det.mo } : {}),
    ...(det.cb ? { createdBy: det.cb } : {}),
    ...(det.mb ? { modifiedBy: det.mb } : {}),
    ...(det.ar ? { area: det.ar } : {}),
    ...(det.sg ? { stage: det.sg } : {}),
    ...(det.de ? { description: det.de } : {}),
    ...(sets.length ? { properties: sets } : {}),
    ...(o.links && det.lk?.length ? { links: det.lk.map(([label, kind, url]) => ({ label, kind, url })) } : {}),
  };
  return { core, more };
}

// ---------------------------------------------------------------- images

const mimeOf = (src: string): string => /^data:([^;,]+)/.exec(src)?.[1] ?? 'image/jpeg';
/** "2026-12-19 08:30 UTC" (what a page photo carries) as an ISO time. */
const isoOf = (t: string): string | undefined => {
  const m = /^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}) UTC$/.exec(t);
  return m ? `${m[1]}T${m[2]}:00Z` : undefined;
};

export interface PayloadPage {
  /** The page has the properties panel: the panel's details are in the block, the photo bytes in its `xo-pp-data` block. */
  panel: boolean;
  /** The live map page: the position of the model on Earth is part of it. */
  gps: boolean;
  shots?: ShotsData | null;
  /** The text of the generator. */
  made?: Date;
}

/** The payload object of a page, or null when the data holds none (a hand-made `OverheadData`). */
export function buildPayload(d: OverheadData, o: PayloadPage): Record<string, unknown> | null {
  const pl = d.payload;
  if (!pl) return null;
  const since = d.since;
  const overview: PayloadImage[] = [];
  if (o.shots?.area) overview.push({ id: 'area', kind: 'overview', ref: '#xo-im-a', mime: mimeOf(o.shots.area.src), width: o.shots.area.w, height: o.shots.area.h, ...(o.shots.areaNote ? { caption: o.shots.areaNote } : {}) });
  const issues = d.pins.flatMap((p) => {
    const e = pl.issues[p.n];
    if (!e) return [];
    const c = e.core;
    const m = o.panel ? e.more : undefined;
    const images: PayloadImage[] = [];
    if (o.panel) {
      (d.details?.[p.n]?.ph ?? []).forEach((x, i) => {
        const taken = x.t ? isoOf(x.t) : undefined;
        images.push({ id: `p${i + 1}`, kind: 'photo', ref: `#xo-pp-data/pins/${p.n}/ph/${i}/s`, mime: mimeOf(x.s), width: x.w, height: x.h, ...(taken ? { takenAt: taken } : {}), ...(x.g ? { lat: x.g[0], lon: x.g[1] } : {}), ...(x.c ? { caption: x.c } : {}) });
      });
    }
    const shot = o.shots?.shots?.[p.n];
    if (shot) images.push({ id: 'shot', kind: 'shot', ref: `#xo-im-${p.n}`, mime: mimeOf(shot.src), width: shot.w, height: shot.h });
    const mark = since?.marks[p.n];
    const was = since?.was[p.n];
    const { properties: columns, lat, lon, ...rest } = c;
    return [{
      ...rest,
      ...(m?.due ? { due: m.due } : {}), ...(m?.created ? { created: m.created } : {}), ...(m?.modified ? { modified: m.modified } : {}), ...(m?.stage ? { stage: m.stage } : {}), ...(m?.area ? { area: m.area } : {}), ...(m?.description ? { description: m.description } : {}),
      ...(m?.createdBy ? { createdBy: m.createdBy } : {}), ...(m?.modifiedBy ? { modifiedBy: m.modifiedBy } : {}),
      ...(o.gps && lat !== undefined && lon !== undefined ? { lat, lon } : {}),
      ...(m?.properties?.length ? { properties: m.properties } : columns?.length ? { properties: columns } : {}),
      ...(m?.links?.length ? { links: m.links } : {}),
      ...(images.length ? { images } : {}),
      ...(mark ? { since: mark } : {}), ...(was ? { was } : {}),
    }];
  });
  const g = d.geo;
  const out: Record<string, unknown> = {
    format: PAYLOAD_FORMAT,
    made: (o.made ?? d.date).toISOString(),
    generator: `X-ray viewer${RELEASE !== null ? ` ${RELEASE}` : ''}`,
    model: { name: d.modelName, files: pl.files },
    page: {
      title: d.title ?? `${d.modelName}: issues, ${d.regionLabel}`,
      region: d.regionLabel,
      regionText: d.regionText,
      filter: d.filtered ? d.filterText : 'Not applied',
      ...(d.subsetText ? { subset: d.subsetText } : {}),
      ...(d.dispatch ? { dispatch: { tasks: d.dispatch.tasks, opportunistic: d.dispatch.opportunistic, radius: d.dispatch.radius, levels: d.dispatch.levels, ...(d.dispatch.walk ? { order: d.dispatch.order, walk: d.dispatch.walk, time: d.dispatch.time, params: d.dispatch.params } : {}) } } : {}),
      ...(pl.file ? { file: pl.file } : {}),
      ...(since ? { since: { date: since.date, new: since.counts.new, changed: since.counts.changed, gone: since.counts.gone } } : {}),
    },
    frame: {
      units: 'm',
      crs: 'ifc-project',
      ...(o.gps && g ? { georef: { lat: g.lat, lon: g.lon, rotation: g.rotation, scale: g.scale, shift: [g.shift[0], g.shift[1]], source: g.source } } : {}),
    },
    ...(overview.length ? { images: overview } : {}),
    issues,
    ...(since?.gone.length ? { gone: since.gone.map((x) => ({ key: x.key, n: x.n, title: x.title, status: x.status })) } : {}),
  };
  return out;
}

/** JSON that is safe inside a `<script>`: no `<` (so `</script>` cannot occur) and no line separators. */
export const safeJson = (v: unknown): string => JSON.stringify(v).replace(/</g, '\\u003c').replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');

/** The block of an HTML page (empty when there is no payload). */
export function payloadScript(d: OverheadData, o: PayloadPage): string {
  const p = buildPayload(d, o);
  return p ? `<script type="application/json" id="${PAYLOAD_ID}" data-format="${PAYLOAD_FORMAT}">${safeJson(p)}</script>` : '';
}

const xmlText = escText;

/** The block of an SVG: the same JSON as XML text (`&`, `<` and `>` escaped, so `]]>` cannot occur either). */
export function payloadMetadata(d: OverheadData, o: PayloadPage): string {
  const p = buildPayload(d, o);
  return p ? `<metadata id="${PAYLOAD_ID}" data-format="${PAYLOAD_FORMAT}">${xmlText(safeJson(p))}</metadata>` : '';
}

/**
 * The reader of the block for the scripts of the page itself (plain ES5): `XP.page` is the parsed block, `XP.list` its issues in order and `XP.by[n]`
 * the issue with pin number n; `XP.img(issue, kind)` is the first picture of that kind. With no block (a hand-made page) the list is empty.
 */
export const PAGE_DATA_JS = `var XP=(function(){var P=null,I={},L=[];try{P=JSON.parse(document.getElementById('xray-issues').textContent);L=P.issues||[]}catch(e){P=null;L=[]}
L.forEach(function(i){I[i.n]=i});
return{page:P,list:L,by:I,img:function(i,k){var a=(i&&i.images)||[],x;for(x=0;x<a.length;x++)if(a[x].kind===k)return a[x];return null}}})();`;

/** The script that reads the block, for an HTML page whose scripts need the data (empty otherwise). */
export const readerScript = (on: boolean): string => (on ? `<script>${PAGE_DATA_JS}</script>` : '');

const attr = escAttr;

/** The attributes that tie a table row or a pin of the plan to its entry in the block: ` data-issue-key="..." data-guid="..."`. */
export const issueAttrs = (d: OverheadData, p: Pick<OverheadPin, 'n' | 'guid'>): string => {
  const key = d.payload?.issues[p.n]?.core.key;
  return `${key ? ` data-issue-key="${attr(key)}"` : ''} data-guid="${attr(p.guid)}"`;
};
