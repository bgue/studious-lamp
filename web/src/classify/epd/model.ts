// EPD (Environmental Product Declaration) links: the library of EPDs of a model, the three linking levels (element, set, material),
// validation, the expired and unit checks, JSON and CSV exchange and the `XR_EPD` property set. Pure, no DOM, no network: a URL is
// only text here, the viewer opens it when a person clicks it. User documentation: docs/manual/18a-facets.md, "EPD".

import { parseCsvRows } from '../../identity/returned';
import { toCsv } from '../../tools/csv';

export const EPD_SCHEMA = 'xray-epd/1';
export const EPD_PSET = 'XR_EPD';

/** One entry of the library. `id` (the registration number) is the key; the other fields are text except `gwpA1A3`. */
export interface EpdEntry {
  id: string;
  programme: string;
  name: string;
  url: string;
  declaredUnit: string;
  /** kg CO2e per declared unit, modules A1 to A3. */
  gwpA1A3?: number;
  /** ISO date, YYYY-MM-DD. */
  validUntil?: string;
  note: string;
}

export interface EpdSet {
  name: string;
  epdId: string;
  /** GlobalIds. */
  members: string[];
}

/** Everything an EPD book holds for one model. */
export interface EpdState {
  entries: EpdEntry[];
  /** Material facet code (`CONCRETE`) to EPD id. */
  materials: Record<string, string>;
  sets: EpdSet[];
  /** GlobalId to EPD id (the per-element override). */
  elements: Record<string, string>;
}

export const emptyEpdState = (): EpdState => ({ entries: [], materials: {}, sets: [], elements: {} });

export type EpdLevel = 'element' | 'set' | 'material';

export interface EpdResolved {
  entry: EpdEntry;
  level: EpdLevel;
  /** The material code, the set name or the element's GlobalId the link comes from. */
  via: string;
}

/** Programme operators offered as suggestions (the field is free text). */
export const EPD_PROGRAMMES: readonly string[] = [
  'EPD International (environdec)', 'IBU', 'EC3', 'OEKOBAUDAT', 'INIES', 'EPD Norge', 'UL Environment', 'BRE Global', 'ECO Platform',
];

/** Declared units offered as suggestions, with the quantity each one needs from an element. */
export const EPD_UNITS: readonly string[] = ['m3', 'm2', 'm', 'kg', 't', 'pcs'];

const UNIT_ALIAS: Record<string, string> = {
  'm3': 'm3', 'm³': 'm3', 'cbm': 'm3', 'm2': 'm2', 'm²': 'm2', 'sqm': 'm2', 'm': 'm', 'lm': 'm', 'kg': 'kg', 't': 't', 'tonne': 't', 'tonnes': 't', 'pcs': 'pcs', 'pc': 'pcs', 'piece': 'pcs', 'pieces': 'pcs', 'unit': 'pcs', 'item': 'pcs',
};

/** The unit as one of EPD_UNITS, or null when it is empty or not one we know ("1 m3" and "per m³" count). */
export function normaliseUnit(u: string | undefined): string | null {
  const t = (u ?? '').trim().toLowerCase().replace(/^(1|per)\s*/, '').replace(/^1\s*/, '');
  return UNIT_ALIAS[t] ?? null;
}

// ---------------------------------------------------------------- validation

const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})$/;
export function isIsoDate(s: string): boolean {
  const m = ISO_DATE.exec(s);
  if (!m) return false;
  const d = new Date(Date.UTC(+m[1]!, +m[2]! - 1, +m[3]!));
  return d.getUTCFullYear() === +m[1]! && d.getUTCMonth() === +m[2]! - 1 && d.getUTCDate() === +m[3]!;
}

/** Only web links open from the viewer; anything else (javascript:, data:, file:) is refused. */
export const isWebUrl = (u: string): boolean => { try { const p = new URL(u); return p.protocol === 'https:' || p.protocol === 'http:'; } catch { return false; } };

/** Problems of an entry, as plain sentences. Empty when it is good. The id is the only required field. */
export function validateEntry(e: Partial<EpdEntry>): string[] {
  const out: string[] = [];
  if (!e.id || !e.id.trim()) out.push('An EPD needs an id or registration number.');
  if (e.url && !isWebUrl(e.url.trim())) out.push('The URL must start with https:// or http://.');
  if (e.gwpA1A3 !== undefined && !(typeof e.gwpA1A3 === 'number' && Number.isFinite(e.gwpA1A3))) out.push('GWP A1-A3 must be a number (kg CO2e per declared unit).');
  if (e.validUntil && !isIsoDate(e.validUntil)) out.push('"Valid until" must be a date as YYYY-MM-DD.');
  return out;
}

