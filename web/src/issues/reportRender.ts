// The issue report in the browser: the report model of the Issues tab's current list, the pictures (the snapshot of each issue and, for
// an issue whose sketch is tied to the model, its Plan and Section rendered through the derived-view switch), the PDF and the CSV.
//
// The Plan and Section pictures are rendered on the live canvas: for each issue the viewpoint is applied, the switch is put on Plan
// and on Section and the canvas is read in the same task. A copy of the canvas is laid over it for the whole run, so the view does
// not flicker, and the view you were in (camera, section, hides, look) is brought back at the end. Docs: docs-features/issues.md.

import { displayModelName } from './modelTitle';
import type { IssuesController } from './controller';
import { isOpenStatus } from './controller';
import { buildReportModel, filterText, issuesCsv, reportFileName } from './reportModel';
import type { ReportModel } from './reportModel';
import { buildIssueReport } from './reportPdf';
import type { IssueImages, PageSize } from './reportPdf';
import type { ReportImage } from '../markup/report';
import { levelOfZ } from './fieldLevel';
import { isSheetSet } from '../markup/model';
import type { BcfTopic, BcfViewpointRef } from '../bcf/model';

export interface ReportOptions {
  page: PageSize;
  /** Render a Plan and a Section for the issues whose sketch is tied to the model. */
  planSection: boolean;
  onProgress?: (text: string, done: number, total: number) => void;
  /** Report these issues (guids, in this order) instead of the list as it is shown. */
  guids?: readonly string[];
  /** The cover with the counts and the table of issues (default true); false: one sheet per issue. */
  summary?: boolean;
  /** The title of the cover. */
  title?: string;
  /** Stops the work between pictures: the report ends with an AbortError and the view is as it was. */
  signal?: AbortSignal;
  /** The file name without .pdf (default: xray-issues, the model and the time). */
  fileName?: string;
  /** Embed the photos of the issues (default true). */
  photos?: boolean;
  /** A small plan of the pins around each issue with a pin (the overhead view). */
  sitePlan?: boolean;
  /** An issue with no stored snapshot gets a picture of the model drawn for it (its viewpoint, else its element, else its pin). Default true. */
  modelViews?: boolean;
  /** The look of the 3D pictures and the small plans: cutaway (default) or seethrough (the outside faded). */
  look?: 'cutaway' | 'seethrough';
  /** The caption text of each issue by guid (issueCaption.ts), printed on its sheet. */
  captions?: ReadonlyMap<string, string>;
  /** Print the links of each issue (format 2). Default true. */
  links?: boolean;
}

export interface ReportResult {
  name: string;
  bytes: Uint8Array;
  issues: number;
  pages: number;
  /** How many pictures of each kind went into the file. */
  images: { snapshot: number; plan: number; section: number; photos?: number; site?: number; model?: number };
  ms: number;
}

interface ViewsApi {
  capture(name?: string): import('../views/model').SavedView;
  restoreView(v: import('../views/model').SavedView, o?: { animate?: boolean }): unknown;
}
const viewsApi = (): ViewsApi | null => (window as unknown as { __xrayViews?: ViewsApi }).__xrayViews ?? null;

/** The issues of the Issues tab's current list (status chip, search, this model) as a report model. */
export function reportModelOf(c: IssuesController, topics: readonly BcfTopic[] = c.visibleIssues()): ReportModel {
  const model = c.app.loaded?.model;
  const idOf = (g: string): number | undefined => model?.byGlobalId.get(g) ?? model?.byGlobalId.get(g.replace(/~\d+$/, ''));
  return buildReportModel({
    topics,
    modelName: displayModelName(c.app.modelName || 'model'),
    ...(c.bcf.project.projectName ? { projectName: c.bcf.project.projectName } : {}),
    filter: filterText({ status: c.statusFilter, query: c.query }),
    date: new Date(),
    resolve: (g) => {
      const id = idOf(g);
      const e = id !== undefined ? model?.elements[id] : undefined;
      return e ? { name: e.name?.trim() || '', ifcClass: e.ifcClass } : null;
    },
    isOpen: isOpenStatus,
    levelOf: (t) => { const z = t.pin?.position[2]; const l = typeof z === 'number' && model ? levelOfZ(model.storeys, z) : null; return l && l.elevation !== undefined ? { name: l.name, elevation: l.elevation } : null; },
    tied: (t) => c.sketchesOf(t).some((s) => !isSheetSet(s) && c.views.tied(s)),
  });
}

