// Site progress for the 4D plan: records that people make on site (or in the office) against an activity or an element, and the overlay
// that lays them over a P6 schedule before the plan is built, so the film, the variance view and the S-curve show real progress
// without waiting for a new P6 export. Pure; no DOM, no storage. Manual: docs/manual/27b-4d-site-progress.md.
//
// Rules (one place, tested in tests/schedule-progress.test.ts):
// - The newest record per target wins (by date, then by the time it was recorded, then by id). Records are never edited: an undo removes one.
// - Only records dated on or after the day of the schedule's data date are applied. Older ones are already in the schedule; when they say more
//   than the schedule does, they are listed as conflicts, not applied and not dropped silently.
// - An element record rolls up to its activity through the ACCEPTED build links: percent = the mean of its elements (installed 100, N %, started 0,
//   no record 0). An explicit activity record beats the roll-up.
// - A field record never un-completes an activity the schedule has complete: listed as a conflict.
// - The source schedule is never changed: the overlay is a copy that shares everything it did not touch. Its data date moves to the end of the
//   newest applied record, so the actual view and the variance view read the schedule as of that day.
// - Nothing here holds a position: a record names an activity code or an element GlobalId, never where a device was.

import type { FourDLinks, Schedule, ScheduleTask } from './types';
import { parseLocal } from './planTime';

export const PROGRESS_SCHEMA = 'xray-progress/1';
export const PROGRESS_FILE_SUFFIX = '.progress.json';

export type ProgressState = 'not-started' | 'started' | 'installed' | 'percent';
export type ProgressTarget = { kind: 'activity' | 'element'; id: string };

export interface ProgressRecord {
  id: string;
  target: ProgressTarget;
  state: ProgressState;
  /** 0..100, with state `percent` (100 means installed). */
  percent?: number;
  /** ISO day the work stands at, 'YYYY-MM-DD'. */
  date: string;
  note?: string;
  /** Ids of photos of the issues module that show the work; the pictures are not in the file. */
  photoIds?: string[];
  /** Who recorded it. Only by opt-in: personal data, never written by the field page. */
  by?: string;
  /** What the target is called (the activity name or the element name), for lists. Display only. */
  label?: string;
  /** ISO time of the record. */
  recordedAt: string;
  /** Where it was made. */
  origin?: 'viewer' | 'field';
}

export interface ProgressFile {
  schema: typeof PROGRESS_SCHEMA;
  model?: { name?: string; identityKey?: string };
  schedule?: { project?: string; sourceHash?: string; dataDate?: string };
  created?: string;
  records: ProgressRecord[];
}

// ---------------------------------------------------------------- records

const DAY_RE = /^\d{4}-\d{2}-\d{2}$/;
export const isDay = (s: unknown): s is string => typeof s === 'string' && DAY_RE.test(s) && !Number.isNaN(Date.parse(`${s}T00:00:00Z`)) && new Date(`${s}T00:00:00Z`).toISOString().slice(0, 10) === s;
const STATES: readonly ProgressState[] = ['not-started', 'started', 'installed', 'percent'];
const MAX_NOTE = 500;
const MAX_ID = 200;

export const targetKey = (t: ProgressTarget): string => `${t.kind}:${t.id}`;

/** Clamp to a whole percent. */
const pct = (n: number): number => Math.min(100, Math.max(0, Math.round(n)));

