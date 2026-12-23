// "Export for the field": one dialog, one place that turns its choices into operator parameters. Pure: no DOM, no three.js. The dialog
// (fieldExportUi.ts) and the operator `issues.exportField` (fieldExportOp.ts) both build their work here, so the HTML and the PDF come out of
// the existing operators (`issues.overhead`, `issues.overheadBatch`, `issues.report`) and nothing of the export code is written twice.
// Tested in tests/issues-field-export.test.ts.
//
// Which issues:  selection (the picked issues) | filter (what the list shows) | open (every open issue) | near (within N m of an issue)
// Format:        html (one offline file for a phone) | pdf (sheets) | both (one zip)
// Captions:      the words of issueCaption.ts
// Output:        one file, or one file per level

import { captionWords, parseCaptionSpec } from './issueCaption';
import { model3dBytes, PAGE_BASE_BYTES, PDF_BASE_BYTES, PHOTO_PAGE_BYTES, PICTURES_SCRIPT_BYTES, ISSUE_PAGE_BYTES, areaPageBytes, pdfSheetBytes, pictureSeconds, planSvgBytes, secondsText, shotPageBytes, sizeText } from './overheadShots';
import type { PageSize } from './reportPdf';

/** The radii of the interactive 3D (metres round each pin) and the one it starts with. */
import { displayModelName } from './modelTitle';
export const MODEL3D_RADII: readonly number[] = [3, 5, 10];
export const MODEL3D_RADIUS_DEFAULT = 5;

export type Which = 'selection' | 'filter' | 'open' | 'all' | 'near';
export type Format = 'html' | 'pdf' | 'both';
export type Panes = 'both' | 'plan' | '3d';
export type PanelMode = 'open' | 'closed' | 'none';
/** How the plan and the 3D pictures are drawn (issues.overhead `look`). cutaway: only what starts below a cut just above the highest issue, so roofs and upper decks do not hide the rooms. */
export type FieldLook = 'cutaway' | 'current' | 'solid' | 'ghost' | 'xray' | 'glow' | 'seethrough';
export const FIELD_LOOKS: readonly FieldLook[] = ['cutaway', 'current', 'solid', 'ghost', 'xray', 'glow', 'seethrough'];

/** The most issues that get a 3D picture of their own in one page (the page grows with each picture). */
export const SHOT_LIMIT = 60;

/** The operator's `pictures` choice: which 3D pictures the page carries. */
export type Pictures = 'none' | 'area' | 'issues' | 'both';
export const PICTURES: readonly Pictures[] = ['none', 'area', 'issues', 'both'];
export const picturesOf = (c: FieldChoice): Pictures => (c.html.area && c.html.perIssue ? 'both' : c.html.area ? 'area' : c.html.perIssue ? 'issues' : 'none');

export const WHICH_LABELS: Record<Which, string> = { selection: 'The selected issues', filter: 'The filtered list', open: 'All open issues', all: 'All issues', near: 'Near an issue' };

/** One base name for every file of an export: the title with anything but letters, digits, dot and dash turned into a dash ("L2 walk" gives "L2-walk"). */
export const fileBase = (name: string): string => (name || '').trim().replace(/[^\w.-]+/g, '-').replace(/^[-.]+|-+$/g, '') || 'field-issues';

export interface FieldChoice {
  which: Which;
  /** Near: the pin number of the reference issue, the radius in metres, and the level. */
  nearIssue: number | null;
  radius: number;
  sameLevel: boolean;
  format: Format;
  /** The title of the pages and the start of the file names. */
  name: string;
  html: {
    panes: Panes;
    panel: PanelMode;
    gps: boolean;
    compass: boolean;
    /** People on site can mark issues, add a note or a photo and send the file back. */
    marks: boolean;
    headingUp: boolean;
    nearby: boolean;
    nearbyRadius: number;
    photos: boolean;
    progress: boolean;
    /** 3D pictures drawn by the viewer: one overview of the region. */
    area: boolean;
    /** 3D pictures: one per issue, shown when its pin is clicked and in the properties panel (the first `SHOT_LIMIT`). */
    perIssue: boolean;
    /** The look of the plan and the 3D pictures. */
    look: FieldLook;
    /** Interactive 3D: the parts near each pin packed into the page, turned and cut on the phone (off by default; needs the live page). */
    model3d: boolean;
    /** Interactive 3D: metres round each pin (3, 5 or 10). */
    model3dRadius: number;
  };
  /** `modelViews`: an issue without a stored snapshot gets a 3D picture drawn from the model (the viewpoint, else its element, else the pin). */
  pdf: { summary: boolean; page: PageSize; photos: boolean; sitePlan: boolean; modelViews: boolean };
  captions: { on: boolean; words: string[] };
  /** html: the open priority 1 issues are the tasks ("Do now"), every other issue is "If time" (issues.overhead `dispatch`). */
  priorityFirst: boolean;
  /** One file per level (a zip with an index). */
  perLevel: boolean;
  /** The links of each issue (format 2) on the pages and sheets. Default true. */
  links: boolean;
}

