// The office side without files: the chained lines of the register, the table of updates, and what `xray responses apply` hands to the import that exists
// (an updates file, or a .bcfzip when the photos go along). Pure; tested in tests/respond.test.ts.

import { stableGuid } from '../bcf/fieldReturn';
import { writeFieldReturn } from '../bcf/writeField';
import type { ReturnTopic } from '../bcf/writeField';
import { UPDATES_FORMAT, csvCell, mergeUpdates } from '../issues/updates';
import type { Conflict, UpdatesDoc } from '../issues/updates';
import { UPDATE_TOPIC_STATUS, updateText } from '../issues/updateWords';
import { sha256HexSync } from '../ledger/sha256';
import type { PageIssue } from './enable';
import type { Response } from './format';

// ---------------------------------------------------------------- the register: one JSON object a line, each with the hash of the line before it

export const FIRST = '0'.repeat(64);
export type Line = Record<string, unknown> & { seq: number; at: string; kind: string; prev: string };
export const lineHash = (text: string): string => sha256HexSync(text);

/** Read the lines. `problem`: where the chain does not hold; the lines before it are given. A last line that was cut off (a crash) is one too. */
export function readLines(text: string): { lines: Line[]; head: string; problem: string | null } {
  const lines: Line[] = [];
  let head = FIRST;
  const rows = text.split('\n');
  if (rows.pop() !== '') return { lines, head, problem: 'the last line is not complete' };
  for (const [i, row] of rows.entries()) {
    let v: Line;
    try { v = JSON.parse(row) as Line; } catch { return { lines, head, problem: `line ${i + 1} cannot be read` }; }
    if (v.prev !== head || v.seq !== i + 1) return { lines, head, problem: `line ${i + 1} does not follow the one before it: something was changed or removed` };
    lines.push(v);
    head = lineHash(row);
  }
  return { lines, head, problem: null };
}
export const nextLine = (entry: Record<string, unknown> & { at: string; kind: string }, count: number, head: string): string => JSON.stringify({ seq: count + 1, ...entry, prev: head });

// ---------------------------------------------------------------- the table

export const TABLE_COLUMNS = ['response', 'release', 'received', 'number', 'externalId', 'source', 'status', 'reason', 'note', 'at', 'photos', 'signed', 'clockOffMinutes', 'setAside', 'key', 'guid'] as const;
export type TableRow = Record<(typeof TABLE_COLUMNS)[number], string>;

/** One row for each update. Who signed is not in it: the initials and the selfie are in the response itself, which can be deleted. */
export function tableRows(r: Response, o: { received: string; clock: number; aside: boolean }): TableRow[] {
  const signed = !r.signoff ? '' : r.signoff.selfie ? 'initials and selfie' : 'initials';
  return r.updates.map((u) => ({
    response: r.id, release: r.release, received: o.received, number: String(u.n), externalId: u.externalId ?? '', source: u.source ?? '', status: u.status, reason: u.reason ?? '', note: u.note ?? '', at: u.at,
    photos: (u.photos ?? []).map((p) => `${p.id}.jpg`).join(' '), signed, clockOffMinutes: o.clock ? String(o.clock) : '', setAside: o.aside ? 'yes' : '', key: u.key, guid: u.guid,
  }));
}
export const TABLE_HEAD = `${TABLE_COLUMNS.join(',')}\r\n`;
export const csvRows = (rows: readonly TableRow[]): string => rows.map((r) => `${TABLE_COLUMNS.map((c) => csvCell(r[c])).join(',')}\r\n`).join('');

// ---------------------------------------------------------------- taking responses in

export interface Taken { response: Response; page: { title: string; made: string; model: string }; issues: ReadonlyMap<string, PageIssue> }

export function updatesOf(taken: readonly Taken[], now: string): { doc: UpdatesDoc; conflicts: Conflict[] } {
  const pages = [...new Set(taken.map((t) => t.page.title))], models = [...new Set(taken.map((t) => t.page.model))];
  const m = mergeUpdates(taken.map((t) => ({ name: t.response.id, doc: { format: UPDATES_FORMAT, page: { ...t.page, viewer: null }, made: t.response.sent, updates: t.response.updates.map(({ photos: _p, ...u }) => u) } })));
  return { doc: { format: UPDATES_FORMAT, page: { title: pages.join(', ').slice(0, 2000), made: earliest(taken, now), model: models.join(', ').slice(0, 2000), viewer: null }, made: now, updates: m.entries }, conflicts: m.conflicts };
}
/** The import compares its own changes with the time of the page: with several pages, the oldest. */
const earliest = (taken: readonly Taken[], now: string): string => taken.map((t) => t.page.made).filter((x) => Number.isFinite(Date.parse(x))).sort((a, b) => Date.parse(a) - Date.parse(b))[0] ?? now;

/** A photo goes with every update of its issue; the office wants it once. */
const once = <T extends { guid: string }>(l: readonly T[]): T[] => [...new Map(l.map((x) => [x.guid, x])).values()];

/** The same as a .bcfzip, with the evidence photos. The selfie is never in it. */
export async function bcfOf(taken: readonly Taken[], now: string, photo: (response: string, id: string) => Uint8Array | null): Promise<Uint8Array> {
  const { doc } = updatesOf(taken, now);
  const topics: ReturnTopic[] = doc.updates.map((u) => {
    const from = taken.filter((t) => t.response.updates.some((x) => x.key === u.key));
    const i = from.map((t) => t.issues.get(u.key)).find((x) => x);
    const each = from.flatMap((t) => t.response.updates.filter((x) => x.key === u.key).map((x) => ({ id: t.response.id, x })));
    return {
      guid: u.guid, title: i?.title ?? '', status: UPDATE_TOPIC_STATUS[u.status], created: doc.page.made,
      // the same response gives the same comment, so the office has it once
      comments: each.map(({ id, x }) => ({ guid: stableGuid(`${id}|${x.key}`), date: x.at, author: 'Field', text: `Field mark: ${updateText(x.status, x.reason)}${x.note ? `. ${x.note}` : ''}` })),
      photos: once(each.flatMap(({ id, x }) => (x.photos ?? []).map((p) => ({ guid: p.id, date: p.taken, data: photo(id, p.id) }))).filter((p): p is { guid: string; date: string; data: Uint8Array } => !!p.data)),
      update: { status: u.status, ...(u.reason ? { reason: u.reason } : {}), ...(u.note ? { note: u.note } : {}), at: u.at },
    };
  });
  return writeFieldReturn(topics, { page: 'responses', exported: doc.page.made, sent: now, title: doc.page.title || 'Responses' }, 'Field');
}