/** A record from untrusted JSON: the clean record, or the reason it is refused. */
export function readRecord(raw: unknown, now = new Date()): { record: ProgressRecord } | { problem: string } {
  if (!raw || typeof raw !== 'object') return { problem: 'not an object' };
  const r = raw as Record<string, unknown>;
  const t = r.target as Record<string, unknown> | undefined;
  if (!t || (t.kind !== 'activity' && t.kind !== 'element') || typeof t.id !== 'string' || !t.id.trim() || t.id.length > MAX_ID) return { problem: 'no target (an activity code or an element id)' };
  if (!STATES.includes(r.state as ProgressState)) return { problem: `unknown state "${String(r.state)}"` };
  if (!isDay(r.date)) return { problem: `"${String(r.date)}" is not a date (YYYY-MM-DD)` };
  let state = r.state as ProgressState;
  let percent: number | undefined;
  if (state === 'percent') {
    if (typeof r.percent !== 'number' || !Number.isFinite(r.percent)) return { problem: 'state percent needs a number' };
    percent = pct(r.percent);
    if (percent >= 100) { state = 'installed'; percent = undefined; }
  }
  const recordedAt = typeof r.recordedAt === 'string' && !Number.isNaN(Date.parse(r.recordedAt)) ? r.recordedAt : now.toISOString();
  const id = typeof r.id === 'string' && r.id && r.id.length <= MAX_ID ? r.id : `${targetKey({ kind: t.kind, id: t.id })}@${r.date}@${recordedAt}`;
  const photoIds = Array.isArray(r.photoIds) ? r.photoIds.filter((x): x is string => typeof x === 'string').slice(0, 24) : [];
  return {
    record: {
      id,
      target: { kind: t.kind, id: t.id.trim() },
      state,
      ...(percent !== undefined ? { percent } : {}),
      date: r.date,
      ...(typeof r.note === 'string' && r.note.trim() ? { note: r.note.trim().slice(0, MAX_NOTE) } : {}),
      ...(photoIds.length ? { photoIds } : {}),
      ...(typeof r.by === 'string' && r.by.trim() ? { by: r.by.trim().slice(0, 100) } : {}),
      ...(typeof r.label === 'string' && r.label.trim() ? { label: r.label.trim().slice(0, 200) } : {}),
      recordedAt,
      ...(r.origin === 'viewer' || r.origin === 'field' ? { origin: r.origin } : {}),
    },
  };
}

/** Newer first: by date, then by the time recorded, then by id (so the order is the same everywhere). */
export const newerFirst = (a: ProgressRecord, b: ProgressRecord): number =>
  a.date < b.date ? 1 : a.date > b.date ? -1 : a.recordedAt < b.recordedAt ? 1 : a.recordedAt > b.recordedAt ? -1 : a.id < b.id ? 1 : a.id > b.id ? -1 : 0;

/** The record that counts for each target: the newest. */
export function newestPerTarget(records: readonly ProgressRecord[]): Map<string, ProgressRecord> {
  const out = new Map<string, ProgressRecord>();
  for (const r of [...records].sort(newerFirst)) { const k = targetKey(r.target); if (!out.has(k)) out.set(k, r); }
  return out;
}

/** Several lists into one: the same id once (the later `recordedAt` wins), oldest first. */
export function mergeRecords(...lists: ReadonlyArray<readonly ProgressRecord[]>): ProgressRecord[] {
  const by = new Map<string, ProgressRecord>();
  for (const l of lists) for (const r of l) { const had = by.get(r.id); if (!had || r.recordedAt > had.recordedAt) by.set(r.id, r); }
  return [...by.values()].sort((a, b) => -newerFirst(a, b));
}

// ---------------------------------------------------------------- the file

export function serializeProgress(records: readonly ProgressRecord[], meta: Pick<ProgressFile, 'model' | 'schedule'> = {}, now = new Date()): string {
  const f: ProgressFile = { schema: PROGRESS_SCHEMA, ...(meta.model ? { model: meta.model } : {}), ...(meta.schedule ? { schedule: meta.schedule } : {}), created: now.toISOString(), records: mergeRecords(records) };
  return `${JSON.stringify(f, null, 2)}\n`;
}

export interface ParsedProgress { file: ProgressFile; problems: string[] }

