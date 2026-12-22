// Dispatch mode of the issue maps: one person is sent to do a necessary task (`dispatch`), the other issues of the subset near it are opportunistic
// ("if time"), everything else is left off. The model (roles, distances, levels, sheets), the refusals, the SVG and HTML markup (large solid task pins,
// small light ones, legend, Distance column, title), the public data block, the batch job and the command line on the process plant.
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, describe, expect, it, vi } from 'vitest';
import { georefFromSite } from '../src/map/geo';
import { DISPATCH_RADIUS_DEFAULT, dispatchTitle, distanceText, planDispatch } from '../src/issues/overheadDispatch';
import { SubsetError, parseJobs } from '../src/issues/issueSubset';
import { buildOverhead, plainIssueSet } from '../src/issues/overheadModel';
import type { OverheadSource } from '../src/issues/overheadModel';
import { buildOverheadHtml, buildOverheadSvg } from '../src/issues/overheadSvg';
import { buildIndexHtml } from '../src/issues/overheadIndex';
import { issuesOverhead, issuesOverheadBatch } from '../src/issues/overheadOpImpl';
import type { FieldTopic } from '../src/issues/fieldTypes';
import type { ElementRecord, SceneModel } from '../src/types';
import { modelIfc } from './ifcsave-helpers';
import { topic } from './field-helpers-a';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

vi.setConfig({ testTimeout: 300000 });
const dir = mkdtempSync(join(tmpdir(), 'xray-dispatch-'));
afterAll(() => rmSync(dir, { recursive: true, force: true }));

const el = (id: number): ElementRecord => ({ id, globalId: `G${String(id).padStart(21, '0')}`, ifcClass: 'IfcWall', name: `E${id}`, storey: 0, color: [1, 1, 1, 1], bounds: [0, 0, -2, 40, 3, 0] } as ElementRecord);
const scene: SceneModel = {
  schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys: [{ id: 0, name: 'Grade', elevation: 0 }, { id: 1, name: 'Deck', elevation: 4 }],
  elements: [el(0)], relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map([[el(0).globalId, 0]]),
} as unknown as SceneModel;

const mk = (n: number, type: string, title: string, x: number, y: number, level = 'Grade', secret = ''): FieldTopic =>
  topic({ pinNumber: n, title, topicType: type, pin: { position: [x, y, level === 'Deck' ? 4.5 : 0.5] } },
    { level: { name: level, elevation: level === 'Deck' ? 4 : 0, source: 'import' }, ...(secret ? { psets: { Field: { Secret: secret } } } : {}) });

// two dampers (the tasks) with issues round them: 12 at the origin, 20 at x = 100
const topics: FieldTopic[] = [
  mk(12, 'Fire damper', 'Fix fire damper', 0, 0),
  mk(13, 'Punch', 'Paint touch-up', 6, 0),        // 6 m from #12
  mk(14, 'RFI', 'Cable tray clash', 0, 9),        // 9 m from #12
  mk(15, 'Punch', 'Far away', 40, 0),             // 40 m: left off
  mk(16, 'Punch', 'On the deck above', 3, 0, 'Deck'),
  mk(20, 'Fire damper', 'Fix second damper', 100, 0),
  mk(21, 'Punch', 'Next to the second', 98, 4),
  mk(22, 'Punch', 'Halfway', 14, 0),              // 14 m from #12
];
const src = (list = topics, over: Partial<OverheadSource> = {}): OverheadSource => ({
  modelName: 'Plant.ifc', scene, partition: null, box: null, issues: () => plainIssueSet(list, scene), isPrivate: (_s, p) => p === 'Secret', people: false, numberOf: (t) => t.pinNumber ?? 0, ...over,
});
const nums = (l: readonly FieldTopic[]): number[] => l.map((t) => t.pinNumber!);