/** Make an entry from loose input: trimmed text, `gwpA1A3` and `validUntil` left out when empty. Throws an Error with the problems when it is not valid. */
export function makeEntry(p: Partial<Record<keyof EpdEntry, unknown>>): EpdEntry {
  const t = (v: unknown): string => (typeof v === 'string' ? v.trim() : typeof v === 'number' ? String(v) : '');
  const gwpRaw = p.gwpA1A3;
  const gwp = typeof gwpRaw === 'number' ? gwpRaw : t(gwpRaw) === '' ? undefined : Number(t(gwpRaw).replace(',', '.'));
  const e: EpdEntry = { id: t(p.id), programme: t(p.programme), name: t(p.name), url: t(p.url), declaredUnit: t(p.declaredUnit), note: t(p.note) };
  if (gwp !== undefined) e.gwpA1A3 = gwp;
  if (t(p.validUntil)) e.validUntil = t(p.validUntil);
  const problems = validateEntry(e);
  if (problems.length) throw new Error(problems.join(' '));
  return e;
}

/** Is the EPD past its valid-until date? `today` is an ISO date (default: today, UTC). The last day itself is still valid. */
export const isExpired = (e: Pick<EpdEntry, 'validUntil'>, today: string = new Date().toISOString().slice(0, 10)): boolean => !!e.validUntil && isIsoDate(e.validUntil) && e.validUntil < today;

/** Quantity names that make each unit usable for an element (a property key ends with one of them). */
const UNIT_QUANTITY: Record<string, RegExp> = {
  m3: /(Net|Gross)?Volume$/i,
  m2: /(Net|Gross)?(Side|Floor|Footprint|Surface)?Area$/i,
  m: /(Length|Perimeter|Height)$/i,
  kg: /(Net|Gross)?(Weight|Mass)$/i,
  t: /(Net|Gross)?(Weight|Mass)$/i,
};

export type UnitFit = 'ok' | 'missing' | 'unknown' | 'no-quantity';

/** Does the declared unit fit the element? `propKeys` are the element's property keys (`Qto_WallBaseQuantities.NetVolume`, ...). */
export function unitFit(unit: string | undefined, propKeys: readonly string[]): UnitFit {
  if (!unit || !unit.trim()) return 'missing';
  const u = normaliseUnit(unit);
  if (!u) return 'unknown';
  if (u === 'pcs') return 'ok';
  const re = UNIT_QUANTITY[u]!;
  return propKeys.some((k) => re.test(k.slice(k.lastIndexOf('.') + 1))) ? 'ok' : 'no-quantity';
}

/** The warnings of one resolved EPD on one element, as plain sentences (expired, unit missing or not fitting). */
export function epdWarnings(e: EpdEntry, propKeys: readonly string[] | undefined, today?: string): string[] {
  const out: string[] = [];
  if (isExpired(e, today)) out.push(`EPD ${e.id} expired on ${e.validUntil}.`);
  const fit = unitFit(e.declaredUnit, propKeys ?? []);
  if (fit === 'missing') out.push(`EPD ${e.id} has no declared unit.`);
  else if (fit === 'unknown') out.push(`The declared unit "${e.declaredUnit}" is not one of ${EPD_UNITS.join(', ')}.`);
  else if (fit === 'no-quantity' && propKeys && propKeys.length > 0) out.push(`This element has no quantity in ${normaliseUnit(e.declaredUnit)}, the declared unit of EPD ${e.id}.`);
  return out;
}

// ---------------------------------------------------------------- the three levels

/** The EPD of an element: its own link, else the first set that holds it, else its Material facet code. Null when none. */
export function resolveEpd(st: EpdState, gid: string, materialCode?: string): EpdResolved | null {
  const byId = (id: string | undefined): EpdEntry | undefined => (id === undefined ? undefined : st.entries.find((x) => x.id === id));
  const own = byId(st.elements[gid]);
  if (own) return { entry: own, level: 'element', via: gid };
  for (const s of st.sets) {
    if (!s.members.includes(gid)) continue;
    const e = byId(s.epdId);
    if (e) return { entry: e, level: 'set', via: s.name };
  }
  if (materialCode) {
    const e = byId(st.materials[materialCode]);
    if (e) return { entry: e, level: 'material', via: materialCode };
  }
  return null;
}

/** Remove the links that name an id the library does not hold (after a removal or an import). */
export function pruneLinks(st: EpdState): EpdState {
  const ids = new Set(st.entries.map((e) => e.id));
  return {
    entries: st.entries,
    materials: Object.fromEntries(Object.entries(st.materials).filter(([, v]) => ids.has(v))),
    sets: st.sets.filter((s) => ids.has(s.epdId)),
    elements: Object.fromEntries(Object.entries(st.elements).filter(([, v]) => ids.has(v))),
  };
}