export const defaultChoice = (): FieldChoice => ({
  which: 'selection', nearIssue: null, radius: 10, sameLevel: true, format: 'html', name: 'Field issues',
  html: { panes: 'both', panel: 'closed', gps: true, compass: true, marks: true, headingUp: false, nearby: true, nearbyRadius: 25, photos: true, progress: false, area: true, perIssue: true, look: 'cutaway', model3d: false, model3dRadius: MODEL3D_RADIUS_DEFAULT },
  pdf: { summary: true, page: 'A4', photos: true, sitePlan: true, modelViews: true },
  captions: { on: true, words: ['number'] },
  priorityFirst: true,
  perLevel: false,
  links: true,
});

/** What the dialog knows of an issue: enough to count, preview and build the parameters. */
export interface FieldIssue {
  guid: string;
  /** The number on its pin; absent for an issue that never had one. */
  n?: number;
  title: string;
  level: string;
  open: boolean;
  /** The priority as it is written in the issue. */
  priority?: string;
  /** It has a pin: only those are on a plan. */
  pin: boolean;
  /** How many photos it has (absent: not known, taken as none). */
  photos?: number;
}

/** Priority 1: "1", "P1", "Priority 1", "1 - Immediate", or a word for it (immediate, critical, urgent, emergency). Not "10", not "non-critical". */
export function isPriorityOne(text: string | undefined): boolean {
  const t = (text ?? '').trim().toLowerCase();
  if (/^(?:p(?:rio(?:rity)?)?)?[\s.:#-]*0*1(?!\d|\.\d)/.test(t)) return true;
  return /\b(?:immediate(?:ly)?|critical|urgent|emergency)\b/.test(t) && !/\b(?:non|not|un)\b/.test(t);
}

/** The tasks of the page: the open priority 1 issues with a pin. None when there is nothing else to be second to them. */
export function firstIssues(pinned: readonly FieldIssue[]): FieldIssue[] {
  const first = pinned.filter((i) => i.pin && i.open && isPriorityOne(i.priority));
  return first.length < pinned.length ? first : [];
}

export interface Pools {
  /** The issues picked in the list, in list order. */
  selection: readonly string[];
  /** The issues the list shows, in list order. */
  filter: readonly string[];
  /** Every open issue of the model. */
  open: readonly string[];
  /** Every issue of the model, open or not. */
  all?: readonly string[];
  /** The result of `near`, when it could be worked out. */
  near: readonly string[];
}

/** The guids the choice names. */
export function chosenGuids(c: FieldChoice, p: Pools): string[] {
  return [...(c.which === 'selection' ? p.selection : c.which === 'filter' ? p.filter : c.which === 'open' ? p.open : c.which === 'all' ? (p.all ?? p.open) : p.near)];
}


// ---------------------------------------------------------------- what can work

/** What the dialog knows of the model and the chosen issues, to say which controls can work. */
export interface FieldFacts {
  /** The model has a place on Earth (GPS is possible). */
  located: boolean;
  /** A 4D plan is built (the 4D tab), so site progress marks have activities. */
  has4d: boolean;
  /** For the estimate: the elements of the model and the photos of the chosen issues (at most 12 each). */
  elements?: number;
  photos?: number;
  /** For the 3D estimate: the triangles of the model, the plan area it covers (m2) and its storeys. */
  triangles?: number;
  area?: number;
  storeys?: number;
}

/** The controls that can be unavailable, by name. */
export type Gated = 'gps' | 'compass' | 'headingUp' | 'nearby' | 'progress' | 'photos' | 'pdfPhotos' | 'perLevel' | 'model3d' | 'priorityFirst';
export type Reasons = Partial<Record<Gated, string>>;

export const REASON = {
  noLocation: 'Needs a location: Settings > Map > Align manually.',
  noGps: 'Needs GPS.',
  no4d: 'Needs a 4D plan: open the 4D tab.',
  noPhoto: 'No chosen issue has a photo.',
  noFirst: 'No chosen issue is priority 1 (immediate, critical, urgent), or all of them are.',
  oneLevel: 'All chosen issues are on one level.',
} as const;

/**
 * Why a control cannot work for this choice, so the dialog can switch it off and say so beside it, and no export ends in a precondition error.
 * Only controls of a format that is chosen get a reason. Pure.
 */
export function preconditions(c: FieldChoice, issues: readonly FieldIssue[], f: FieldFacts): Reasons {
  const r: Reasons = {};
  const html = c.format === 'html' || c.format === 'both';
  const pdf = c.format === 'pdf' || c.format === 'both';
  const pinned = issues.filter((i) => i.pin);
  const anyPhoto = issues.some((i) => (i.photos ?? 0) > 0);
  if (html) {
    if (!f.located) { r.gps = REASON.noLocation; r.model3d = REASON.noLocation; }
    const gps = c.html.gps && f.located;
    if (!gps) { r.compass = REASON.noGps; r.headingUp = REASON.noGps; r.nearby = REASON.noGps; r.model3d = r.model3d ?? REASON.noGps; }
    if (!f.has4d) r.progress = REASON.no4d;
    if (!anyPhoto) r.photos = REASON.noPhoto;
    if (byLevel(pinned).length <= 1) r.perLevel = REASON.oneLevel;
    if (!firstIssues(pinned).length) r.priorityFirst = REASON.noFirst;
  }
  if (pdf) {
    if (!anyPhoto) { r.pdfPhotos = REASON.noPhoto; r.photos = REASON.noPhoto; }
    if (!html && byLevel(issues).length <= 1) r.perLevel = REASON.oneLevel;
  }
  return r;
}

/** The choice with every control that cannot work switched off: what is run (the stored choice keeps what the person ticked). */
export function applyReasons(c: FieldChoice, r: Reasons): FieldChoice {
  const h = { ...c.html };
  if (r.gps) h.gps = false;
  if (r.compass) h.compass = false;
  if (r.headingUp) h.headingUp = false;
  if (r.nearby) h.nearby = false;
  if (r.progress) h.progress = false;
  if (r.photos) h.photos = false;
  if (r.model3d) h.model3d = false;
  return { ...c, priorityFirst: c.priorityFirst && !r.priorityFirst, html: h, pdf: r.pdfPhotos ? { ...c.pdf, photos: false } : c.pdf, perLevel: r.perLevel ? false : c.perLevel };
}

/** The parameters of `issues.exportField` for a choice and the chosen issues: what the dialog runs, so a script and the dialog give the same files. */
export function exportParams(c: FieldChoice, issues: readonly FieldIssue[]): Record<string, unknown> {
  const cap = captionParam(c);
  return {
    name: c.name.trim() || 'Field issues',
    ids: issues.map(refOf),
    format: c.format,
    panes: c.html.panes, panel: c.html.panel, gps: c.html.gps, compass: c.html.compass, marks: c.html.marks, headingUp: c.html.headingUp, nearbyMode: c.html.nearby, nearby: c.html.nearbyRadius,
    photos: c.html.photos, progress: c.html.progress,
    pictures: picturesOf(c), look: c.html.look,
    ...model3dParams(c),
    summary: c.pdf.summary, page: c.pdf.page, pdfPhotos: c.pdf.photos, sitePlan: c.pdf.sitePlan, modelViews: c.pdf.modelViews,
    perLevel: c.perLevel, priorityFirst: c.priorityFirst,
    ...cap,
  };
}

/** The parameters of the interactive 3D model: none when it is off, so an export without it is the export it always was. */
export const model3dParams = (c: FieldChoice): Record<string, unknown> => (c.format !== 'pdf' && c.html.model3d ? { model3d: 'near', model3dRadius: c.html.model3dRadius } : {});

/** The default choice for what is on screen: the selection when there is one, else what the list shows. */
export function defaultWhich(selected: number): Which {
  return selected > 0 ? 'selection' : 'filter';
}

// ---------------------------------------------------------------- the operator parameters

/** The reference of an issue in an operator parameter: its pin number, else its guid. */
export const refOf = (i: FieldIssue): string => (i.n !== undefined ? String(i.n) : i.guid);

export interface OpCall { op: string; params: Record<string, unknown> }

export interface FieldPlan {
  html: OpCall | null;
  pdf: OpCall | null;
  /** The issues the plan covers, and how many of them are on a plan (have a pin). */
  count: number;
  pinned: number;
  /** Things the person should know: no pin, GPS needs a location. */
  notes: string[];
}

/** The note of the operator log (and a script) when the page asks for GPS and the model has no place; the dialog says it beside the GPS control instead. */
export const NO_LOCATION_NOTE = 'The model has no location, so the page has no GPS (Settings > Map > Align manually sets one).';

/** "#4, #9 have no pin and are left out of the page (the PDF has them)". */
export function noPinNote(list: readonly FieldIssue[], pdfHasThem: boolean): string {
  const names = list.map((i) => (i.n !== undefined ? `#${i.n}` : i.title || 'an issue'));
  const shown = names.length > 6 ? `${names.slice(0, 6).join(', ')} and ${names.length - 6} more` : names.join(', ');
  return `${shown} ${list.length === 1 ? 'has' : 'have'} no pin and ${list.length === 1 ? 'is' : 'are'} left out of the page${pdfHasThem ? ' (the PDF has them)' : ''}.`;
}

const slugLevel = (l: string): string => l.replace(/[^\w.-]+/g, '-').replace(/^[-.]+|-+$/g, '').slice(0, 40) || 'no-level';

const captionParam = (c: FieldChoice): { captions?: string[] } => {
  if (!c.captions.on) return {};
  let words: string[] = [];
  try { words = captionWords(parseCaptionSpec(c.captions.words)); } catch { words = []; }
  return words.length ? { captions: words } : {};
};

/** The groups of the issues by level, in the order of first appearance ("No level" last). */
export function byLevel(issues: readonly FieldIssue[]): Array<{ level: string; issues: FieldIssue[] }> {
  const m = new Map<string, FieldIssue[]>();
  for (const i of issues) { const k = i.level.trim(); const l = m.get(k); if (l) l.push(i); else m.set(k, [i]); }
  const out = [...m].map(([level, list]) => ({ level, issues: list }));
  return out.sort((a, b) => (a.level === '' ? 1 : b.level === '' ? -1 : 0));
}

/** The operator calls for the choice. `issues` are the chosen ones, in order. `located`: the model has a place on Earth (GPS is possible). */
export function buildPlan(c: FieldChoice, issues: readonly FieldIssue[], o: { located: boolean }): FieldPlan {
  const notes: string[] = [];
  const pinned = issues.filter((i) => i.pin);
  const wantHtml = c.format === 'html' || c.format === 'both';
  const wantPdf = c.format === 'pdf' || c.format === 'both';
  if (wantHtml && pinned.length < issues.length) notes.push(noPinNote(issues.filter((i) => !i.pin), wantPdf));
  const gps = c.html.gps && o.located;
  if (wantHtml && c.html.gps && !o.located) notes.push(NO_LOCATION_NOTE);
  const name = c.name.trim() || 'Field issues';
  const base = fileBase(name);
  const cap = captionParam(c);
  // the 3D pictures: the viewer draws them (render); with none the page has no 3D pane, so it starts with the plan
  // the interactive 3D opens from a picture (its poster), so it always brings the overview with it
  const m3 = c.html.model3d && gps;
  const pics = c.html.area || c.html.perIssue || m3;
  const render = pics ? { render: true, area: c.html.area || (m3 && !c.html.perIssue), shots: c.html.perIssue, shotLimit: SHOT_LIMIT, png: false } : {};
  const model = m3 ? { model3d: 'near', model3dRadius: c.html.model3dRadius } : {};
  const panes = pics ? c.html.panes : 'plan';

  let html: OpCall | null = null;
  if (wantHtml && pinned.length) {
    const page = {
      format: 'html', filter: false, title: name, fileName: base,
      panes, panel: c.html.panel, ...render, ...model, look: c.html.look,
      ...(c.html.photos ? { photos: true } : {}),
      ...(c.links ? {} : { links: false }),
      ...(c.html.progress ? { progress: true } : {}),
      ...cap,
    };
    const gpsParams = gps ? { gps: true, nearby: c.html.nearbyRadius, ...(c.html.compass ? {} : { compass: false }), ...(c.html.marks ? {} : { marks: false }), ...(c.html.headingUp ? { headingUp: true } : {}), ...(c.html.nearby ? {} : { nearbyMode: false }) } : {};
    // priority 1 first: those issues are the tasks, all the others are if time
    const first = (list: readonly FieldIssue[]): Record<string, unknown> => { const t = c.priorityFirst ? firstIssues(list) : []; return t.length ? { dispatch: `ids:${t.map(refOf).join(',')}`, dispatchAll: true } : {}; };
    if (c.perLevel) {
      const groups = byLevel(pinned);
      if (groups.length > 1) {
        html = {
          op: 'issues.overheadBatch',
          params: {
            filter: false,
            jobs: groups.map((g) => ({ name: `${name} ${g.level || 'no level'}`.trim(), ids: g.issues.map(refOf), ...first(g.issues), title: `${name}: ${g.level || 'no level'}`, fileName: `${base}-${slugLevel(g.level)}`, format: 'html', look: c.html.look, ...(gps ? { gps: true } : {}), ...pickJob(gpsParams), ...pickJob(cap) })),
            zipName: wantPdf ? `${base}-pages.zip` : `${base}.zip`,
            panes, panel: c.html.panel, ...render, ...model,
            ...(c.html.photos ? { photos: true } : {}), ...(c.links ? {} : { links: false }), ...(c.html.progress ? { progress: true } : {}),
            ...(gps ? { nearby: c.html.nearbyRadius } : {}),
          },
        };
      }
    }
    if (!html) html = { op: 'issues.overhead', params: { ids: pinned.map(refOf), ...first(pinned), ...page, ...gpsParams } };
    if (c.html.perIssue) {
      const biggest = html.op === 'issues.overheadBatch' ? Math.max(...byLevel(pinned).map((g) => g.issues.length)) : pinned.length;
      if (biggest > SHOT_LIMIT) notes.push(`Only the first ${SHOT_LIMIT} issues of a page get a 3D picture of their own; the others show the overview.`);
    }
  }

  let pdf: OpCall | null = null;
  if (wantPdf && issues.length) {
    pdf = {
      op: 'issues.report',
      params: {
        ids: issues.map(refOf), summary: c.pdf.summary, page: c.pdf.page, photos: c.pdf.photos, sitePlan: c.pdf.sitePlan, title: name, fileName: base, ...(c.pdf.modelViews ? {} : { modelViews: false }), ...(c.links ? {} : { links: false }), ...(c.html.look === 'seethrough' ? { look: 'seethrough' } : {}), ...cap,
      },
    };
  }
  return { html, pdf, count: issues.length, pinned: pinned.length, notes };
}

/** The per-job keys of a parameter set (a batch job takes what a job takes). */
function pickJob(p: Record<string, unknown>): Record<string, unknown> {
  const { compass, marks, headingUp, nearbyMode, captions } = p as Record<string, unknown>;
  return { ...(compass !== undefined ? { compass } : {}), ...(marks !== undefined ? { marks } : {}), ...(headingUp !== undefined ? { headingUp } : {}), ...(nearbyMode !== undefined ? { nearbyMode } : {}), ...(captions !== undefined ? { captions } : {}) };
}


// ---------------------------------------------------------------- how big and how long

export interface Estimate {
  /** Bytes of what is downloaded (one file, or the zip of them). */
  bytes: number;
  seconds: number;
  html: number;
  pdf: number;
  /** "about 1.5 MB, about 30 s". */
  text: string;
}

/** The size and time of the export the plan makes, from the model's element count and the photos of the chosen issues. Fitted to measured exports (overheadShots.ts). */
export function estimate(plan: FieldPlan, facts: Pick<FieldFacts, 'elements' | 'photos' | 'triangles' | 'area' | 'storeys'>): Estimate {
  const el = facts.elements ?? 0;
  let html = 0;
  let pdf = 0;
  let seconds = 0.1;
  const h = plan.html;
  if (h) {
    const jobs = h.op === 'issues.overheadBatch' ? ((h.params['jobs'] as Array<{ ids?: unknown[] }>) ?? []) : [{ ids: (h.params['ids'] as unknown[]) ?? [] }];
    const render = h.params['render'] === true;
    for (const j of jobs) {
      const n = (j.ids ?? []).length;
      const shots = render && h.params['shots'] === true ? Math.min(n, SHOT_LIMIT) : 0;
      const area = render && h.params['area'] === true ? 1 : 0;
      const pics = (shots * shotPageBytes(el)) + (area ? areaPageBytes(el) : 0);
      const m3 = h.params['model3d'] === 'near' ? model3dBytes(facts, n, Number(h.params['model3dRadius']) || MODEL3D_RADIUS_DEFAULT) : 0;
      const base = PAGE_BASE_BYTES + planSvgBytes(el) + n * ISSUE_PAGE_BYTES + (render ? PICTURES_SCRIPT_BYTES : 0) + m3;
      html += base + (render ? pics : 0);
      seconds += (shots + area) * pictureSeconds(el);
    }
    if (h.params['photos'] === true) html += (facts.photos ?? 0) * PHOTO_PAGE_BYTES;
  }
  const p = plan.pdf;
  if (p) {
    const n = ((p.params['ids'] as unknown[]) ?? []).length;
    pdf = PDF_BASE_BYTES + n * pdfSheetBytes(el) + (p.params['photos'] !== false ? (facts.photos ?? 0) * PHOTO_PAGE_BYTES * 0.8 : 0);
    seconds += n * (p.params['modelViews'] === false ? 0.1 : pictureSeconds(el) + 0.1);
  }
  const bytes = Math.round(html + pdf);
  const lead = plan.count ? `about ${sizeText(bytes)}, about ${secondsText(seconds)}` : '';
  return { bytes, seconds, html: Math.round(html), pdf: Math.round(pdf), text: lead.replace('about under', 'under') };
}

// ---------------------------------------------------------------- remembered choices

export const CHOICE_PATH = 'issues.fieldExport.choice';

/**
 * What is kept of a choice between visits: the options, never the issues, the name or a reference. (A person's name or a key cannot get in:
 * nothing free-typed is stored.)
 */
export function storable(c: FieldChoice): Record<string, unknown> {
  return {
    which: c.which === 'near' ? 'near' : undefined, radius: c.radius, sameLevel: c.sameLevel, format: c.format,
    html: c.html, pdf: c.pdf, captions: { on: c.captions.on, words: c.captions.words.filter((w) => /^[\w .-]{1,80}$/.test(w)) }, perLevel: c.perLevel, links: c.links, priorityFirst: c.priorityFirst,
  };
}

/** The key of the remembered choices of one project: the model name goes in as a hash, never as text. */
export const projectChoicePath = (modelName: string): string => {
  let h = 0x811c9dc5;
  for (const ch of modelName) { h ^= ch.codePointAt(0)!; h = Math.imul(h, 0x01000193) >>> 0; }
  return `${CHOICE_PATH}.${h.toString(16).padStart(8, '0')}`;
};

/** The title a new export starts with: the model and the day ("fzk-haus walk 2026-12-10"). Letters, digits, space, dot and dash only. */
export function defaultTitle(modelName: string, date: Date): string {
  const m = displayModelName(modelName.split(',')[0]!.trim()).replace(/[^\w .-]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 40);
  const d = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
  return `${m || 'Field'} walk ${d}`;
}

/** What is kept for one project: the options, and the title typed there when it is plain words (letters, digits, space, dot and dash). Never an issue. */
export function projectStorable(c: FieldChoice): Record<string, unknown> {
  const name = c.name.trim();
  return { ...storable(c), ...(/^[\w .-]{1,80}$/.test(name) ? { name } : {}) };
}

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const bool = (v: unknown, d: boolean): boolean => (typeof v === 'boolean' ? v : d);
const oneOf = <T extends string>(v: unknown, list: readonly T[], d: T): T => (typeof v === 'string' && (list as readonly string[]).includes(v) ? (v as T) : d);
const numIn = (v: unknown, lo: number, hi: number, d: number): number => (typeof v === 'number' && Number.isFinite(v) && v >= lo && v <= hi ? v : d);

/** A stored choice of any older shape over the defaults: bad parts fall back. */
export function restoreChoice(raw: unknown): FieldChoice {
  const d = defaultChoice();
  if (!isObj(raw)) return d;
  const h = isObj(raw['html']) ? raw['html'] : {};
  const p = isObj(raw['pdf']) ? raw['pdf'] : {};
  const k = isObj(raw['captions']) ? raw['captions'] : {};
  const words = Array.isArray(k['words']) ? k['words'].filter((w): w is string => typeof w === 'string' && /^[\w .-]{1,80}$/.test(w)).slice(0, 6) : d.captions.words;
  const name = typeof raw['name'] === 'string' && /^[\w .-]{1,80}$/.test(raw['name'].trim()) ? raw['name'].trim() : d.name;
  return {
    ...d,
    name,
    format: oneOf(raw['format'], ['html', 'pdf', 'both'] as const, d.format),
    radius: numIn(raw['radius'], 1, 1000, d.radius),
    sameLevel: bool(raw['sameLevel'], d.sameLevel),
    perLevel: bool(raw['perLevel'], d.perLevel),
    links: bool(raw['links'], d.links),
    priorityFirst: bool(raw['priorityFirst'], d.priorityFirst),
    html: {
      panes: oneOf(h['panes'], ['both', 'plan', '3d'] as const, d.html.panes),
      panel: oneOf(h['panel'], ['open', 'closed', 'none'] as const, d.html.panel),
      gps: bool(h['gps'], d.html.gps), compass: bool(h['compass'], d.html.compass), marks: bool(h['marks'], d.html.marks), headingUp: bool(h['headingUp'], d.html.headingUp),
      nearby: bool(h['nearby'], d.html.nearby), nearbyRadius: numIn(h['nearbyRadius'], 5, 500, d.html.nearbyRadius),
      photos: bool(h['photos'], d.html.photos), progress: bool(h['progress'], d.html.progress),
      area: bool(h['area'], d.html.area), perIssue: bool(h['perIssue'], d.html.perIssue), look: oneOf(h['look'], FIELD_LOOKS, d.html.look),
      model3d: bool(h['model3d'], d.html.model3d), model3dRadius: MODEL3D_RADII.includes(Number(h['model3dRadius'])) ? Number(h['model3dRadius']) : d.html.model3dRadius,
    },
    pdf: { summary: bool(p['summary'], d.pdf.summary), page: oneOf(p['page'], ['A4', 'Letter'] as const, d.pdf.page), photos: bool(p['photos'], d.pdf.photos), sitePlan: bool(p['sitePlan'], d.pdf.sitePlan), modelViews: bool(p['modelViews'], d.pdf.modelViews) },
    captions: { on: bool(k['on'], d.captions.on), words: words.length ? words : d.captions.words },
  };
}

/** A line that says what will be written: "3 issues: one HTML page and a PDF of 4 pages (a summary and 3 sheets)". */
export function planSummary(p: FieldPlan, c: FieldChoice): string {
  const parts: string[] = [];
  if (p.html) parts.push(p.html.op === 'issues.overheadBatch' ? `one HTML page per level (${((p.html.params['jobs'] as unknown[]) ?? []).length})` : 'one HTML page');
  if (p.pdf) parts.push(`a PDF of ${pdfPages(p.count, c.pdf.summary)} page${pdfPages(p.count, c.pdf.summary) === 1 ? '' : 's'}`);
  return `${p.count} issue${p.count === 1 ? '' : 's'}: ${parts.join(' and ') || 'nothing to write'}`;
}

/** The pages of the PDF: a sheet per issue, plus the summary (one cover page up to `rows` issues; the report's cover table holds more on later pages). */
export function pdfPages(issues: number, summary: boolean, coverRows = 28): number {
  return issues + (summary ? Math.max(1, Math.ceil(issues / coverRows)) : 0);
}
