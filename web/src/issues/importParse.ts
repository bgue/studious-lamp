// Field import, step 1: read a CSV or JSON issue list into rows of text (design 4.1). Pure: no DOM, no viewer.
// Limits are checked before any work is kept: over a limit the parse throws an ImportLimitError and nothing has changed.

import { parseCsvRows } from '../identity/returned';
import { IMPORT_LIMITS, IMPORT_LIMITS_V2 } from './importLimits';
import { ISSUE_IMPORT_FORMAT } from './importSchema';
import { ISSUE_IMPORT_FORMAT_2 } from './importSchema2';
import { declaredFormat, validateImportDocument, validateImportDocumentV2, versionOfFormat } from './importValidate';
import { v2Headers } from './importHeaders';
import { declaredSources, findSource } from './importSources';
import type { DeclaredSources } from './importSources';
import type { V2Header } from './importHeaders';
import type { FieldValue, ImportError, ImportFormat, ImportMeta, LengthUnit, ParsedImport, RawLink, RawProp, RawRow } from './fieldTypes';

export { IMPORT_LIMITS };

export class ImportLimitError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'ImportLimitError';
  }
}

const DESCRIPTION_HEADER = /^(description|desc|details?|remarks?|notes?|comments?|text|body)$/i;
const isDescriptionColumn = (h: string): boolean => DESCRIPTION_HEADER.test(h.replace(/^.*\./, '').trim());
const capOf = (header: string): number => (isDescriptionColumn(header) ? IMPORT_LIMITS.descriptionChars : IMPORT_LIMITS.cellChars);
const cut = (s: string, max: number): string => (s.length > max ? s.slice(0, max) : s);

export const yieldToUi = (): Promise<void> => new Promise((r) => setTimeout(r, 0));

export function checkSize(text: string): void {
  if (text.length > IMPORT_LIMITS.maxBytes) throw new ImportLimitError(`The file is over ${IMPORT_LIMITS.maxBytes / 1024 / 1024} MB. Nothing was imported.`);
}

/** Unique, non-empty header names: an empty header becomes `column N`, a repeated one gets `_2`, `_3`. */
export function cleanHeaders(raw: readonly string[]): string[] {
  const seen = new Set<string>();
  return raw.map((h, i) => {
    let name = h.replace(/^\s+|\s+$/g, '') || `column ${i + 1}`;
    if (seen.has(name)) {
      let n = 2;
      while (seen.has(`${name}_${n}`)) n++;
      name = `${name}_${n}`;
    }
    seen.add(name);
    return name;
  });
}

function checkCounts(columns: number, rows: number, maxColumns: number = IMPORT_LIMITS.maxColumns): void {
  if (columns > maxColumns) throw new ImportLimitError(`The file has ${columns} columns; the limit is ${maxColumns}. Nothing was imported.`);
  if (rows > IMPORT_LIMITS.maxRows) throw new ImportLimitError(`The file has ${rows} rows; the limit is ${IMPORT_LIMITS.maxRows}. Nothing was imported.`);
}

/** What the CSV header row holds beyond version 1: typed property columns and link columns (they are not offered for mapping). */
interface CsvV2 {
  headers: Map<string, V2Header>;
  /** Every column of the header row, in order (cells are read by position). */
  fullColumns: string[];
}

