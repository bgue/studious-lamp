// The work schedule inside an IFC: read back what our own writer saves (same task codes and dates), a foreign tool's layout (nested
// tasks, several schedules, ratio completion, no schedule entity), and the refusals.
import { describe, expect, it } from 'vitest';
import { existsSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { parseSchedule, detectScheduleFormat, listScheduleProjects } from '../src/schedule/read';
import { ifcHasSchedule, parseIfcSchedule } from '../src/schedule/ifcSchedule';
import { parseXer } from '../src/schedule/xer';
import { fromSidecar } from '../src/schedule/model';
import { linkSchedule } from '../src/schedule/link';
import { buildPlan } from '../src/schedule/plan';
import { buildWorkSchedule, emitWorkSchedule } from '../src/ifcsave/workSchedule';
import { writeWorkSchedule } from '../src/ifcsave/writeWorkSchedule';
import type { FourDConfig } from '../src/schedule/types';
import { modelIfc } from './ifcsave-helpers';

const file = (p: string): string => fileURLToPath(new URL(p, import.meta.url));
const xer = parseXer(new Uint8Array(readFileSync(file('../public/samples/fzk-haus.xer'))));
const config = JSON.parse(readFileSync(file('../public/samples/fzk-haus.4d.json'), 'utf8')) as FourDConfig;
const model = fromSidecar(JSON.parse(readFileSync(file('../public/models/fzk-haus.json'), 'utf8')), { identityKey: 'fzk-sample' });
const links = linkSchedule(xer, model, config, []);
const plan = buildPlan(xer, links, model, config.style, { config });
const expressIds = new Map(model.elements.map((e, i) => [e.globalId, 5000 + i]));
const { save } = buildWorkSchedule({ schedule: xer, links, expressIds, plan });

const HEAD = (schema: string): string => `ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('ViewDefinition [x]'),'2;1');\nFILE_NAME('a.ifc','2027-01-01T00:00:00',(''),(''),'','','');\nFILE_SCHEMA(('${schema}'));\nENDSEC;\nDATA;\n`;
const wrap = (body: string, schema = 'IFC4'): string => `${HEAD(schema)}${body}\nENDSEC;\nEND-ISO-10303-21;\n`;
const enc = (s: string): Uint8Array => new TextEncoder().encode(s);

describe('round trip through our own writer', () => {
  it('writes and reads the same task codes, names, milestones and dates (pure part)', () => {
    expect(save).not.toBeNull();
    const text = wrap(emitWorkSchedule(save!, 1000).lines.join('\n'));
    expect(ifcHasSchedule(text)).toBe(true);
    expect(detectScheduleFormat(text)).toBe('ifc');
    const s = parseSchedule(text);
    const written = [...new Set(save!.tasks.map((t) => t.code))].sort();
    expect(s.tasks.map((t) => t.code).sort()).toEqual(written);
    expect(s.project.shortName).toBe('FZK-HAUS');
    expect(s.project.dataDate).toBe('2027-05-19T08:00');
    const planTask = new Map(plan.tasks.map((t) => [t.code, t]));
    for (const w of save!.tasks) {
      const t = s.tasks.find((x) => x.code === w.code)!;
      const src = xer.tasks.find((x) => x.code === w.code)!;
      expect(t.name).toBe(src.name);
      expect(t.type).toBe(src.type === 'task' ? 'task' : 'milestone');
      expect(t.dates.earlyStart).toBe(w.scheduleStart!.slice(0, 16));
      expect(t.dates.earlyEnd).toBe(w.scheduleFinish!.slice(0, 16));
      expect(Date.parse(`${t.dates.earlyStart}:00Z`)).toBe(planTask.get(w.code)!.start);
      expect(t.dates.actualStart).toBe(src.dates.actualStart);
      expect(t.dates.actualEnd).toBe(src.dates.actualEnd);
      expect(t.status).toBe(src.status === 'notStarted' ? 'notStarted' : src.dates.actualEnd ? 'complete' : 'active');
      expect(t.driving).toBe(planTask.get(w.code)!.critical);
    }
    // the sequences between written tasks come back with type and lag
    expect(s.relations.length).toBe(save!.sequences.length);
    const byId = new Map(s.tasks.map((t) => [t.id, t.code]));
    const got = s.relations.map((r) => `${byId.get(r.predecessorId)}>${byId.get(r.taskId)} ${r.type} ${r.lagHours}`).sort();
    const want = save!.sequences.map((q) => `${q.predecessor.split('|')[0]}>${q.successor.split('|')[0]} ${q.type} ${q.lagHours}`).sort();
    expect(got).toEqual(want);
  });

  it('writes into a real IFC with the writer and reads the schedule back from the saved bytes', async () => {
    const path = modelIfc('AC20-FZK-Haus.ifc');
    if (!existsSync(path)) return;
    const bytes = new Uint8Array(readFileSync(path));
    const w = await writeWorkSchedule(bytes, save!);
    const s = parseSchedule(w.bytes);
    expect(s.tasks.map((t) => t.code).sort()).toEqual([...new Set(save!.tasks.map((t) => t.code))].sort());
    expect(s.tasks.find((t) => t.code === save!.tasks[0]!.code)!.dates.earlyStart).toBe(save!.tasks[0]!.scheduleStart!.slice(0, 16));
    expect(s.sourceHash).toMatch(/^[0-9a-f]{64}$/);
  }, 60000);

  it('a plan from the read-back schedule has the same task spans as the plan it was written from', () => {
    const s = parseSchedule(wrap(emitWorkSchedule(save!, 1000).lines.join('\n')));
    const back = buildPlan(s, links, model, config.style, { config });
    const spans = (p: typeof plan): string[] => p.tasks.filter((t) => s.tasks.some((x) => x.code === t.code)).map((t) => `${t.code} ${t.start} ${t.end}`).sort();
    expect(spans(back)).toEqual(spans(plan));
  });
});

describe('other tools and edge cases', () => {
  const foreign = wrap([
    "#10=IFCWORKSCHEDULE('g1',$,'Master','Alpha',$,'WS-1','2027-03-01T08:00:00',$,$,$,$,'2027-03-01T08:00:00','2027-04-30T17:00:00',.PLANNED.);",
    "#11=IFCWORKSCHEDULE('g2',$,'Other','Beta',$,'WS-2','2027-03-01T08:00:00',$,$,$,$,$,$,.ACTUAL.);",
    "#20=IFCTASKTIME($,$,$,$,$,'2027-03-01T08:00:00','2027-03-31T17:00:00',$,$,$,$,$,$,$,'2027-03-20T08:00:00',$,'2027-03-01T08:00:00',$,$,IFCPOSITIVERATIOMEASURE(0.5));",
    "#21=IFCTASKTIME($,$,$,$,$,'2027-03-01T08:00:00','2027-03-10T17:00:00',$,$,$,$,$,IFCDURATION('P2D'),.T.,$,$,'2027-03-01T08:00:00','2027-03-09T17:00:00',$,IFCPOSITIVERATIOMEASURE(1.));",
    "#22=IFCTASKTIME($,$,$,$,$,'2027-03-11T08:00:00','2027-03-31T17:00:00',$,$,$,$,$,$,.F.,$,$,$,$,$,$);",
    "#30=IFCTASK('t1',$,'Structure',$,$,'S-100',$,$,$,.F.,$,#20,.CONSTRUCTION.);",
    "#31=IFCTASK('t2',$,'Walls \\X2\\00E4\\X0\\',$,$,'S-110',$,$,$,.F.,$,#21,.CONSTRUCTION.);",
    "#32=IFCTASK('t3',$,'Roof',$,$,$,$,$,$,.T.,$,#22,.CONSTRUCTION.);",
    "#33=IFCTASK('t4',$,'Other schedule task',$,$,'O-1',$,$,$,.F.,$,#22,.CONSTRUCTION.);",
    "#40=IFCRELASSIGNSTOCONTROL('r1',$,$,$,(#30,#32),$,#10);",
    "#41=IFCRELASSIGNSTOCONTROL('r2',$,$,$,(#33),$,#11);",
    "#42=IFCRELNESTS('r3',$,$,$,#30,(#31));",
    "#50=IFCRELSEQUENCE('r4',$,$,$,#31,#32,$,.FINISH_START.,$);",
    "#51=IFCLAGTIME($,$,$,IFCDURATION('PT16H'),.WORKTIME.);",
    "#52=IFCRELSEQUENCE('r5',$,$,$,#31,#32,#51,.START_START.,$);",
  ].join('\n'));

  it('lists the work schedules and wants a choice when there are several', () => {
    expect(listScheduleProjects(foreign).projects.map((p) => p.shortName)).toEqual(['Alpha', 'Beta']);
    expect(() => parseSchedule(foreign)).toThrow(/holds 2 work schedules.*Alpha, Beta/);
    expect(() => parseSchedule(foreign, { project: 'Gamma' })).toThrow(/is not in this file/);
  });

  it('reads tasks of one schedule: code, nesting, milestone, times, completion, float, critical, links', () => {
    const s = parseSchedule(foreign, { project: 'Alpha' });
    expect(s.project).toMatchObject({ shortName: 'Alpha', name: 'Master' });
    expect(s.tasks.map((t) => t.code)).toEqual(['S-100', 'S-110', 'Roof']);
    const [a, b, c] = s.tasks;
    expect(a).toMatchObject({ type: 'wbsSummary', status: 'active', percentComplete: 50, wbsPath: [] });
    expect(a!.dates).toMatchObject({ targetStart: '2027-03-01T08:00', actualStart: '2027-03-01T08:00' });
    expect(b).toMatchObject({ name: 'Walls ä', type: 'task', status: 'complete', percentComplete: 100, driving: true, totalFloatHours: 48, wbsPath: ['Structure'] });
    expect(b!.dates).toMatchObject({ earlyStart: '2027-03-01T08:00', earlyEnd: '2027-03-10T17:00', actualEnd: '2027-03-09T17:00' });
    expect(c).toMatchObject({ type: 'milestone', code: 'Roof', driving: false });
    expect(s.project.dataDate).toBe('2027-03-20T08:00');
    expect(s.wbs.map((w) => w.name)).toEqual(['Structure']);
    expect(s.relations).toEqual([
      { taskId: '32', predecessorId: '31', type: 'FS', lagHours: 0 },
      { taskId: '32', predecessorId: '31', type: 'SS', lagHours: 16 },
    ]);
  });

  it('reads tasks without any work schedule entity as one schedule, with a warning', () => {
    const s = parseSchedule(wrap("#20=IFCTASKTIME($,$,$,$,$,'2027-03-01T08:00:00','2027-03-02T17:00:00',$,$,$,$,$,$,$,$,$,$,$,$,$);\n#30=IFCTASK('t1',$,'Dig',$,$,'D1',$,$,$,.F.,$,#20,.CONSTRUCTION.);"));
    expect(s.project.shortName).toBe('IFC');
    expect(s.tasks.map((t) => t.code)).toEqual(['D1']);
    expect(s.warnings.join(' ')).toMatch(/no IfcWorkSchedule/);
  });

  it('merges the build and the remove task of one activity into one', () => {
    const t = (id: number, ty: string): string => `#${id}=IFCTASK('g${id}',$,'Wall',$,$,'W1',$,$,$,.F.,$,#2${id % 10},.${ty}.);`;
    const s = parseSchedule(wrap(["#10=IFCWORKSCHEDULE('g',$,'Xray 4D','P',$,$,'2027-03-01T00:00:00',$,$,$,$,$,$,.PLANNED.);",
      "#20=IFCTASKTIME($,$,$,$,$,'2027-03-01T08:00:00','2027-03-02T17:00:00',$,$,$,$,$,$,$,$,$,$,$,$,$);", "#21=IFCTASKTIME($,$,$,$,$,'2027-03-01T08:00:00','2027-03-02T17:00:00',$,$,$,$,$,$,$,$,$,$,$,$,$);",
      t(30, 'CONSTRUCTION').replace('#20', '#20'), t(31, 'DEMOLITION'), "#40=IFCRELASSIGNSTOCONTROL('r',$,$,$,(#30,#31),$,#10);"].join('\n')));
    expect(s.tasks.map((x) => x.code)).toEqual(['W1']);
    expect(s.warnings).toEqual([]);
  });

  it('refuses IFC2X3, a file without tasks, and a schedule with no assigned tasks', () => {
    expect(() => parseSchedule(wrap("#30=IFCTASK('t',$,'x',$,$,'X',$,$,$,$,$,$,$);", 'IFC2X3'))).toThrow(/IFC2X3/);
    expect(() => parseSchedule(wrap("#1=IFCWALL('g',$,'w',$,$,$,$,$);"))).toThrow(/no IfcTask/);
    expect(ifcHasSchedule(wrap("#1=IFCWALL('g',$,'w',$,$,$,$,$);"))).toBe(false);
    expect(() => parseIfcSchedule(wrap("#10=IFCWORKSCHEDULE('g',$,'N','P',$,$,$,$,$,$,$,$,$,.PLANNED.);\n#30=IFCTASK('t',$,'x',$,$,'X',$,$,$,$,$,$,$);"), enc(''))).toThrow(/no tasks assigned/);
  });
});
