// The work schedule inside an IFC file -> Schedule (the contract in ./types.ts), so a model saved with 4D by this tool (src/ifcsave/
// workSchedule.ts) or by another tool opens with no separate schedule file. Pure text over the STEP file (the same approach as
// src/ifcsave/nativeTasks.ts), so it runs in the viewer and in node (the CLI, vitest). IFC4 and IFC4X3; IFC2X3 keeps the times in
// IfcScheduleTimeControl and is refused with a clear message.
//
//   IfcWorkSchedule / IfcWorkPlan   a project: Description (our short name) else Name; CreationDate is the data date unless tasks carry StatusTime
//   IfcRelAssignsToControl          which tasks belong to which work schedule (tasks outside every schedule are ignored when a schedule exists)
//   IfcRelNests                     task hierarchy: a task with nested tasks is a summary (never drives geometry), its ancestors are the WBS path
//   IfcTask                         ACTIVITY CODE = Identification, else Name, else the express id; IsMilestone; PredefinedType DEMOLITION stays a task
//   IfcTaskTime                     ScheduleStart/Finish -> target and early dates (EarlyStart/Finish win for early), LateStart/Finish,
//                                   ActualStart/Finish, Completion (ratio) -> percent, IsCritical -> driving, TotalFloat, StatusTime -> data date
//   IfcRelSequence (+ IfcLagTime)   predecessor relations with type and lag
// Two tasks with the same code (a build and a remove task of one activity, as the writer makes them) are one activity.

import { parseStatement } from '../ifcsave/stepText';
import type { StepValue } from '../ifcsave/stepText';
import { sha256Hex } from './sha256';
import { Issues, clean, isoDurationToHours, isoLocal } from './readCommon';
import type { RelationType, Schedule, ScheduleProject, ScheduleRelation, ScheduleTask, ScheduleWbs, TaskStatus } from './types';

export interface ParseIfcScheduleOptions {
  /** Short name of the work schedule to read when the file holds several. */
  project?: string;
}

const sv = (v: StepValue | undefined): string => (v && v.t === 'str' ? v.v : '');
const refs = (v: StepValue | undefined): number[] => (v && v.t === 'list' ? v.v.filter((x): x is { t: 'ref'; id: number } => x.t === 'ref').map((x) => x.id) : []);
const ref1 = (v: StepValue | undefined): number => (v && v.t === 'ref' ? v.id : -1);
const en = (v: StepValue | undefined): string => (v && v.t === 'enum' ? v.v.toUpperCase() : '');
/** A measure: a bare number or a typed one (IFCDURATION('PT8H') -> text, IFCPOSITIVERATIOMEASURE(0.5) -> number text). */
const inner = (v: StepValue | undefined): StepValue | undefined => (v && v.t === 'typed' ? v.args[0] : v);

function statementEnd(text: string, from: number): number {
  let i = from;
  const n = text.length;
  while (i < n) {
    const c = text.charCodeAt(i);
    if (c === 0x27) { i++; while (i < n && text.charCodeAt(i) !== 0x27) i++; i++; }
    else if (c === 0x3b) return i + 1;
    else i++;
  }
  return n;
}

/** A cheap test (no parsing): does this IFC text hold a work schedule or tasks? */
export function ifcHasSchedule(text: string): boolean {
  return /#\d+\s*=\s*IFC(WORKSCHEDULE|WORKPLAN|TASK)\s*\(/i.test(text);
}

const SEQ: Record<string, RelationType> = { START_START: 'SS', START_FINISH: 'SF', FINISH_START: 'FS', FINISH_FINISH: 'FF' };

interface RawTask { id: number; code: string; name: string; milestone: boolean; time?: ParsedTime }
interface ParsedTime {
  start?: string; finish?: string; earlyStart?: string; earlyFinish?: string; lateStart?: string; lateFinish?: string;
  actualStart?: string; actualFinish?: string; completion?: number; critical?: boolean; floatHours?: number; status?: string;
}
interface RawWs { id: number; name: string; description: string; identification: string; created?: string }