function csvRowsOf(grid: string[][], columns: string[], from: number, to: number, errors: ImportError[], out: RawRow[], v2?: CsvV2): void {
  for (let r = from; r < to; r++) {
    const cells = grid[r]!;
    if (cells.length > columns.length + (v2?.headers.size ?? 0)) {
      errors.push({ row: r + 1, problem: 'more cells than header columns' });
      continue;
    }
    const o: Record<string, string> = {};
    const full = v2 ? v2.fullColumns : columns;
    const props: RawProp[] = [];
    const links: RawLink[] = [];
    for (let c = 0; c < full.length; c++) {
      const h = full[c]!;
      const hd = v2?.headers.get(h);
      if (!hd) { o[h] = cut((cells[c] ?? '').trim(), capOf(h)); continue; }
      const raw = cut((cells[c] ?? '').trim(), IMPORT_LIMITS_V2.valueChars);
      if (!raw) continue;
      if (hd.kind === 'prop') props.push({ ...(hd.set ? { set: hd.set } : {}), name: hd.name, value: raw, ...(hd.type ? { type: hd.type } : {}), ...(hd.unit ? { unit: hd.unit } : {}), ...(hd.private ? { private: true } : {}), at: h });
      else if (hd.kind === 'link') links.push({ url: raw, ...(hd.label ? { label: hd.label } : {}), ...(hd.linkKind ? { kind: hd.linkKind } : {}), at: h });
      else {
        const i = raw.indexOf(':');
        const source = i > 0 ? raw.slice(0, i).trim() : '', externalId = i > 0 ? raw.slice(i + 1).trim() : '';
        if (!source || !externalId) { errors.push({ row: r + 1, column: h, problem: 'an issue link is written source:externalId' }); continue; }
        links.push({ issue: { source, externalId }, ...(hd.label ? { label: hd.label } : {}), ...(hd.linkKind ? { kind: hd.linkKind } : {}), at: h });
      }
    }
    out.push({ row: r + 1, cells: o, ...(props.length ? { props } : {}), ...(links.length ? { links } : {}) });
  }
}

function csvStart(text: string): { grid: string[][]; columns: string[]; v2?: CsvV2 } {
  checkSize(text);
  const grid = parseCsvRows(text);
  if (grid.length === 0) throw new ImportLimitError('The file is empty.');
  const all = cleanHeaders(grid[0]!);
  const headers = v2Headers(all);
  checkCounts(all.length, grid.length - 1, headers.size ? IMPORT_LIMITS_V2.maxColumns : IMPORT_LIMITS.maxColumns);
  if (!headers.size) return { grid, columns: all };
  const columns = all.filter((c) => !headers.has(c));
  return { grid, columns, v2: { headers, fullColumns: all } };
}

/** Parse a CSV synchronously (RFC 4180, `,` or `;`, BOM allowed, header in row 1). Throws ImportLimitError over a limit. */
export function parseIssueCsv(text: string): ParsedImport {
  const { grid, columns, v2 } = csvStart(text);
  const rows: RawRow[] = [];
  const errors: ImportError[] = [];
  csvRowsOf(grid, columns, 1, grid.length, errors, rows, v2);
  return { format: 'csv', columns, rows, errors, ...(v2 ? { meta: { declared: false, version: 2 as const } } : {}) };
}

// ---------------------------------------------------------------- JSON

const scalarText = (v: unknown): string | null => {
  if (v === null || v === undefined) return '';
  if (typeof v === 'string') return v;
  if (typeof v === 'number' || typeof v === 'boolean') return String(v);
  return null;
};

/** Nested objects become dotted columns; an array of scalars becomes one `;` joined cell; other arrays are dropped. */
function flatten(obj: unknown, prefix: string, out: Record<string, string>, depth = 0): void {
  if (obj === null || typeof obj !== 'object' || depth > 6) return;
  for (const [k, v] of Object.entries(obj as Record<string, unknown>)) {
    const key = prefix ? `${prefix}.${k}` : k;
    const s = scalarText(v);
    if (s !== null) out[key] = s;
    else if (Array.isArray(v)) {
      const parts = v.map(scalarText);
      if (parts.every((p) => p !== null)) out[key] = (parts as string[]).join(';');
    } else flatten(v, key, out, depth + 1);
  }
}

interface JsonRead {
  items: unknown[];
  meta?: ImportMeta;
  /** Problems found by the schema check, as import errors (column holds the JSON pointer). */
  errors: ImportError[];
  /** Zero-based indexes of issues left out because the schema check found a problem in them. */
  skip: ReadonlySet<number>;
  /** 2 when the document declares format 2: `properties` and `links` are read. */
  version: 1 | 2;
  /** Format 2: the declared sources, to give each issue its source. */
  declared?: DeclaredSources;
}

