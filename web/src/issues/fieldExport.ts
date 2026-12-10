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
import type { PageSize } from './reportPdf';

export type Which = 'selection' | 'filter' | 'open' | 'near';
export type Format = 'html' | 'pdf' | 'both';
export type Panes = 'both' | 'plan' | '3d';
export type PanelMode = 'open' | 'closed' | 'none';
/** How the plan and the 3D pictures are drawn (issues.overhead `look`). cutaway: only what starts below a cut just above the highest issue, so roofs and upper decks do not hide the rooms. */
export type FieldLook = 'cutaway' | 'current' | 'solid' | 'ghost' | 'xray' | 'glow';
export const FIELD_LOOKS: readonly FieldLook[] = ['cutaway', 'current', 'solid', 'ghost', 'xray', 'glow'];

/** The most issues that get a 3D picture of their own in one page (the page grows with each picture). */
export const SHOT_LIMIT = 60;

/** The operator's `pictures` choice: which 3D pictures the page carries. */
export type Pictures = 'none' | 'area' | 'issues' | 'both';
export const PICTURES: readonly Pictures[] = ['none', 'area', 'issues', 'both'];
export const picturesOf = (c: FieldChoice): Pictures => (c.html.area && c.html.perIssue ? 'both' : c.html.area ? 'area' : c.html.perIssue ? 'issues' : 'none');

export const WHICH_LABELS: Record<Which, string> = { selection: 'The selected issues', filter: 'What the list shows (the filter)', open: 'All open issues', near: 'Near an issue' };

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
  };
  /** `modelViews`: an issue without a stored snapshot gets a 3D picture drawn from the model (the viewpoint, else its element, else the pin). */
  pdf: { summary: boolean; page: PageSize; photos: boolean; sitePlan: boolean; modelViews: boolean };
  captions: { on: boolean; words: string[] };
  /** One file per level (a zip with an index). */
  perLevel: boolean;
}

export const defaultChoice = (): FieldChoice => ({
  which: 'selection', nearIssue: null, radius: 10, sameLevel: true, format: 'html', name: 'Field issues',
  html: { panes: 'both', panel: 'closed', gps: true, compass: true, marks: true, headingUp: false, nearby: true, nearbyRadius: 25, photos: false, progress: false, area: true, perIssue: true, look: 'cutaway' },
  pdf: { summary: true, page: 'A4', photos: true, sitePlan: true, modelViews: true },
  captions: { on: false, words: ['number', 'title'] },
  perLevel: false,
});

/** What the dialog knows of an issue: enough to count, preview and build the parameters. */
export interface FieldIssue {
  guid: string;
  /** The number on its pin; absent for an issue that never had one. */
  n?: number;
  title: string;
  level: string;
  open: boolean;
  /** It has a pin: only those are on a plan. */
  pin: boolean;
}

export interface Pools {
  /** The issues picked in the list, in list order. */
  selection: readonly string[];
  /** The issues the list shows, in list order. */
  filter: readonly string[];
  /** Every open issue of the model. */
  open: readonly string[];
  /** The result of `near`, when it could be worked out. */
  near: readonly string[];
}