export function issuesCsvOf(c: IssuesController): { name: string; text: string; issues: number } {
  const m = reportModelOf(c);
  return { name: reportFileName(m.modelName, m.date, 'csv'), text: issuesCsv(m), issues: m.issues.length };
}

const frame = (): Promise<void> => new Promise((res) => {
  let done = false;
  const go = (): void => { if (!done) { done = true; res(); } };
  requestAnimationFrame(go);
  setTimeout(go, 60);
});

/** Any image bytes (PNG or JPEG) as an RGB JPEG of at most `maxSide` pixels. Null when the browser cannot read them. */
export async function toJpeg(bytes: Uint8Array, mime: string, maxSide = 1100): Promise<ReportImage | null> {
  let bmp: ImageBitmap;
  try {
    bmp = await createImageBitmap(new Blob([bytes as Uint8Array<ArrayBuffer>], { type: mime }));
  } catch {
    return null;
  }
  try {
    return await canvasJpeg(bmp, bmp.width, bmp.height, maxSide);
  } finally {
    bmp.close?.();
  }
}

async function canvasJpeg(src: CanvasImageSource, w: number, h: number, maxSide: number): Promise<ReportImage | null> {
  if (!w || !h) return null;
  const s = Math.min(1, maxSide / Math.max(w, h));
  const cv = document.createElement('canvas');
  cv.width = Math.max(1, Math.round(w * s));
  cv.height = Math.max(1, Math.round(h * s));
  const g = cv.getContext('2d');
  if (!g) return null;
  g.fillStyle = '#e9edf2'; // under any transparent pixel
  g.fillRect(0, 0, cv.width, cv.height);
  g.drawImage(src, 0, 0, cv.width, cv.height);
  const blob = await new Promise<Blob | null>((res) => cv.toBlob(res, 'image/jpeg', 0.85));
  if (!blob) return null;
  return { bytes: new Uint8Array(await blob.arrayBuffer()), width: cv.width, height: cv.height };
}

/** A still copy of the canvas laid over it: what the user sees while the live view is switched for the pictures. */
function freezeCanvas(c: IssuesController): () => void {
  const src = c.app.canvas;
  const r = src.getBoundingClientRect();
  const cover = document.createElement('canvas');
  cover.width = src.width;
  cover.height = src.height;
  try {
    c.app.renderer.markDirty();
    c.app.renderer.render();
    cover.getContext('2d')?.drawImage(src, 0, 0);
  } catch {
    /* an empty cover is still better than a flicker */
  }
  cover.setAttribute('data-report-freeze', '');
  cover.style.cssText = `position:fixed;left:${r.left}px;top:${r.top}px;width:${r.width}px;height:${r.height}px;z-index:15;pointer-events:auto;cursor:progress`;
  document.body.appendChild(cover);
  return () => cover.remove();
}

/** The canvas as it is now, as a JPEG of at most `maxSide` pixels (rendered and read in the same task). */
async function liveJpeg(c: IssuesController, maxSide: number): Promise<ReportImage | null> {
  const r = c.app.renderer;
  r.markDirty();
  r.render();
  const src = c.app.canvas;
  const cv = document.createElement('canvas');
  cv.width = src.width;
  cv.height = src.height;
  const g = cv.getContext('2d');
  if (!g) return null;
  g.drawImage(src, 0, 0);
  return canvasJpeg(cv, cv.width, cv.height, maxSide);
}

/** The stored snapshot of an issue (a viewpoint with a picture of its own, not a derived Plan or Section). */
export const hasStoredSnapshot = (t: Pick<BcfTopic, 'viewpoints'>): boolean => t.viewpoints.some((v) => !!v.snapshot && !v.derived);

/** The issues that get a model view: no stored snapshot, and a pin to frame (the pin is where the camera looks when there is no viewpoint or element). */
export function modelViewTopics<T extends Pick<BcfTopic, 'viewpoints' | 'pin'>>(topics: readonly T[]): T[] {
  return topics.filter((t) => !hasStoredSnapshot(t) && !!t.pin);
}