const NO_SKIP: ReadonlySet<number> = new Set();

/** Read the JSON. A document that declares `format` is checked against the schema first (importValidate); a bare array or a document without `format` is not. */
function jsonItems(text: string): JsonRead {
  checkSize(text);
  let doc: unknown;
  try {
    doc = JSON.parse(text.charCodeAt(0) === 0xfeff ? text.slice(1) : text);
  } catch {
    throw new ImportLimitError('The file is not valid JSON.');
  }
  const declared = declaredFormat(doc);
  let meta: ImportMeta | undefined;
  const errors: ImportError[] = [];
  let skip = NO_SKIP;
  let version: 1 | 2 = 1;
  let decl: DeclaredSources | undefined;
  if (declared !== undefined) {
    const ver = declared === null ? null : versionOfFormat(declared);
    if (ver === null) throw new ImportLimitError(`The file declares the format ${declared === null ? 'in a form this viewer cannot read' : `"${declared}"`}; this viewer reads ${ISSUE_IMPORT_FORMAT} and ${ISSUE_IMPORT_FORMAT_2}. Nothing was imported.`);
    version = ver;
    const v = ver === 2 ? validateImportDocumentV2(doc) : validateImportDocument(doc);
    if (v.documentProblems.length) {
      const first = v.documentProblems.slice(0, 5).map((p) => `${p.pointer || '/'} ${p.problem}`).join('; ');
      throw new ImportLimitError(`The file does not match ${declared}: ${first}${v.documentProblems.length > 5 ? `; and ${v.documentProblems.length - 5} more` : ''}. Nothing was imported.`);
    }
    for (const p of v.problems) errors.push({ row: p.row, column: p.pointer, problem: p.problem });
    skip = v.invalid;
    const d = doc as { frame?: 'ifc' | 'viewer'; units?: LengthUnit };
    decl = ver === 2 ? declaredSources(doc) : undefined;
    // version 1: `source`; version 2: `source`, or the only entry of `sources`; with several, each source keeps its own record link and `complete`
    const top = ver === 2 ? decl!.fallback : (doc as { source?: { name?: string } }).source;
    const several = ver === 2 && decl!.all.length > 1;
    const one = top as { name?: string; recordUrl?: string; complete?: boolean; system?: string; exported?: string } | undefined;
    meta = {
      declared: true, format: declared!, validation: v.summary, ...(one?.name ? { sourceName: one.name } : {}), ...(d.frame ? { frame: d.frame } : {}), ...(d.units ? { units: d.units } : {}),
      ...(ver === 2 ? {
        version: 2 as const,
        ...(!several && typeof one?.recordUrl === 'string' && one.recordUrl ? { recordUrl: one.recordUrl } : {}),
        ...(!several && one?.complete === true ? { complete: true } : {}),
        ...(typeof one?.system === 'string' ? { system: one.system } : {}),
        ...(typeof one?.exported === 'string' ? { exported: one.exported } : {}),
        ...(several ? { sources: decl!.all.map((e) => ({ ...e })) } : {}),
      } : {}),
    };
  }
  const list = Array.isArray(doc) ? doc : doc && typeof doc === 'object' && Array.isArray((doc as { issues?: unknown }).issues) ? (doc as { issues: unknown[] }).issues : null;
  if (!list) throw new ImportLimitError('The JSON must be an array of objects or { "issues": [...] }.');
  if (list.length > IMPORT_LIMITS.maxRows) checkCounts(0, list.length);
  return { items: list, ...(meta ? { meta } : {}), errors, skip, version, ...(decl ? { declared: decl } : {}) };
}