/** A `.progress.json` text. Throws a plain message when it is not one; records that are wrong are left out and named in `problems`. */
export function parseProgress(text: string): ParsedProgress {
  let j: unknown;
  try { j = JSON.parse(text.replace(/^﻿/, '')); } catch { throw new Error('This is not a progress file (not valid JSON).'); }
  const o = j as Partial<ProgressFile> | null;
  if (!o || typeof o !== 'object' || o.schema !== PROGRESS_SCHEMA || !Array.isArray(o.records)) throw new Error(`This is not a progress file (expected schema ${PROGRESS_SCHEMA}).`);
  const records: ProgressRecord[] = [];
  const problems: string[] = [];
  o.records.forEach((raw, i) => { const r = readRecord(raw); if ('record' in r) records.push(r.record); else problems.push(`record ${i + 1}: ${r.problem}`); });
  return { file: { schema: PROGRESS_SCHEMA, ...(o.model ? { model: o.model } : {}), ...(o.schedule ? { schedule: o.schedule } : {}), ...(typeof o.created === 'string' ? { created: o.created } : {}), records: mergeRecords(records) }, problems };
}

// ---------------------------------------------------------------- the overlay

export interface TaskSnapshot { status: ScheduleTask['status']; percent?: number; actualStart?: string; actualEnd?: string }

export interface AppliedChange {
  code: string;
  name: string;
  /** `activity`: its own record; `rollup`: from the records of its elements. */
  source: 'activity' | 'rollup';
  from: TaskSnapshot;
  to: TaskSnapshot;
  /** Ids of the records behind it. */
  records: string[];
}

export type ConflictKind =
  /** The record is older than the schedule's data date, and the schedule has less (field says more than P6 with a newer data date). */
  | 'older-than-schedule'
  /** The record would take back work the schedule has complete. */
  | 'schedule-complete'
  | 'unknown-activity'
  | 'unlinked-element';

export interface ProgressConflict { kind: ConflictKind; target: ProgressTarget; record: string; code?: string; message: string }

export interface OverlayResult {
  /** The schedule with the records laid over (a copy that shares what it did not change; the source when nothing applied). */
  schedule: Schedule;
  applied: AppliedChange[];
  conflicts: ProgressConflict[];
  /** Records that are not newer than the data date and agree with the schedule, or are not the newest of their target. */
  skipped: number;
  /** The records that counted: the newest of each target. */
  considered: number;
  /** The data date the overlay set ('YYYY-MM-DDT17:00'), or undefined when it kept the schedule's. */
  dataDate?: string;
}

const snap = (t: ScheduleTask): TaskSnapshot => ({ status: t.status, ...(t.percentComplete !== undefined ? { percent: t.percentComplete } : {}), ...(t.dates.actualStart ? { actualStart: t.dates.actualStart } : {}), ...(t.dates.actualEnd ? { actualEnd: t.dates.actualEnd } : {}) });
const fraction = (r: ProgressRecord): number => (r.state === 'installed' ? 100 : r.state === 'percent' ? r.percent ?? 0 : 0);
const worked = (r: ProgressRecord): boolean => r.state !== 'not-started';
const dayOf = (s: string | undefined): string | undefined => (s ? s.slice(0, 10) : undefined);
const label = (r: ProgressRecord): string => (r.state === 'installed' ? 'Installed' : r.state === 'percent' ? `${r.percent} %` : r.state === 'started' ? 'Started' : 'Not started');

/** What a target's records add up to: the day it started, the state of the newest, the day it was done. */
interface Standing { state: ProgressState; percent: number; started?: string; done?: string; last: string; ids: string[] }

/** The standing of one activity from its own records (`mine`, all of them) and the newest one that counts. */
function standingOf(newest: ProgressRecord, mine: readonly ProgressRecord[]): Standing {
  const firstWork = mine.filter(worked).map((r) => r.date).sort()[0];
  const pctNow = fraction(newest);
  return { state: newest.state, percent: pctNow, ...(worked(newest) ? { started: firstWork ?? newest.date } : {}), ...(newest.state === 'installed' ? { done: newest.date } : {}), last: newest.date, ids: [newest.id] };
}

/**
 * Lay records over a schedule. `links` gives the accepted build links that roll element records up to activities; without them only activity
 * records apply (element records are listed as unlinked).
 */