describe('planDispatch', () => {
  it('the tasks by a where filter, the issues within 15 m in plan on the same level as opportunistic, nearest first', () => {
    const p = planDispatch(topics, scene, { dispatch: "Type = 'Fire damper'" });
    expect(nums(p.tasks)).toEqual([12, 20]);
    expect(p.radius).toBe(DISPATCH_RADIUS_DEFAULT);
    expect(p.levels).toBe('same');
    expect(nums(p.sheet.opportunistic)).toEqual([21, 13, 14, 22]);
    const r = (n: number) => p.sheet.roles.get(topics.find((t) => t.pinNumber === n)!.guid)!;
    expect(r(12)).toEqual({ role: 'task' });
    expect(r(13)).toMatchObject({ role: 'opportunistic', distance: 6, nearTask: topics[0]!.guid });
    expect(r(21)).toMatchObject({ distance: 4.5, nearTask: topics.find((t) => t.pinNumber === 20)!.guid });
    expect(p.sheet.roles.has(topics.find((t) => t.pinNumber === 15)!.guid)).toBe(false);
    // the deck issue is above the damper: not on the same level
    expect(p.sheet.roles.has(topics.find((t) => t.pinNumber === 16)!.guid)).toBe(false);
  });
  it('dispatchRadius narrows or widens, dispatchLevels = all takes other levels too', () => {
    expect(nums(planDispatch(topics, scene, { dispatch: "Type = 'Fire damper'", radius: 7 }).sheet.opportunistic)).toEqual([21, 13]);
    expect(nums(planDispatch(topics, scene, { dispatch: "Type = 'Fire damper'", radius: 50 }).sheet.opportunistic)).toContain(15);
    expect(nums(planDispatch(topics, scene, { dispatch: '12', levels: 'all' }).sheet.opportunistic)).toEqual([16, 13, 14, 22]);
  });
  it('the tasks by pin numbers, with or without #, or by ids:', () => {
    expect(nums(planDispatch(topics, scene, { dispatch: '12, #20' }).tasks)).toEqual([12, 20]);
    expect(nums(planDispatch(topics, scene, { dispatch: 'ids:13' }).tasks)).toEqual([13]);
  });
  it('one sheet per task: its own opportunistic set, the other tasks left off', () => {
    const sheets = planDispatch(topics, scene, { dispatch: "Type = 'Fire damper'" }).perTask();
    expect(sheets.map((s) => nums(s.tasks))).toEqual([[12], [20]]);
    expect(nums(sheets[0]!.opportunistic)).toEqual([13, 14, 22]);
    expect(nums(sheets[1]!.opportunistic)).toEqual([21]);
    const twoNear = planDispatch([...topics, mk(30, 'Fire damper', 'Third damper', 4, 0)], scene, { dispatch: "Type = 'Fire damper'" }).perTask();
    expect(nums(twoNear[0]!.opportunistic)).not.toContain(30);
  });
  it('refuses with a clear message: nothing matches, a task without a pin, a bad radius or levels, a bad filter', () => {
    expect(() => planDispatch(topics, scene, { dispatch: "Type = 'Boiler'" })).toThrow(/no issue of the subset matches "Type = 'Boiler'"/);
    expect(() => planDispatch(topics, scene, { dispatch: '99' })).toThrow(SubsetError);
    expect(() => planDispatch([{ ...mk(1, 'X', 'No pin', 0, 0), pin: undefined } as FieldTopic], scene, { dispatch: '1' })).toThrow(/no pin/);
    expect(() => planDispatch(topics, scene, { dispatch: '12', radius: 0 })).toThrow(/dispatchRadius/);
    expect(() => planDispatch(topics, scene, { dispatch: '12', radius: -3 })).toThrow(/dispatchRadius/);
    expect(() => planDispatch(topics, scene, { dispatch: '12', levels: 'up' })).toThrow(/dispatchLevels/);
    expect(() => planDispatch(topics, scene, { dispatch: 'Nope = 1' })).toThrow(/dispatch:/);
    expect(() => planDispatch(topics, scene, { dispatch: '  ' })).toThrow(/dispatch:/);
  });
  it('words', () => {
    expect(distanceText('task', undefined, undefined)).toBe('Task');
    expect(distanceText('opportunistic', 6, 12)).toBe('6 m from #12');
    expect(distanceText(undefined, undefined, undefined)).toBe('');
    expect(dispatchTitle([topics[0]!], 4, (t) => t.pinNumber!)).toBe('Task #12 \u2014 Fix fire damper (and 4 nearby if time)');
    expect(dispatchTitle([topics[0]!], 0, (t) => t.pinNumber!)).toBe('Task #12 \u2014 Fix fire damper (nothing else nearby)');
    expect(dispatchTitle([topics[0]!, topics[5]!], 3, (t) => t.pinNumber!)).toBe('2 tasks (and 3 nearby if time)');
  });
});