/** Add or replace (same id) an entry. */
export function upsertEntry(st: EpdState, e: EpdEntry): EpdState {
  const i = st.entries.findIndex((x) => x.id === e.id);
  const entries = i < 0 ? [...st.entries, e] : st.entries.map((x, k) => (k === i ? e : x));
  return { ...st, entries };
}

export function removeEntry(st: EpdState, id: string): EpdState {
  return pruneLinks({ ...st, entries: st.entries.filter((e) => e.id !== id) });
}

// ---------------------------------------------------------------- JSON and CSV

export const EPD_CSV_COLUMNS = ['Id', 'Programme', 'Name', 'Url', 'DeclaredUnit', 'GwpA1A3', 'ValidUntil', 'Note'] as const;

export function exportEpdJson(st: EpdState): string {
  return JSON.stringify({ schema: EPD_SCHEMA, epds: st.entries, links: { materials: st.materials, sets: st.sets, elements: st.elements } }, null, 2);
}

export function exportEpdCsv(st: EpdState): string {
  return toCsv(EPD_CSV_COLUMNS, st.entries.map((e) => [e.id, e.programme, e.name, e.url, e.declaredUnit, e.gwpA1A3 ?? '', e.validUntil ?? '', e.note]));
}

export interface EpdImport {
  state: EpdState;
  /** Entries added or replaced. */
  count: number;
  /** Plain-language problems; the good rows still come in. */
  problems: string[];
}

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);

/** Read a library from JSON (our own export, or a bare array of entries) or from CSV (header row; names are matched ignoring case and punctuation). Never throws. */
export function parseEpdText(text: string, into: EpdState = emptyEpdState()): EpdImport {
  const problems: string[] = [];
  let st: EpdState = { ...into, entries: [...into.entries] };
  let count = 0;
  const add = (raw: Partial<Record<keyof EpdEntry, unknown>>, where: string): void => {
    try { st = upsertEntry(st, makeEntry(raw)); count++; } catch (e) { problems.push(`${where}: ${e instanceof Error ? e.message : String(e)}`); }
  };
  const t = text.replace(/^﻿/, '').trim();
  if (t.startsWith('{') || t.startsWith('[')) {
    let j: unknown;
    try { j = JSON.parse(t); } catch { return { state: st, count: 0, problems: ['This is not valid JSON.'] }; }
    const list = Array.isArray(j) ? j : isObj(j) && Array.isArray(j['epds']) ? (j['epds'] as unknown[]) : null;
    if (!list) return { state: st, count: 0, problems: ['No "epds" list found.'] };
    if (isObj(j) && j['schema'] !== undefined && j['schema'] !== EPD_SCHEMA) problems.push(`Unknown schema "${String(j['schema'])}"; reading it as ${EPD_SCHEMA}.`);
    list.forEach((x, i) => { if (isObj(x)) add(x as Partial<Record<keyof EpdEntry, unknown>>, `Entry ${i + 1}`); else problems.push(`Entry ${i + 1}: not an object.`); });
    const links = isObj(j) && isObj(j['links']) ? j['links'] : null;
    if (links) {
      if (isObj(links['materials'])) for (const [k, v] of Object.entries(links['materials'])) if (typeof v === 'string') st.materials = { ...st.materials, [k]: v };
      if (Array.isArray(links['sets'])) for (const s of links['sets']) if (isObj(s) && typeof s['name'] === 'string' && typeof s['epdId'] === 'string' && Array.isArray(s['members'])) st.sets = [...st.sets.filter((x) => x.name !== s['name']), { name: s['name'], epdId: s['epdId'], members: (s['members'] as unknown[]).filter((m): m is string => typeof m === 'string') }];
      if (isObj(links['elements'])) for (const [k, v] of Object.entries(links['elements'])) if (typeof v === 'string') st.elements = { ...st.elements, [k]: v };
    }
  } else {
    const rows = parseCsvRows(t);
    const head = rows[0]?.map((h) => h.toLowerCase().replace(/[^a-z0-9]/g, '')) ?? [];
    const col = (...names: string[]): number => head.findIndex((h) => names.includes(h));
    const c = { id: col('id', 'epdid', 'registration', 'registrationnumber'), programme: col('programme', 'programoperator', 'programmeoperator', 'operator'), name: col('name', 'product', 'productname', 'epdname'), url: col('url', 'link'), unit: col('declaredunit', 'unit'), gwp: col('gwpa1a3', 'gwp', 'gwpa1a3kgco2e'), valid: col('validuntil', 'valid', 'validto'), note: col('note', 'notes') };
    if (c.id < 0) return { state: st, count: 0, problems: ['The first row must name the columns; an "Id" column is needed.'] };
    rows.slice(1).forEach((r, i) => {
      const g = (k: number): string => (k >= 0 ? r[k] ?? '' : '');
      add({ id: g(c.id), programme: g(c.programme), name: g(c.name), url: g(c.url), declaredUnit: g(c.unit), gwpA1A3: g(c.gwp), validUntil: g(c.valid), note: g(c.note) }, `Row ${i + 2}`);
    });
  }
  const pruned = pruneLinks(st);
  return { state: pruned, count, problems };
}