const rawValue = (v: unknown): FieldValue | null => (typeof v === 'string' ? cut(v, IMPORT_LIMITS_V2.valueChars) : typeof v === 'number' || typeof v === 'boolean' ? v : null);

/** The `properties` and `links` of a format 2 issue (already checked against the schema). */
function v2Parts(it: Record<string, unknown>, index: number): { props: RawProp[]; links: RawLink[] } {
  const props: RawProp[] = [];
  const links: RawLink[] = [];
  if (Array.isArray(it['properties'])) {
    it['properties'].forEach((p, j) => {
      if (!p || typeof p !== 'object') return;
      const o = p as Record<string, unknown>;
      const value = rawValue(o['value']);
      if (value === null || value === '' || typeof o['name'] !== 'string') return;
      props.push({
        ...(typeof o['set'] === 'string' && o['set'].trim() ? { set: o['set'] } : {}), name: o['name'], value,
        ...(typeof o['type'] === 'string' ? { type: o['type'] as RawProp['type'] } : {}), ...(typeof o['unit'] === 'string' && o['unit'] ? { unit: cut(o['unit'], IMPORT_LIMITS_V2.unitChars) } : {}),
        ...(o['private'] === true ? { private: true } : {}), at: `/issues/${index}/properties/${j}`,
      });
    });
  }
  if (Array.isArray(it['links'])) {
    it['links'].forEach((l, j) => {
      if (!l || typeof l !== 'object') return;
      const o = l as Record<string, unknown>;
      const at = `/issues/${index}/links/${j}`;
      const label = typeof o['label'] === 'string' ? o['label'] : undefined, kind = typeof o['kind'] === 'string' ? o['kind'] : undefined;
      const t = o['issue'];
      if (typeof o['url'] === 'string') links.push({ url: o['url'], ...(label ? { label } : {}), ...(kind ? { kind } : {}), at });
      else if (t && typeof t === 'object') {
        const s = (t as Record<string, unknown>)['source'], e = (t as Record<string, unknown>)['externalId'];
        if (typeof s === 'string' && (typeof e === 'string' || typeof e === 'number')) links.push({ issue: { source: s, externalId: String(e) }, ...(label ? { label } : {}), ...(kind ? { kind } : {}), at });
      }
    });
  }
  return { props, links };
}

function jsonRowsOf(items: unknown[], from: number, to: number, order: Map<string, true>, errors: ImportError[], out: RawRow[], skip: ReadonlySet<number> = NO_SKIP, version: 1 | 2 = 1, declared?: DeclaredSources): void {
  for (let i = from; i < to; i++) {
    if (skip.has(i)) continue;
    const it = items[i];
    if (it === null || typeof it !== 'object' || Array.isArray(it)) {
      errors.push({ row: i + 2, problem: 'not an object' });
      continue;
    }
    const flat: Record<string, string> = {};
    flatten(it, '', flat);
    const cells: Record<string, string> = {};
    for (const [k, v] of Object.entries(flat)) {
      if (version === 2 && k === 'source') continue;
      if (!order.has(k)) order.set(k, true);
      cells[k] = cut(v.trim(), capOf(k));
    }
    if (version === 2) {
      const { props, links } = v2Parts(it as Record<string, unknown>, i);
      // the `source` of an issue is read here, not kept as a column (the schema check made sure it names a declared source)
      const named = (it as Record<string, unknown>)['source'];
      const src = typeof named === 'string' && declared ? findSource(declared, named)?.name : undefined;
      delete cells['source'];
      // the work estimate: the property Issue.Estimate, not a column of its own
      const est = rawValue((it as Record<string, unknown>)['estimate']);
      if (est !== null && est !== '') { delete cells['estimate']; order.delete('estimate'); props.push({ set: 'Issue', name: 'Estimate', value: est, at: `/issues/${i}/estimate` }); }
      out.push({ row: i + 2, cells, ...(src ? { source: src } : {}), ...(props.length ? { props } : {}), ...(links.length ? { links } : {}) });
    } else out.push({ row: i + 2, cells });
  }
}

