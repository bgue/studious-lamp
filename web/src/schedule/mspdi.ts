// Microsoft Project XML (MSPDI, the "XML format" of Save As in MS Project, also written by Project Online, Primavera and others)
// -> Schedule (the contract in ./types.ts). Pure: no DOM (see ./xml.ts), no fs. Data problems go to `warnings`; only a file that is
// not an MSPDI project, or has no tasks element, throws. Usage and field list: docs/manual/28-4d-exchange.md.
//
// ACTIVITY CODE RULE (the key every link, film and report uses; `ScheduleTask.code`):
//   1. a task custom field whose alias (or name) reads "Activity ID", "Activity Code", "Task ID", "Task Code" or "Act ID" (any
//      case, space / dash / underscore alike), when at least one task has a value; a task without a value falls back to rule 2;
//   2. else the task's <WBS> code when the WBS codes of all detail tasks are non-empty and unique;
//   3. else the <OutlineNumber> under the same condition;
//   4. else the <UID>.
//   A code that still repeats is written `CODE#UID` for the later task, with a warning.
// The task's own UID is always `ScheduleTask.id`.
//
// Mapping: Start/Finish -> early dates (and the target dates unless the task has baseline 0, which then gives the target dates),
// EarlyStart/EarlyFinish/LateStart/LateFinish when present, ActualStart/ActualFinish, PhysicalPercentComplete else PercentComplete,
// Critical -> driving, TotalSlack (tenths of a minute) -> total float hours, Milestone flag (or zero duration) -> milestone, Summary
// -> wbsSummary (a WBS node as well; it never drives geometry), PredecessorLink -> relations, StatusDate -> data date, Calendars ->
// calendars (week days and exceptions, base calendars resolved). Other custom fields (text, outline codes) become activity codes
// by alias, number fields become user fields. Inactive tasks and the project summary task (UID 0) are left out.

import { sha256Hex } from './sha256';
import { Issues, clean, isoDurationToHours, isoLocal } from './readCommon';
import { child, childrenOf, parseXml, textOf } from './xml';
import type { XmlNode } from './xml';
import type { RelationType, Schedule, ScheduleCalendar, ScheduleProject, ScheduleRelation, ScheduleTask, ScheduleWbs, TaskStatus } from './types';

/** True when the (decoded) text looks like an MSPDI file: an XML document whose root is <Project> in the Microsoft Project namespace. */
export function looksLikeMspdi(text: string): boolean {
  const head = text.slice(0, 4096);
  return /<Project[\s>]/.test(head) && /schemas\.microsoft\.com\/project/.test(head);
}

const ACTIVITY_ID = /^activity[\s_-]*(id|code)$|^task[\s_-]*(id|code)$|^act[\s_-]*id$/i;
const REL_TYPES: Record<string, RelationType> = { '0': 'FF', '1': 'FS', '2': 'SF', '3': 'SS' };

type Ranges = Array<[number, number]>;
const hhmm = (s: string): number | undefined => { const m = /^(\d{1,2}):(\d{2})/.exec(s); return m ? Number(m[1]) + Number(m[2]) / 60 : undefined; };

function workingTimes(n: XmlNode): Ranges {
  const out: Ranges = [];
  for (const w of childrenOf(child(n, 'WorkingTimes') ?? { name: '', attrs: {}, children: [], text: '' }, 'WorkingTime')) {
    const a = hhmm(textOf(w, 'FromTime'));
    let b = hhmm(textOf(w, 'ToTime'));
    if (a === undefined || b === undefined) continue;
    if (b === 0) b = 24;
    if (b > a) out.push([a, b]);
  }
  return out;
}