function readAll(text: string): {
  schema: string; ws: RawWs[]; tasks: Map<number, RawTask>; control: Array<{ ws: number; tasks: number[] }>; nests: Array<{ parent: number; kids: number[] }>;
  seq: Array<{ pred: number; succ: number; type: RelationType; lag: number }>;
} {
  const schema = /FILE_SCHEMA\s*\(\s*\(\s*'([^']*)'/i.exec(text.slice(0, 5000))?.[1] ?? '';
  const re = /#(\d+)\s*=\s*(IFCWORKSCHEDULE|IFCWORKPLAN|IFCTASK|IFCTASKTIME|IFCLAGTIME|IFCRELASSIGNSTOCONTROL|IFCRELNESTS|IFCRELSEQUENCE)\s*\(/gi;
  const ws: RawWs[] = [];
  const taskStm = new Map<number, StepValue[]>();
  const times = new Map<number, ParsedTime>();
  const lags = new Map<number, number>();
  const control: Array<{ ws: number; tasks: number[] }> = [];
  const nests: Array<{ parent: number; kids: number[] }> = [];
  const seqRaw: Array<{ pred: number; succ: number; lag: number; type: string }> = [];
  const rawCtl: Array<{ ctl: number; objs: number[] }> = [];
  const wsIds = new Set<number>();
  const date = (v: StepValue | undefined): string | undefined => { const s = sv(inner(v)); return s ? isoLocal(s) : undefined; };
  for (let m = re.exec(text); m; m = re.exec(text)) {
    const end = statementEnd(text, m.index);
    re.lastIndex = end;
    const st = parseStatement(text.slice(m.index, end));
    if (!st) continue;
    const a = st.args;
    const id = Number(m[1]);
    switch (st.type) {
      case 'IFCWORKSCHEDULE': case 'IFCWORKPLAN':
        wsIds.add(id);
        ws.push({ id, name: sv(a[2]), description: sv(a[3]), identification: sv(a[5]), ...(date(a[6]) ? { created: date(a[6])! } : {}) });
        break;
      case 'IFCTASK': taskStm.set(id, a); break;
      case 'IFCTASKTIME': {
        const dur = inner(a[12]);
        const comp = inner(a[19]);
        const compN = comp && comp.t === 'num' ? Number(comp.v) : undefined;
        const floatH = dur && dur.t === 'str' ? isoDurationToHours(dur.v) : undefined;
        times.set(id, clean<ParsedTime>({
          start: date(a[5]), finish: date(a[6]), earlyStart: date(a[7]), earlyFinish: date(a[8]), lateStart: date(a[9]), lateFinish: date(a[10]),
          actualStart: date(a[16]), actualFinish: date(a[17]), status: sv(inner(a[14])) || undefined,
          completion: compN !== undefined && Number.isFinite(compN) ? compN : undefined,
          critical: a[13]?.t === 'enum' ? a[13].v === 'T' : undefined, floatHours: floatH,
        }));
        break;
      }
      case 'IFCLAGTIME': { const v = inner(a[3]); if (v && v.t === 'str') { const h = isoDurationToHours(v.v); if (h !== undefined) lags.set(id, h); } break; }
      case 'IFCRELASSIGNSTOCONTROL': rawCtl.push({ ctl: ref1(a[6]), objs: refs(a[4]) }); break;
      case 'IFCRELNESTS': nests.push({ parent: ref1(a[4]), kids: refs(a[5]) }); break;
      case 'IFCRELSEQUENCE': seqRaw.push({ pred: ref1(a[4]), succ: ref1(a[5]), lag: ref1(a[6]), type: en(a[7]) }); break;
      default: break;
    }
  }
  const tasks = new Map<number, RawTask>();
  for (const [id, a] of taskStm) {
    const t = a[11] && a[11].t === 'ref' ? times.get(a[11].id) : undefined;
    tasks.set(id, { id, name: sv(a[2]), code: sv(a[5]) || sv(a[2]) || `#${id}`, milestone: a[9]?.t === 'enum' && a[9].v === 'T', ...(t ? { time: t } : {}) });
  }
  for (const r of rawCtl) if (wsIds.has(r.ctl)) control.push({ ws: r.ctl, tasks: r.objs.filter((o) => tasks.has(o)) });
  const seq = seqRaw.filter((s) => tasks.has(s.pred) && tasks.has(s.succ)).map((s) => ({
    pred: s.pred, succ: s.succ, type: SEQ[s.type] ?? 'FS', lag: lags.get(s.lag) ?? 0,
  }));
  return { schema, ws, tasks, control, nests, seq };
}