/** Parse a JSON issue list. Row numbers are 1-based with the first object on row 2, so they read like a CSV with a header. */
export function parseIssueJson(text: string): ParsedImport {
  const read = jsonItems(text);
  const order = new Map<string, true>();
  const rows: RawRow[] = [];
  const errors: ImportError[] = [...read.errors];
  jsonRowsOf(read.items, 0, read.items.length, order, errors, rows, read.skip, read.version, read.declared);
  return finishJson(order, rows, errors, read.meta);
}

function finishJson(order: Map<string, true>, rows: RawRow[], errors: ImportError[], meta?: ImportMeta): ParsedImport {
  const columns = [...order.keys()];
  checkCounts(columns.length, rows.length);
  return { format: 'json', columns, rows, errors, ...(meta ? { meta } : {}) };
}

/** Sliced variant of both parsers: yields to the browser between slices of 2,000 rows and reports progress. */
export async function parseIssueListAsync(format: ImportFormat, text: string, onProgress?: (done: number, total: number) => void, yielder: () => Promise<void> = yieldToUi): Promise<ParsedImport> {
  const step = IMPORT_LIMITS.slice;
  const rows: RawRow[] = [];
  const errors: ImportError[] = [];
  if (format === 'csv') {
    const { grid, columns, v2 } = csvStart(text);
    for (let r = 1; r < grid.length; r += step) {
      csvRowsOf(grid, columns, r, Math.min(grid.length, r + step), errors, rows, v2);
      onProgress?.(Math.min(grid.length - 1, r + step - 1), grid.length - 1);
      await yielder();
    }
    return { format: 'csv', columns, rows, errors, ...(v2 ? { meta: { declared: false, version: 2 as const } } : {}) };
  }
  const read = jsonItems(text);
  const items = read.items;
  errors.push(...read.errors);
  const order = new Map<string, true>();
  for (let i = 0; i < items.length; i += step) {
    jsonRowsOf(items, i, Math.min(items.length, i + step), order, errors, rows, read.skip, read.version, read.declared);
    onProgress?.(Math.min(items.length, i + step), items.length);
    await yielder();
  }
  return finishJson(order, rows, errors, read.meta);
}

// ---------------------------------------------------------------- recognising a dropped file

/** Header words that make a list look like issues (a drop of any other csv must not open the dialog). */
const ISSUE_WORDS = /^(id|no|number|ref|item|wo|title|subject|summary|name|status|state|priority|type|category|tag|equipment|asset|mark|description|guid|globalid|level|storey|floor|assignee|due|duedate|rfino|workorder)$/;
const wordOf = (h: string): string => h.toLowerCase().replace(/[^a-z0-9]/g, '');

/** Looks at the first lines only. Returns the format when the text reads as an issue list, else null. */
export function sniffIssueList(name: string, text: string): ImportFormat | null {
  const lower = name.toLowerCase();
  if (lower.endsWith('.json')) {
    const head = text.slice(0, 20000).replace(/^﻿/, '').trimStart();
    if (head.startsWith('[')) return /^\[\s*\{/.test(head) ? 'json' : null;
    if (head.startsWith('{') && /"issues"\s*:\s*\[/.test(head)) return 'json';
    return null;
  }
  if (lower.endsWith('.csv') || lower.endsWith('.txt') || lower.endsWith('.tsv')) {
    const firstLine = (text.replace(/^﻿/, '').split(/\r?\n/, 1)[0] ?? '');
    const cells = parseCsvRows(firstLine)[0] ?? [];
    if (cells.length < 2) return null;
    const hits = cells.filter((c) => ISSUE_WORDS.test(wordOf(c))).length;
    return hits >= 2 ? 'csv' : null;
  }
  return null;
}

export const formatOfName = (name: string): ImportFormat => (name.toLowerCase().endsWith('.json') ? 'json' : 'csv');