function readCalendars(root: XmlNode, issues: Issues): ScheduleCalendar[] {
  const nodes = childrenOf(child(root, 'Calendars') ?? { name: '', attrs: {}, children: [], text: '' }, 'Calendar');
  const byUid = new Map(nodes.map((c) => [textOf(c, 'UID'), c]));
  const resolve = (c: XmlNode, seen: Set<string>): { week: Array<Ranges | undefined>; exceptions: Record<string, Ranges> } => {
    const week: Array<Ranges | undefined> = [undefined, undefined, undefined, undefined, undefined, undefined, undefined];
    const exceptions: Record<string, Ranges> = {};
    const baseUid = textOf(c, 'BaseCalendarUID');
    const base = baseUid && baseUid !== textOf(c, 'UID') && !seen.has(baseUid) ? byUid.get(baseUid) : undefined;
    if (base) {
      const b = resolve(base, new Set([...seen, textOf(c, 'UID')]));
      for (let d = 0; d < 7; d++) week[d] = b.week[d];
      Object.assign(exceptions, b.exceptions);
    }
    const days = [...childrenOf(child(c, 'WeekDays') ?? c, 'WeekDay'), ...childrenOf(child(c, 'Exceptions') ?? c, 'Exception')];
    for (const wd of days) {
      const type = Number(textOf(wd, 'DayType') || '0');
      const working = textOf(wd, 'DayWorking') !== '0' && textOf(wd, 'DayWorking').toLowerCase() !== 'false';
      const ranges = working ? workingTimes(wd) : [];
      const tp = child(wd, 'TimePeriod');
      if (type >= 1 && type <= 7 && !tp) {
        // a working day without listed times keeps the base's hours, or the 8 to 17 default
        week[type - 1] = working ? (ranges.length ? ranges : week[type - 1]?.length ? week[type - 1] : [[8, 12], [13, 17]]) : [];
      } else if (tp) {
        const a = isoLocal(textOf(tp, 'FromDate'));
        const b = isoLocal(textOf(tp, 'ToDate'));
        if (!a || !b) { issues.add('calendar exception', `calendar ${textOf(c, 'Name')}: an exception has no readable dates`); continue; }
        const t0 = Date.parse(`${a.slice(0, 10)}T00:00:00Z`);
        const t1 = Date.parse(`${b.slice(0, 10)}T00:00:00Z`);
        for (let t = t0, k = 0; t <= t1 && k < 3700; t += 86400000, k++) exceptions[new Date(t).toISOString().slice(0, 10)] = ranges.length || !working ? ranges : [[8, 12], [13, 17]];
      }
    }
    return { week, exceptions };
  };
  return nodes.map((c) => {
    const r = resolve(c, new Set());
    const week = r.week.map((w) => w ?? []);
    const hours = Math.max(0, ...week.map((w) => w.reduce((s, [a, b]) => s + (b - a), 0)));
    const cal: ScheduleCalendar = { id: textOf(c, 'UID'), name: textOf(c, 'Name') || textOf(c, 'UID'), week, exceptions: r.exceptions };
    if (hours > 0) cal.hoursPerDay = hours;
    return cal;
  });
}

interface FieldDef { alias: string; name: string; kind: 'text' | 'number' | 'other'; values: Map<string, string> }

function readFieldDefs(root: XmlNode): Map<string, FieldDef> {
  const defs = new Map<string, FieldDef>();
  for (const e of childrenOf(child(root, 'ExtendedAttributes') ?? root, 'ExtendedAttribute')) {
    const id = textOf(e, 'FieldID');
    const name = textOf(e, 'FieldName');
    if (!id) continue;
    const kind = /^(text|outline code|enterprise outline code)\d*/i.test(name) ? 'text' : /^(number|cost)\d*/i.test(name) ? 'number' : 'other';
    defs.set(id, { alias: textOf(e, 'Alias'), name, kind, values: new Map() });
  }
  for (const o of childrenOf(child(root, 'OutlineCodes') ?? root, 'OutlineCode')) {
    const id = textOf(o, 'FieldID');
    if (!id) continue;
    const d = defs.get(id) ?? { alias: '', name: textOf(o, 'FieldName'), kind: 'text' as const, values: new Map<string, string>() };
    if (!d.alias) d.alias = textOf(o, 'Alias');
    d.kind = 'text';
    for (const v of childrenOf(child(o, 'Values') ?? o, 'Value')) {
      const vid = textOf(v, 'ValueID');
      const desc = textOf(v, 'Description') || textOf(v, 'Value');
      if (vid && desc) d.values.set(vid, desc);
    }
    defs.set(id, d);
  }
  return defs;
}

const flag = (n: XmlNode, name: string): boolean => { const t = textOf(n, name).toLowerCase(); return t === '1' || t === 'true'; };