/** The data of the page for the sheet of the tasks matching `dispatch`. */
function pageOf(dispatch: string, o: { radius?: number; levels?: string; georef?: boolean } = {}) {
  const plan = planDispatch(topics, scene, { dispatch, ...(o.radius ? { radius: o.radius } : {}), ...(o.levels ? { levels: o.levels } : {}) });
  const keep = new Set(plan.sheet.roles.keys());
  const source = src(topics.filter((t) => keep.has(t.guid)), o.georef ? { georef: georefFromSite({ lat: 49.1, lon: 8.43, trueNorth: 0 }, [0, 0, 0])!, geoStatus: 'From IfcSite' } : {});
  const data = buildOverhead(source, { region: { kind: 'model' }, filter: false, payload: true, detail: true, dispatch: { roles: plan.sheet.roles, radius: plan.radius, levels: plan.levels }, title: dispatchTitle(plan.tasks, plan.sheet.opportunistic.length, (t) => t.pinNumber!) });
  return { plan, data };
}

describe('the data of a dispatch page', () => {
  it('pins carry the role, distance and nearest task; tasks come first, then the others by distance', () => {
    const { data } = pageOf("Type = 'Fire damper'");
    expect(data.pins.map((p) => [p.n, p.role, p.distance, p.nearTask])).toEqual([
      [12, 'task', undefined, undefined], [20, 'task', undefined, undefined],
      [21, 'opportunistic', 4.5, 20], [13, 'opportunistic', 6, 12], [14, 'opportunistic', 9, 12], [22, 'opportunistic', 14, 12],
    ]);
    expect(data.dispatch).toEqual({ tasks: 2, opportunistic: 4, radius: 15, levels: 'same' });
    expect(data.title).toBe('2 tasks (and 4 nearby if time)');
  });
  it('the public block: role on every issue, distance and nearTask on the opportunistic, the settings in the page', () => {
    const { data } = pageOf('12');
    const html = buildOverheadHtml(data);
    const block = JSON.parse(/id="xray-issues"[^>]*>([\s\S]*?)<\/script>/.exec(html)![1]!);
    expect(block.page.dispatch).toEqual({ tasks: 1, opportunistic: 3, radius: 15, levels: 'same' });
    const by = Object.fromEntries(block.issues.map((i: { n: number }) => [i.n, i]));
    expect(by[12].role).toBe('task');
    expect(by[12]).not.toHaveProperty('distance');
    expect(by[13]).toMatchObject({ role: 'opportunistic', distance: 6, nearTask: 12 });
    expect(block.issues.map((i: { n: number }) => i.n)).toEqual([12, 13, 14, 22]);
  });
  it('a page without dispatch has no role, no distance and no dispatch settings', () => {
    const data = buildOverhead(src(), { region: { kind: 'model' }, filter: false, payload: true });
    expect(data.dispatch).toBeUndefined();
    const html = buildOverheadHtml(data);
    expect(html).not.toMatch(/"role"|nearTask|xo-task|xo-opp|If time/);
  });
});