async function snapshotOf(c: IssuesController, t: BcfTopic): Promise<ReportImage | null> {
  const ref = t.viewpoints.find((v) => v.snapshot && !v.derived);
  if (!ref?.snapshot) return null;
  const mime = ref.snapshotMime ?? 'image/png';
  // With drawings on the viewpoint the picture has them burned in, as the issue's detail shows it.
  let bytes: Uint8Array = ref.snapshot;
  let m: string = mime;
  if (ref.annotations?.length) {
    const burned = await c.bcf.composeSnapshot(t, ref).catch(() => null);
    if (burned) { bytes = burned; m = ref.snapshotMime ?? 'image/png'; }
  }
  return toJpeg(bytes, m);
}

/** The issues of a list whose sketch is tied to the model: the topic, its sketch and the viewpoint of that sketch. */
function tiedSketches(c: IssuesController, topics: readonly BcfTopic[]): Array<{ topic: BcfTopic; set: import('../markup/model').MarkupSet; vp: BcfViewpointRef }> {
  const out: Array<{ topic: BcfTopic; set: import('../markup/model').MarkupSet; vp: BcfViewpointRef }> = [];
  for (const topic of topics) {
    for (const set of c.sketchesOf(topic)) {
      if (isSheetSet(set) || !c.views.tied(set)) continue;
      const vp = topic.viewpoints.find((v) => v.sketchId === set.id);
      if (vp) { out.push({ topic, set, vp }); break; }
    }
  }
  return out;
}

/**
 * Render the Plan and the Section of each tied issue. The live view is covered by a copy of itself meanwhile and put back after.
 * Returns the pictures by issue guid.
 */
export async function renderDerivedImages(c: IssuesController, topics: readonly BcfTopic[], onProgress?: (done: number, total: number) => void): Promise<Map<string, { plan?: ReportImage; section?: ReportImage }>> {
  const out = new Map<string, { plan?: ReportImage; section?: ReportImage }>();
  const list = tiedSketches(c, topics);
  if (!list.length || !c.app.loaded) return out;
  const views = viewsApi();
  const keep = views?.capture('before report');
  const keepActive = c.markup.activeId;
  const unfreeze = freezeCanvas(c);
  let lastSet: string | null = null;
  try {
    for (let i = 0; i < list.length; i++) {
      const { topic, set, vp } = list[i]!;
      onProgress?.(i, list.length);
      if (vp.data) c.bcf.applyViewpoint(topic.guid, vp.guid);
      const got: { plan?: ReportImage; section?: ReportImage } = {};
      for (const mode of ['plan', 'section'] as const) {
        if (!c.views.apply(set.id, mode)) continue;
        lastSet = set.id;
        try { c.app.controller.settle(); } catch { /* a test double without settle */ }
        await frame();
        await frame();
        const im = await liveJpeg(c, 640);
        if (im) got[mode] = im;
      }
      if (vp.data) c.bcf.clearViewpoint(true);
      if (got.plan || got.section) out.set(topic.guid, got);
    }
    onProgress?.(list.length, list.length);
  } finally {
    try { if (lastSet) c.views.apply(lastSet, '3d'); } catch { /* the view is put back below */ }
    try { c.bcf.clearViewpoint(true); } catch { /* nothing applied */ }
    if (keep) views?.restoreView(keep, { animate: false });
    c.markup.activeId = keepActive;
    c.app.renderer.markDirty();
    c.markup.emit(true);
    await frame();
    unfreeze();
  }
  return out;
}

/** The metres around an issue that its site plan shows (each side of the pin). */
export const SITE_PLAN_RADIUS = 14;

/**
 * A small plan of the pins around each issue that has a pin: the overhead view (issues/overheadModel.ts) of a square of `SITE_PLAN_RADIUS`
 * metres, drawn as the page draws it and rasterised in the browser. Returns the pictures by issue guid; nothing when the overhead view is
 * not installed or the browser cannot rasterise an SVG.
 */
