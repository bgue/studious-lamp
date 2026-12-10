// Field progress in the exported pages: the activities near each pin (from a 4D plan and the element positions), the block and the script in
// both page forms (and nothing without the option), the file the page writes (held to src/schedule/progress.ts, with no position in it), the
// export parameter through the job file and the command line.
import { describe, expect, it } from 'vitest';
import { buildOverhead, plainIssueSet } from '../src/issues/overheadModel';
import type { OverheadSource } from '../src/issues/overheadModel';
import { buildOverheadHtml } from '../src/issues/overheadSvg';
import { PROGRESS_FILE_JS, PROGRESS_SCRIPT, NEAR_PER_PIN, pageProgressFrom, progressPageId } from '../src/issues/overheadProgress';
import { issuesOverhead } from '../src/issues/overheadOpImpl';
import { parseJobs } from '../src/issues/issueSubset';
import { parseCli } from '../src/ops/cliArgs';
import { georefFromSite } from '../src/map/geo';
import { parseProgress, applyProgress } from '../src/schedule/progress';
import type { FourDPlan, FourDLinks } from '../src/schedule/types';
import type { FieldTopic } from '../src/issues/fieldTypes';
import type { ElementRecord, SceneModel } from '../src/types';
import { topic } from './field-helpers-a';
import { buildSchedule } from './fourd-fixtures';

// elements at plan (10,20), (40,20), (70,20); the viewer frame is Y up with IFC north on -Z
const box = (x: number, y: number): [number, number, number, number, number, number] => [x - 1, 0, -(y + 1), x + 1, 1, -(y - 1)];
const el = (id: number, x: number, y: number): ElementRecord => ({ id, globalId: `G${id}`, ifcClass: 'IfcWall', name: `W${id}`, storey: null, color: [1, 1, 1, 1], bounds: box(x, y) } as unknown as ElementRecord);
const scene = (): SceneModel => ({ schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys: [{ id: 0, name: 'Grade', elevation: 0 }], elements: [el(0, 10, 20), el(1, 40, 20), el(2, 70, 20)], relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map() } as unknown as SceneModel);

const D = 86400000;
const t0 = Date.UTC(2027, 0, 20);
const plan = (): FourDPlan => ({
  schema: 'xray-4d-plan/1', model: { identityKey: 'k', name: 'Haus.ifc' }, schedule: { project: 'TOWER', dataDate: '2027-01-20T08:00', sourceHash: 'abc123' },
  style: {} as never, window: { from: t0, to: t0 + 30 * D },
  elements: [0, 1, 2].map((i) => ({ globalId: `G${i}`, intervals: [{ from: t0 + i * D, to: t0 + (i + 1) * D, state: 'active' as const, task: `A${i + 1}00` }, { from: t0 + (i + 1) * D, to: t0 + 30 * D, state: 'complete' as const, task: `A${i + 1}00` }] })),
  tasks: [
    { code: 'A100', name: 'West wall', start: t0, end: t0 + D, critical: false, milestone: false, elements: 1 },
    { code: 'A200', name: 'Middle wall', start: t0 + D, end: t0 + 2 * D, critical: false, milestone: false, elements: 1 },
    { code: 'A300', name: 'East wall', start: t0 + 2 * D, end: t0 + 3 * D, critical: false, milestone: false, elements: 1 },
    { code: 'A900', name: 'Handover', start: t0 + 29 * D, end: t0 + 29 * D, critical: false, milestone: true, elements: 0 },
    { code: 'A950', name: 'Snagging', start: t0 + 20 * D, end: t0 + 25 * D, critical: false, milestone: false, elements: 0 },
  ],
  milestones: [], timeMap: [[t0, 0], [t0 + 30 * D, 10]], progress: [],
});
const pin = (n: number, x: number, y: number): FieldTopic => ({ ...topic({ pinNumber: n, title: `Issue ${n}`, topicType: 'Punch', topicStatus: 'Open', priority: 'High', pin: { position: [x, y, 1] } }) } as unknown as FieldTopic);
const source = (p: FourDPlan | null = plan()): OverheadSource => {
  const sc = scene();
  const topics = [pin(1, 11, 22), pin(2, 68, 21), pin(3, 40, 19)];
  const g = georefFromSite({ lat: 49.1, lon: 8.43, trueNorth: 12 }, [0, 0, 0])!;
  return { modelName: 'Haus.ifc', scene: sc, partition: null, box: null, issues: () => plainIssueSet(topics, sc), isPrivate: () => false, people: false, numberOf: (t) => t.pinNumber ?? 0, georef: g, geoStatus: 'From IfcSite', ...(p ? { progressPlan: () => p } : {}) };
};
const data = () => buildOverhead(source(), { region: { kind: 'model' }, filter: false, date: new Date('2026-12-04T10:00:00Z') });