describe('the markup of a dispatch page', () => {
  const { data } = pageOf("Type = 'Fire damper'");
  const svg = buildOverheadSvg(data);
  const html = buildOverheadHtml(data);
  it('task pins are larger and solid, opportunistic pins smaller and lighter, each with its class and a tooltip that says so', () => {
    const pin = (n: number): string => new RegExp(`<g[^>]*id="xo-p${n}"[^>]*>[\\s\\S]*?</g></g>`).exec(svg)![0];
    const r = (n: number): number => Number([...pin(n).matchAll(/<circle r="([\d.]+)" fill="#[0-9a-f]{6}"/gi)].pop()![1]);
    expect(pin(12)).toContain('class="xo-pin xo-task"');
    expect(pin(13)).toContain('class="xo-pin xo-opp"');
    expect(r(12)).toBeGreaterThan(9);
    expect(r(13)).toBeLessThan(9);
    expect(pin(13)).toContain('fill-opacity="0.55"');
    expect(pin(12)).not.toContain('fill-opacity="0.55"');
    expect(pin(12)).toContain('<title>Task: 12. Fix fire damper');
    expect(pin(13)).toContain('If time: 13. Paint touch-up (Punch, Open), 6 m from #12');
  });
  it('the legend says Task and If time with their counts, the title block has the dispatch line and the title', () => {
    expect(svg).toContain('>Task 2<');
    expect(svg).toContain('>If time 4<');
    expect(svg).toContain('4 if time within 15 m of a task (same level)');
    expect(svg).toContain('2 tasks (and 4 nearby if time)');
  });
  it('the table has a Distance column: "Task", then "6 m from #12", tasks first, sorting by metres', () => {
    expect(html).toContain('<button type="button">Distance</button>');
    const rows = [...html.matchAll(/<tr id="xo-r(\d+)"[^>]*class="(xo-task|xo-opp)"[^>]*>([\s\S]*?)<\/tr>/g)];
    expect(rows.map((m) => m[1])).toEqual(['12', '20', '21', '13', '14', '22']);
    const cell = (i: number): string[] => /<td data-v="([^"]*)">(Task|[\d.]+ m from #\d+)<\/td>/.exec(rows[i]![3]!)!.slice(1);
    expect(cell(0)).toEqual(['0', 'Task']);
    expect(cell(3)).toEqual(['6', '6 m from #12']);
    expect(html).toContain('#xo-table tbody tr.xo-opp td{color:var(--mu)}');
  });
  it('the panel names the role, the page stays self-contained and keeps its CSP', () => {
    expect(html).toContain("rl:i.role?(i.role==='task'?'Task'");
    expect(html).toContain("['Dispatch',p.rl]");
    expect(html).toContain("default-src 'none'");
    expect(html).toContain("connect-src 'none'");
    expect(html.replace(/xmlns="http:\/\/www\.w3\.org\/2000\/svg"/g, '')).not.toMatch(/https?:\/\/|<link|<script[^>]*src|<img|@import/i);
  });
  it('the GPS page has the same pins, legend and a From task column next to the distance from you', () => {
    const g = pageOf("Type = 'Fire damper'", { georef: true });
    const live = buildOverheadHtml(g.data, { gps: true });
    expect(live).toContain('class="xo-pin xo-task"');
    expect(live).toContain('Task 2');
    expect(live).toContain('If time 4');
    expect(live).toContain('<button type="button">From task</button>');
    expect(live).toContain('<button type="button">Distance</button>');
    expect(live).toContain('6 m from #12');
    expect(live).toContain("default-src 'none'");
  });
  it('issue text goes through the escapes, a private property never shows', () => {
    const evil = [mk(1, 'Fire damper', '<img src=x onerror=alert(1)> & "q"', 0, 0, 'Grade', 'TOPSECRET'), mk(2, 'Punch', '</script><b>x', 3, 0, 'Grade', 'TOPSECRET')];
    const plan = planDispatch(evil, scene, { dispatch: '1' });
    const d = buildOverhead(src(evil), { region: { kind: 'model' }, filter: false, payload: true, detail: true, props: ['Field.Secret'], dispatch: { roles: plan.sheet.roles, radius: 15, levels: 'same' }, title: dispatchTitle(plan.tasks, 1, (t) => t.pinNumber!) });
    const out = buildOverheadHtml(d);
    expect(out).not.toContain('<img src=x');
    expect(out).not.toContain('</script><b>');
    expect(out).not.toContain('TOPSECRET');
  });
});