export async function sitePlans(c: IssuesController, topics: readonly BcfTopic[], onProgress?: (done: number, total: number) => void, look: 'cutaway' | 'seethrough' = 'cutaway'): Promise<Map<string, ReportImage>> {
  const out = new Map<string, ReportImage>();
  const field = c.app.services.get('field');
  const src = field?.overhead?.source();
  if (!src) return out;
  const [{ buildOverhead }, { prepareFootprints }, { buildPlanPaneSvg }] = await Promise.all([import('./overheadModel'), import('./overheadFootprints'), import('./overheadSvg')]);
  const plan = prepareFootprints(src.scene.elements, src.scene.originShift ?? [0, 0, 0]);
  const list = topics.filter((t) => !!t.pin);
  for (const [i, t] of list.entries()) {
    onProgress?.(i, list.length);
    const [x, y] = t.pin!.position;
    const r = SITE_PLAN_RADIUS;
    try {
      // the page's look: the plan cut at the level of this issue, walls dark and slabs pale
      const d0 = buildOverhead(src, { region: { kind: 'bbox', rect: [x - r, y - r, x + r, y + r] }, filter: false, grid: true, props: [], look }, plan);
      const own = d0.pins.find((p) => p.guid === t.guid)?.n;
      const lv = d0.levels?.find((l) => own !== undefined && l.pins.includes(own));
      const d = lv ? { ...d0, shapes: lv.shapes, cutZ: lv.cutZ } : d0;
      const svg = buildPlanPaneSvg({ ...d, levels: undefined, pins: d.pins.filter((p) => p.guid === t.guid || !lv || lv.pins.includes(p.n)) }, 800, 600);
      const url = URL.createObjectURL(new Blob([svg], { type: 'image/svg+xml' }));
      try {
        const img = new Image();
        img.decoding = 'async';
        await new Promise<void>((res, rej) => { img.onload = () => res(); img.onerror = () => rej(new Error('svg')); img.src = url; });
        const im = await canvasJpeg(img, 800, 600, 800);
        if (im) out.set(t.guid, im);
      } finally {
        URL.revokeObjectURL(url);
      }
    } catch { /* this issue gets no site plan */ }
  }
  onProgress?.(list.length, list.length);
  return out;
}

/**
 * A 3D picture of the model for each of these issues, drawn on the live canvas by the field plugin's picture code (the one the HTML export
 * uses): the issue's viewpoint camera when it has one, else framed on the element it is anchored to, else on the pin. The on-screen view,
 * selection and look are put back. Nothing when the field issues are not installed or the browser cannot draw. By issue guid.
 */
export async function modelViews(c: IssuesController, topics: readonly BcfTopic[], onProgress?: (done: number, total: number) => void, signal?: AbortSignal, look: 'cutaway' | 'seethrough' = 'cutaway'): Promise<Map<string, ReportImage>> {
  const out = new Map<string, ReportImage>();
  const field = c.app.services.get('field');
  const src = field?.overhead?.source();
  const list = modelViewTopics(topics);
  if (!field?.overhead?.renderPack || !src || !list.length) return out;
  const [{ buildOverhead }, { prepareFootprints }, { renderJobOf, renderSettings }] = await Promise.all([import('./overheadModel'), import('./overheadFootprints'), import('./overheadRender')]);
  const keep = new Set(list.map((t) => t.guid));
  const view = { ...src, issues: (f: boolean) => { const s = src.issues(f); return { ...s, topics: s.topics.filter((t) => keep.has(t.guid)) }; } };
  const d = buildOverhead(view, { region: { kind: 'model' }, filter: false, grid: false, props: [], look }, prepareFootprints(src.scene.elements, src.scene.originShift ?? [0, 0, 0]));
  const pinElements = new Map(list.map((t) => [t.guid, t.pin?.elementGuid ?? ''] as const).filter(([, e]) => !!e));
  // a close-up of 960 x 600 with the pin numbers and the ring at the issue's own pin burned in (a PNG; the sheet takes it as a JPEG)
  const job = { ...renderJobOf(d, { settings: renderSettings({ area: false, png: false, shots: true, shotLimit: Math.min(500, Math.max(1, d.pins.length)) }), html: false, base: 0, pinElements }), shotPng: { w: 960, h: 600 } };
  if (!job.pins.length) return out;
  const r = await field.overhead.renderPack(job, (text) => { const m = /(\d+) of (\d+)/.exec(text); if (m) onProgress?.(Number(m[1]), Number(m[2])); }, signal);
  const byN = new Map<number, string>();
  for (const p of d.pins) if (p.n > 0 && !byN.has(p.n)) byN.set(p.n, p.guid);
  for (const [n, png] of Object.entries(r.shotPngs ?? {})) {
    const guid = byN.get(Number(n));
    const m = /^data:([^;,]+);base64,(.*)$/.exec(png);
    if (!guid || !m) continue;
    const bin = atob(m[2]!);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    const im = await toJpeg(bytes, m[1]!, 1000);
    if (im) out.set(guid, im);
  }
  onProgress?.(list.length, list.length);
  return out;
}

