// A schedule from a spreadsheet: CSV as Excel's "Save as CSV" writes it (comma or semicolon, quoted fields, UTF-8 or Windows-1252)
// -> Schedule (the contract in ./types.ts). Pure. Usage and the column names: docs/manual/28-4d-exchange.md.
//
// The header row is found among the first ten rows (rows above it may hold `Project;NAME` and `Data date;2027-05-19 08:00`).
// Column names are matched ignoring case, spaces, dashes, underscores and dots. Required: an activity ID or a name, a start and a
// finish. The ACTIVITY CODE (the key of every link) is the ID column; without one it is the name; a repeated one becomes `CODE#row`.
//   id         id, activity id, activity code, code, task id, task code, act id, uid
//   name       name, activity name, task name, task, activity, description, title
//   start      start, start date, planned start, early start, scheduled start, begin
//   finish     finish, finish date, end, end date, planned finish, early finish, scheduled finish
//   actual     actual start, actual finish (actual end)
//   baseline   baseline start/finish, target start/finish (the reference of the variance view; default: start/finish)
//   percent    % complete, percent complete, pct complete, progress, % done
//   wbs        wbs, wbs path, group (text, levels split on / or >), or parent, parent id, parent task (names another row: that row
//              becomes a summary, which never drives geometry)
//   type       type, activity type (task, milestone, summary, loe, resource) or milestone (yes/no/1/0)
//   links      predecessors (codes separated by ; | or space, each optionally with FS/SS/FF/SF and a lag like +2d or -4h)
//   critical   critical, driving (yes/no)
// Every other column with values becomes an activity code named after its header (a column of numbers becomes a user field).
// Dates: ISO (2027-03-14, with 08:00 or 08:00:00, T or space), day.month.year, day/month/year or month/day/year (decided by scanning the
// column for a day over 12, then the other date columns; undecidable: the file is refused naming the column), "14 Mar 2027",
// "Mar 14, 2027", Excel serial numbers. A date without a time is 08:00 for starts and 17:00 for finishes (a milestone finishes when it starts).
// Data date: the `Data date` row above the header, else the latest actual date, else none.

import { decodeXer } from './xer';
import { sha256Hex } from './sha256';
import { Issues, clean } from './readCommon';
import type { RelationType, Schedule, ScheduleProject, ScheduleRelation, ScheduleTask, ScheduleWbs, TaskStatus, TaskType } from './types';

export interface ParseCsvOptions {
  /** Project short name when the file does not say (default 'Schedule'). */
  name?: string;
}

// ---------------------------------------------------------------- tokens

const norm = (h: string): string => h.toLowerCase().replace(/[_\-.]+/g, ' ').replace(/\s+/g, ' ').trim();

/** Rows of cells; `delimiter` is detected from the first non-empty row. */
export function readCsvRows(text: string): { rows: string[][]; delimiter: string } {
  const t = text.replace(/^﻿/, '');
  const firstLine = t.split(/\r\n|\n|\r/).find((l) => l.trim() !== '') ?? '';
  let best = ','; let bestN = -1;
  for (const d of [',', ';', '\t', '|']) {
    let n = 0; let q = false;
    for (const c of firstLine) { if (c === '"') q = !q; else if (c === d && !q) n++; }
    if (n > bestN) { best = d; bestN = n; }
  }
  const rows: string[][] = [];
  let row: string[] = []; let cell = ''; let q = false;
  const end = (): void => { row.push(cell); cell = ''; };
  for (let i = 0; i < t.length; i++) {
    const c = t[i]!;
    if (q) {
      if (c === '"') { if (t[i + 1] === '"') { cell += '"'; i++; } else q = false; } else cell += c;
    } else if (c === '"' && cell === '') q = true;
    else if (c === best) end();
    else if (c === '\n' || c === '\r') { if (c === '\r' && t[i + 1] === '\n') i++; end(); rows.push(row); row = []; }
    else cell += c;
  }
  if (cell !== '' || row.length) { end(); rows.push(row); }
  return { rows, delimiter: best };
}

// ---------------------------------------------------------------- columns