describe('the index page', () => {
  it('shows the tasks and the if-time counts of each page', () => {
    const idx = buildIndexHtml({ title: 'T', modelName: 'M', date: new Date('2026-12-21'), rows: [
      { file: 'a.html', label: 'Task #12', issues: 4, bytes: 2000, detail: '', dispatch: { tasks: 1, opportunistic: 3 } },
      { file: 'b.html', label: 'Task #20', issues: 2, bytes: 2000, detail: '', dispatch: { tasks: 1, opportunistic: 1 } },
    ] });
    expect(idx).toContain('<th class="n">Tasks</th><th class="n">If time</th>');
    expect(idx).toContain('<td class="n">4</td><td class="n">1</td><td class="n">3</td>');
    expect(buildIndexHtml({ title: 'T', modelName: 'M', date: new Date(), rows: [{ file: 'a.html', label: 'x', issues: 1, bytes: 1, detail: '' }] })).not.toContain('If time');
  });
});

describe('the job keys', () => {
  it('dispatch, dispatchRadius and dispatchLevels are job fields with their types', () => {
    const j = parseJobs({ jobs: [{ name: 'a', dispatch: "Type = 'Fire damper'", dispatchRadius: 20, dispatchLevels: 'all', splitBy: 'task' }] });
    expect(j[0]).toMatchObject({ dispatch: "Type = 'Fire damper'", dispatchRadius: 20, dispatchLevels: 'all', splitBy: 'task' });
    expect(() => parseJobs([{ dispatch: 12 }])).toThrow(/jobs\[0\]\.dispatch: expected string/);
    expect(() => parseJobs([{ dispatchRadius: 'far' }])).toThrow(/dispatchRadius: expected number/);
    expect(parseJobs({ defaults: { dispatchRadius: 10 }, jobs: [{ dispatch: '1' }] })[0]!.dispatchRadius).toBe(10);
  });
});

// ---------------------------------------------------------------- the command line, process plant

const model = modelIfc('Process-Plant.ifc');
const list = join(__dirname, '../public/samples/process-plant-punch.json');
async function cli(argv: string[]): Promise<{ code: number; err: string; json: any }> {
  let out = '';
  let err = '';
  const code = (await run(argv, { out: (s: string) => (out += `${s}\n`), err: (s: string) => (err += `${s}\n`) })) as number;
  let json: unknown = null;
  try { json = JSON.parse(out); } catch { /* text */ }
  return { code, err, json };
}
const blockOf = (html: string): any => JSON.parse(/id="xray-issues"[^>]*>([\s\S]*?)<\/script>/.exec(html)![1]!.replace(/\\u003c/g, '<'));

