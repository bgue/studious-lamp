// "What is new since the last pack" for the overhead pages: the baseline file (`issues-state.json`, written by `issues.overheadBatch`) and the
// comparison of a page with it. Pure; tested in tests/issues-since.test.ts.
//
// The identity of an issue is its dedupe key: `<source>:<externalId>` (lower case) when the import gave it an external id, else `guid:<guid>`
// (an issue list that is imported again gets new GUIDs, the key survives). `hash` is a stable 16-hex hash of what the PAGE shows of the issue, so
// "changed" means a crew would see something different.
//
// Privacy: the state file holds only what the pages show: number, title, type, status, the hash and the page file names. Never a private
// property, a person, a token, the source tree or the property index; the hash is one-way and made of fields the page already carries.

import type { FieldTopic } from './fieldTypes';
import type { OverheadData, OverheadPin } from './overheadModel';

export const STATE_FORMAT = 'xray-issues-state/1';
export const STATE_FILE = 'issues-state.json';

export interface StateIssue {
  key: string;
  n: number;
  title: string;
  type: string;
  status: string;
  hash: string;
  /** The page files the issue is on. */
  files: string[];
  /** Only when the issue shows differently on pages of one run (other property columns): the hash by file name. */
  alt?: Record<string, string>;
}

export interface IssuesState {
  format: typeof STATE_FORMAT;
  made: string;
  model: string;
  issues: StateIssue[];
}

/** What a page shows of one issue, and how to find it again: filled while a page is made. */
export interface PageEntry { key: string; n: number; guid: string; title: string; type: string; status: string; hash: string }

export type Mark = 'new' | 'changed';

/** The comparison of one page, kept in `OverheadData.since`. */
export interface SinceInfo {
  /** The date (YYYY-MM-DD) of the baseline. */
  date: string;
  counts: { new: number; changed: number; gone: number };
  /** By pin number. */
  marks: Record<number, Mark>;
  /** By pin number: the status the baseline had, for a changed issue whose status differs. */
  was: Record<number, string>;
  /** In the baseline and not on the page now. */
  gone: Array<{ key: string; n: number; title: string; status: string }>;
}

/** The key of a topic. */
export function issueKey(t: Pick<FieldTopic, 'guid' | 'field'>): string {
  const src = t.field?.source?.trim();
  const ext = t.field?.externalId?.trim();
  return ext ? `${(src ?? '').toLowerCase()}:${ext.toLowerCase()}` : `guid:${t.guid.trim().toLowerCase()}`;
}

/** A stable hash of 16 hex characters (two 32-bit mixes, no crypto: the viewer runs it too). */
export function hash16(s: string): string {
  let h1 = 0xdeadbeef;
  let h2 = 0x41c6ce57;
  for (let i = 0; i < s.length; i++) {
    const c = s.charCodeAt(i);
    h1 = Math.imul(h1 ^ c, 2654435761);
    h2 = Math.imul(h2 ^ c, 1597334677);
  }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return (h2 >>> 0).toString(16).padStart(8, '0') + (h1 >>> 0).toString(16).padStart(8, '0');
}

const r1 = (v: number): number => Math.round(v * 10) / 10 + 0;

/**
 * The hash of what the page shows of a pin: its cells, its place to 0.1 m and, when the page has the properties panel, what the panel
 * shows (description, due date, stage, people when shown, property sets, links). Left out: the position text (the place is in already)
 * and the created and last-changed dates, which a re-import may move without anything a crew would see.
 */
export function pinHash(p: OverheadPin, d: OverheadData): string {
  const det = d.details?.[p.n];
  const shown = det ? Object.entries(det).filter(([k]) => k !== 'pos' && k !== 'cr' && k !== 'mo').sort((a, b) => (a[0] < b[0] ? -1 : 1)) : null;
  return hash16(JSON.stringify([p.title, p.type, p.status, p.priority, p.level ?? '', p.levelAt ?? '', p.place, p.assignee, p.props, r1(p.x), r1(p.y), shown]));
}

/** The entries of the pins of a page. `topics`: the topic of each pin by guid. */
export function pageEntries(d: OverheadData, topics: ReadonlyMap<string, Pick<FieldTopic, 'guid' | 'field'>>): PageEntry[] {
  const out: PageEntry[] = [];
  for (const p of d.pins) {
    const t = topics.get(p.guid);
    out.push({ key: t ? issueKey(t) : `guid:${p.guid.toLowerCase()}`, n: p.n, guid: p.guid, title: p.title, type: p.type, status: p.status, hash: pinHash(p, d) });
  }
  return out;
}

