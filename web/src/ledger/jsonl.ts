// The ledger file: JSON Lines, one header line then one event per line, with a sha256 hash chain. `writeLedger` chains the lines, `readLedger`
// parses, `verifyLedger` walks the chain and names the first bad line. No DOM.
//
// The chain: event line n has "prev" = sha256 of the exact text of line n-1 (the header line for the first event), so an edited, removed or
// inserted line breaks the chain at the line after it. A cut at the end does not break it: the manifest and the report keep the event count
// and the head hash (the sha256 of the last line) for that check.

import { sha256Hex } from './sha256';
import { CLASSIFICATION_KINDS, LEDGER_SCHEMA } from './types';
import type { ChainResult, EventInput, LedgerEvent, LedgerHeader, VerifyResult } from './types';

export type StoredEvent = Omit<LedgerEvent, 'seq' | 'prev'> & { seq?: number };

export interface WriteOptions {
  /** Only these kinds ('classification' = the classification events). Without: every event. */
  filter?: 'classification';
  /** Only events from this time (ISO, inclusive) to this time (exclusive). */
  from?: string;
  to?: string;
}

/** The events a write keeps, and how many it leaves out. */
export function selectEvents(events: readonly StoredEvent[], o: WriteOptions = {}): { kept: StoredEvent[]; dropped: number } {
  const kept = events.filter((e) => (!o.filter || CLASSIFICATION_KINDS.has(e.kind)) && (!o.from || e.t >= o.from) && (!o.to || e.t < o.to));
  return { kept, dropped: events.length - kept.length };
}

const line = (v: unknown): string => JSON.stringify(v);

/** Chain the events under a header and write the text. `seq` is renumbered from 1 and `prev` set; the inputs are not changed. */
export async function writeLedger(header: LedgerHeader, events: readonly StoredEvent[], o: WriteOptions = {}): Promise<ChainResult> {
  const { kept, dropped } = selectEvents(events, o);
  const h: LedgerHeader = { ...header, schema: LEDGER_SCHEMA };
  if (o.filter || o.from || o.to) h.filter = { kind: o.filter ? 'classification' : 'range', ...(o.from ? { from: o.from } : {}), ...(o.to ? { to: o.to } : {}), dropped };
  const out: string[] = [line(h)];
  let prev = await sha256Hex(out[0]!);
  let n = 0;
  for (const e of kept) {
    const ev: LedgerEvent = { seq: ++n, t: e.t, kind: e.kind, ...(e.target ? { target: e.target } : {}), ...(e.sig ? { sig: e.sig } : {}), ...(e.data ? { data: e.data } : {}), prev };
    const text = line(ev);
    out.push(text);
    prev = await sha256Hex(text);
  }
  return { text: `${out.join('\n')}\n`, count: n, head: prev, lines: out.length };
}

export interface ReadResult {
  header: LedgerHeader | null;
  events: LedgerEvent[];
  /** The raw lines, header first. */
  lines: string[];
  problem?: string;
}

export function readLedger(text: string): ReadResult {
  const lines = text.split('\n');
  while (lines.length && lines[lines.length - 1] === '') lines.pop();
  if (lines.length === 0) return { header: null, events: [], lines, problem: 'The file is empty.' };
  let header: LedgerHeader;
  try { header = JSON.parse(lines[0]!) as LedgerHeader; } catch { return { header: null, events: [], lines, problem: 'Line 1 is not JSON.' }; }
  if (header?.schema !== LEDGER_SCHEMA) return { header: null, events: [], lines, problem: `Line 1 is not an ${LEDGER_SCHEMA} header.` };
  const events: LedgerEvent[] = [];
  for (let i = 1; i < lines.length; i++) {
    try { events.push(JSON.parse(lines[i]!) as LedgerEvent); } catch { return { header, events, lines, problem: `Line ${i + 1} is not JSON.` }; }
  }
  return { header, events, lines };
}

/** Walk the chain. The first bad line (1-based, the header is line 1) and the reason; `expect` checks the count and head against a manifest. */
export async function verifyLedger(text: string, expect: { events?: number; head?: string } = {}): Promise<VerifyResult> {
  const lines = text.split('\n');
  while (lines.length && lines[lines.length - 1] === '') lines.pop();
  if (lines.length === 0) return { ok: false, events: 0, head: '', badLine: 1, problem: 'The file is empty.' };
  let header: LedgerHeader;
  try { header = JSON.parse(lines[0]!) as LedgerHeader; } catch { return { ok: false, events: 0, head: '', badLine: 1, problem: 'Line 1 is not JSON.' }; }
  if (header?.schema !== LEDGER_SCHEMA) return { ok: false, events: 0, head: '', badLine: 1, problem: `Line 1 is not an ${LEDGER_SCHEMA} header.` };
  let prev = await sha256Hex(lines[0]!);
  for (let i = 1; i < lines.length; i++) {
    let ev: LedgerEvent;
    try { ev = JSON.parse(lines[i]!) as LedgerEvent; } catch { return { ok: false, events: i - 1, head: prev, badLine: i + 1, problem: 'The line is not JSON.', header }; }
    if (ev.seq !== i) return { ok: false, events: i - 1, head: prev, badLine: i + 1, problem: `The sequence number is ${String(ev.seq)}, expected ${i}: a line was removed, added or changed.`, header };
    if (ev.prev !== prev) return { ok: false, events: i - 1, head: prev, badLine: i + 1, problem: `The chain breaks here: line ${i} was changed, or a line before this one was removed or added.`, header };
    prev = await sha256Hex(lines[i]!);
  }
  const events = lines.length - 1;
  if (expect.events !== undefined && expect.events !== events) return { ok: false, events, head: prev, badLine: lines.length, problem: `The file has ${events} events, the manifest says ${expect.events}: the end was cut or lines were added.`, header };
  if (expect.head !== undefined && expect.head !== prev) return { ok: false, events, head: prev, badLine: lines.length, problem: 'The last line does not match the head hash that was recorded.', header };
  return { ok: true, events, head: prev, header };
}

/** Make a stored event from a recorder input. */
export const toStored = (i: EventInput, now: () => Date = () => new Date()): StoredEvent => ({
  t: i.t ?? now().toISOString(), kind: i.kind, ...(i.target ? { target: i.target } : {}), ...(i.sig ? { sig: i.sig } : {}), ...(i.data ? { data: i.data } : {}),
});
