// Field marks, pure part (no DOM, no storage): the four marks, the event log they make, and what a mark means for a topic. Tested in node.
// The log is the truth: every mark, note and photo is one event with its own GUID. The status of an issue is its last mark; a comment of the
// return file is one event (a stable GUID, so the office adds it once however often the file is imported). Nothing here holds a position.

import { UPDATE_LABEL, UPDATE_STATUSES, UPDATE_TOPIC_STATUS, isReason, updateText } from '../issues/updateWords';
import type { Reason, UpdateStatus } from '../issues/updateWords';

export type MarkKind = UpdateStatus;

export interface MarkDef { k: MarkKind; label: string; /** The BCF status the mark gives the issue. */ status: string }
export const MARKS: readonly MarkDef[] = UPDATE_STATUSES.map((k) => ({ k, label: UPDATE_LABEL[k], status: UPDATE_TOPIC_STATUS[k] }));
export const markDef = (k: string): MarkDef | undefined => MARKS.find((m) => m.k === k);

export interface Ev {
  /** The GUID of this event (the comment GUID, or the photo's). */
  id: string;
  /** The topic GUID. */
  g: string;
  k: 'mark' | 'note' | 'photo';
  /** A mark kind, the note text, or nothing for a photo. */
  v: string;
  /** Why, for a constrained mark. */
  r?: Reason;
  /** ISO time. */
  t: string;
}

export interface Store {
  v: 1;
  ev: Ev[];
  /** A name the person chose to add on this device; absent unless they did. */
  name?: string;
  /** Events [0, sent) went out in a file. */
  sent: number;
  sentAt?: string;
}

export const emptyStore = (): Store => ({ v: 1, ev: [], sent: 0 });

const GUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** A random GUID (version 4) from the page's random source. */
export function newGuid(rand: (n: number) => Uint8Array = (n) => { const b = new Uint8Array(n); crypto.getRandomValues(b); return b; }): string {
  const b = rand(16);
  b[6] = (b[6]! & 0x0f) | 0x40;
  b[8] = (b[8]! & 0x3f) | 0x80;
  const h = Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

/** Read a stored value: anything that is not a well-formed store gives an empty one; events are cleaned one by one. */
export function parseStore(text: string | null): Store {
  if (!text) return emptyStore();
  let o: unknown;
  try { o = JSON.parse(text); } catch { return emptyStore(); }
  if (!o || typeof o !== 'object') return emptyStore();
  const r = o as Record<string, unknown>;
  const ev: Ev[] = [];
  if (Array.isArray(r['ev'])) {
    for (const x of r['ev'].slice(0, 5000)) {
      const e = x as Record<string, unknown>;
      if (!e || typeof e['id'] !== 'string' || typeof e['g'] !== 'string' || !GUID_RE.test(e['id']) || !GUID_RE.test(e['g'])) continue;
      if (e['k'] !== 'mark' && e['k'] !== 'note' && e['k'] !== 'photo') continue;
      if (typeof e['v'] !== 'string' || typeof e['t'] !== 'string') continue;
      // pages before v64 had "Cannot reach": constrained, by access
      const old = e['k'] === 'mark' && e['v'] === 'cannot';
      const v = old ? 'constrained' : e['v'];
      if (e['k'] === 'mark' && !markDef(v)) continue;
      const r = old ? 'access' : isReason(e['r']) ? e['r'] : 'other';
      ev.push({ id: e['id'], g: e['g'], k: e['k'], v: v.slice(0, 2000), ...(e['k'] === 'mark' && v === 'constrained' ? { r } : {}), t: e['t'] });
    }
  }
  const store: Store = { v: 1, ev, sent: Math.min(ev.length, Math.max(0, Math.floor(Number(r['sent'])) || 0)) };
  if (typeof r['name'] === 'string' && r['name'].trim()) store.name = r['name'].trim().slice(0, 60);
  if (typeof r['sentAt'] === 'string') store.sentAt = r['sentAt'];
  return store;
}

/** The latest mark of a topic, or null. */
export function markOf(ev: readonly Ev[], g: string): MarkKind | null {
  for (let i = ev.length - 1; i >= 0; i--) if (ev[i]!.g === g && ev[i]!.k === 'mark') return ev[i]!.v as MarkKind;
  return null;
}
/** The last mark event of a topic: the mark, its reason and its time. */
export function lastMark(ev: readonly Ev[], g: string): Ev | null {
  for (let i = ev.length - 1; i >= 0; i--) if (ev[i]!.g === g && ev[i]!.k === 'mark') return ev[i]!;
  return null;
}
/** "Constrained: Material". */
export const markText = (e: Ev): string => updateText(e.v as MarkKind, e.r);
export function noteOf(ev: readonly Ev[], g: string): string {
  for (let i = ev.length - 1; i >= 0; i--) if (ev[i]!.g === g && ev[i]!.k === 'note') return ev[i]!.v;
  return '';
}
export const photosOf = (ev: readonly Ev[], g: string): Ev[] => ev.filter((e) => e.g === g && e.k === 'photo');

export interface Counts { marked: number; done: number; notes: number; photos: number; topics: number; unsent: number }
/** `marked`: issues with a mark; `topics`: issues with any event. `unsent`: events not yet in a file. */
export function counts(s: Store): Counts {
  const marked = new Set<string>(), done = new Set<string>(), topics = new Set<string>();
  let notes = 0, photos = 0;
  for (const e of s.ev) {
    topics.add(e.g);
    if (e.k === 'mark') marked.add(e.g);
    else if (e.k === 'note') notes++;
    else photos++;
  }
  for (const g of marked) if (markOf(s.ev, g) === 'done') done.add(g);
  return { marked: marked.size, done: done.size, notes, photos, topics: topics.size, unsent: s.ev.length - s.sent };
}

/** Add an event; a note that says what the last note of the topic says (or nothing new) adds nothing. */
export function addEvent(s: Store, e: Ev): Store {
  if (e.k === 'note' && noteOf(s.ev, e.g) === e.v) return s;
  if (e.k === 'note' && !e.v.trim() && !noteOf(s.ev, e.g)) return s;
  if (e.k === 'mark') { const m = lastMark(s.ev, e.g); if (m && m.v === e.v && m.r === e.r) return s; }
  return { ...s, ev: [...s.ev, e] };
}

/** Two copies of the log put together: every event once, in the order of time. What only one of them has is counted as sent only when it was sent there. */
export function mergeStores(a: Store, b: Store): Store {
  const sent = new Set([...a.ev.slice(0, a.sent), ...b.ev.slice(0, b.sent)].map((e) => e.id));
  const more = b.ev.length > a.ev.length ? b : a, less = more === a ? b : a;
  const have = new Set(more.ev.map((e) => e.id));
  const only = less.ev.filter((e) => !have.has(e.id));
  const ev = only.length ? [...more.ev, ...only].sort((x, y) => Date.parse(x.t) - Date.parse(y.t)) : more.ev;
  let n = 0;
  while (n < ev.length && sent.has(ev[n]!.id)) n++;
  const at = [a.sentAt, b.sentAt].filter((x): x is string => !!x).sort().pop();
  return { v: 1, ev, sent: n, ...(more.name ? { name: more.name } : {}), ...(at ? { sentAt: at } : {}) };
}

/** "5 marks not sent": the wording of the bar; empty when everything is sent. */
export const unsentText = (n: number): string => (n <= 0 ? '' : `${n} ${n === 1 ? 'change' : 'changes'} not sent`);

/** "7 of 20 done". */
export const doneText = (done: number, total: number): string => `${done} of ${total} done`;

/** The sentence the Send sheet shows: what is in the file. */
export function sendSummary(c: Counts): string {
  const p = (n: number, one: string): string => `${n} ${one}${n === 1 ? '' : 's'}`;
  return `${p(c.marked, 'mark')}, ${p(c.notes, 'note')}, ${p(c.photos, 'photo')} in ${p(c.topics, 'issue')}`;
}

/** Offer Send after every fifth unsent change. */
export const offerSend = (unsent: number): boolean => unsent > 0 && unsent % 5 === 0;

/** The marks and notes as text, for a phone that hands over no file. Photos are only counted. */
export function marksAsText(title: string, day: string, ev: readonly Ev[], pins: ReadonlyArray<{ g: string; n: number; t: string }>): string {
  const out = [`${title}, field update ${day}`];
  for (const p of pins) {
    if (!p.g || !ev.some((e) => e.g === p.g)) continue;
    const m = lastMark(ev, p.g), note = noteOf(ev, p.g).replace(/\s+/g, ' ').trim(), k = photosOf(ev, p.g).length;
    out.push(`#${p.n} ${p.t}: ${[m ? markText(m) : 'not marked', ...(note ? [`note: ${note}`] : []), ...(k ? [`${k} photo${k === 1 ? '' : 's'}, not in this text`] : [])].join('; ')}`);
  }
  return `${out.join('\n')}\n`;
}

/** The size a picture is drawn at: the long side at most `max`, never enlarged. */
export function fitSize(w: number, h: number, max = 1600): { w: number; h: number } {
  const k = Math.min(1, max / Math.max(w, h, 1));
  return { w: Math.max(1, Math.round(w * k)), h: Math.max(1, Math.round(h * k)) };
}