const SYN: Record<string, string[]> = {
  code: ['id', 'activity id', 'activityid', 'activity code', 'code', 'task id', 'task code', 'act id', 'uid'],
  name: ['name', 'activity name', 'task name', 'task', 'activity', 'description', 'title'],
  start: ['start', 'start date', 'planned start', 'planned start date', 'early start', 'scheduled start', 'begin'],
  finish: ['finish', 'finish date', 'end', 'end date', 'planned finish', 'planned finish date', 'planned end', 'early finish', 'scheduled finish'],
  actualStart: ['actual start', 'actual start date', 'act start'],
  actualFinish: ['actual finish', 'actual finish date', 'actual end', 'actual end date', 'act finish', 'act end'],
  baseStart: ['baseline start', 'baseline start date', 'target start'],
  baseFinish: ['baseline finish', 'baseline finish date', 'baseline end', 'target finish', 'target end'],
  percent: ['% complete', 'percent complete', 'pct complete', 'complete', 'progress', '% done', 'percent', '%'],
  wbs: ['wbs', 'wbs path', 'wbs name', 'group', 'parent', 'parent id', 'parent task', 'parent code', 'summary task'],
  type: ['type', 'activity type', 'task type'],
  milestone: ['milestone', 'is milestone'],
  preds: ['predecessors', 'predecessor', 'preds', 'depends on', 'dependencies'],
  critical: ['critical', 'is critical', 'driving'],
};
const KEYS = Object.keys(SYN);
const keyOf = (h: string): string | undefined => { const n = norm(h); return KEYS.find((k) => SYN[k]!.includes(n)); };

// ---------------------------------------------------------------- dates

const MONTHS = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];
type Parsed =
  | { kind: 'ok'; date: string; time?: string }
  | { kind: 'numeric'; a: number; b: number; y: number; time?: string }   // a/b order decided later
  | { kind: 'bad' };

const year = (s: string): number => (s.length === 2 ? 2000 + Number(s) : Number(s));

function parseCell(raw: string): Parsed {
  let s = raw.trim();
  let time: string | undefined;
  const tm = /(?:^|[\sT,]+)(\d{1,2}):(\d{2})(?::\d{2}(?:\.\d+)?)?\s*([AaPp][Mm])?\s*$/.exec(s);
  if (tm) {
    let h = Number(tm[1]);
    if (tm[3]) { const pm = tm[3].toLowerCase() === 'pm'; if (h === 12) h = pm ? 12 : 0; else if (pm) h += 12; }
    if (h > 23 || Number(tm[2]) > 59) return { kind: 'bad' };
    time = `${String(h).padStart(2, '0')}:${tm[2]}`;
    s = s.slice(0, tm.index).trim();
  }
  const ok = (y: number, m: number, d: number): Parsed => {
    const c = new Date(Date.UTC(y, m - 1, d));
    if (c.getUTCFullYear() !== y || c.getUTCMonth() !== m - 1 || c.getUTCDate() !== d) return { kind: 'bad' };
    return { kind: 'ok', date: `${String(y).padStart(4, '0')}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`, ...(time ? { time } : {}) };
  };
  let m = /^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$/.exec(s);
  if (m) return ok(Number(m[1]), Number(m[2]), Number(m[3]));
  m = /^(\d{1,2})([/.-])(\d{1,2})\2(\d{4}|\d{2})$/.exec(s);
  if (m) {
    if (m[2] === '.') return ok(year(m[4]!), Number(m[3]), Number(m[1]));
    return { kind: 'numeric', a: Number(m[1]), b: Number(m[3]), y: year(m[4]!), ...(time ? { time } : {}) };
  }
  m = /^(\d{1,2})[ .-]([A-Za-z]{3,9})\.?,?[ .-](\d{4}|\d{2})$/.exec(s);
  if (m) { const mi = MONTHS.indexOf(m[2]!.slice(0, 3).toLowerCase()); return mi < 0 ? { kind: 'bad' } : ok(year(m[3]!), mi + 1, Number(m[1])); }
  m = /^([A-Za-z]{3,9})\.? (\d{1,2}),? (\d{4})$/.exec(s);
  if (m) { const mi = MONTHS.indexOf(m[1]!.slice(0, 3).toLowerCase()); return mi < 0 ? { kind: 'bad' } : ok(Number(m[3]), mi + 1, Number(m[2])); }
  m = /^(\d{5})(?:\.(\d+))?$/.exec(s); // Excel serial day (1900 date system)
  if (m) {
    const ms = Date.UTC(1899, 11, 30) + Number(m[1]) * 86400000 + (m[2] ? Math.round(Number(`0.${m[2]}`) * 86400) * 1000 : 0);
    const d = new Date(ms);
    const t = m[2] ? `${String(d.getUTCHours()).padStart(2, '0')}:${String(d.getUTCMinutes()).padStart(2, '0')}` : undefined;
    return { kind: 'ok', date: d.toISOString().slice(0, 10), ...(t ? { time: t } : {}) };
  }
  return { kind: 'bad' };
}

