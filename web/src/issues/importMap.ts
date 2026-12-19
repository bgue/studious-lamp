// Field import, step 2: guess what each column is (design 4.2). Header synonyms scored against a sample of 50 values.
// Pure. `confidence` = half the header score, half the value score; under 0.6 the dialog shows "check".

import type { ColumnMapping, FieldTemplate, ImportTarget, ParsedImport } from './fieldTypes';

export const CHECK_BELOW = 0.6;
export const SAMPLE = 50;
export const DEFAULT_SET = 'Field';

type Singular = Exclude<ImportTarget, 'ignore' | 'person' | 'upstreamId' | 'space' | 'source' | { pset: string; prop: string }>;

/** Header words per target, punctuation and case ignored; multi-word entries are written joined (`assignedto`). */
export const SYNONYMS: Readonly<Record<Singular, readonly string[]>> = {
  externalId: ['id', 'no', 'number', 'ref', 'item', 'wo', 'rfino', 'rfinumber', 'issueid', 'issueno', 'itemno', 'itemid', 'workorder', 'workorderno', 'punchno', 'reference', 'externalid'],
  title: ['title', 'subject', 'summary', 'name', 'issue', 'heading'],
  description: ['description', 'desc', 'details', 'detail', 'remarks', 'remark', 'notes', 'note', 'comment', 'comments', 'text'],
  type: ['type', 'category', 'kind', 'issuetype'],
  status: ['status', 'state'],
  priority: ['priority', 'prio', 'severity', 'urgency'],
  dueDate: ['due', 'duedate', 'deadline', 'targetdate', 'duedatum'],
  labels: ['labels', 'label', 'tags', 'keywords'],
  level: ['level', 'storey', 'story', 'floor', 'lvl', 'geschoss', 'etage'],
  tag: ['tag', 'equipment', 'asset', 'mark', 'element', 'component', 'kks', 'lineno', 'equipmenttag', 'assettag', 'tagno', 'tagnumber', 'equipmentno', 'equipmentid', 'assetid', 'mark', 'kennzeichen'],
  globalId: ['guid', 'globalid', 'ifcguid', 'ifcglobalid', 'elementguid'],
  x: ['x', 'easting', 'east', 'xcoord', 'xcoordinate', 'positionx', 'locationx', 'coordx', 'pointx', 'pinx'],
  y: ['y', 'northing', 'north', 'ycoord', 'ycoordinate', 'positiony', 'locationy', 'coordy', 'pointy', 'piny'],
  z: ['z', 'elev', 'zcoord', 'zcoordinate', 'positionz', 'locationz', 'coordz', 'pointz', 'pinz', 'height'],
  elevation: ['elevation', 'alt', 'altitude', 'ele'],
  lat: ['lat', 'latitude', 'breite'],
  lon: ['lon', 'lng', 'long', 'longitude', 'laenge'],
};
export const PERSON_SYNONYMS = ['assignee', 'assignedto', 'owner', 'inspector', 'raisedby', 'author', 'reporter', 'responsible', 'createdby', 'zustaendig'];
/** The canonical names of format `xray-issue-import/1` (a JSON key or a CSV header) and what each is. Exact, case sensitive, confidence 1 in a file that declares the format. */
export const CANONICAL: Readonly<Record<string, Singular | 'person'>> = {
  externalId: 'externalId', title: 'title', type: 'type', status: 'status', priority: 'priority', description: 'description', due: 'dueDate', level: 'level', tag: 'tag',
  globalId: 'globalId', x: 'x', y: 'y', z: 'z', lat: 'lat', lon: 'lon', elevation: 'elevation', assignee: 'person', labels: 'labels',
};
/** Format 2 adds two anchors to the canonical names. */
export const CANONICAL_V2: Readonly<Record<string, Singular | 'person' | 'upstreamId' | 'space' | 'source'>> = { ...CANONICAL, upstreamId: 'upstreamId', space: 'space' };
/** `Set.Prop`, `props.Set.Prop` and `psets.Set.Prop` name a property of a set. The prefixes `props.` and `psets.` are not part of the set name. */
export const PROP_PREFIX = /^(?:psets?|props)\./i;
const SET_PROP = /^([^.\s]+)\.([^.\s].*)$/;
/** One-letter words match only the whole header. */
const WHOLE_ONLY = new Set(['x', 'y', 'z', 'no', 'id']);

const words = (h: string): string[] =>
  h.replace(/([a-z])([A-Z])/g, '$1 $2').toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);
const joined = (h: string): string => h.toLowerCase().replace(/[^a-z0-9]/g, '');

function headerScore(header: string, syn: readonly string[]): number {
  const j = joined(header);
  if (syn.includes(j)) return 1;
  const ws = words(header);
  return ws.length > 1 && ws.some((w) => syn.includes(w) && !WHOLE_ONLY.has(w)) ? 0.7 : 0;
}

// ---------------------------------------------------------------- level text