/** Read a baseline. Throws an Error with a plain sentence when the text is not an `issues-state.json`. */
export function parseState(text: string | unknown): IssuesState {
  let doc: unknown = text;
  if (typeof text === 'string') {
    try { doc = JSON.parse(text); } catch { throw new Error('since: this is not an issues-state.json (it is not JSON). Give the issues-state.json that an earlier xray batch wrote, or its folder.'); }
  }
  const o = doc as Record<string, unknown> | null;
  if (!o || typeof o !== 'object' || o['format'] !== STATE_FORMAT || !Array.isArray(o['issues'])) throw new Error(`since: this is not an issues-state.json (format ${STATE_FORMAT}). Give the issues-state.json that an earlier xray batch wrote, or its folder.`);
  const issues: StateIssue[] = [];
  for (const raw of o['issues'] as unknown[]) {
    const i = raw as Record<string, unknown> | null;
    if (!i || typeof i !== 'object' || typeof i['key'] !== 'string' || typeof i['hash'] !== 'string') throw new Error('since: the issues-state.json has an issue without a key or a hash; it is damaged or not from xray batch.');
    issues.push({
      key: i['key'], n: typeof i['n'] === 'number' ? i['n'] : 0, title: typeof i['title'] === 'string' ? i['title'] : '', type: typeof i['type'] === 'string' ? i['type'] : '', status: typeof i['status'] === 'string' ? i['status'] : '', hash: i['hash'],
      files: Array.isArray(i['files']) ? (i['files'] as unknown[]).filter((f): f is string => typeof f === 'string') : [],
      ...(i['alt'] && typeof i['alt'] === 'object' ? { alt: i['alt'] as Record<string, string> } : {}),
    });
  }
  return { format: STATE_FORMAT, made: typeof o['made'] === 'string' ? o['made'] : '', model: typeof o['model'] === 'string' ? o['model'] : '', issues };
}

/** The state of a run: the entries of each page file. Sorted by key; the same input gives the same text apart from `made`. */
export function buildState(pages: ReadonlyArray<{ file: string; entries: readonly PageEntry[] }>, model: string, made: Date): IssuesState {
  const by = new Map<string, StateIssue>();
  for (const pg of pages) {
    for (const e of pg.entries) {
      const have = by.get(e.key);
      if (!have) { by.set(e.key, { key: e.key, n: e.n, title: e.title, type: e.type, status: e.status, hash: e.hash, files: [pg.file] }); continue; }
      if (!have.files.includes(pg.file)) have.files.push(pg.file);
      if (e.hash !== have.hash) (have.alt ??= {})[pg.file] = e.hash;
    }
  }
  const issues = [...by.values()].sort((a, b) => (a.key < b.key ? -1 : a.key > b.key ? 1 : 0));
  for (const i of issues) i.files.sort();
  return { format: STATE_FORMAT, made: made.toISOString(), model, issues };
}

export const stateText = (s: IssuesState): string => `${JSON.stringify(s, null, 1)}\n`;

/**
 * Compare one page with the baseline. `entries`: the issues of the page (before "changed only" drops any); `file`: the page's file name;
 * `listed`: the keys of every issue of the run, for a page the baseline knows nothing of (a single page under another name): the issues that
 * are in no list now are the ones gone.
 */
export function compare(base: IssuesState, entries: readonly PageEntry[], file: string, listed: ReadonlySet<string>): SinceInfo {
  const known = new Map(base.issues.map((i) => [i.key, i]));
  const marks: Record<number, Mark> = {};
  const was: Record<number, string> = {};
  let nNew = 0;
  let nChanged = 0;
  for (const e of entries) {
    const b = known.get(e.key);
    if (!b) { marks[e.n] = 'new'; nNew++; continue; }
    if ((b.alt?.[file] ?? b.hash) === e.hash) continue;
    marks[e.n] = 'changed';
    nChanged++;
    if (b.status !== e.status && b.status) was[e.n] = b.status;
  }
  const here = new Set(entries.map((e) => e.key));
  const pageKnown = base.issues.some((i) => i.files.includes(file));
  const gone = base.issues
    .filter((i) => !here.has(i.key) && (pageKnown ? i.files.includes(file) : !listed.has(i.key)))
    .map((i) => ({ key: i.key, n: i.n, title: i.title, status: i.status }))
    .sort((a, b) => a.n - b.n);
  return { date: base.made.slice(0, 10), counts: { new: nNew, changed: nChanged, gone: gone.length }, marks, was, gone };
}

/** Totals of a run: distinct issues new or changed on any page, and baseline issues that are on no page. */
export function totals(base: IssuesState, pages: ReadonlyArray<{ entries: readonly PageEntry[]; since: SinceInfo }>): { date: string; new: number; changed: number; gone: number } {
  const nw = new Set<string>();
  const ch = new Set<string>();
  const on = new Set<string>();
  for (const p of pages) for (const e of p.entries) {
    on.add(e.key);
    const m = p.since.marks[e.n];
    if (m === 'new') nw.add(e.key); else if (m === 'changed') ch.add(e.key);
  }
  return { date: base.made.slice(0, 10), new: nw.size, changed: ch.size, gone: base.issues.filter((i) => !on.has(i.key)).length };
}

/** The meta text: "Since 2026-12-01: 3 new · 2 changed · 1 no longer listed". */
export const sinceText = (s: Pick<SinceInfo, 'date' | 'counts'>): string => `Since ${s.date}: ${s.counts.new} new · ${s.counts.changed} changed · ${s.counts.gone} no longer listed`;

/** The text of the Since column cell. */
export const sinceCell = (s: SinceInfo, n: number): string => (s.marks[n] === 'new' ? 'New' : s.marks[n] === 'changed' ? (s.was[n] ? `Changed (was ${s.was[n]})` : 'Changed') : '');