describe('dispatch on the command line (Process-Plant, sample punch list)', () => {
  it('one page for two tasks: roles in the data block, the plan framed on the tasks, nothing else of the list', async () => {
    const out = join(dir, 'one.html');
    const r = await cli(['run', 'issues.overhead', '--param', 'format=html', '--param', 'dispatch=ids:PP-005,PP-009', '--issues', list, '--json', '--out', out, model]);
    expect(r.code).toBe(0);
    expect(r.json.value.dispatch).toMatchObject({ tasks: 2, radius: 15, levels: 'same' });
    const b = blockOf(readFileSync(out, 'utf8'));
    expect(b.issues.filter((i: any) => i.role === 'task').map((i: any) => i.externalId)).toEqual(['PP-005', 'PP-009']);
    const opp = b.issues.filter((i: any) => i.role === 'opportunistic');
    expect(opp.length).toBe(8);
    expect(opp.every((i: any) => i.distance <= 15 && [5, 9].includes(i.nearTask))).toBe(true);
    // the default order is a walking route per task: steps 1, 2, ... from each, and the clock only goes on
    for (const task of [5, 9]) expect(opp.filter((i: any) => i.nearTask === task).map((i: any) => i.walkStep)).toEqual(opp.filter((i: any) => i.nearTask === task).map((_: any, k: number) => k + 1));
    expect(b.issues.map((i: any) => i.atMinute)).toEqual([...b.issues.map((i: any) => i.atMinute)].sort((a, c) => a - c));
    expect(b.page.dispatch.walk.map((w: any) => w.task)).toEqual([5, 9]);
    const d = await cli(['run', 'issues.overhead', '--param', 'format=html', '--param', 'dispatch=ids:PP-005,PP-009', '--param', 'dispatchOrder=distance', '--issues', list, '--out', join(dir, 'dist.html'), model]);
    expect(d.code).toBe(0);
    const dist = blockOf(readFileSync(join(dir, 'dist.html'), 'utf8'));
    const far = dist.issues.filter((i: any) => i.role === 'opportunistic').map((i: any) => i.distance);
    expect(far).toEqual([...far].sort((a, c) => a - c));
    expect(dist.page.dispatch).not.toHaveProperty('walk');
    expect(readFileSync(join(dir, 'dist.html'), 'utf8')).not.toMatch(/class="xo-route"|class="xo-stop"|>Walk</);
    expect(dist.issues.every((i: any) => !("walkStep" in i) && !("estimate" in i))).toBe(true);
    expect(b.issues.length).toBeLessThan(81);
    expect(b.page.title).toBe('2 tasks (and 8 nearby if time)');
  });
  it('splitBy=task: one page per task with its own opportunistic set, and an index with the counts', async () => {
    const o = join(dir, 'split');
    const r = await cli(['run', 'issues.overhead', '--param', 'format=html', '--param', "dispatch=externalId IN ('PP-005', 'PP-009')", '--param', 'dispatchRadius=10', '--param', 'splitBy=task', '--issues', list, '--out', `${o}/`, model]);
    expect(r.code).toBe(0);
    const files = r.json.value.files as Array<{ file: string; label: string; issues: number; tasks: number; opportunistic: number }>;
    expect(files.map((f) => f.file)).toEqual(['Process-Plant-task-5-solid.html', 'Process-Plant-task-9-solid.html']);
    expect(files.every((f) => f.tasks === 1 && f.issues === 1 + f.opportunistic)).toBe(true);
    expect(files[0]!.label).toMatch(/^Task #5 \u2014 .+\(and \d+ nearby if time\)$/);
    for (const f of files) {
      const b = blockOf(readFileSync(join(o, f.file), 'utf8'));
      expect(b.issues.filter((i: any) => i.role === 'task')).toHaveLength(1);
      expect(b.issues.every((i: any) => i.role === 'task' || i.distance <= 10)).toBe(true);
    }
    const index = readFileSync(join(o, 'index.html'), 'utf8');
    expect(index).toContain('<th class="n">Tasks</th><th class="n">If time</th>');
    expect(index).toContain('Process-Plant-task-5-solid.html');
  });
  it('with a bbox, since and changedOnly the tasks stay, and the page is still a page', async () => {
    const first = join(dir, 'since1');
    const a = await cli(['run', 'issues.overhead', '--param', 'format=html', '--param', 'dispatch=ids:PP-005', '--param', 'splitBy=task', '--issues', list, '--out', `${first}/`, model]);
    expect(a.code).toBe(0);
    const o = join(dir, 'since2');
    const b = await cli(['run', 'issues.overhead', '--param', 'format=html', '--param', 'dispatch=ids:PP-005', '--param', 'splitBy=task', '--param', 'changedOnly=true', '--since', join(first, 'issues-state.json'), '--issues', list, '--out', `${o}/`, model]);
    expect(b.code).toBe(0);
    const html = readFileSync(join(o, 'Process-Plant-task-5-solid.html'), 'utf8');
    expect(blockOf(html).issues.filter((i: any) => i.role === 'task')).toHaveLength(1);
    const c = await cli(['run', 'issues.overhead', '--param', 'format=svg', '--param', 'dispatch=ids:PP-005', '--param', 'bbox=-100000,-100000,100000,100000', '--issues', list, '--out', join(dir, 'bb.svg'), model]);
    expect(c.code).toBe(0);
    expect(readFileSync(join(dir, 'bb.svg'), 'utf8')).toContain('xo-task');
  });
  it('a batch job with dispatch', async () => {
    const jobs = join(dir, 'jobs.json');
    const o = join(dir, 'batch');
    const fs = await import('node:fs');
    fs.writeFileSync(jobs, JSON.stringify({ jobs: [{ name: 'crew-a', dispatch: 'ids:PP-005', dispatchRadius: 12, format: 'html' }, { name: 'plain', where: "Priority = 'High'", format: 'svg' }] }));
    const r = await cli(['batch', jobs, '--issues', list, '--out', `${o}/`, model]);
    expect(r.code).toBe(0);
    const files = r.json.value.files as Array<{ file: string; tasks?: number }>;
    expect(files[0]!.tasks).toBe(1);
    expect(files[1]!.tasks).toBeUndefined();
    const b = blockOf(readFileSync(join(o, files[0]!.file), 'utf8'));
    expect(b.page.dispatch.radius).toBe(12);
    expect(readFileSync(join(o, files[1]!.file), 'utf8')).not.toContain('xo-task');
    const bad = await cli(['batch', (() => { const p = join(dir, 'jobs2.json'); fs.writeFileSync(p, JSON.stringify([{ name: 'x', dispatch: "Type = 'Nonexistent'" }])); return p; })(), '--issues', list, '--out', `${join(dir, 'b2')}/`, model]);
    expect(bad.code).toBe(1);
    expect(bad.err).toMatch(/jobs\[0\] \(x\): dispatch: no issue of the subset matches/);
  });
  it('refusals: nothing matches, near, a stray dispatchRadius, splitBy=task without dispatch, another splitBy, a private property', async () => {
    const base = ['run', 'issues.overhead', '--issues', list, '--out', join(dir, 'x.svg')];
    const bad = async (...params: string[]) => cli([...base, ...params.flatMap((p) => ['--param', p]), model]);
    const r1 = await bad("dispatch=Type = 'Nonexistent'");
    expect(r1.code).toBe(1);
    expect(r1.err).toMatch(/dispatch: no issue of the subset matches "Type = 'Nonexistent'"/);
    const r2 = await bad('dispatch=ids:PP-005', 'near=#1', 'radius=10');
    expect(r2.code).toBe(1);
    expect(r2.err).toMatch(/dispatch: not with near/);
    const r3 = await bad('dispatchRadius=20');
    expect(r3.code).toBe(1);
    expect(r3.err).toMatch(/dispatchRadius: these are for dispatch mode/);
    const r4 = await bad('splitBy=task');
    expect(r4.code).toBe(1);
    expect(r4.err).toMatch(/splitBy=task/);
    const r5 = await bad('dispatch=ids:PP-005', 'splitBy=level');
    expect(r5.code).toBe(1);
    expect(r5.err).toMatch(/only splitBy=task/);
    const r6 = await bad('dispatch=ids:PP-005', 'dispatchRadius=0');
    expect(r6.code).toBe(1);
    expect(r6.err).toMatch(/dispatchRadius/);
    const r7 = await bad('dispatch=ids:PP-005', 'dispatchLevels=up');
    expect(r7.code).toBe(1);
  });
  it('the operators are the ones the page builders use', () => {
    expect(typeof issuesOverhead.execute).toBe('function');
    expect(typeof issuesOverheadBatch.execute).toBe('function');
  });
});