type Order = 'dmy' | 'mdy';

// ---------------------------------------------------------------- other cell readers

const truthy = (s: string): boolean => /^(y|yes|true|1|x|ja|j|oui|si|milestone)$/i.test(s.trim());

function parsePercent(vals: string[], issues: Issues, rows: number[]): Array<number | undefined> {
  const hasSign = vals.some((v) => v.includes('%'));
  const nums = vals.map((v) => { const t = v.replace('%', '').replace(',', '.').trim(); return t === '' || !Number.isFinite(Number(t)) ? undefined : Number(t); });
  const fractions = !hasSign && nums.some((n) => n !== undefined && n > 0) && nums.every((n) => n === undefined || (n >= 0 && n <= 1)) && nums.some((n) => n !== undefined && n > 0 && n < 1);
  return nums.map((n, i) => {
    if (n === undefined) { if (vals[i]!.trim() !== '') issues.add('percent', `row ${rows[i]}: "${vals[i]}" is not a percentage (ignored)`); return undefined; }
    return Math.min(100, Math.max(0, fractions ? n * 100 : n));
  });
}

const REL = /^(.*?)(FS|SS|FF|SF)?\s*(?:([+-])\s*(\d+(?:[.,]\d+)?)\s*([hd])?)?$/i;

// ---------------------------------------------------------------- reader

export function looksLikeScheduleCsv(text: string): boolean {
  try {
    const { rows } = readCsvRows(text.slice(0, 20000));
    return findHeader(rows) >= 0;
  } catch { return false; }
}

function findHeader(rows: string[][]): number {
  for (let i = 0; i < Math.min(rows.length, 10); i++) {
    const keys = new Set(rows[i]!.map((c) => keyOf(c)).filter((k): k is string => !!k));
    if (keys.size >= 2 && (keys.has('start') || keys.has('finish')) ) return i;
  }
  return -1;
}

