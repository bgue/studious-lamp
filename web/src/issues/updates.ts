// The updates file a crew saves from a field page, `xray-issue-updates/2` (`/1` is still read, and turned into `/2`): validation, merge of several files, matching to the loaded issues
// and one table per source system. Pure: no DOM. The page writes the file (overheadUpdates.ts), the operator `issues.importUpdates` and the
// viewer read it. Schema: public/schemas/xray-issue-updates-2.schema.json, docs: docs-features/issue-updates.md.
//
// The file is untrusted input: every level is closed (an unknown key is refused, so is a name of a person), sizes and lengths are limited, and
// a problem is named by its JSON pointer without the value.

import type { FieldTopic } from './fieldTypes';
import { issueKey } from './overheadSince';
import { REASONS, UPDATE_STATUSES, isReason } from './updateWords';
import type { Reason, UpdateStatus } from './updateWords';

export { UPDATE_STATUSES };
export type { UpdateStatus };
export const UPDATES_FORMAT = 'xray-issue-updates/2';
/** The first version: its statuses, and what they are called now. It had no reason, and called the version of the viewer `release`. */
export const UPDATES_FORMAT_1 = 'xray-issue-updates/1';
const OLD_STATUS: Readonly<Record<string, UpdateStatus>> = { done: 'done', blocked: 'constrained', info: 'question' };
export const UPDATE_LIMITS = { maxBytes: 5 * 1024 * 1024, maxEntries: 10_000, maxFiles: 100, noteChars: 500, idChars: 200, keyChars: 420, textChars: 2000, problems: 20 } as const;
/** Two different marks of one issue this close together were most likely made side by side. */
export const CLOSE_MS = 10 * 60 * 1000;

export interface UpdateEntry { key: string; source?: string; externalId?: string; guid: string; n: number; status: UpdateStatus; /** Why, when constrained. Absent only in an update read from a `/1` file. */ reason?: Reason; note?: string; at: string }
export interface UpdatesDoc { format: typeof UPDATES_FORMAT; page: { title: string; made: string; model: string; viewer: number | null }; made: string; updates: UpdateEntry[] }
export interface Problem { pointer: string; problem: string }
export type Parsed = { ok: true; doc: UpdatesDoc } | { ok: false; problems: Problem[] };

/** The key of an issue as the pages and this file say it: `source:externalId` in lower case, else `guid:<guid>`. */
export const keyOf = (e: { source?: string; externalId?: string; guid: string }): string =>
  (e.externalId ? `${(e.source ?? '').trim().toLowerCase()}:${e.externalId.trim().toLowerCase()}` : `guid:${e.guid.trim().toLowerCase()}`);

