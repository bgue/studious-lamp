// The properties panel of the exported HTML pages, the data part (pure): what the panel shows of one issue, and the starting layout of the
// page (`panes`, `panel`). The markup, style and script are in overheadPanel.ts. Tested in tests/issues-overhead-panel.test.ts.
//
// Privacy. A detail carries only what the panel shows: number, title, type, status, priority, level, area, position, description, stage,
// the dates, and the property sets of the issue as key : value tables (the grouping of the issue details, propsModel.setViews). Never labels,
// comments, viewpoints or the guid; the links (https, http, mailto; label, kind, address) unless the export clears "Links". A person (the assignee, who created or changed the issue) only with `people`, the export's opt-in;
// without it also no property whose key names a person (personField.ts), no e-mail address in a value and, whatever the opt-in, no property
// that a template marks private and none whose key names a token, key or password.

import type { FieldTopic, FieldValue } from './fieldTypes';
import { mayShowProp } from './personField';
import { labelOfLink, safeHref } from './importLinks';
import { setViews } from './propsModel';
import { issuePath } from '../partition/path';

export interface PinDetail {
  /** Level, and the place in the partitions other than the level (area, unit, cell: "Unit 20 › Bay C-D"). */
  lv?: string;
  ar?: string;
  /** "x 12.3  y 4.5  z 1.0 m", IFC frame. */
  pos: string;
  /** The stage of the issue and its description. */
  sg?: string;
  de?: string;
  /** Due, created and last changed date (YYYY-MM-DD). */
  du?: string;
  cr?: string;
  mo?: string;
  /** Only with `people`: assigned to, created by, last changed by. */
  as?: string;
  cb?: string;
  mb?: string;
  /** The property sets: [set, [[key, value], ...]]. */
  ps?: Array<[string, Array<[string, string]>]>;
  /** The links of the issue (format 2): [label, kind, address]. Only url links that pass the link checks; unless the export clears "Links". */
  lk?: Array<[string, string, string]>;
  /** Only with `photos`: the issue's pictures (overheadPhotos.ts). */
  ph?: Array<{ s: string; w: number; h: number; c?: string; t?: string; g?: [number, number] }>;
}

/** The most the panel carries of one issue: sets, properties per set, characters of a value and of the description. */
export const MAX_SETS = 16;
export const MAX_PROPS = 40;
export const MAX_VALUE = 300;
export const MAX_DESC = 2000;
export const MAX_LINKS = 20;

const cut = (s: string, n: number): string => (s.length > n ? `${s.slice(0, n - 1)}…` : s);
const day = (s: string | undefined): string | undefined => {
  const t = (s ?? '').trim();
  if (!t) return undefined;
  return /^\d{4}-\d{2}-\d{2}/.test(t) ? t.slice(0, 10) : cut(t, 40);
};
const num = (v: number): string => (Math.round(v * 100) / 100).toFixed(2).replace(/\.?0+$/, '');
const text = (v: string | number | boolean): string => (typeof v === 'boolean' ? (v ? 'Yes' : 'No') : cut(String(v), MAX_VALUE));

/** One property the page shows, with its value as the issue model has it (a number stays a number). */
export interface ShownProp { name: string; value: FieldValue; type: string; unit?: string }

/**
 * The property sets of an issue that a page may show: the one rule for the panel (`pinDetail`) and for the public payload (overheadPayload.ts).
 * No private property, no person (unless `people`), no secret, no empty value; at most MAX_SETS sets and MAX_PROPS properties each.
 */
export function shownSets(t: FieldTopic, people: boolean, isPrivate: (set: string, prop: string) => boolean): Array<{ set: string; rows: ShownProp[] }> {
  const sets: Array<{ set: string; rows: ShownProp[] }> = [];
  for (const v of setViews(t.field, [], [], false)) {
    if (sets.length >= MAX_SETS) break;
    const rows: ShownProp[] = [];
    for (const r of v.rows) {
      if (r.value === undefined || r.value === '' || rows.length >= MAX_PROPS) continue;
      if (!mayShowProp(v.name, r.key, r.value, people, isPrivate)) continue;
      if (!people && r.meta?.type === 'person') continue;
      rows.push({ name: r.key, value: r.value, type: r.meta?.type ?? r.type, ...(r.meta?.unit ? { unit: r.meta.unit } : {}) });
    }
    if (rows.length) sets.push({ set: v.name, rows });
  }
  return sets;
}