const projectName = (w: RawWs): string => w.description || w.name || `WS#${w.id}`;

/** The work schedules of an IFC file as projects (an empty list: it has none). */
export function listIfcProjects(text: string): ScheduleProject[] {
  const { ws } = readAll(text);
  return ws.map((w) => clean<ScheduleProject>({ id: `#${w.id}`, shortName: projectName(w), name: w.name && w.name !== projectName(w) ? w.name : undefined, dataDate: w.created }));
}

/**
 * @param text the IFC file as latin1 text
 * @param bytes the file's bytes, for the content hash
 */
export function parseIfcSchedule(text: string, bytes: Uint8Array, opts: ParseIfcScheduleOptions = {}): Schedule {
  const issues = new Issues();
  const all = readAll(text);
  if (/^IFC2X3/i.test(all.schema)) throw new Error('this IFC is IFC2X3: its work schedule (IfcScheduleTimeControl) is not read; save it as IFC4 to carry a schedule');
  if (all.tasks.size === 0) throw new Error('this IFC file holds no IfcTask: it has no work schedule to read');

  // ---- which work schedule
  const projects: ScheduleProject[] = all.ws.map((w) => clean<ScheduleProject>({ id: `#${w.id}`, shortName: projectName(w), name: w.name && w.name !== projectName(w) ? w.name : undefined, dataDate: w.created }));
  let project: ScheduleProject;
  let members: Set<number>;
  if (all.ws.length === 0) {
    project = { id: 'ifc', shortName: opts.project || 'IFC' };
    projects.push(project);
    members = new Set(all.tasks.keys());
    issues.add('no work schedule', 'the file has IfcTask entities but no IfcWorkSchedule; all tasks are read as one schedule');
  } else {
    let pick = all.ws[0]!;
    if (opts.project !== undefined && all.ws.length > 1) {
      const want = opts.project.toLowerCase();
      const hit = all.ws.find((w) => projectName(w) === opts.project) ?? all.ws.find((w) => projectName(w).toLowerCase() === want);
      if (!hit) throw new Error(`work schedule "${opts.project}" is not in this file. Work schedules: ${projects.map((p) => p.shortName).join(', ')}`);
      pick = hit;
    } else if (all.ws.length > 1) {
      throw new Error(`this file holds ${all.ws.length} work schedules; choose one with --project. Work schedules: ${projects.map((p) => p.shortName).join(', ')}`);
    }
    project = projects[all.ws.indexOf(pick)]!;
    members = new Set(all.control.filter((c) => c.ws === pick.id).flatMap((c) => c.tasks));
    if (members.size === 0) throw new Error(`the work schedule "${project.shortName}" has no tasks assigned (IfcRelAssignsToControl)`);
  }
  // nested tasks belong to the schedule of their parent
  const parentOf = new Map<number, number>();
  for (const n of all.nests) for (const k of n.kids) if (all.tasks.has(k) && all.tasks.has(n.parent)) parentOf.set(k, n.parent);
  for (let grow = true; grow; ) { grow = false; for (const [k, p] of parentOf) if (members.has(p) && !members.has(k)) { members.add(k); grow = true; } }

  // ---- tasks in express id order, one per code
  const ids = [...members].filter((i) => all.tasks.has(i)).sort((a, b) => a - b);
  const keep = new Map<string, number>();
  const alias = new Map<number, number>();
  for (const i of ids) {
    const t = all.tasks.get(i)!;
    const first = keep.get(t.code);
    if (first === undefined) keep.set(t.code, i);
    else {
      alias.set(i, first);
      const a = all.tasks.get(first)!.time; const b = t.time;
      if (a?.start !== b?.start || a?.finish !== b?.finish) issues.add('duplicate code', `task code ${t.code} appears twice with different dates; the first one is kept`);
    }
  }
  const kept = ids.filter((i) => !alias.has(i));
  const hasKids = new Set<number>();
  for (const [k, p] of parentOf) if (members.has(k) && !alias.has(k)) hasKids.add(p);
  const nameOf = (i: number): string => all.tasks.get(i)!.name || all.tasks.get(i)!.code;
  const pathOf = (i: number): string[] => {
    const out: string[] = [];
    for (let p = parentOf.get(i), g = 0; p !== undefined && g < 50; p = parentOf.get(p), g++) out.unshift(nameOf(p));
    return out;
  };
  const wbs: ScheduleWbs[] = [];
  const tasks: ScheduleTask[] = [];
  let latestStatus = '';
  let noTime = 0;
  for (const i of kept) {
    const t = all.tasks.get(i)!;
    const tm = t.time;
    if (!tm || (!tm.start && !tm.earlyStart && !tm.finish && !tm.earlyFinish && !tm.actualStart)) noTime++;
    const summary = hasKids.has(i);
    if (summary) wbs.push({ id: String(i), parentId: parentOf.has(i) && hasKids.has(parentOf.get(i)!) ? String(parentOf.get(i)) : null, shortName: nameOf(i), name: nameOf(i), seq: wbs.length });
    if (tm?.status && tm.status > latestStatus) latestStatus = tm.status;
    const comp = tm?.completion;
    const pct = comp === undefined ? undefined : Math.min(100, Math.max(0, comp <= 1 ? comp * 100 : comp));
    const status: TaskStatus = tm?.actualFinish || (pct ?? 0) >= 100 ? 'complete' : tm?.actualStart || (pct ?? 0) > 0 ? 'active' : 'notStarted';
    const par = parentOf.get(i);
    tasks.push(clean<ScheduleTask>({
      id: String(i), code: t.code, name: t.name || t.code, wbsId: par !== undefined ? String(par) : '', wbsPath: pathOf(i), calendarId: '',
      type: summary ? 'wbsSummary' : t.milestone ? 'milestone' : 'task', status,
      dates: clean({
        targetStart: tm?.start ?? tm?.earlyStart, targetEnd: tm?.finish ?? tm?.earlyFinish,
        earlyStart: tm?.earlyStart ?? tm?.start, earlyEnd: tm?.earlyFinish ?? tm?.finish,
        lateStart: tm?.lateStart, lateEnd: tm?.lateFinish, actualStart: tm?.actualStart, actualEnd: tm?.actualFinish,
      }),
      totalFloatHours: tm?.floatHours, driving: tm?.critical, percentComplete: pct, codes: {}, udfs: {},
    }));
  }
  if (noTime) issues.add('no times', `${noTime} task${noTime > 1 ? 's have' : ' has'} no IfcTaskTime dates and take${noTime > 1 ? '' : 's'} no part in the film`);
  if (latestStatus) { const dd = isoLocal(latestStatus); if (dd) project = { ...project, dataDate: dd }; }
  if (!project.dataDate) issues.add('data date', 'the work schedule has no creation date or status time: the file has no data date');

  const relations: ScheduleRelation[] = [];
  const idSet = new Set(kept.map(String));
  for (const s of all.seq) {
    const a = String(alias.get(s.pred) ?? s.pred); const b = String(alias.get(s.succ) ?? s.succ);
    if (a !== b && idSet.has(a) && idSet.has(b)) relations.push({ taskId: b, predecessorId: a, type: s.type, lagHours: s.lag });
  }
  const seen = new Set<string>();
  const rels = relations.filter((r) => { const k = `${r.taskId}|${r.predecessorId}|${r.type}|${r.lagHours}`; if (seen.has(k)) return false; seen.add(k); return true; });
  const projectsOut = projects.map((p) => (p.id === project.id ? project : p));
  return {
    schema: 'xray-schedule/1', sourceHash: sha256Hex(bytes), project, projects: projectsOut, calendars: [], wbs, tasks, relations: rels, codeTypes: {}, udfLabels: [],
    warnings: issues.list(),
  };
}