export function applyProgress(schedule: Schedule, links: FourDLinks | null | undefined, records: readonly ProgressRecord[]): OverlayResult {
  const conflicts: ProgressConflict[] = [];
  const applied: AppliedChange[] = [];
  const newest = newestPerTarget(records);
  const dd = dayOf(schedule.project.dataDate);
  const ddMs = parseLocal(schedule.project.dataDate);
  const isNew = (r: ProgressRecord): boolean => dd === undefined || r.date >= dd;
  const byCode = new Map(schedule.tasks.map((t) => [t.code, t]));
  let skipped = records.length - newest.size;

  // activities of the accepted build links, and the activity of each element
  const elementsOf = new Map<string, Set<string>>();
  const activitiesOf = new Map<string, string[]>();
  for (const l of links?.links ?? []) {
    if (l.status !== 'accepted' || l.role !== 'build') continue;
    const set = elementsOf.get(l.activity) ?? elementsOf.set(l.activity, new Set()).get(l.activity)!;
    for (const g of l.elements) { set.add(g); const a = activitiesOf.get(g) ?? activitiesOf.set(g, []).get(g)!; if (!a.includes(l.activity)) a.push(l.activity); }
  }

  const stand = new Map<string, Standing & { source: 'activity' | 'rollup' }>();
  const rolled = new Map<string, Array<{ r: ProgressRecord; mine: ProgressRecord[] }>>();
  const allBy = new Map<string, ProgressRecord[]>();
  for (const r of records) { const k = targetKey(r.target); (allBy.get(k) ?? allBy.set(k, []).get(k)!).push(r); }

  // 1. each target's newest record: older than the schedule, unknown, or a candidate
  const candidates: Array<[ProgressRecord, ScheduleTask | undefined]> = [];
  for (const r of newest.values()) {
    if (r.target.kind === 'activity') {
      const t = byCode.get(r.target.id);
      if (!t) { conflicts.push({ kind: 'unknown-activity', target: r.target, record: r.id, message: `Activity ${r.target.id} is not in this schedule.` }); continue; }
      candidates.push([r, t]);
    } else {
      const acts = activitiesOf.get(r.target.id);
      if (!acts?.length) { conflicts.push({ kind: 'unlinked-element', target: r.target, record: r.id, message: `${r.label ?? r.target.id} has no accepted link to an activity, so its progress cannot count.` }); continue; }
      candidates.push([r, undefined]);
    }
  }
  for (const [r, t] of candidates) {
    if (!isNew(r)) {
      // already in the schedule's data date: a conflict only when the field says more than the schedule
      const acts = t ? [t] : (activitiesOf.get(r.target.id) ?? []).map((c) => byCode.get(c)).filter((x): x is ScheduleTask => !!x);
      const behind = acts.find((a) => (r.state === 'installed' && a.status !== 'complete') || ((r.state === 'started' || r.state === 'percent') && a.status === 'notStarted'));
      if (behind && worked(r)) conflicts.push({ kind: 'older-than-schedule', target: r.target, record: r.id, code: behind.code, message: `${r.label ?? r.target.id}: the site says ${label(r)} on ${r.date}, but the schedule's data date is ${dd} and ${behind.code} is ${behind.status === 'notStarted' ? 'not started' : 'not complete'} there. Not applied.` });
      else skipped++;
      continue;
    }
    if (t) {
      const mine = (allBy.get(targetKey(r.target)) ?? [r]).filter(isNew);
      stand.set(t.code, { ...standingOf(r, mine), source: 'activity' });
    } else for (const code of activitiesOf.get(r.target.id) ?? []) (rolled.get(code) ?? rolled.set(code, []).get(code)!).push({ r, mine: (allBy.get(targetKey(r.target)) ?? [r]).filter(isNew) });
  }

  // 2. roll the element records up (an explicit activity record has the say)
  for (const [code, list] of rolled) {
    if (stand.has(code)) continue;
    const n = elementsOf.get(code)?.size ?? list.length;
    const sum = list.reduce((s, x) => s + fraction(x.r), 0);
    let percent = Math.round(sum / Math.max(1, n));
    const allDone = list.length >= n && list.every((x) => x.r.state === 'installed');
    const any = list.filter((x) => worked(x.r));
    if (!any.length) continue;
    if (!allDone) percent = Math.min(99, percent);
    const started = any.flatMap((x) => x.mine.filter(worked).map((m) => m.date)).sort()[0]!;
    const last = list.map((x) => x.r.date).sort().pop()!;
    stand.set(code, { state: allDone ? 'installed' : percent > 0 ? 'percent' : 'started', percent: allDone ? 100 : percent, started, ...(allDone ? { done: last } : {}), last, ids: list.map((x) => x.r.id), source: 'rollup' });
  }

  // 3. lay the standings over the tasks
  const changed = new Map<string, ScheduleTask>();
  let latest: string | undefined;
  for (const [code, s] of stand) {
    const t = byCode.get(code)!;
    if (!worked({ state: s.state } as ProgressRecord)) continue;
    if (t.status === 'complete' && s.state !== 'installed') {
      conflicts.push({ kind: 'schedule-complete', target: { kind: 'activity', id: code }, record: s.ids[0]!, code, message: `${code}: the site says ${label({ state: s.state, percent: s.percent } as ProgressRecord)} on ${s.last}, but the schedule has it complete. The schedule stays.` });
      continue;
    }
    const from = snap(t);
    const next: ScheduleTask = { ...t, dates: { ...t.dates } };
    const startDay = dayOf(t.dates.actualStart) && dayOf(t.dates.actualStart)! <= (s.started ?? s.last) ? dayOf(t.dates.actualStart)! : s.started ?? s.last;
    const startAt = dayOf(t.dates.actualStart) === startDay ? t.dates.actualStart! : `${startDay}T08:00`;
    next.dates.actualStart = startAt;
    if (s.state === 'installed') {
      const done = s.done! < startDay ? startDay : s.done!;
      next.status = 'complete';
      next.percentComplete = 100;
      next.dates.actualEnd = `${done}T17:00`;
      delete next.dates.remainingStart;
      delete next.dates.remainingEnd;
    } else {
      next.status = 'active';
      next.percentComplete = s.state === 'percent' ? s.percent : t.percentComplete ?? 0;
      delete next.dates.actualEnd;
    }
    const to = snap(next);
    if (from.status === to.status && from.percent === to.percent && from.actualStart === to.actualStart && from.actualEnd === to.actualEnd) { skipped++; continue; }
    changed.set(code, next);
    applied.push({ code, name: t.name, source: s.source, from, to, records: s.ids });
    if (!latest || s.last > latest) latest = s.last;
  }
  applied.sort((a, b) => (a.code < b.code ? -1 : a.code > b.code ? 1 : 0));

  if (!changed.size) return { schedule, applied, conflicts, skipped, considered: newest.size };
  // the schedule as of the end of the newest applied day
  let dataDate: string | undefined;
  if (latest) { const cand = `${latest}T17:00`; if (ddMs === undefined || (parseLocal(cand) ?? 0) > ddMs) dataDate = cand; }
  return {
    schedule: { ...schedule, project: dataDate ? { ...schedule.project, dataDate } : schedule.project, tasks: schedule.tasks.map((t) => changed.get(t.code) ?? t) },
    applied, conflicts, skipped, considered: newest.size, ...(dataDate ? { dataDate } : {}),
  };
}

// ---------------------------------------------------------------- the words

export const describeRecord = (r: ProgressRecord): string => `${label(r)} on ${r.date}`;

/** One line for a report or a status line: "3 activities updated from 5 records, 1 conflict". */
export function summarizeOverlay(o: OverlayResult): string {
  const c = o.conflicts.length;
  return `${o.applied.length} activit${o.applied.length === 1 ? 'y' : 'ies'} updated from site progress${c ? `, ${c} conflict${c === 1 ? '' : 's'}` : ''}`;
}