/** The PDF of the Issues tab's current list. */
export async function makeIssueReport(c: IssuesController, o: ReportOptions): Promise<ReportResult> {
  const t0 = performance.now();
  let topics: BcfTopic[] = c.visibleIssues();
  if (o.guids) {
    const by = new Map(c.bcf.currentTopics.map((t) => [t.guid, t]));
    topics = o.guids.map((g) => by.get(g)).filter((t): t is BcfTopic => !!t);
  }
  const model = reportModelOf(c, topics);
  if (o.guids) model.filter = `${topics.length} chosen issue${topics.length === 1 ? '' : 's'}`;
  const images = new Map<string, IssueImages>();
  const count = { snapshot: 0, plan: 0, section: 0, photos: 0, site: 0, model: 0 };
  const say = o.onProgress ?? (() => undefined);
  for (let i = 0; i < topics.length; i++) {
    if (o.signal?.aborted) throw new DOMException('Stopped.', 'AbortError');
    say(`Pictures ${i + 1} / ${topics.length}`, i, topics.length);
    const im = await snapshotOf(c, topics[i]!);
    if (im) { images.set(topics[i]!.guid, { snapshot: im }); count.snapshot++; }
    if (i % 5 === 4) await frame();
  }
  // an issue made in the field (a photo, a quick create, a pin) has no snapshot: draw the model for it
  if (o.modelViews !== false && c.app.loaded) {
    try {
      const made = await modelViews(c, topics.filter((t) => !images.get(t.guid)?.snapshot), (d, n) => say(`Drawing 3D pictures ${d}/${n}...`, d, n), o.signal, o.look);
      for (const [guid, im] of made) {
        const e = images.get(guid) ?? {};
        e.snapshot = im;
        e.snapshotKind = 'model';
        count.model++;
        images.set(guid, e);
      }
    } catch (e) { console.warn(`[report] model views left out: ${e instanceof Error ? e.message : String(e)}`); }
  }
  if (o.planSection && c.app.loaded) {
    const derived = await renderDerivedImages(c, topics, (d, n) => say(`Plan and Section ${d} / ${n}`, d, n));
    for (const [guid, d] of derived) {
      const e = images.get(guid) ?? {};
      if (d.plan) { e.plan = d.plan; count.plan++; }
      if (d.section) { e.section = d.section; count.section++; }
      images.set(guid, e);
    }
  }
  // the photos of the issues, flattened with their captions (read through the photos service when the plugin is there)
  if (o.sitePlan) {
    const made = await sitePlans(c, topics, (d, n) => say(`Site plans ${d} / ${n}`, d, n), o.look);
    for (const [guid, im] of made) {
      const e = images.get(guid) ?? {};
      e.site = im;
      count.site++;
      images.set(guid, e);
    }
  }
  const photos = o.photos === false ? undefined : c.app.services.get('photos');
  if (photos) {
    for (const t of topics) {
      if (!photos.list(t.guid).length) continue;
      const pics = await photos.pictures(t.guid, 1024);
      if (!pics.length) continue;
      const e = images.get(t.guid) ?? {};
      e.photos = pics.map((x) => ({ image: { bytes: x.jpeg, width: x.width, height: x.height }, caption: x.caption, takenAt: x.takenAt, ...(x.lat !== undefined ? { lat: x.lat, lon: x.lon } : {}) }));
      images.set(t.guid, e);
      count.photos += pics.length;
    }
  }
  say('Writing the PDF', topics.length, topics.length);
  const bytes = buildIssueReport(model, images, { page: o.page, author: c.markup.author.trim(), ...(o.summary === false ? { summary: false } : {}), ...(o.title ? { title: o.title } : {}), ...(o.captions ? { captions: o.captions } : {}), ...(o.links === false ? { links: false } : {}) });
  return { name: o.fileName ? `${o.fileName}.pdf` : reportFileName(model.modelName, model.date, 'pdf'), bytes, issues: topics.length, pages: pageCountOf(bytes), images: count, ms: Math.round(performance.now() - t0) };
}

/** The page count written in the file's page tree. */
function pageCountOf(bytes: Uint8Array): number {
  const s = String.fromCharCode(...bytes.subarray(0, 4096)); // the page tree is the second object
  const m = /\/Type \/Pages \/Count (\d+)/.exec(s);
  return m ? Number(m[1]) : 0;
}