/** `Level 02`, `LVL2`, `L2`, `02`, `2` all give `2`; other text keeps its letters and digits. */
export function normLevel(s: string): string {
  const t = s.toLowerCase().replace(/[^a-z0-9äöüß]+/g, ' ').trim().replace(/^(level|lvl|l|ebene|geschoss|floor|storey|story)\s*/, '');
  return t.replace(/\b0+(\d)/g, '$1').replace(/\s+/g, '');
}

// ---------------------------------------------------------------- value checks

const GUID22 = /^[0-9A-Za-z_$]{22}$/;
const isNum = (s: string): boolean => s !== '' && Number.isFinite(Number(s.replace(',', '.')));
export const numOf = (s: string): number => Number(s.replace(',', '.'));
const ratio = (vals: readonly string[], f: (s: string) => boolean): number => (vals.length ? vals.filter(f).length / vals.length : 0);

/** Value score 0..1 of a column for a target; 0 means the target is impossible for this column. */
function valueScore(target: Singular | 'person', vals: readonly string[], storeys: readonly string[]): number {
  const n = vals.length;
  if (n === 0) return 0.3;
  const distinct = new Set(vals.map((v) => v.toLowerCase())).size;
  switch (target) {
    case 'externalId': return distinct / n >= 0.95 && vals.every((v) => v.length <= 40) ? 1 : 0.1;
    case 'title': return ratio(vals, (v) => v.length > 8 || v.includes(' ')) >= 0.5 ? 1 : 0.5;
    case 'description': return 0.9;
    case 'type': case 'status': case 'priority': return distinct <= Math.max(12, n * 0.2) ? 1 : 0.1;
    case 'dueDate': return ratio(vals, (v) => /^\d{4}-\d{2}-\d{2}/.test(v) || /^\d{1,2}[./]\d{1,2}[./]\d{2,4}$/.test(v)) >= 0.8 ? 1 : 0;
    case 'labels': return 0.6;
    case 'level': {
      if (!storeys.length) return 0.6;
      const set = new Set(storeys.map(normLevel));
      return ratio(vals, (v) => set.has(normLevel(v))) >= 0.5 ? 1 : 0.1;
    }
    case 'tag': return ratio(vals, (v) => v.length <= 40 && /[A-Za-z]/.test(v) && /\d/.test(v)) >= 0.6 ? 1 : 0.1;
    case 'globalId': return ratio(vals, (v) => GUID22.test(v)) >= 0.8 ? 1 : 0;
    case 'x': case 'y': case 'z': case 'elevation': return ratio(vals, isNum) >= 0.9 ? 1 : 0;
    case 'lat': return ratio(vals, (v) => isNum(v) && Math.abs(numOf(v)) <= 90) >= 0.9 ? 1 : 0;
    case 'lon': return ratio(vals, (v) => isNum(v) && Math.abs(numOf(v)) <= 180) >= 0.9 ? 1 : 0;
    case 'person': return 1;
  }
}

function sampleOf(parsed: ParsedImport, column: string): string[] {
  const out: string[] = [];
  const rows = parsed.rows;
  const stride = Math.max(1, Math.floor(rows.length / SAMPLE));
  for (let i = 0; i < rows.length && out.length < SAMPLE; i += stride) {
    const v = rows[i]!.cells[column];
    if (v) out.push(v);
  }
  return out;
}

/** Three sample values of a column for the dialog (first non-empty). */
export function samplesOf(parsed: ParsedImport, column: string, n = 3): string[] {
  const out: string[] = [];
  for (const r of parsed.rows) {
    const v = r.cells[column];
    if (v) {
      out.push(v);
      if (out.length >= n) break;
    }
  }
  return out;
}

export interface MapContext {
  /** Storey names of the loaded model (for the level check). */
  storeys: readonly string[];
  templates: readonly FieldTemplate[];
  /** The set that takes columns nothing else claims. Default `Field`. */
  setName?: string;
}