export function parseMspdi(input: string | Uint8Array): Schedule {
  const bytes = typeof input === 'string' ? new TextEncoder().encode(input) : input;
  const text = typeof input === 'string' ? input : decodeXmlBytes(input);
  const issues = new Issues();
  let root: XmlNode;
  try { root = parseXml(text); } catch (e) { throw new Error(e instanceof Error ? e.message : String(e)); }
  if (root.name !== 'Project') throw new Error('not a Microsoft Project XML file: the root element is not <Project>');
  const tasksNode = child(root, 'Tasks');
  if (!tasksNode) throw new Error('not a usable Microsoft Project XML file: it has no <Tasks> element');

  const calendars = readCalendars(root, issues);
  const defs = readFieldDefs(root);
  const aliasOf = (id: string): string => { const d = defs.get(id); return d ? d.alias || d.name : ''; };
  const codeFieldId = [...defs].find(([, d]) => ACTIVITY_ID.test(d.alias.trim()) || ACTIVITY_ID.test(d.name.trim()))?.[0];

  const project: ScheduleProject = { id: '1', shortName: textOf(root, 'Name') || textOf(root, 'Title') || 'Project' };
  const title = textOf(root, 'Title');
  if (title && title !== project.shortName) project.name = title;
  const dataDate = isoLocal(textOf(root, 'StatusDate'));
  if (dataDate) project.dataDate = dataDate;
  else issues.add('status date', 'the project has no StatusDate: the file has no data date');
  const calUid = textOf(root, 'CalendarUID');
  if (calUid) project.calendarId = calUid;

  // ---- raw tasks
  const raw = childrenOf(tasksNode, 'Task').filter((t) => {
    const uid = textOf(t, 'UID');
    if (uid === '' ) { issues.add('task uid', 'a task has no UID and is ignored'); return false; }
    if (uid === '0' || flag(t, 'IsNull')) return false;
    if (t.children.some((c) => c.name === 'Active') && !flag(t, 'Active')) { issues.add('inactive task', `task ${textOf(t, 'Name') || uid} is inactive and is ignored`); return false; }
    return true;
  });

  // ---- the activity code rule
  const customCode = (t: XmlNode): string => {
    if (!codeFieldId) return '';
    for (const e of childrenOf(t, 'ExtendedAttribute')) if (textOf(e, 'FieldID') === codeFieldId) return textOf(e, 'Value').trim();
    return '';
  };
  const detail = raw.filter((t) => !flag(t, 'Summary'));
  const unique = (vals: string[]): boolean => vals.every((v) => v !== '') && new Set(vals).size === vals.length;
  const useCustom = codeFieldId !== undefined && detail.some((t) => customCode(t) !== '');
  const useWbs = !useCustom && unique(detail.map((t) => textOf(t, 'WBS')));
  const useOutline = !useCustom && !useWbs && unique(detail.map((t) => textOf(t, 'OutlineNumber')));
  const codeOf = (t: XmlNode): string => {
    const uid = textOf(t, 'UID');
    if (useCustom) return customCode(t) || textOf(t, 'WBS') || uid;
    if (useWbs) return textOf(t, 'WBS') || uid;
    if (useOutline) return textOf(t, 'OutlineNumber') || uid;
    return uid;
  };

  // ---- tasks and WBS (summary tasks are WBS nodes as well as wbsSummary tasks)
  const tasks: ScheduleTask[] = [];
  const wbs: ScheduleWbs[] = [];
  const codeTypes: Record<string, string[]> = {};
  const udfLabels: string[] = [];
  const usedCodes = new Set<string>();
  const stack: Array<{ level: number; uid: string; name: string }> = [];
  const idOfUid = new Map<string, string>();
  let seq = 0;
  for (const t of raw) {
    const uid = textOf(t, 'UID');
    const name = textOf(t, 'Name');
    const level = Number(textOf(t, 'OutlineLevel') || '1');
    while (stack.length && stack[stack.length - 1]!.level >= level) stack.pop();
    const parent = stack[stack.length - 1];
    const summary = flag(t, 'Summary');
    let code = codeOf(t);
    if (usedCodes.has(code)) { issues.add('duplicate code', `activity code ${code} appears twice; the later task (UID ${uid}) is written ${code}#${uid}`); code = `${code}#${uid}`; }
    usedCodes.add(code);
    idOfUid.set(uid, uid);
    if (summary) {
      wbs.push({ id: uid, parentId: parent?.uid ?? null, shortName: name || uid, name: name || uid, seq: seq++ });
      stack.push({ level, uid, name: name || uid });
    }

    const d = (field: string, time = '08:00'): string | undefined => {
      const s = textOf(t, field);
      if (!s) return undefined;
      const v = isoLocal(s, time);
      if (!v) issues.add('unreadable date', `unreadable date "${s}" in ${field} of task ${code}`);
      return v;
    };
    const start = d('Start');
    const finish = d('Finish', '17:00');
    let baseStart: string | undefined; let baseFinish: string | undefined;
    for (const b of childrenOf(t, 'Baseline')) if ((textOf(b, 'Number') || '0') === '0') { baseStart = isoLocal(textOf(b, 'Start'), '08:00'); baseFinish = isoLocal(textOf(b, 'Finish'), '17:00'); }
    const actualStart = d('ActualStart');
    const actualEnd = d('ActualFinish', '17:00');
    const pctRaw = Number(textOf(t, 'PhysicalPercentComplete') || 0) > 0 ? textOf(t, 'PhysicalPercentComplete') : textOf(t, 'PercentComplete');
    const pct = pctRaw === '' || !Number.isFinite(Number(pctRaw)) ? undefined : Math.min(100, Math.max(0, Number(pctRaw)));
    const durHours = isoDurationToHours(textOf(t, 'Duration'));
    const milestone = !summary && (flag(t, 'Milestone') || (durHours === 0 && start !== undefined));
    const status: TaskStatus = actualEnd || (pct ?? 0) >= 100 ? 'complete' : actualStart ? 'active' : 'notStarted';
    const slack = Number(textOf(t, 'TotalSlack'));
    const dates: ScheduleTask['dates'] = clean({
      targetStart: baseStart ?? start, targetEnd: baseFinish ?? finish,
      earlyStart: d('EarlyStart') ?? start, earlyEnd: d('EarlyFinish', '17:00') ?? finish,
      lateStart: d('LateStart'), lateEnd: d('LateFinish', '17:00'),
      actualStart, actualEnd,
      remainingStart: status === 'complete' ? undefined : d('Resume') ?? (actualStart ? undefined : start),
      remainingEnd: status === 'complete' ? undefined : finish,
    });
    const codes: Record<string, string> = {};
    const udfs: Record<string, string | number> = {};
    for (const e of childrenOf(t, 'ExtendedAttribute')) {
      const id = textOf(e, 'FieldID');
      if (id === codeFieldId) continue;
      const def = defs.get(id);
      let value = textOf(e, 'Value');
      const label = aliasOf(id);
      if (!def || !label || value === '') continue;
      if (def.kind === 'text') {
        value = def.values.get(value) ?? value;
        if (!Object.hasOwn(codes, label)) codes[label] = value;
        const list = (codeTypes[label] ??= []);
        if (!list.includes(value)) list.push(value);
      } else if (def.kind === 'number' && Number.isFinite(Number(value))) {
        udfs[label] = Number(value);
        if (!udfLabels.includes(label)) udfLabels.push(label);
      }
    }
    tasks.push(clean<ScheduleTask>({
      id: uid, code, name, wbsId: parent?.uid ?? '', wbsPath: stack.filter((s) => !(summary && s.uid === uid)).map((s) => s.name),
      calendarId: textOf(t, 'CalendarUID') || project.calendarId || '',
      type: summary ? 'wbsSummary' : milestone ? 'milestone' : 'task', status, dates,
      totalFloatHours: Number.isFinite(slack) && textOf(t, 'TotalSlack') !== '' ? slack / 600 : undefined,
      driving: textOf(t, 'Critical') === '' ? undefined : flag(t, 'Critical'),
      percentComplete: pct, codes, udfs,
    }));
  }
  if (tasks.length === 0) issues.add('no activities', 'the project has no tasks');

  // ---- relations
  const relations: ScheduleRelation[] = [];
  for (const t of raw) {
    const uid = textOf(t, 'UID');
    for (const l of childrenOf(t, 'PredecessorLink')) {
      const p = textOf(l, 'PredecessorUID');
      if (!idOfUid.has(p)) { issues.add('relation outside project', `a predecessor link of task ${uid} names a task that is not in the file; it is dropped`); continue; }
      const ty = REL_TYPES[textOf(l, 'Type') || '1'];
      if (!ty) issues.add('relation type', `unknown link type "${textOf(l, 'Type')}" (treated as FS)`);
      const lag = Number(textOf(l, 'LinkLag') || 0);
      relations.push({ taskId: uid, predecessorId: p, type: ty ?? 'FS', lagHours: Number.isFinite(lag) ? lag / 600 : 0 });
    }
  }

  return {
    schema: 'xray-schedule/1', sourceHash: sha256Hex(bytes), project, projects: [project], calendars, wbs, tasks, relations, codeTypes, udfLabels,
    warnings: issues.list(),
  };
}

function decodeXmlBytes(bytes: Uint8Array): string {
  let b = bytes;
  if (b[0] === 0xef && b[1] === 0xbb && b[2] === 0xbf) b = b.subarray(3);
  if (b[0] === 0xff && b[1] === 0xfe) return new TextDecoder('utf-16le').decode(b.subarray(2));
  if (b[0] === 0xfe && b[1] === 0xff) return new TextDecoder('utf-16be').decode(b.subarray(2));
  const head = new TextDecoder('latin1').decode(b.subarray(0, 200));
  const enc = /encoding\s*=\s*["']([A-Za-z0-9_-]+)["']/.exec(head)?.[1]?.toLowerCase();
  if (enc === 'windows-1252' || enc === 'iso-8859-1' || enc === 'latin1') return new TextDecoder('latin1').decode(b);
  return new TextDecoder('utf-8').decode(b);
}