/** The detail of one issue for the panel. `isPrivate`: the template rule; `people`: the export's opt-in. */
export function pinDetail(t: FieldTopic, people: boolean, isPrivate: (set: string, prop: string) => boolean, links = true): PinDetail {
  const p = t.pin?.position;
  const path = issuePath(undefined, t.field?.location);
  const out: PinDetail = { pos: p ? `x ${num(p[0])}  y ${num(p[1])}  z ${num(p[2])} m` : '' };
  const lv = t.field?.level?.name?.trim();
  if (lv) out.lv = cut(lv, 120);
  if (path.text) out.ar = cut(path.text, 200);
  if (t.stage?.trim()) out.sg = cut(t.stage.trim(), 120);
  if (t.description?.trim()) out.de = cut(t.description.trim(), MAX_DESC);
  const du = day(t.dueDate); if (du) out.du = du;
  const cr = day(t.creationDate); if (cr) out.cr = cr;
  const mo = day(t.modifiedDate); if (mo) out.mo = mo;
  if (people) {
    if (t.assignedTo?.trim()) out.as = cut(t.assignedTo.trim(), 120);
    if (t.creationAuthor?.trim()) out.cb = cut(t.creationAuthor.trim(), 120);
    if (t.modifiedAuthor?.trim()) out.mb = cut(t.modifiedAuthor.trim(), 120);
  }
  const sets: NonNullable<PinDetail['ps']> = [];
  for (const v of shownSets(t, people, isPrivate)) sets.push([cut(v.set, 120), v.rows.map((r) => [cut(r.name, 120), text(r.value)] as [string, string])]);
  if (sets.length) out.ps = sets;
  if (links) {
    const lk: Array<[string, string, string]> = [];
    for (const l of t.field?.links ?? []) {
      const href = safeHref(l.url);
      if (!href || lk.length >= MAX_LINKS) continue;
      lk.push([cut(labelOfLink(l), 200), cut(l.kind, 40), href]);
    }
    if (lk.length) out.lk = lk;
  }
  return out;
}

// ---------------------------------------------------------------- the starting layout

export type Panes = 'both' | 'plan' | '3d';
export type PanelMode = 'open' | 'closed' | 'none';
export interface LayoutOptions { panes: Panes; panel: PanelMode }
export const PANES: readonly Panes[] = ['both', 'plan', '3d'];
export const PANEL_MODES: readonly PanelMode[] = ['open', 'closed', 'none'];
export const DEFAULT_LAYOUT: LayoutOptions = { panes: 'both', panel: 'closed' };

/** The starting layout from the parameters (`panes`, `panel`; absent: both, closed). Throws an Error that says what is allowed. */
export function parseLayout(p: { panes?: unknown; panel?: unknown }): LayoutOptions {
  const panes = p.panes === undefined ? DEFAULT_LAYOUT.panes : p.panes;
  const panel = p.panel === undefined ? DEFAULT_LAYOUT.panel : p.panel;
  if (typeof panes !== 'string' || !(PANES as readonly string[]).includes(panes)) throw new Error(`panes: ${PANES.join(', ')} (got ${JSON.stringify(panes)}); which of the 2D plan and the 3D picture the page starts with`);
  if (typeof panel !== 'string' || !(PANEL_MODES as readonly string[]).includes(panel)) throw new Error(`panel: ${PANEL_MODES.join(', ')} (got ${JSON.stringify(panel)}); the properties panel starts open, collapsed to its edge tab, or is left out`);
  return { panes: panes as Panes, panel: panel as PanelMode };
}