// ---------------------------------------------------------------- XR_EPD

/** Property names of `XR_EPD`, in order. `Level` and `Via` say where the link comes from (`material` and `CONCRETE`). */
export const EPD_PROP_FIELDS = ['Id', 'Programme', 'Name', 'Url', 'DeclaredUnit', 'GwpA1A3', 'ValidUntil', 'Note', 'Level', 'Via'] as const;

/** The flat `XR_EPD.<Field>` properties of one resolved EPD (empty values left out), for the facet write path of Save IFC. */
export function epdProperties(r: EpdResolved): Record<string, string | number | boolean> {
  const e = r.entry;
  const out: Record<string, string | number | boolean> = {};
  const put = (k: string, v: string | number | undefined): void => { if (v !== undefined && v !== '') out[`${EPD_PSET}.${k}`] = v; };
  put('Id', e.id); put('Programme', e.programme); put('Name', e.name); put('Url', e.url); put('DeclaredUnit', e.declaredUnit);
  put('GwpA1A3', e.gwpA1A3); put('ValidUntil', e.validUntil); put('Note', e.note); put('Level', r.level);
  if (r.level !== 'element') put('Via', r.via);
  return out;
}

/** The XR_EPD properties of every element that has an EPD, by GlobalId. `materialOf` gives the Material facet code of an element. */
export function epdPropertyMap(st: EpdState, gids: Iterable<string>, materialOf: (gid: string) => string | undefined): Map<string, Record<string, string | number | boolean>> {
  const out = new Map<string, Record<string, string | number | boolean>>();
  for (const g of gids) {
    const r = resolveEpd(st, g, materialOf(g));
    if (r) out.set(g, epdProperties(r));
  }
  return out;
}

const s = (v: unknown): string => (typeof v === 'string' ? v : '');

/**
 * Read `XR_EPD` back from the element properties of a loaded file. Entries are rebuilt (the first of an id wins); a link written as `material`
 * comes back as the material link, `set` as a set of that name, `element` as an override. Existing data of the book is kept: this only adds.
 */
export function readEpdBack(elements: ReadonlyArray<{ globalId: string; props?: Record<string, string | number | boolean> }>, into: EpdState = emptyEpdState()): EpdState {
  const st: EpdState = { entries: [...into.entries], materials: { ...into.materials }, sets: into.sets.map((x) => ({ ...x, members: [...x.members] })), elements: { ...into.elements } };
  for (const el of elements) {
    const p = el.props;
    const id = p ? s(p[`${EPD_PSET}.Id`]).trim() : '';
    if (!p || !id || !el.globalId) continue;
    if (!st.entries.some((x) => x.id === id)) {
      const gwp = p[`${EPD_PSET}.GwpA1A3`];
      try {
        st.entries.push(makeEntry({ id, programme: p[`${EPD_PSET}.Programme`], name: p[`${EPD_PSET}.Name`], url: p[`${EPD_PSET}.Url`], declaredUnit: p[`${EPD_PSET}.DeclaredUnit`], gwpA1A3: typeof gwp === 'number' ? gwp : undefined, validUntil: p[`${EPD_PSET}.ValidUntil`], note: p[`${EPD_PSET}.Note`] }));
      } catch { continue; }
    }
    const level = s(p[`${EPD_PSET}.Level`]);
    const via = s(p[`${EPD_PSET}.Via`]);
    if (level === 'material' && via) { if (!(via in st.materials)) st.materials[via] = id; }
    else if (level === 'set' && via) {
      let set = st.sets.find((x) => x.name === via);
      if (!set) st.sets.push((set = { name: via, epdId: id, members: [] }));
      if (set.epdId === id && !set.members.includes(el.globalId)) set.members.push(el.globalId);
    } else if (!(el.globalId in st.elements)) st.elements[el.globalId] = id;
  }
  return st;
}
