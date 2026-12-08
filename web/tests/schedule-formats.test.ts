// The four schedule readers (P6 XER, Microsoft Project XML, CSV, the IFC work schedule) behind one detector, and the FZK-Haus sample
// in three formats giving the same plan.
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { detectScheduleFormat, listScheduleProjects, parseSchedule, serializeSchedule } from '../src/schedule/read';
import { fromSidecar } from '../src/schedule/model';
import { linkSchedule } from '../src/schedule/link';
import { buildPlan } from '../src/schedule/plan';
import { clearPlans, registerPlan } from '../src/anim/fourd/plans';
import { compileWithData, errorsOf } from './scriptb-helpers';
import { fzkModel } from './scriptk-helpers';
import type { FourDConfig, Schedule } from '../src/schedule/types';

const file = (p: string): string => fileURLToPath(new URL(p, import.meta.url));
const bytes = (p: string): Uint8Array => new Uint8Array(readFileSync(file(`../public/samples/${p}`)));
export const FZK = { xer: bytes('fzk-haus.xer'), mspdi: bytes('fzk-haus.mspdi.xml'), csv: bytes('fzk-haus.csv') };
const config = JSON.parse(readFileSync(file('../public/samples/fzk-haus.4d.json'), 'utf8')) as FourDConfig;
const model = fromSidecar(JSON.parse(readFileSync(file('../public/models/fzk-haus.json'), 'utf8')), { identityKey: 'fzk-sample' });

describe('detection by content', () => {
  it('names the format whatever the file is called', () => {
    expect(detectScheduleFormat(FZK.xer)).toBe('xer');
    expect(detectScheduleFormat(FZK.mspdi)).toBe('mspdi');
    expect(detectScheduleFormat(FZK.csv)).toBe('csv');
    expect(detectScheduleFormat('ISO-10303-21;\nHEADER;')).toBe('ifc');
    expect(detectScheduleFormat('{"schema":"xray-schedule/1","tasks":[]}')).toBe('json');
  });
  it('refuses a file that is none of them, with one clear message', () => {
    for (const bad of ['hello world', '<html><body>x</body></html>', '<?xml version="1.0"?><note/>', 'a,b\n1,2\n', '']) {
      expect(detectScheduleFormat(bad)).toBeNull();
      expect(() => parseSchedule(bad)).toThrow(/not a schedule file/);
    }
  });
  it('lists projects: P6 and IFC may hold several, the others one', () => {
    expect(listScheduleProjects(FZK.xer).projects.map((p) => p.shortName)).toEqual(['FZK-HAUS']);
    expect(listScheduleProjects(FZK.mspdi).projects.map((p) => p.shortName)).toEqual(['FZK-HAUS']);
    expect(listScheduleProjects(FZK.csv).projects.map((p) => p.shortName)).toEqual(['FZK-HAUS']);
  });
  it('keeps a schedule through serializeSchedule', () => {
    const s = parseSchedule(FZK.mspdi);
    const back = parseSchedule(serializeSchedule(s));
    expect(back).toEqual(s);
  });
});

function plansOf(s: Schedule, view: 'planned' | 'actual' | 'variance'): ReturnType<typeof buildPlan> {
  const links = linkSchedule(s, model, config, []);
  return buildPlan(s, links, model, { ...config.style, view }, { config });
}

describe('the FZK-Haus sample in three formats', () => {
  const xer = parseSchedule(FZK.xer);
  const mspdi = parseSchedule(FZK.mspdi);
  const csv = parseSchedule(FZK.csv);
  it('has the same activity codes, names and dates', () => {
    for (const s of [mspdi, csv]) {
      const detail = s.tasks.filter((t) => t.type !== 'wbsSummary');
      expect(detail.map((t) => t.code)).toEqual(expect.arrayContaining(xer.tasks.map((t) => t.code)));
      expect(detail.length).toBe(xer.tasks.length);
      expect(s.project.dataDate).toBe(xer.project.dataDate);
      for (const t of xer.tasks) {
        const o = s.tasks.find((x) => x.code === t.code)!;
        expect(o.name).toBe(t.name);
        expect(o.dates.earlyStart).toBe(t.dates.earlyStart);
        expect(o.dates.earlyEnd).toBe(t.dates.earlyEnd);
        expect(o.dates.targetStart).toBe(t.dates.targetStart);
        expect(o.dates.actualStart).toBe(t.dates.actualStart);
        expect(o.dates.actualEnd).toBe(t.dates.actualEnd);
        expect(o.codes.Level).toBe(t.codes.Level);
        expect(o.codes.Trade).toBe(t.codes.Trade);
        expect(o.wbsPath).toEqual(t.wbsPath);
      }
    }
    expect(mspdi.warnings).toEqual([]);
    expect(csv.warnings).toEqual([]);
    expect(mspdi.relations.length).toBe(xer.relations.length);
    expect(csv.relations.length).toBe(xer.relations.length);
  });
  it('gives the same plan in the planned, actual and variance views', () => {
    for (const view of ['planned', 'actual', 'variance'] as const) {
      const base = plansOf(xer, view);
      for (const s of [mspdi, csv]) {
        const p = plansOf(s, view);
        expect(p.elements).toEqual(base.elements);
        expect(p.tasks).toEqual(base.tasks);
        expect(p.milestones).toEqual(base.milestones);
        expect(p.window).toEqual(base.window);
        expect(p.schedule.dataDate).toBe(base.schedule.dataDate);
      }
    }
  });
  it('gives the same time map and progress curve from the XML (it carries the calendar)', () => {
    const base = plansOf(xer, 'planned');
    const p = plansOf(mspdi, 'planned');
    expect(p.timeMap).toEqual(base.timeMap);
    expect(p.progress).toEqual(base.progress);
  });
});

describe('use fourd plan "P" in a script', () => {
  it('counts the same whichever format the schedule came from', async () => {
    const text = 'use fourd plan "P"\ncaption (the count of (active at date "2027-04-20")) & "/" & (the count of (completed at date "2027-06-10")) & "/" & (the count of activities) & "/" & (the count of (late at date "2027-05-25")) for 1 seconds';
    const caption = async (s: Schedule): Promise<string> => {
      clearPlans();
      registerPlan('P', plansOf(s, 'variance'));
      const r = await compileWithData(text, fzkModel());
      expect(errorsOf(r)).toEqual([]);
      return (r.score!.cues.find((c) => c.kind === 'caption') as unknown as { title: string }).title;
    };
    const base = await caption(parseSchedule(FZK.xer));
    expect(base).not.toMatch(/^0\/0\//);
    expect(await caption(parseSchedule(FZK.mspdi))).toBe(base);
    expect(await caption(parseSchedule(FZK.csv))).toBe(base);
    clearPlans();
  });
});