const ISO = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d{1,9})?)?(Z|[+-]\d{2}:\d{2})$/;
const isoTime = (v: string): boolean => {
  if (!ISO.test(v) || !Number.isFinite(Date.parse(v))) return false;
  // Date.parse rolls 02-30 over into March: the day must exist
  const [y, m, d] = v.slice(0, 10).split('-').map(Number) as [number, number, number];
  return new Date(Date.UTC(y, m - 1, d)).getUTCDate() === d;
};
const isObj = (v: unknown): v is Record<string, unknown> => v !== null && typeof v === 'object' && !Array.isArray(v);
const CONTROL = /[\u0000-\u001f\u007f]/;
const CONTROL_NOTE = /[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/;

/** Parse and check one updates file. `bytes` is the size of the file as read. */
export function parseUpdates(input: Uint8Array | string): Parsed {
  const size = typeof input === 'string' ? new TextEncoder().encode(input).length : input.length;
  if (size > UPDATE_LIMITS.maxBytes) return { ok: false, problems: [{ pointer: '', problem: `the file is larger than ${UPDATE_LIMITS.maxBytes / 1024 / 1024} MB` }] };
  let doc: unknown;
  try {
    doc = JSON.parse(typeof input === 'string' ? input.replace(/^\uFEFF/, '') : new TextDecoder('utf-8').decode(input));
  } catch { return { ok: false, problems: [{ pointer: '', problem: 'not JSON' }] }; }
  const problems: Problem[] = [];
  const bad = (pointer: string, problem: string): void => { if (problems.length < UPDATE_LIMITS.problems) problems.push({ pointer, problem }); };
  const closed = (o: Record<string, unknown>, at: string, keys: readonly string[]): void => {
    for (const k of Object.keys(o)) if (!keys.includes(k)) bad(`${at}/${k.slice(0, 40).replace(/~/g, '~0').replace(/\//g, '~1').replace(/[\u0000-\u001f\u007f]/g, ' ')}`, 'unknown key');
  };
  const text = (v: unknown, at: string, max: number, min = 0): v is string => {
    if (typeof v !== 'string') { bad(at, 'must be text'); return false; }
    if (v.length < min) { bad(at, 'is empty'); return false; }
    if (v.length > max) { bad(at, `is longer than ${max} characters`); return false; }
    return true;
  };
  const time = (v: unknown, at: string): void => { if (typeof v !== 'string' || v.length > 40 || !isoTime(v)) bad(at, 'must be an ISO 8601 time such as 2027-01-15T08:30:00Z'); };
  if (!isObj(doc)) return { ok: false, problems: [{ pointer: '', problem: 'must be an object' }] };
  const v1 = doc['format'] === UPDATES_FORMAT_1;
  const statuses = v1 ? Object.keys(OLD_STATUS) : UPDATE_STATUSES as readonly string[];
  const viewerKey = v1 ? 'release' : 'viewer';
  if (!v1 && doc['format'] !== UPDATES_FORMAT) return { ok: false, problems: [{ pointer: '/format', problem: `must be "${UPDATES_FORMAT}"` }] };
  closed(doc, '', ['format', 'page', 'made', 'updates']);
  const page = doc['page'];
  if (!isObj(page)) bad('/page', 'must be an object');
  else {
    closed(page, '/page', ['title', 'made', 'model', viewerKey]);
    text(page['title'], '/page/title', UPDATE_LIMITS.textChars);
    time(page['made'], '/page/made');
    text(page['model'], '/page/model', UPDATE_LIMITS.textChars);
    const r = page[viewerKey];
    if (r !== null && !(Number.isInteger(r) && (r as number) >= 0)) bad(`/page/${viewerKey}`, 'must be a version number or null');
  }
  time(doc['made'], '/made');
  const list = doc['updates'];
  if (!Array.isArray(list)) bad('/updates', 'must be a list');
  else if (list.length > UPDATE_LIMITS.maxEntries) bad('/updates', `has more than ${UPDATE_LIMITS.maxEntries} entries`);
  else {
    const seen = new Set<string>();
    for (let i = 0; i < list.length && problems.length < UPDATE_LIMITS.problems; i++) {
      const at = `/updates/${i}`;
      const e: unknown = list[i];
      if (!isObj(e)) { bad(at, 'must be an object'); continue; }
      closed(e, at, ['key', 'source', 'externalId', 'guid', 'n', 'status', ...(v1 ? [] : ['reason']), 'note', 'at']);
      const before = problems.length;
      for (const k of ['source', 'externalId'] as const) {
        if (e[k] !== undefined && text(e[k], `${at}/${k}`, UPDATE_LIMITS.idChars, 1) && CONTROL.test(e[k] as string)) bad(`${at}/${k}`, 'has a control character');
      }
      if (text(e['guid'], `${at}/guid`, 80, 1) && /[\s\u0000-\u001f]/.test(e['guid'] as string)) bad(`${at}/guid`, 'is not a GUID');
      if (!(Number.isInteger(e['n']) && (e['n'] as number) >= 0)) bad(`${at}/n`, 'must be a whole number');
      if (!statuses.includes(e['status'] as string)) bad(`${at}/status`, `must be one of ${statuses.join(', ')}`);
      if (!v1 && e['status'] === 'constrained' && !isReason(e['reason'])) bad(`${at}/reason`, `must be one of ${REASONS.map((x) => x[0]).join(', ')}`);
      if (!v1 && e['status'] !== 'constrained' && e['reason'] !== undefined) bad(`${at}/reason`, 'is only for constrained');
      if (e['note'] !== undefined && text(e['note'], `${at}/note`, UPDATE_LIMITS.noteChars) && CONTROL_NOTE.test(e['note'] as string)) bad(`${at}/note`, 'has a control character');
      time(e['at'], `${at}/at`);
      const keyOk = text(e['key'], `${at}/key`, UPDATE_LIMITS.keyChars, 1);
      if (keyOk && problems.length === before) {
        const key = e['key'] as string;
        if (key !== keyOf(e as unknown as UpdateEntry)) bad(`${at}/key`, 'does not match the source, externalId and guid of the entry');
        else if (seen.has(key)) bad(`${at}/key`, 'the same issue is listed twice');
        seen.add(key);
      }
    }
  }
  if (problems.length) return { ok: false, problems };
  return { ok: true, doc: v1 ? fromV1(doc) : doc as unknown as UpdatesDoc };
}

/** A checked `/1` document in the words of `/2`. */
function fromV1(doc: Record<string, unknown>): UpdatesDoc {
  const { release, ...page } = doc['page'] as Record<string, unknown>;
  const updates = (doc['updates'] as Array<Record<string, unknown>>).map((e) => ({ ...e, status: OLD_STATUS[e['status'] as string]! }));
  return { ...doc, format: UPDATES_FORMAT, page: { ...page, viewer: release }, updates } as unknown as UpdatesDoc;
}

export const problemText = (name: string, problems: readonly Problem[]): string => `${name} is not a valid ${UPDATES_FORMAT} file:\n${problems.map((p) => `  ${p.pointer || '/'}: ${p.problem}`).join('\n')}`;

// ---------------------------------------------------------------- merge

export interface Conflict { issue: string; chosen: UpdateStatus; close: boolean; marks: Array<{ file: string; status: UpdateStatus; at: string }> }
export interface Merged { entries: UpdateEntry[]; conflicts: Conflict[] }

/** One entry per issue: the latest `at` wins (equal times: the later file). Different statuses of one issue are listed. */
export function mergeUpdates(files: ReadonlyArray<{ name: string; doc: UpdatesDoc }>): Merged {
  const by = new Map<string, Array<{ file: string; e: UpdateEntry }>>();
  for (const f of files) for (const e of f.doc.updates) (by.get(e.key) ?? by.set(e.key, []).get(e.key)!).push({ file: f.name, e });
  const entries: UpdateEntry[] = [];
  const conflicts: Conflict[] = [];
  for (const [key, marks] of by) {
    marks.sort((a, b) => Date.parse(a.e.at) - Date.parse(b.e.at));
    const last = marks[marks.length - 1]!.e;
    entries.push(last);
    const other = marks.filter((m) => m.e.status !== last.status);
    if (other.length) {
      conflicts.push({ issue: key, chosen: last.status, close: other.some((m) => Date.parse(last.at) - Date.parse(m.e.at) <= CLOSE_MS), marks: marks.map((m) => ({ file: m.file, status: m.e.status, at: m.e.at })) });
    }
  }
  return { entries, conflicts };
}

// ---------------------------------------------------------------- match

/** The loaded issue an entry is about: by its key, else by its guid (not when the issue has another external id of its own). */
export function matcher(topics: readonly FieldTopic[]): (e: UpdateEntry) => FieldTopic | undefined {
  const byKey = new Map<string, FieldTopic>();
  const byGuid = new Map<string, FieldTopic>();
  for (const t of topics) { byKey.set(issueKey(t), t); byGuid.set(t.guid.trim().toLowerCase(), t); }
  return (e) => {
    const k = byKey.get(e.key);
    if (k) return k;
    const g = byGuid.get(e.guid.trim().toLowerCase());
    return g && (!e.externalId || !g.field?.externalId?.trim()) ? g : undefined;
  };
}

// ---------------------------------------------------------------- tables per source

export type StatusMap = Record<UpdateStatus, string>;
export const DEFAULT_STATUS_MAP: StatusMap = { done: 'done', notdone: 'notdone', constrained: 'constrained', question: 'question' };

/** `done:Closed,constrained:On hold,question:Needs info`; a status left out keeps its own word. The older names blocked and info are read too. Throws an Error that says what is allowed. */
export function parseStatusMap(text: string | undefined, base: StatusMap = DEFAULT_STATUS_MAP): StatusMap {
  const out: StatusMap = { ...base };
  for (const part of (text ?? '').split(',')) {
    if (!part.trim()) continue;
    const c = part.indexOf(':');
    const name = part.slice(0, c).trim();
    const k = (Object.hasOwn(OLD_STATUS, name) ? OLD_STATUS[name]! : name) as UpdateStatus;
    const v = part.slice(c + 1).trim();
    if (c < 0 || !UPDATE_STATUSES.includes(k) || !v || v.length > 80 || CONTROL.test(v)) throw new Error(`statusMap: give pairs such as done:Closed,constrained:On hold,question:Needs info (the statuses are ${UPDATE_STATUSES.join(', ')})`);
    out[k] = v;
  }
  return out;
}

/** One CSV cell, always quoted. A cell a spreadsheet would run as a formula gets a quote mark in front. */
export function csvCell(v: string): string {
  const s = /^[=+\-@\t\r\n]/.test(v) ? `'${v}` : v;
  return `"${s.replace(/"/g, '""')}"`;
}

export interface UpdateRow { externalId: string; status: string; note: string; at: string; recordUrl: string; guid: string; matched: boolean | null; /** Why, when constrained: the key of the reason. */ reason: string }
export const CSV_COLUMNS = ['externalId', 'status', 'note', 'at', 'recordUrl', 'guid', 'matched', 'reason'] as const;
export const csvOfRows = (rows: readonly UpdateRow[]): string =>
  `${[CSV_COLUMNS.join(','), ...rows.map((r) => [r.externalId, r.status, r.note, r.at, r.recordUrl, r.guid, r.matched === null ? '' : r.matched ? 'yes' : 'no', r.reason].map(csvCell).join(','))].join('\r\n')}\r\n`;

export interface SourceTable { source: string | null; file: string; rows: UpdateRow[] }
export interface Tables { tables: SourceTable[]; matched: number; unknown: string[] }

const slugOf = (s: string): string => s.replace(/[^A-Za-z0-9_.-]+/g, '-').replace(/^[-.]+|[-.]+$/g, '').slice(0, 60);

/**
 * The entries grouped by source system. With `topics` (a list was given) the source, the external id and the record link are those of the
 * matched issue; without, the file's own. An entry of no source goes to `unsourced`.
 */
export function tablesOf(entries: readonly UpdateEntry[], topics: readonly FieldTopic[] | null, map: StatusMap): Tables {
  const match = topics ? matcher(topics) : null;
  const groups = new Map<string, { source: string | null; rows: UpdateRow[] }>();
  const unknown: string[] = [];
  let matched = 0;
  for (const e of entries) {
    const t = match?.(e);
    if (match) { if (t) matched++; else unknown.push(e.key); }
    const source = (t ? t.field?.source : e.source)?.trim() || null;
    const g = groups.get(source?.toLowerCase() ?? '') ?? groups.set(source?.toLowerCase() ?? '', { source, rows: [] }).get(source?.toLowerCase() ?? '')!;
    g.rows.push({
      externalId: (t ? t.field?.externalId : e.externalId)?.trim() ?? '', status: map[e.status], note: e.note ?? '', at: e.at,
      recordUrl: t?.field?.links?.find((l) => l.kind === 'record' && l.url)?.url ?? '', guid: t?.guid ?? e.guid, matched: match ? !!t : null, reason: e.reason ?? '',
    });
  }
  const taken = new Set(['unsourced', 'summary']);
  const tables = [...groups.values()].sort((a, b) => (a.source ?? '').localeCompare(b.source ?? '')).map((g) => {
    let name = 'unsourced';
    if (g.source !== null) {
      const base = slugOf(g.source) || 'source';
      name = base;
      for (let i = 2; taken.has(name.toLowerCase()); i++) name = `${base}-${i}`;
      taken.add(name.toLowerCase());
    }
    g.rows.sort((a, b) => a.externalId.localeCompare(b.externalId, undefined, { numeric: true }) || a.guid.localeCompare(b.guid));
    return { source: g.source, file: `updates-${name}`, rows: g.rows };
  });
  return { tables, matched, unknown: unknown.sort() };
}