describe('the activities near each pin', () => {
  const d = data();
  const pp = pageProgressFrom(plan(), source().scene, d.pins, progressPageId('Haus.ifc', 'abc123'), 'Haus.ifc')!;
  it('lists the located activities nearest first, then the others by start date; milestones are left out', () => {
    expect(pp.acts.map((a) => a.c)).toEqual(['A100', 'A200', 'A300', 'A950']);
    const codes = (n: number): string[] => pp.pin[n]!.map((i) => pp.acts[i]!.c);
    expect(codes(1)).toEqual(['A100', 'A200', 'A300']);
    expect(codes(2)[0]).toBe('A300');
    expect(codes(3)[0]).toBe('A200');
    expect(pp.pin[1]!.length).toBeLessThanOrEqual(NEAR_PER_PIN);
    expect(pp.acts[0]).toEqual({ c: 'A100', n: 'West wall', s: '2027-01-20', e: '2027-01-21' });
    expect(pp.project).toBe('TOWER');
    expect(pp.hash).toBe('abc123');
  });
  it('the page id depends on the model and the schedule file, not on the day', () => {
    expect(progressPageId('Haus.ifc', 'abc123')).toBe(pp.id);
    expect(progressPageId('Haus.ifc', 'other')).not.toBe(pp.id);
  });
  it('a plan without activities gives nothing', () => {
    expect(pageProgressFrom({ ...plan(), tasks: [] }, source().scene, d.pins, 'x', 'm')).toBeNull();
  });
});

describe('the pages', () => {
  const withProgress = (): ReturnType<typeof data> => { const d = data(); d.progress = pageProgressFrom(plan(), source().scene, d.pins, 'pid', 'Haus.ifc')!; return d; };
  it('carry the block, the data and the script in both forms, and nothing without the option', () => {
    for (const html of [buildOverheadHtml(withProgress()), buildOverheadHtml(withProgress(), { gps: true })]) {
      for (const id of ['xo-prog', 'xp-near', 'xp-list', 'xp-save', 'xp-date', 'xp-note', 'xp-pct', 'xo-prog-data']) expect(html).toContain(`id="${id}"`);
      expect(html).toContain('XO_PROG');
      expect(html).toMatch(/\.xp button\{[^}]*min-height:44px|\.xp button,\.xp input,\.xp select\{[^}]*min-height:44px/);
      expect(html).toContain("default-src 'none'");
    }
    for (const html of [buildOverheadHtml(data()), buildOverheadHtml(data(), { gps: true })]) { expect(html).not.toContain('id="xo-prog"'); expect(html).not.toContain('xp-save'); }
  });
  it('the progress script makes no network request and reads no position', () => {
    for (const bad of ['fetch(', 'XMLHttpRequest', 'sendBeacon', 'WebSocket', 'geolocation', 'watchPosition', 'EventSource', 'import(']) expect(PROGRESS_SCRIPT).not.toContain(bad);
    expect(PROGRESS_SCRIPT).toContain('localStorage');
  });
  it('the data block cannot end its script early', () => {
    const d = withProgress();
    d.progress!.acts[0]!.n = '</script><b>x';
    const html = buildOverheadHtml(d);
    expect(html).not.toContain('</script><b>x');
  });
});