export function parseCsvSchedule(input: string | Uint8Array, opts: ParseCsvOptions = {}): Schedule {
  const bytes = typeof input === 'string' ? new TextEncoder().encode(input) : input;
  const text = decodeXer(input).text;
  const issues = new Issues();
  const { rows: all } = readCsvRows(text);
  const hi = findHeader(all);
  if (hi < 0) throw new Error('not a schedule table: no header row with a start or finish column was found in the first rows (columns: id, name, start, finish, ...)');
  const header = all[hi]!;
  const col: Record<string, number> = {};
  const extra: number[] = [];
  header.forEach((h, i) => {
    const k = keyOf(h);
    if (k === 'wbs' && col.wbs !== undefined) { extra.push(i); return; }
    if (k && col[k] === undefined) col[k] = i;
    else if (h.trim() !== '') extra.push(i);
  });
  const parentCol = col.wbs !== undefined && /parent/.test(norm(header[col.wbs]!));
  const missing: string[] = [];
  if (col.code === undefined && col.name === undefined) missing.push('an activity ID or name (id, activity id, name, task)');
  if (col.start === undefined) missing.push('a start (start, start date, planned start)');
  if (col.finish === undefined) missing.push('a finish (finish, end, end date, planned finish)');
  if (missing.length) throw new Error(`the table has no column for ${missing.join(' and ')}; the header row (row ${hi + 1}) has: ${header.filter((h) => h.trim()).join(', ')}`);

  // preface rows above the header: project name and data date
  const project: ScheduleProject = { id: '1', shortName: opts.name || 'Schedule' };
  let dataDate: string | undefined;
  for (const r of all.slice(0, hi)) {
    const k = norm(r[0] ?? '');
    const v = (r[1] ?? '').trim();
    if (!v) continue;
    if (k === 'project' || k === 'project name') project.shortName = v;
    else if (k === 'data date' || k === 'status date') dataDate = v;
  }

  const body: Array<{ row: number; cells: string[] }> = [];
  all.slice(hi + 1).forEach((cells, i) => { if (cells.some((c) => c.trim() !== '')) body.push({ row: hi + 2 + i, cells }); });
  const cell = (r: { cells: string[] }, c: number | undefined): string => (c === undefined ? '' : (r.cells[c] ?? '').trim());

  // ---- dates: resolve day-first or month-first per column, then file-wide
  const dateCols = (['start', 'finish', 'actualStart', 'actualFinish', 'baseStart', 'baseFinish'] as const).filter((k) => col[k] !== undefined);
  const parsed = new Map<string, Parsed[]>();
  const errors: string[] = [];
  const order = new Map<string, Order | undefined>();
  const colName = (k: string): string => header[col[k]!]!.trim();
  for (const k of dateCols) {
    const list = body.map((r) => (cell(r, col[k]) === '' ? ({ kind: 'bad' } as Parsed) : parseCell(cell(r, col[k]))));
    parsed.set(k, list);
    let dmy = -1; let mdy = -1;
    list.forEach((p, i) => { if (p.kind === 'numeric' && p.a !== p.b) { if (p.a > 12 && dmy < 0) dmy = i; if (p.b > 12 && mdy < 0) mdy = i; } });
    if (dmy >= 0 && mdy >= 0) throw new Error(`column "${colName(k)}" mixes day/month/year (row ${body[dmy]!.row}) and month/day/year (row ${body[mdy]!.row}) dates; use one format or ISO dates (2027-03-14)`);
    order.set(k, dmy >= 0 ? 'dmy' : mdy >= 0 ? 'mdy' : undefined);
  }
  const fileOrder = [...order.values()].find((o) => o !== undefined);
  for (const k of dateCols) {
    const list = parsed.get(k)!;
    if (order.get(k) === undefined) {
      const amb = list.findIndex((p) => p.kind === 'numeric' && p.a !== p.b && p.a <= 12 && p.b <= 12);
      if (amb >= 0 && fileOrder === undefined) throw new Error(`cannot tell day/month from month/day in column "${colName(k)}" (row ${body[amb]!.row}: "${cell(body[amb]!, col[k])}", and no date in the file has a day over 12). Write the dates as 2027-03-14, or put the day first and use dots (14.03.2027)`);
      order.set(k, fileOrder ?? 'dmy');
    }
  }
  const dateOf = (k: string, i: number, def: string): string | undefined => {
    const p = parsed.get(k)?.[i];
    if (!p || p.kind === 'bad') {
      const raw = cell(body[i]!, col[k]);
      if (raw !== '') errors.push(`row ${body[i]!.row}, column "${colName(k)}": cannot read "${raw}" as a date`);
      return undefined;
    }
    if (p.kind === 'ok') return `${p.date}T${p.time ?? def}`;
    const dmy = order.get(k) === 'dmy';
    const d = dmy ? p.a : p.b; const m = dmy ? p.b : p.a;
    const c = new Date(Date.UTC(p.y, m - 1, d));
    if (m < 1 || m > 12 || c.getUTCMonth() !== m - 1 || c.getUTCDate() !== d) { errors.push(`row ${body[i]!.row}, column "${colName(k)}": "${cell(body[i]!, col[k])}" is not a date (read ${dmy ? 'day/month/year' : 'month/day/year'})`); return undefined; }
    return `${String(p.y).padStart(4, '0')}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}T${p.time ?? def}`;
  };

  // ---- tasks
  const pctList = col.percent !== undefined ? parsePercent(body.map((r) => cell(r, col.percent)), issues, body.map((r) => r.row)) : [];
  const codes0 = body.map((r) => cell(r, col.code) || cell(r, col.name));
  const used = new Set<string>();
  const codeList = codes0.map((c, i) => {
    const row = body[i]!.row;
    let code = c || `R${row}`;
    if (!c) issues.add('no id', `row ${row} has no ${col.code !== undefined ? 'activity ID' : 'name'}; it is called ${code}`);
    if (used.has(code)) { issues.add('duplicate code', `activity ID ${code} appears twice (row ${row}); the later one is written ${code}#${row}`); code = `${code}#${row}`; }
    used.add(code);
    return code;
  });
  const byKey = new Map<string, number>();
  body.forEach((r, i) => { byKey.set(codes0[i]!, i); const n = cell(r, col.name); if (n && !byKey.has(n)) byKey.set(n, i); });
  const parentOf = (i: number): number | undefined => {
    if (!parentCol) return undefined;
    const v = cell(body[i]!, col.wbs);
    const p = v === '' ? undefined : byKey.get(v);
    return p === i ? undefined : p;
  };
  const hasKids = new Set<number>();
  body.forEach((_, i) => { const p = parentOf(i); if (p !== undefined) hasKids.add(p); });

  const wbs: ScheduleWbs[] = [];
  const wbsSeen = new Set<string>();
  const addWbs = (path: string[]): string => {
    const id = path.join('/');
    if (id && !wbsSeen.has(id)) { wbsSeen.add(id); wbs.push({ id, parentId: path.length > 1 ? path.slice(0, -1).join('/') : null, shortName: path[path.length - 1]!, name: path[path.length - 1]!, seq: wbs.length }); }
    return id;
  };
  const pathOf = (i: number, depth = 0): string[] => {
    if (parentCol) {
      const raw = cell(body[i]!, col.wbs);
      const p = parentOf(i);
      if (p !== undefined && depth < 50) return [...pathOf(p, depth + 1), cell(body[p]!, col.name) || codes0[p]!];
      return raw !== '' && p === undefined && depth === 0 ? [raw] : [];
    }
    return cell(body[i]!, col.wbs).split(/\s*[/>]\s*/).filter(Boolean);
  };

  const codeTypes: Record<string, string[]> = {};
  const udfLabels: string[] = [];
  const numericCols = new Set(extra.filter((c) => { const vals = body.map((r) => cell(r, c)).filter((v) => v !== ''); return vals.length > 0 && vals.every((v) => Number.isFinite(Number(v.replace(',', '.')))); }));
  const tasks: ScheduleTask[] = [];
  const prelim = body.map((r, i) => {
    const k = (n: string, def: string): string | undefined => (col[n] === undefined ? undefined : dateOf(n, i, def));
    return { start: k('start', '08:00'), finish: k('finish', '17:00'), as: k('actualStart', '08:00'), af: k('actualFinish', '17:00'), bs: k('baseStart', '08:00'), bf: k('baseFinish', '17:00'), r };
  });
  if (errors.length) {
    const more = errors.length > 5 ? ` (and ${errors.length - 5} more)` : '';
    throw new Error(`${errors.slice(0, 5).join('; ')}${more}`);
  }
  let lastActual = '';
  body.forEach((r, i) => {
    const p = prelim[i]!;
    const typeText = norm(cell(r, col.type));
    let type: TaskType = 'task';
    if (typeText) {
      if (/finish mile/.test(typeText)) type = 'finishMilestone';
      else if (/mile|^ms$/.test(typeText)) type = 'milestone';
      else if (/summary|^wbs/.test(typeText)) type = 'wbsSummary';
      else if (/loe|level of effort/.test(typeText)) type = 'loe';
      else if (/resource/.test(typeText)) type = 'resource';
      else if (!/^(task|activity|normal|detail)$/.test(typeText)) issues.add('type', `row ${r.row}: unknown type "${cell(r, col.type)}" (read as a task)`);
    }
    if (col.milestone !== undefined && truthy(cell(r, col.milestone))) type = 'milestone';
    if (hasKids.has(i)) type = 'wbsSummary';
    const mile = type === 'milestone' || type === 'finishMilestone';
    let start = p.start; let finish = p.finish;
    if (mile) { start = start ?? finish; finish = start; }
    if (start === undefined && finish !== undefined) start = finish;
    if (finish === undefined && start !== undefined) finish = start;
    if (start === undefined) issues.add('no dates', `row ${r.row} (${codeList[i]}) has no start or finish; it takes no part in the film`);
    if (finish && start && finish < start) { issues.add('finish before start', `row ${r.row} (${codeList[i]}): the finish is before the start; the dates are swapped`); const [s0, f0] = [start, finish]; start = `${f0.slice(0, 10)}T${s0.slice(11)}`; finish = `${s0.slice(0, 10)}T${f0.slice(11)}`; }
    const pct = pctList[i];
    const status: TaskStatus = p.af || (pct ?? 0) >= 100 ? 'complete' : p.as || (pct ?? 0) > 0 ? 'active' : 'notStarted';
    for (const a of [p.as, p.af]) if (a && a > lastActual) lastActual = a;
    const path = pathOf(i);
    const wbsId = path.length ? addWbs(path) : '';
    const codes: Record<string, string> = {};
    const udfs: Record<string, string | number> = {};
    for (const c of extra) {
      const v = cell(r, c);
      const label = header[c]!.trim();
      if (v === '' || !label) continue;
      if (numericCols.has(c)) { udfs[label] = Number(v.replace(',', '.')); if (!udfLabels.includes(label)) udfLabels.push(label); }
      else { codes[label] = v; const list = (codeTypes[label] ??= []); if (!list.includes(v)) list.push(v); }
    }
    const crit = cell(r, col.critical);
    tasks.push(clean<ScheduleTask>({
      id: codeList[i]!, code: codeList[i]!, name: cell(r, col.name) || codes0[i]!, wbsId, wbsPath: path, calendarId: '', type, status,
      dates: clean({
        targetStart: p.bs ?? start, targetEnd: p.bf ?? finish, earlyStart: start, earlyEnd: finish, actualStart: p.as, actualEnd: p.af,
        remainingStart: status === 'complete' ? undefined : p.as ? undefined : start, remainingEnd: status === 'complete' ? undefined : finish,
      }),
      driving: col.critical === undefined || crit === '' ? undefined : truthy(crit),
      percentComplete: pct, codes, udfs,
    }));
  });
  // ---- relations
  const relations: ScheduleRelation[] = [];
  if (col.preds !== undefined) {
    const idByCode = new Map(codeList.map((c, i) => [codes0[i]!, codeList[i]!] as const));
    body.forEach((r, i) => {
      for (const part of cell(r, col.preds).split(/[;|\s]+/).filter(Boolean)) {
        let pred = part; let type: RelationType = 'FS'; let lag = 0;
        if (!idByCode.has(part)) {
          const m = REL.exec(part);
          pred = m?.[1]?.trim() ?? part;
          type = (m?.[2]?.toUpperCase() ?? 'FS') as RelationType;
          lag = m?.[4] ? Number(m[4].replace(',', '.')) * (m[5]?.toLowerCase() === 'd' ? 8 : 1) * (m[3] === '-' ? -1 : 1) : 0;
        }
        const pid = idByCode.get(pred);
        if (!pid) { issues.add('predecessor', `row ${r.row}: predecessor "${part}" is not an activity of the table (dropped)`); continue; }
        relations.push({ taskId: codeList[i]!, predecessorId: pid, type, lagHours: lag });
      }
    });
  }
  if (tasks.length === 0) issues.add('no activities', 'the table has no rows');
  if (dataDate) {
    const pd = parseCell(dataDate);
    if (pd.kind === 'ok') project.dataDate = `${pd.date}T${pd.time ?? '08:00'}`;
    else if (pd.kind === 'numeric') { const dmy = (fileOrder ?? 'dmy') === 'dmy'; const d = dmy ? pd.a : pd.b; const m = dmy ? pd.b : pd.a; project.dataDate = `${pd.y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}T${pd.time ?? '08:00'}`; }
    else issues.add('data date', `the data date "${dataDate}" cannot be read (ignored)`);
  }
  if (!project.dataDate) {
    if (lastActual) { project.dataDate = lastActual; issues.add('data date', `the table has no data date row; the latest actual date (${lastActual.replace('T', ' ')}) is used`); }
    else issues.add('data date', 'the table has no data date and no actual dates: the file has no data date');
  }
  return {
    schema: 'xray-schedule/1', sourceHash: sha256Hex(bytes), project, projects: [project], calendars: [], wbs, tasks, relations, codeTypes, udfLabels, warnings: issues.list(),
  };
}