/** The guids the choice names. */
export function chosenGuids(c: FieldChoice, p: Pools): string[] {
  return [...(c.which === 'selection' ? p.selection : c.which === 'filter' ? p.filter : c.which === 'open' ? p.open : p.near)];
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
    summary: c.pdf.summary, page: c.pdf.page, pdfPhotos: c.pdf.photos, sitePlan: c.pdf.sitePlan, modelViews: c.pdf.modelViews,
    perLevel: c.perLevel,
    ...cap,
  };
}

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
  if (wantHtml && pinned.length < issues.length) notes.push(`${issues.length - pinned.length} issue${issues.length - pinned.length === 1 ? ' has' : 's have'} no pin and ${issues.length - pinned.length === 1 ? 'is' : 'are'} left out of the page (the PDF has them).`);
  const gps = c.html.gps && o.located;
  if (wantHtml && c.html.gps && !o.located) notes.push('The model has no location, so the page has no GPS (Settings > Map > Align manually sets one).');
  const name = c.name.trim() || 'Field issues';
  const cap = captionParam(c);
  // the 3D pictures: the viewer draws them (render); with none the page has no 3D pane, so it starts with the plan
  const pics = c.html.area || c.html.perIssue;
  const render = pics ? { render: true, area: c.html.area, shots: c.html.perIssue, shotLimit: SHOT_LIMIT, png: false } : {};
  const panes = pics ? c.html.panes : 'plan';

  let html: OpCall | null = null;
  if (wantHtml && pinned.length) {
    const page = {
      format: 'html', filter: false, title: name,
      panes, panel: c.html.panel, ...render, look: c.html.look,
      ...(c.html.photos ? { photos: true } : {}),
      ...(c.html.progress ? { progress: true } : {}),
      ...cap,
    };
    const gpsParams = gps ? { gps: true, nearby: c.html.nearbyRadius, ...(c.html.compass ? {} : { compass: false }), ...(c.html.marks ? {} : { marks: false }), ...(c.html.headingUp ? { headingUp: true } : {}), ...(c.html.nearby ? {} : { nearbyMode: false }) } : {};
    if (c.perLevel) {
      const groups = byLevel(pinned);
      if (groups.length > 1) {
        html = {
          op: 'issues.overheadBatch',
          params: {
            filter: false,
            jobs: groups.map((g) => ({ name: `${name} ${g.level || 'no level'}`.trim(), ids: g.issues.map(refOf), title: `${name}: ${g.level || 'no level'}`, format: 'html', look: c.html.look, ...(gps ? { gps: true } : {}), ...pickJob(gpsParams), ...pickJob(cap) })),
            panes, panel: c.html.panel, ...render,
            ...(c.html.photos ? { photos: true } : {}), ...(c.html.progress ? { progress: true } : {}),
            ...(gps ? { nearby: c.html.nearbyRadius } : {}),
          },
        };
      }
    }
    if (!html) html = { op: 'issues.overhead', params: { ids: pinned.map(refOf), ...page, ...gpsParams } };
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
        ids: issues.map(refOf), summary: c.pdf.summary, page: c.pdf.page, photos: c.pdf.photos, sitePlan: c.pdf.sitePlan, title: name, ...(c.pdf.modelViews ? {} : { modelViews: false }), ...cap,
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

// ---------------------------------------------------------------- remembered choices

export const CHOICE_PATH = 'issues.fieldExport.choice';

/**
 * What is kept of a choice between visits: the options, never the issues, the name or a reference. (A person's name or a key cannot get in:
 * nothing free-typed is stored.)
 */
export function storable(c: FieldChoice): Record<string, unknown> {
  return {
    which: c.which === 'near' ? 'near' : undefined, radius: c.radius, sameLevel: c.sameLevel, format: c.format,
    html: c.html, pdf: c.pdf, captions: { on: c.captions.on, words: c.captions.words.filter((w) => /^[\w .-]{1,80}$/.test(w)) }, perLevel: c.perLevel,
  };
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
  return {
    ...d,
    format: oneOf(raw['format'], ['html', 'pdf', 'both'] as const, d.format),
    radius: numIn(raw['radius'], 1, 1000, d.radius),
    sameLevel: bool(raw['sameLevel'], d.sameLevel),
    perLevel: bool(raw['perLevel'], d.perLevel),
    html: {
      panes: oneOf(h['panes'], ['both', 'plan', '3d'] as const, d.html.panes),
      panel: oneOf(h['panel'], ['open', 'closed', 'none'] as const, d.html.panel),
      gps: bool(h['gps'], d.html.gps), compass: bool(h['compass'], d.html.compass), marks: bool(h['marks'], d.html.marks), headingUp: bool(h['headingUp'], d.html.headingUp),
      nearby: bool(h['nearby'], d.html.nearby), nearbyRadius: numIn(h['nearbyRadius'], 5, 500, d.html.nearbyRadius),
      photos: bool(h['photos'], d.html.photos), progress: bool(h['progress'], d.html.progress),
      area: bool(h['area'], d.html.area), perIssue: bool(h['perIssue'], d.html.perIssue), look: oneOf(h['look'], FIELD_LOOKS, d.html.look),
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