/** A name usable as a property or set name: no dot and no quotes (design section 2). */
export const cleanName = (s: string, max = 60): string => s.replace(/[.'"`]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, max);

const TARGET_ORDER: Singular[] = ['globalId', 'externalId', 'lat', 'lon', 'x', 'y', 'z', 'elevation', 'tag', 'level', 'title', 'type', 'status', 'priority', 'dueDate', 'description', 'labels'];

export function detectMapping(parsed: ParsedImport, ctx: MapContext): ColumnMapping[] {
  const setName = cleanName(ctx.setName ?? DEFAULT_SET) || DEFAULT_SET;
  interface Cand { column: string; target: Singular | 'person'; conf: number; rank: number }
  const cands: Cand[] = [];
  // a file that declares the format uses the canonical names: taken as they are
  const canonical = new Map<string, Singular | 'person' | 'upstreamId' | 'space' | 'source'>();
  if (parsed.meta?.declared) {
    const names = parsed.meta.version === 2 ? CANONICAL_V2 : CANONICAL;
    for (const c of parsed.columns) if (Object.hasOwn(names, c)) canonical.set(c, names[c]!);
  }
  // format 2 anchors in a CSV: the header `upstreamId` always (version 1 had no such anchor); `space` and `source` only in a file with typed or link headers
  if (!parsed.meta?.declared) {
    for (const c of parsed.columns) {
      const j = joined(c);
      if (j === 'upstreamid') canonical.set(c, 'upstreamId');
      else if (j === 'space' && parsed.meta?.version === 2) canonical.set(c, 'space');
      else if (j === 'source' && parsed.meta?.version === 2) canonical.set(c, 'source');
    }
  }
  for (const column of parsed.columns) {
    if (PROP_PREFIX.test(column) || canonical.has(column)) continue;
    const vals = sampleOf(parsed, column);
    const personH = headerScore(column, PERSON_SYNONYMS);
    if (personH > 0) cands.push({ column, target: 'person', conf: 0.5 * personH + 0.5, rank: -1 });
    TARGET_ORDER.forEach((target, rank) => {
      const h = headerScore(column, SYNONYMS[target]);
      if (h === 0) return;
      const v = valueScore(target, vals, ctx.storeys);
      if (v === 0) return;
      cands.push({ column, target, conf: 0.5 * h + 0.5 * v, rank });
    });
  }
  cands.sort((a, b) => b.conf - a.conf || a.rank - b.rank);
  const byColumn = new Map<string, ColumnMapping>();
  const taken = new Set<string>();
  for (const [column, target] of canonical) {
    if (target !== 'person' && target !== 'upstreamId' && target !== 'space' && target !== 'source') taken.add(target);
    byColumn.set(column, { column, target, confidence: 1 });
  }
  for (const c of cands) {
    if (byColumn.has(c.column)) continue;
    if (c.target !== 'person') {
      if (taken.has(c.target)) continue;
      taken.add(c.target);
    }
    byColumn.set(c.column, { column: c.column, target: c.target, confidence: Math.round(c.conf * 100) / 100 });
  }
  const templateProp = new Map<string, { pset: string; prop: string }>();
  for (const t of ctx.templates) for (const p of t.props) templateProp.set(joined(p.name), { pset: t.name, prop: p.name });
  return parsed.columns.map((column): ColumnMapping => {
    const got = byColumn.get(column);
    if (got) return got;
    const dotted = /^(?:psets?|props)\.([^.]+)\.(.+)$/i.exec(column) ?? SET_PROP.exec(column);
    if (dotted && cleanName(dotted[1]!) && cleanName(dotted[2]!)) return { column, target: { pset: cleanName(dotted[1]!), prop: cleanName(dotted[2]!) }, confidence: 1 };
    const tp = templateProp.get(joined(column));
    if (tp) return { column, target: tp, confidence: 0.9 };
    const prop = cleanName(column);
    return prop ? { column, target: { pset: setName, prop }, confidence: 0.7 } : { column, target: 'ignore', confidence: 1 };
  });
}

export const needsCheck = (m: ColumnMapping): boolean => m.confidence < CHECK_BELOW;

// ---------------------------------------------------------------- source name

/** `punch-2026-12-01.csv` -> `punch`. A trailing date (any common order of digits) or version is not part of the name. */
export function sourceNameOf(fileName: string): string {
  let base = fileName.replace(/^.*[\\/]/, '').replace(/\.[A-Za-z0-9]{1,5}$/, '').trim();
  const orig = base;
  const tail = /[\s._-]*(?:\(\d+\)|v\d+(?:\.\d+)*|rev\.?\s*\w{1,2}|\d{4}[-_.]\d{1,2}[-_.]\d{1,2}|\d{1,2}[-_.]\d{1,2}[-_.]\d{4}|\d{8}|\d{6})$/i;
  for (let i = 0; i < 3; i++) {
    const next = base.replace(tail, '');
    if (next === base) break;
    base = next;
  }
  return base || orig || 'import';
}

// ---------------------------------------------------------------- remembered mapping

interface StorageLike {
  getItem(k: string): string | null;
  setItem(k: string, v: string): void;
}
const memKey = (source: string): string => `xray.field.importMap.${source.trim().toLowerCase()}`;

export function rememberMapping(storage: StorageLike | null, source: string, mapping: readonly ColumnMapping[]): void {
  try {
    storage?.setItem(memKey(source), JSON.stringify(mapping.map((m) => [m.column, m.target])));
  } catch { /* storage full or blocked */ }
}

/** The mapping remembered for `source`, laid over the detected one: only columns still present in the file are taken. */
export function recallMapping(storage: StorageLike | null, source: string, detected: readonly ColumnMapping[]): ColumnMapping[] {
  let saved: Array<[string, ImportTarget]> = [];
  try {
    const raw = storage?.getItem(memKey(source));
    if (raw) saved = JSON.parse(raw) as Array<[string, ImportTarget]>;
  } catch { return [...detected]; }
  if (!Array.isArray(saved)) return [...detected];
  const by = new Map(saved.filter((e) => Array.isArray(e) && typeof e[0] === 'string').map((e) => [e[0], e[1]] as const));
  return detected.map((d) => (by.has(d.column) ? { column: d.column, target: by.get(d.column)!, confidence: 1 } : d));
}