describe('the progress file the page writes', () => {
  const xpFile = new Function(`${PROGRESS_FILE_JS}; return xpFile;`)() as (r: unknown[], p: unknown, now: string) => string;
  const P = { id: 'pid', model: 'Haus.ifc', project: 'TOWER', hash: 'abc123', dd: '2027-01-20T08:00', acts: [], pin: {} };
  const recs = [
    { id: 'f-1', c: 'A100', l: 'West wall', st: 'started', d: '2027-01-22', t: '2027-01-22T07:00:00.000Z' },
    { id: 'f-2', c: 'A200', l: 'Middle wall', st: 'percent', p: 40, d: '2027-01-22', t: '2027-01-22T08:00:00.000Z', note: 'north bay' },
    { id: 'f-3', c: 'A100', l: 'West wall', st: 'installed', d: '2027-01-23', t: '2027-01-23T09:00:00.000Z' },
  ];
  const text = xpFile(recs, P, '2027-01-23T10:00:00.000Z');
  it('is read by the viewer without a problem, with the activity as the target', () => {
    const r = parseProgress(text);
    expect(r.problems).toEqual([]);
    expect(r.file.records.map((x) => [x.target.kind, x.target.id, x.state, x.percent, x.origin])).toEqual([
      ['activity', 'A100', 'started', undefined, 'field'], ['activity', 'A200', 'percent', 40, 'field'], ['activity', 'A100', 'installed', undefined, 'field'],
    ]);
    expect(r.file.records.find((x) => x.note)!.note).toBe('north bay');
    expect(r.file.schedule).toEqual({ project: 'TOWER', sourceHash: 'abc123', dataDate: '2027-01-20T08:00' });
  });
  it('holds no position, no pin number, no name of a person', () => {
    const allowed = new Set(['schema', 'model', 'name', 'schedule', 'project', 'sourceHash', 'dataDate', 'created', 'records', 'id', 'target', 'kind', 'state', 'date', 'recordedAt', 'origin', 'percent', 'note', 'label']);
    const keys = new Set<string>();
    JSON.parse(text, function (this: unknown, k: string, v: unknown) { if (k && !/^\d+$/.test(k)) keys.add(k); return v; });
    for (const k of keys) expect(allowed.has(k), k).toBe(true);
    expect(text).not.toMatch(/lat|lon|position|accuracy|heading|"by"|"pin"/i);
  });
  it('the record that counts is the newest, and the viewer overlay uses it', () => {
    const r = parseProgress(text).file.records;
    const s = buildSchedule();
    s.tasks.push({ ...s.tasks.find((t) => t.code === 'A310')!, code: 'A100', id: 'id-A100' });
    const links: FourDLinks = { id: 'l', model: { identity_key: 'k' }, links: [] };
    const o = applyProgress(s, links, r);
    expect(o.applied.find((a) => a.code === 'A100')!.to.status).toBe('complete');
  });
});

describe('the export parameter', () => {
  it('is a job field and a command line flag', () => {
    expect(parseJobs([{ name: 'a', progress: true }])[0]!.progress).toBe(true);
    expect(() => parseJobs([{ progress: 'yes' }])).toThrow(/progress: expected boolean/);
    const c = parseCli(['run', 'issues.overhead', '--progress', '--progress-plan', 'build.4d.json', 'm.ifc']);
    expect(c.cmd === 'run' && c.params).toEqual([['progress', 'true'], ['progressPlan', 'build.4d.json']]);
    const b = parseCli(['batch', 'jobs.json', '--progress', 'm.ifc']);
    expect(b.cmd === 'run' && b.params.some((p) => p[0] === 'progress')).toBe(true);
  });
  const ctx = (p: FourDPlan | null, out: Array<{ name: string; text: string }>, planFile?: FourDPlan): Parameters<typeof issuesOverhead.execute>[0] => ({
    model: { scene: scene(), files: [{ name: 'Haus.ifc' }] }, viewer: true, host: 'viewer', log: () => undefined,
    services: { get: () => ({ overhead: { source: () => source(p) } }) },
    io: { write: async (name: string, text: string) => { out.push({ name, text: String(text) }); }, read: async () => ({ name: 'plan.4d.json', bytes: new TextEncoder().encode(JSON.stringify(planFile)) }) },
  } as never);
  it('writes the block with the plan of the 4D tab, from a plan file, and refuses without a plan', async () => {
    const a: Array<{ name: string; text: string }> = [];
    const r1 = await issuesOverhead.execute(ctx(plan(), a), { format: 'html', gps: true, progress: true, filter: false } as never);
    expect(r1.ok).toBe(true);
    expect(a[0]!.text).toContain('xo-prog-data');
    const b: Array<{ name: string; text: string }> = [];
    const r2 = await issuesOverhead.execute(ctx(null, b, plan()), { format: 'html', progressPlan: { $file: 'plan.4d.json' }, filter: false } as never);
    expect(r2.ok).toBe(true);
    expect(b[0]!.text).toContain('xo-prog-data');
    const c: Array<{ name: string; text: string }> = [];
    const r3 = await issuesOverhead.execute(ctx(null, c), { format: 'html', progress: true, filter: false } as never);
    expect(r3.ok).toBe(false);
    expect(!r3.ok && r3.error.message).toMatch(/needs a 4D plan/);
    const d: Array<{ name: string; text: string }> = [];
    expect((await issuesOverhead.execute(ctx(plan(), d), { format: 'svg', progress: true, filter: false } as never)).ok).toBe(false);
    const e: Array<{ name: string; text: string }> = [];
    await issuesOverhead.execute(ctx(plan(), e), { format: 'html', filter: false } as never);
    expect(e[0]!.text).not.toContain('xo-prog');
  });
});
